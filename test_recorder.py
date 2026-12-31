from __future__ import annotations

from datetime import date

from checks import find_possible_duplicates, reconcile_mpesa, validate_row


def test_validate_row_accepts_consistent_record():
    row = {"date": "2026-12-10", "item": "Bread", "quantity": 2, "unit_price": 50, "total": 100, "payment_method": "cash"}
    assert validate_row(row, month=12, year=2026) == []


def test_validate_row_flags_inconsistent_total_and_date():
    row = {"date": "2026-11-10", "item": "Bread", "quantity": 2, "unit_price": 50, "total": 90}
    issues = validate_row(row, month=12, year=2026)
    assert "Date is outside the selected month" in issues
    assert "Total does not equal quantity multiplied by unit price" in issues


def test_duplicate_detection_uses_invoice_or_content():
    records = [
        {"invoice_number": "E-24", "item": "Bread"},
        {"invoice_number": "e-24", "item": "Other"},
        {"date": "2026-12-01", "item": "Milk", "total": 60},
        {"date": "2026-12-01", "item": "Milk", "total": 60},
    ]
    assert find_possible_duplicates(records) == [(0, 1), (2, 3)]


def test_mpesa_reconciliation_matches_date_direction_and_amount():
    recorded = [{"date": "2026-12-01", "direction": "in", "amount": 200}]
    statement = [
        {"date": "2026-12-01", "direction": "out", "amount": 200},
        {"date": "2026-12-01", "direction": "in", "amount": 200},
    ]
    result = reconcile_mpesa(recorded, statement)
    assert len(result["matched"]) == 1
    assert len(result["unmatched_statement"]) == 1
    assert result["unmatched_records"] == []


def test_missing_date_and_invoice_are_flagged():
    row = {"item": "Rice", "quantity": 1, "unit_price": 100, "total": 100}
    issues = validate_row(row, require_etims=True)
    assert "Missing or invalid date" in issues
    assert "Missing eTIMS/invoice number; review source paper" in issues
