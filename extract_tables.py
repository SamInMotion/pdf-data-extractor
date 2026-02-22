"""
extract_tables.py

Extracts structured data from PDF financial reports.
Takes a PDF with embedded tables (quarterly reports, invoices, ESG filings)
and outputs clean CSV and JSON. Handles multi-row headers, merged cells,
and mixed text/table layouts.

Usage:
    python extract_tables.py sample_data/nordvik_q3_2025_financial_summary.pdf

Output:
    output/key_financial_indicators.csv
    output/revenue_by_segment.csv
    output/revenue_by_region.csv
    output/operating_expenses.csv
    output/extraction_report.json
"""

import pdfplumber
import pandas as pd
import json
import sys
import os
from datetime import datetime


def clean_cell(value):
    """Clean extracted cell values."""
    if value is None:
        return ""
    text = str(value).strip()
    # Collapse internal whitespace/newlines
    text = " ".join(text.split())
    return text


def extract_tables_from_page(page, page_num):
    """Extract tables from a single page using line-based detection."""
    
    # First try: use lines (works well with styled tables)
    tables = page.extract_tables({
        "vertical_strategy": "lines_strict",
        "horizontal_strategy": "lines_strict",
        "snap_tolerance": 4,
    })
    
    if not tables or all(len(t) < 2 for t in tables):
        # Fallback: text-based detection
        tables = page.extract_tables({
            "vertical_strategy": "text",
            "horizontal_strategy": "text",
            "snap_tolerance": 5,
            "join_tolerance": 5,
            "min_words_vertical": 2,
            "min_words_horizontal": 1,
        })
    
    results = []
    for i, table in enumerate(tables):
        if table and len(table) >= 2:
            cleaned = []
            for row in table:
                cleaned_row = [clean_cell(cell) for cell in row]
                # Skip rows that are entirely empty
                if any(c for c in cleaned_row):
                    cleaned.append(cleaned_row)
            if cleaned:
                results.append({
                    "page": page_num,
                    "table_index": i,
                    "raw_rows": len(table),
                    "cleaned_rows": len(cleaned),
                    "data": cleaned
                })
    
    return results


def identify_table(headers):
    """Match extracted table to known structure based on header content."""
    header_text = " ".join(h.lower() for h in headers if h)
    
    if "metric" in header_text and ("q3" in header_text or "ytd" in header_text):
        return "key_financial_indicators"
    elif "business segment" in header_text or ("segment" in header_text and "share" in header_text):
        return "revenue_by_segment"
    elif "region" in header_text and "employee" in header_text:
        return "revenue_by_region"
    elif "expense" in header_text or "% of revenue" in header_text:
        return "operating_expenses"
    else:
        return None


def parse_financial_table(raw_data):
    """Convert raw extracted rows into a clean DataFrame."""
    if not raw_data or len(raw_data) < 2:
        return None
    
    # Handle multi-line headers (common in PDF tables)
    # Check if first row looks like a header
    header = raw_data[0]
    data_rows = raw_data[1:]
    
    # Some headers get split across columns due to newlines in PDF
    # Normalize header names
    clean_headers = []
    seen = {}
    for h in header:
        h = clean_cell(h)
        # Fix common extraction artifacts
        h = h.replace("\n", " ").replace("  ", " ")
        # Handle duplicate column names
        if h in seen:
            seen[h] += 1
            h = f"{h} ({seen[h]})"
        else:
            seen[h] = 1
        clean_headers.append(h)
    
    # Build DataFrame
    df = pd.DataFrame(data_rows, columns=clean_headers)
    
    # Drop fully empty columns
    df = df.loc[:, df.any()]
    
    # Strip whitespace from all string columns
    for col in df.columns:
        try:
            df[col] = df[col].str.strip()
        except AttributeError:
            pass
    
    return df


