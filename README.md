# Week 1: Logistics Data Collection and Cleaning

YUVA Intern, Logistics Data Science Analyst Internship. Author: Daem Anas.

## Objectives
Collect a public logistics dataset with Python, explore it, find quality problems, clean and validate it, and document every decision.

## Dataset
- **Name:** Supply Chain Shipment Pricing Data (SCMS Delivery History), USAID
- **Original source:** https://data.usaid.gov/d/a3rc-nmf6
- **Catalogue record:** https://data.amerigeoss.org/dataset/supply-chain-shipment-pricing-data
- **Copy downloaded:** https://github.com/MatheusNelvam/DB2-RDF-Project (pinned commit, SHA-256 checked)
- **Licence:** the dataset page lists CC BY-ND 4.0, while the catalogue's access note mentions CC BY. This project follows the stricter one: the raw file is unmodified and attributed, and the cleaned CSV is git-ignored.

## Installation
```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## How to run (from the project folder, in this order)
```bash
python src/data_collection.py    # download/verify and inspect
python src/data_exploration.py   # profile the raw data, charts
python src/data_cleaning.py      # clean, validate, export
```
`src/generate_report.py` rebuilds the Word report from these results.

## Cleaning workflow
1. Standardise column names; fix spacing and one encoding error.
2. Remove exact duplicates; flag rows identical except for ID.
3. Label unknown shipment mode `Unknown` and non-applicable dosage `Not Applicable`.
4. Parse five date columns; keep reasons for empty dates.
5. Split weight and freight into number, status and reference ID (nothing is invented).
6. Estimate blank insurance as yearly median rate x line value, with a flag.
7. Run integrity rules, add flags, reload and validate the output.

## Results
| Metric | Before | After |
|---|---|---|
| Rows | 10,324 | 10,324 |
| Columns | 33 | 46 |
| Exact duplicates | 0 | 0 |
| Blank or placeholder cells (7 columns) | 18,874 | 16,491 true nulls, reasons recorded |
| Text cells with spacing/encoding faults | 94 | 0 |
| Blank insurance values | 287 | 0 |

88.51% of shipment lines were delivered on or before the scheduled date.

## Structure
```
dataset/       original_dataset.csv
output/        cleaned CSV, summaries, logs
src/           data_collection.py, data_exploration.py, data_cleaning.py, generate_report.py
reports/       Week_1_Final_Report.docx, submission_description.txt
screenshots/   generated charts
```
