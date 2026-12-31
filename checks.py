from __future__ import annotations

from collections import Counter
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable


def _decimal(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None


def _parse_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not value:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%b-%Y"):
        try:
            return datetime.strptime(str(value).strip(), fmt).date()
        except ValueError:
            continue
    return None


def validate_row(
    row: dict[str, Any],
    *,
    month: int | None = None,
    year: int | None = None,
    normal_prices: dict[str, Any] | None = None,
    require_etims: bool = False,
) -> list[str]:
    """Return human-readable validation flags; never silently correct source data."""
    issues: list[str] = []
    item = str(row.get("item") or "").strip()
    if not item:
        issues.append("Missing item name")

    parsed_date = _parse_date(row.get("date") or row.get("document_date"))
    if parsed_date is None:
        issues.append("Missing or invalid date")
    elif month is not None and year is not None and (parsed_date.month != month or parsed_date.year != year):
        issues.append("Date is outside the selected month")

    quantity = _decimal(row.get("quantity"))
    unit_price = _decimal(row.get("unit_price") or row.get("price"))
    total = _decimal(row.get("total"))
    if quantity is None or quantity <= 0:
        issues.append("Missing or invalid quantity")
    if total is None or total < 0:
        issues.append("Missing or invalid total")

    if quantity is not None and unit_price is not None and total is not None:
        expected = quantity * unit_price
        if expected.quantize(Decimal("0.01")) != total.quantize(Decimal("0.01")):
            issues.append("Total does not equal quantity multiplied by unit price")

    if normal_prices and item in normal_prices and unit_price is not None:
        configured = _decimal(normal_prices[item])
        if configured is not None and unit_price != configured:
            issues.append("Unit price differs from configured normal selling price; review discount or price change")

    payment = str(row.get("payment_method") or row.get("payment") or "").strip().lower()
    if payment and payment not in {"cash", "mpesa", "m-pesa", "bank", "credit", "card", "other"}:
        issues.append("Unrecognised payment method")
    if require_etims and not str(row.get("invoice_number") or "").strip():
        issues.append("Missing eTIMS/invoice number; review source paper")
    return issues


def find_possible_duplicates(records: Iterable[dict[str, Any]]) -> list[tuple[int, int]]:
    """Return index pairs that may represent the same paper or invoice."""
    rows = list(records)
    signatures: dict[tuple[Any, ...], list[int]] = {}
    for index, row in enumerate(rows):
        invoice = str(row.get("invoice_number") or "").strip().casefold()
        if invoice:
            key = ("invoice", invoice)
        else:
            day = str(row.get("date") or row.get("document_date") or "").strip()
            item = str(row.get("item") or "").strip().casefold()
            amount = str(row.get("total") or "").strip()
            key = ("content", day, item, amount)
        signatures.setdefault(key, []).append(index)
    pairs: list[tuple[int, int]] = []
    for indices in signatures.values():
        for pos, left in enumerate(indices):
            for right in indices[pos + 1 :]:
                if len(indices) > 1:
                    pairs.append((left, right))
    return pairs


def reconcile_mpesa(
    recorded: Iterable[dict[str, Any]],
    statement: Iterable[dict[str, Any]],
) -> dict[str, list[dict[str, Any]]]:
    """Match M-Pesa movements on date, direction and amount; return exceptions."""
    statement_rows = list(statement)
    used: set[int] = set()
    matched: list[dict[str, Any]] = []
    unmatched_records: list[dict[str, Any]] = []
    for record in recorded:
        target_date = _parse_date(record.get("date"))
        target_amount = _decimal(record.get("amount") or record.get("total"))
        target_direction = str(record.get("direction") or "").strip().lower()
        found = None
        for idx, entry in enumerate(statement_rows):
            if idx in used:
                continue
            entry_date = _parse_date(entry.get("date"))
            entry_amount = _decimal(entry.get("amount"))
            entry_direction = str(entry.get("direction") or "").strip().lower()
            if target_date == entry_date and target_amount == entry_amount and target_direction == entry_direction:
                found = idx
                break
        if found is None:
            unmatched_records.append(record)
        else:
            used.add(found)
            matched.append({"record": record, "statement": statement_rows[found]})
    unmatched_statement = [entry for idx, entry in enumerate(statement_rows) if idx not in used]
    return {
        "matched": matched,
        "unmatched_records": unmatched_records,
        "unmatched_statement": unmatched_statement,
    }


def count_issue_types(issue_lists: Iterable[list[str]]) -> dict[str, int]:
    """Summarise validation flags for display."""
    return dict(Counter(issue for issues in issue_lists for issue in issues))
