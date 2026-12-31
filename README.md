# Shop Recorder

A Python and Streamlit bookkeeping assistant for a small shop. It uses the Claude API to read photos of receipts and sales notebook pages, applies deterministic checks in Python, and creates an Excel workbook from records that a person has reviewed and approved.

**Core principle:** AI extracts the information; Python checks it; a person compares it with the original paper and decides what is approved.

> This is a portfolio and practice project. Use fictional or permissioned records when testing. It is not accounting, tax, or audit software.

## What it does

- **Read paper records:** Upload JPG, PNG, or WebP photos of receipts and sales notebook pages. The Claude model returns structured rows such as date, item, quantity, price, total, payment method, supplier/customer, and invoice number.
- **Check the extracted rows:** Python validates required fields, dates, quantities, totals, configured selling prices, and selected invoice details. If a correctable problem is found, the agent can inspect the image once more.
- **Keep a person in control:** Review the original image beside the extracted rows, edit the fields, then approve the paper or leave it out. Only approved records are included in the generated workbook.
- **Review possible duplicates:** The application flags papers with matching invoice details or matching dates, item lines, and amounts.
- **Compare M-Pesa activity:** Import a CSV or Excel statement and compare recorded M-Pesa transactions with statement lines by date, direction, and amount. Unmatched entries are shown for review.
- **Generate an Excel workbook:** Create a workbook from the supplied template, with separate Sales, Purchases, and Expenses sheets and supporting stock/debt sheets and calculations from the template.

## How the validation works

The checks are ordinary Python rules, not AI judgments. They can flag:

- Missing or invalid dates and dates outside the selected month.
- Missing item names, invalid expense types, missing quantities or totals, and invalid payment methods.
- Totals that do not agree with quantity multiplied by the available unit price or configured normal selling price.
- Sales prices that differ from the configured normal price (flagged for a person to inspect).
- Missing eTIMS invoice numbers where the configured rules expect one (flagged for review).
- Possible duplicate papers.

These checks do **not** prove that a record is correct. For example, a supplier name or invoice number can be misread while still passing numerical checks. The reviewer must compare every entry with the source paper before approving it.

## Project workflow

1. Choose a shop name and the month being recorded.
2. Enter a Claude API key in the application (or provide `ANTHROPIC_API_KEY` in the environment).
3. Upload photos and let the agent extract the rows.
4. Compare each extraction with its photo, correct any errors, and approve it or leave it out.
5. Optionally upload an M-Pesa CSV/XLSX statement and review matched and unmatched transactions.
6. Complete the stock information and generate/download the Excel workbook.

## Run locally

Requirements: Python 3.10 or later is recommended.

```bash
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

On Windows, you can also double-click `start_windows.bat` after installing Python and the dependencies.

The application uses the Claude API for image reading. API usage may incur charges under the Anthropic account used. The default model is `claude-sonnet-5-6`; set `SHOP_AGENT_MODEL` to select another supported model.

## Tests

Run the automated test suite from the project directory:

```bash
python -m pytest -q
```

The included tests use a stand-in (fake client) for the AI API, so they do not require a Claude API key or make live API calls. They cover validation rules, duplicate detection, workbook generation, M-Pesa statement parsing/matching, and the agent's second-look flow. In the supplied project archive, all **5 tests passed** in the local test run.

This test result does not establish live OCR accuracy. Live reading of real handwriting, real shop documents, and different M-Pesa export formats has not been benchmarked in this project.

## Data handling and privacy

- Receipt photos are sent to Anthropic when the AI reading step is used. Obtain the shop owner's permission before sending business documents, and cover PINs, identity numbers, and other unnecessary sensitive information.
- The app stores its working records and photos locally in the `data/` directory. When starting another shop/month, the app can move the previous working folder into a directory whose name begins with `saved `.
- Do **not** commit `data/`, `saved */`, `.env` files, API keys, real customer/supplier records, or real receipts to GitHub.
- The app's API-key field is a password-style input and the application does not write the entered key into its shop data files. An environment variable supplied by the user remains managed by that user's environment.

## Scope and limitations

- The application is designed to record one shop and one selected month at a time.
- M-Pesa matching currently compares date, direction, and amount; it is a reconciliation aid, not proof that a payment belongs to a particular customer or invoice.
- The workbook requires the user to complete relevant stock information. Incorrect or missing costs and opening quantities can affect the workbook's profit calculations.
- Debts paid, owner contributions, and bank transfers are not automatically extracted as separate transaction types; they may need to be entered manually in the workbook.
- The project is not tax software and does not replace professional bookkeeping or accounting review.

## Main files

| File | Purpose |
|---|---|
| `app.py` | Streamlit interface and approval workflow |
| `agent.py` | Claude API image reading, structured extraction, and one additional look after validation feedback |
| `checks.py` | Deterministic validation, duplicate detection, and M-Pesa matching rules |
| `books.py` | M-Pesa statement parsing and Excel workbook generation |
| `books/Template.xlsx` | Workbook template |
| `test_recorder.py` | Automated tests using a fake AI client |
| `requirements.txt` | Python dependencies |
| `start_windows.bat` | Windows launch helper |
| `.streamlit/config.toml` | Streamlit configuration |

## Development note

Developed with AI-assisted coding. The project work included defining the bookkeeping workflow, testing the rules with practice records, reviewing outputs against the source material, and refining the application. The automated tests deliberately use a fake AI client so that the core checks and workbook logic can be tested without API charges.

## Copyright

Copyright (c) 2026 Elkanah1. All rights reserved.

This repository is published for portfolio viewing. No licence is granted to copy, modify, distribute, or use this code commercially without prior written permission from the copyright holder. Public visibility does not mean the code is open source.
