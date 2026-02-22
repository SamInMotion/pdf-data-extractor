# pdf-data-extractor

Takes a PDF financial report and pulls out all the tables as clean CSV and JSON files. Built for quarterly reports, invoices, and ESG filings where you need the numbers in a spreadsheet, not trapped in a PDF.

## What it does

Feed it a PDF like the included sample (a 2-page quarterly report with 4 tables), and it gives you:

```
output/
├── key_financial_indicators.csv
├── key_financial_indicators.json
├── revenue_by_segment.csv
├── revenue_by_segment.json
├── revenue_by_region.csv
├── revenue_by_region.json
├── operating_expenses.csv
├── operating_expenses.json
└── extraction_report.json
```

The extraction report logs which pages were processed, how many tables were found, and flags anything that needed manual review.

### Example output (revenue_by_region.csv)

```
Region,Q3 2025 (NOK m),Q3 2024 (NOK m),YoY Change,Employees
Norway,22.8,21.3,+7.0%,98
Sweden,11.4,9.7,+17.5%,42
Denmark,6.9,5.8,+19.0%,24
Finland,3.4,3.1,+9.7%,14
Other (EU/UK),2.8,2.2,+27.3%,9
Total,47.3,42.1,+12.4%,187
```

## Usage

```bash
pip install -r requirements.txt
python extract_tables.py sample_data/nordvik_q3_2025_financial_summary.pdf
```

Output lands in `output/` by default, or pass a second argument for a different folder:

```bash
python extract_tables.py your_report.pdf results/
```

## How it works

The script opens the PDF with `pdfplumber` and tries line-based cell detection first. If that doesn't find anything (common with styled reports that use background colors instead of grid lines), it falls back to text-based extraction. Each table gets matched to a known structure by checking the header content, then cleaned up and exported.

It handles a few things that trip up simpler approaches:
- Styled headers with colored backgrounds
- Column headers split across two lines (like "Q3 2025\n(NOK m)")
- Duplicate column names across comparison periods, which break pandas if you don't catch them
- Summary rows mixed in with data
- Multiple tables on the same page with narrative text between them

## Sample data

The included PDF (`nordvik_q3_2025_financial_summary.pdf`) is a fictional quarterly report for a Nordic energy consultancy. Two pages, four tables, mixed text and data. The kind of thing you'd get from a client who needs the numbers in a spreadsheet.

## Requirements

- Python 3.8+
- pdfplumber
- pandas