def try_text_extraction(page, page_num):
    """
    Fallback: extract tables by parsing structured text lines.
    Useful when pdfplumber's table detection fails on styled tables.
    """
    text = page.extract_text()
    if not text:
        return []
    
    lines = text.strip().split("\n")
    tables = []
    current_table = []
    in_table = False
    
    for line in lines:
        stripped = line.strip()
        # Heuristic: table rows tend to have multiple space-separated numbers
        # or percentage signs
        num_count = sum(1 for word in stripped.split() 
                       if any(c.isdigit() for c in word))
        
        if num_count >= 3:
            if not in_table:
                # Check if previous line was a header
                if current_table:
                    tables.append(current_table)
                current_table = []
                in_table = True
            current_table.append(stripped)
        elif in_table and num_count >= 1 and len(stripped.split()) >= 3:
            current_table.append(stripped)
        else:
            if in_table and current_table:
                tables.append(current_table)
                current_table = []
            in_table = False
    
    if current_table:
        tables.append(current_table)
    
    # Convert text-based tables to structured format
    results = []
    for i, table_lines in enumerate(tables):
        if len(table_lines) >= 2:
            parsed_rows = []
            for line in table_lines:
                # Split on 2+ spaces (common delimiter in text-extracted tables)
                parts = [p.strip() for p in line.split("  ") if p.strip()]
                parsed_rows.append(parts)
            results.append({
                "page": page_num,
                "table_index": i,
                "raw_rows": len(table_lines),
                "cleaned_rows": len(parsed_rows),
                "data": parsed_rows,
                "method": "text_fallback"
            })
    
    return results


def extract_pdf(pdf_path, output_dir="output"):
    """Main extraction pipeline."""
    
    os.makedirs(output_dir, exist_ok=True)
    
    if not os.path.exists(pdf_path):
        print(f"Error: File not found: {pdf_path}")
        sys.exit(1)
    
    print(f"Processing: {pdf_path}")
    print(f"Output directory: {output_dir}/")
    print("-" * 50)
    
    extraction_log = {
        "source_file": os.path.basename(pdf_path),
        "extracted_at": datetime.now().isoformat(),
        "pages_processed": 0,
        "tables_found": 0,
        "tables_exported": [],
        "warnings": []
    }
    
    all_tables = []
    
    with pdfplumber.open(pdf_path) as pdf:
        extraction_log["pages_processed"] = len(pdf.pages)
        print(f"Pages: {len(pdf.pages)}")
        
        for page_num, page in enumerate(pdf.pages, 1):
            print(f"\nPage {page_num}:")
            
            # Primary extraction
            tables = extract_tables_from_page(page, page_num)
            
            if not tables:
                # Fallback to text-based extraction
                print(f"  Line-based extraction found nothing, trying text fallback...")
                tables = try_text_extraction(page, page_num)
            
            for t in tables:
                print(f"  Found table: {t['cleaned_rows']} rows")
                all_tables.append(t)
    
    extraction_log["tables_found"] = len(all_tables)
    print(f"\nTotal tables extracted: {len(all_tables)}")
    print("-" * 50)
    
    # Process and export each table
    exported_count = 0
    for table_info in all_tables:
        data = table_info["data"]
        if not data or len(data) < 2:
            continue
        
        # Try to identify the table
        table_name = identify_table(data[0])
        
        if table_name is None:
            # Try second row (sometimes header spans two rows)
            if len(data) > 1:
                table_name = identify_table(data[1])
        
        if table_name is None:
            table_name = f"table_p{table_info['page']}_{table_info['table_index']}"
            extraction_log["warnings"].append(
                f"Could not identify table on page {table_info['page']}, "
                f"exported as {table_name}"
            )
        
        # Parse to DataFrame
        df = parse_financial_table(data)
        if df is not None and not df.empty:
            csv_path = os.path.join(output_dir, f"{table_name}.csv")
            df.to_csv(csv_path, index=False)
            
            json_path = os.path.join(output_dir, f"{table_name}.json")
            df.to_json(json_path, orient="records", indent=2)
            
            exported_count += 1
            export_info = {
                "name": table_name,
                "source_page": table_info["page"],
                "rows": len(df),
                "columns": list(df.columns),
                "csv_file": f"{table_name}.csv",
                "json_file": f"{table_name}.json"
            }
            extraction_log["tables_exported"].append(export_info)
            
            print(f"\nExported: {table_name}")
            print(f"  Rows: {len(df)}, Columns: {len(df.columns)}")
            print(f"  → {csv_path}")
            print(f"  → {json_path}")
    
    # Save extraction report
    report_path = os.path.join(output_dir, "extraction_report.json")
    with open(report_path, "w") as f:
        json.dump(extraction_log, f, indent=2)
    print(f"\nExtraction report: {report_path}")
    
    print(f"\nDone. {exported_count} tables exported to {output_dir}/")
    return extraction_log


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python extract_tables.py <pdf_file> [output_dir]")
        print("Example: python extract_tables.py sample_data/nordvik_q3_2025_financial_summary.pdf")
        sys.exit(1)
    
    pdf_file = sys.argv[1]
    out_dir = sys.argv[2] if len(sys.argv) > 2 else "output"
    
    extract_pdf(pdf_file, out_dir)
