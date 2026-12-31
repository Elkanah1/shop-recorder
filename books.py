"""Read the template, read the M-Pesa file, and write approved rows to Excel."""
import csv
import io
import re
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

from checks import number, to_date

FIRST_ROW = 6  # row 5 holds the grey example
MAX_ITEMS, MAX_CUSTOMERS, MAX_SUPPLIERS = 60, 40, 20
HEADINGS = {
    "code": ["receipt no", "receipt number", "receipt", "transaction id"],
    "date": ["completion time", "completed", "date", "time"],
    "details": ["details", "description", "reason"],
    "in": ["paid in", "money in", "credit"],
    "out": ["withdrawn", "withdrawal", "paid out", "money out", "debit"],
}


def expense_types(template):
    start = load_workbook(template, read_only=True)["Start Here"]
    return {a: b for a, b in start.iter_rows(min_row=5, max_row=16, min_col=4, max_col=5, values_only=True) if a}


def names_used(documents, kinds):
    """Names that need a line on the Debts sheet."""
    return sorted({r["party"] for rows in documents.values() for r in rows if r["kind"] in kinds and r["paid_by"] == "Credit" and r["party"]})


def item_list(documents, saved):
    """One entry per item. New items get their first details from the papers."""
    items = {name: dict(v) for name, v in saved.items()}
    rows = [r for rs in documents.values() for r in rs if r["kind"] != "expense" and r["item"]]
    for r in rows:
        item = items.setdefault(r["item"], {"track": None, "price": None, "cost": None, "opening": None})
        each = number(r["unit_price"]) or (number(r["total"]) or 0) / (number(r["quantity"]) or 1)
        key = "price" if r["kind"] == "sale" else "cost"
        if item[key] is None:
            item[key] = round(each, 2)
        if r["kind"] == "purchase" and item["track"] is None:
            item["track"] = "Yes"
    return items


def find_statement_table(table):
    """Find the heading row and columns in an M-Pesa export."""
    for i, line in enumerate(table):
        cells = [str(c or "").strip().lower() for c in line]
        found = {}
        for key, words in HEADINGS.items():
            for word in words:
                hit = next((n for n, c in enumerate(cells) if c.startswith(word) and n not in found.values()), None)
                if hit is not None:
                    found[key] = hit
                    break
        if {"date", "in", "out"} <= set(found):
            return i, found
    raise ValueError("I could not find columns for the date, money in and money out in this file.")


def statement_date(value):
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    text = str(value or "").strip()
    if m := re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", text):
        y, mo, d = map(int, m.groups())
    elif m := re.match(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", text):
        d, mo, y = map(int, m.groups())
    else:
        return None
    try:
        return date(y, mo, d).isoformat()
    except ValueError:
        return None


def load_statement(name, data):
    if name.lower().endswith(".csv"):
        table = list(csv.reader(io.StringIO(data.decode("utf-8-sig", errors="replace"))))
    else:
        table = [list(r) for r in load_workbook(io.BytesIO(data), data_only=True).worksheets[0].iter_rows(values_only=True)]
    top, col = find_statement_table(table)
    get = lambda line, key: line[col[key]] if key in col and col[key] < len(line) else None
    lines = []
    for line in table[top + 1:]:
        day, paid_in, paid_out = statement_date(get(line, "date")), abs(number(get(line, "in")) or 0), abs(number(get(line, "out")) or 0)
        if day and (paid_in or paid_out):
            lines.append(dict(code=str(get(line, "code") or ""), date=day, details=str(get(line, "details") or ""),
                              direction="in" if paid_in else "out", amount=paid_in or paid_out))
    return lines


def safe(value):
    """Never let text from a paper become an Excel formula."""
    return "'" + value if isinstance(value, str) and value[:1] in "=+-@" else value


def make_workbook(template, target, shop, documents, items):
    """Build the whole file again from the blank template, so nothing is ever doubled."""
    wb = load_workbook(template)
    wb["Start Here"]["B5"], wb["Start Here"]["B6"] = safe(shop["name"]), shop["month"]
    customers, suppliers = names_used(documents, ["sale"]), names_used(documents, ["purchase", "expense"])
    for label, count, limit in (("items", len(items), MAX_ITEMS), ("credit customers", len(customers), MAX_CUSTOMERS), ("suppliers owed", len(suppliers), MAX_SUPPLIERS)):
        if count > limit:
            raise ValueError(f"The template holds {limit} {label}, but there are {count}.")
    for line, (name, item) in enumerate(items.items(), FIRST_ROW):
        for letter, value in zip("ACDEF", (name, item["track"] or "No", item["price"], item["cost"], item["opening"])):
            wb["Stock"][f"{letter}{line}"] = safe(value)
    for letter, names in (("A", customers), ("G", suppliers)):
        for line, name in enumerate(names, FIRST_ROW):
            wb["Debts"][f"{letter}{line}"] = safe(name)
    sheets = {"sale": ("Sales", 1000), "purchase": ("Purchases", 300), "expense": ("Expenses", 300)}
    free = {sheet: FIRST_ROW for sheet, _ in sheets.values()}
    rows = sorted((r for rs in documents.values() for r in rs), key=lambda r: str(r["date"]))
    for row in rows:
        sheet, size = sheets[row["kind"]]
        if free[sheet] >= FIRST_ROW + size:
            raise ValueError(f"The {sheet} sheet is full.")
        quantity, total = number(row["quantity"]), number(row["total"])
        price = number(row["unit_price"]) or total / quantity
        if row["kind"] == "sale" and price == items[row["item"]]["price"]:
            price = None  # the workbook fills in the normal price
        middle = [row["description"], total] if row["kind"] == "expense" else [quantity, price]
        values = [to_date(row["date"]), row["item"], *middle, row["paid_by"], row["party"], row["invoice_no"]]
        for column, value in enumerate(values, 1):
            wb[sheet].cell(free[sheet], column).value = safe(value)
        free[sheet] += 1
    wb.calculation.fullCalcOnLoad = True
    Path(target).parent.mkdir(parents=True, exist_ok=True)
    wb.save(target)
    return len(rows)
