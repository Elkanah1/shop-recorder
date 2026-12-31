"""Plain Python checks. No AI here, so the same rows always give the same answer.

Each check returns (level, message):
  "fix"  = the row cannot be approved until it is corrected
  "look" = compare it with the original, then decide
"""
from datetime import date

FIELDS = ["kind", "date", "item", "description", "quantity", "unit_price",
          "total", "paid_by", "party", "invoice_no"]
KINDS = ["sale", "purchase", "expense"]
PAYMENTS = ["Cash", "M-Pesa", "Bank", "Credit"]


def number(value):
    """Turn '1,200' or 1200 into 1200.0. Return None if it is not a number."""
    try:
        result = float(str(value).replace(",", "").strip())
        return result if result == result else None  # NaN is not equal to itself
    except (TypeError, ValueError):
        return None


def to_date(value):
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def expected_price(row, shop):
    """Price on the document, or the normal selling price for a sale."""
    price = number(row.get("unit_price"))
    if price is None and row.get("kind") == "sale":
        price = shop["prices"].get(row.get("item"))
    return price


def check_row(row, shop):
    problems = []
    kind, item = row.get("kind"), row.get("item")
    if kind not in KINDS:
        return [("fix", "Choose sale, purchase or expense.")]

    day = to_date(row.get("date"))
    if day is None:
        problems.append(("fix", "The date is missing or not a real date."))
    elif (day.year, day.month) != (shop["month"].year, shop["month"].month):
        problems.append(("fix", f"{day} is not in this month. Leave the document out or correct the date."))

    if kind == "expense":
        if item not in shop["expense_types"]:
            problems.append(("fix", f"'{item}' is not an expense type in the workbook."))
    elif not item:
        problems.append(("fix", "The item name is missing."))

    quantity, total, price = number(row.get("quantity")), number(row.get("total")), expected_price(row, shop)
    if quantity is None or quantity <= 0:
        problems.append(("fix", "The quantity is missing."))
    if total is None or total <= 0:
        problems.append(("fix", "The total is missing."))
    if quantity and total and price and abs(quantity * price - total) > 0.5:
        if number(row.get("unit_price")) is None:
            problems.append(("fix", f"The normal price of {item} is {price:,.0f}, which gives {quantity * price:,.0f}, but the total says {total:,.0f}. "
                                    f"If the picture agrees with the total, type {total / quantity:,.2f} in the Price box."))
        else:
            problems.append(("fix", f"{quantity:g} x {price:,.2f} = {quantity * price:,.2f}, but the total says {total:,.2f}."))

    paid_by, party = row.get("paid_by"), row.get("party")
    if paid_by not in PAYMENTS:
        problems.append(("fix", "Choose how it was paid."))
    if paid_by == "Credit":
        if not party:
            problems.append(("fix", "This is on credit, so add the name of the customer or supplier."))

    if kind == "sale" and number(row.get("unit_price")) is not None:
        normal = shop["prices"].get(item)
        if normal and abs(number(row["unit_price"]) - normal) > 0.5:
            problems.append(("look", f"The price is not the normal price of {normal:,.0f}."))
    needs_invoice = kind == "purchase" or (kind == "expense" and shop["expense_types"].get(item) != "No")
    if needs_invoice and not row.get("invoice_no"):
        problems.append(("look", "No eTIMS invoice number."))
    if row.get("unsure"):
        problems.append(("look", f"The AI was not sure about: {row['unsure']}"))
    return problems


def find_duplicates(documents):
    """Return {document: (earlier document, reason)} for papers that look the same."""
    def summary(rows):
        same = lambda v: "".join(ch for ch in str(v or "").lower() if ch.isalnum())
        first = rows[0]
        return dict(invoice=same(first.get("invoice_no")), party=same(first.get("party")), date=str(first.get("date")),
                    kind=first.get("kind"), total=sum(number(r.get("total")) or 0 for r in rows),
                    lines=sorted((same(r.get("item")), number(r.get("total")) or 0) for r in rows))
    seen, repeats = [], {}
    for name, rows in documents.items():
        if not rows:
            continue
        new = summary(rows)
        for old_name, old in seen:
            if new["invoice"] and new["invoice"] == old["invoice"] and (new["party"] == old["party"] or new["total"] == old["total"]):
                repeats[name] = (old_name, "the same invoice number")
            elif new["date"] == old["date"] and new["lines"] == old["lines"] and new["kind"] == old["kind"]:
                repeats[name] = (old_name, "the same date, items and amounts")
            if name in repeats:
                break
        seen.append((name, new))
    return repeats


def match_mpesa(documents, statement):
    """Match recorded M-Pesa rows to statement lines by date, direction and amount.

    Each statement line can be used once. Sales match one by one. A receipt with
    several items is one payment, so its rows are added together first.
    """
    recorded = []
    for name, rows in sorted(documents.items()):
        rows = [r for r in rows if r.get("paid_by") == "M-Pesa"]
        for i, r in enumerate(rows):
            if r["kind"] == "sale":
                recorded.append(dict(document=name, date=str(r["date"])[:10], what=f"{r['item']} x {number(r['quantity']):g}",
                                     direction="in", amount=number(r["total"])))
        costs = [r for r in rows if r["kind"] != "sale"]
        if costs:
            recorded.append(dict(document=name, date=str(costs[0]["date"])[:10], what=", ".join(r["item"] for r in costs),
                                 direction="out", amount=sum(number(r["total"]) for r in costs)))
    unused = [dict(line) for line in statement]
    matched, not_on_statement = [], []
    for entry in recorded:
        hit = next((l for l in unused if l["date"] == entry["date"] and l["direction"] == entry["direction"]
                    and abs(l["amount"] - entry["amount"]) < 0.5), None)
        if hit:
            unused.remove(hit)
            matched.append({**entry, "code": hit["code"]})
        else:
            not_on_statement.append(entry)
    return matched, not_on_statement, unused
