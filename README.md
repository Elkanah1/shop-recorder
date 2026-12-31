# Shop recorder

An AI agent that helps a bookkeeper record a small shop's papers. It reads photos of receipts and sales notebook pages, checks the figures, and builds an Excel workbook with a monthly report. **The AI records, and a person checks every paper before it is saved.**

![Checking a sales page against the photo](images/check.png)

*The shop and all figures in the pictures are made up.*

## The problem

Many small shops in Kenya keep paper receipts and a sales notebook. Typing them up is slow. An AI can read them quickly, but it can also misread a figure and still sound sure. So this project puts checks and a person between the AI and the books.

## How it works

1. A Claude model reads each photo and returns rows: date, item, quantity, price, total, payment, supplier and invoice number. It is told to say what it could not read instead of guessing.
2. Python, not the AI, checks the rows. If something is wrong, the AI looks at the photo once more.
3. The person compares each row with the paper, corrects it, and saves it or leaves the paper out.
4. Recorded M-Pesa payments are matched to the statement.
5. The saved rows go into an Excel workbook that calculates profit, stock, debts and money.

## What the checks find

- Totals that do not equal quantity x price, or do not fit the normal price
- Dates outside the month, and missing details
- Papers that look the same as an earlier one
- Payments on only one side of the M-Pesa match

Some mistakes pass every check, such as a wrong supplier name or a wrong invoice number. Only comparing with the paper finds those.

## Testing

- Automated tests cover the checks, duplicate search, statement reading, Excel file and the agent's second look: `python -m pytest`
- The whole app was run in a browser on 14 made-up papers, with a stand-in for the AI.
- **Not measured yet:** how accurately the live AI reads papers, especially handwriting. No accuracy figure is claimed here. It has also not been tried on a real M-Pesa export.

## Run it

Needs Python and a Claude API key, which is paid for by use.

    python -m pip install -r requirements.txt
    python -m streamlit run app.py

On Windows, you can double-click `start_windows.bat`. The app asks for the key each time and does not save it. The default model is `claude-sonnet-5-6`. Set `SHOP_AGENT_MODEL` to use another.

## Privacy

- Photos are sent to Anthropic to be read. Get the shop owner's permission first, and cover PINs and ID numbers.
- Records stay on your computer in the `data` folder and in folders starting with `saved`. Never upload these.

## Limits

- One shop and one month at a time.
- Debts paid, owner money and transfers are typed into the Excel file by hand.
- It is not tax software.

## Files

| File | What it does |
|---|---|
| `app.py` | The screens |
| `agent.py` | Sends the photo to the AI and asks for a second look |
| `checks.py` | Rules, duplicate search and M-Pesa matching |
| `books.py` | Reads the statement and writes the Excel file |
| `test_recorder.py` | Tests |

## How it was built

Built with the help of Claude, an AI assistant, which wrote the code. My part was the idea, working through three practice sets of made-up shop papers, and reporting problems. One of those, an unclear message about discounted prices, was fixed in this version.

## Copyright

Copyright (c) 2026 Elkanah1. All rights reserved. This code is public so that you can view it as part of my portfolio. Please ask me before you copy, use or sell it.
