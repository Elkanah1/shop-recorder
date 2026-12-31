from __future__ import annotations

import csv
import io
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl import load_workbook


def read_mpesa_statement(upload: Any) -> list[dict[str, Any]]:
    """Read a CSV or Excel statement into date/direction/amount rows."""
    name = str(getattr(upload, "name", "")).lower()
    if name.endswith(".csv"):
        raw = upload.read() if hasattr(upload, "read") else upload
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8-sig", errors="replace")
        frame = pd.read_csv(io.StringIO(raw))
    else:
        frame = pd.read_excel(upload)
    frame.columns = [str(col).strip().lower() for col in frame.columns]
    date_col = next((c for c in frame.columns if c in {"date", "transaction date", "completion time"}), None)
    amount_col = next((c for c in frame.columns if c in {"amount", "paid in", "paid out", "withdrawn", "deposit"}), None)
    if date_col is None or amount_col is None:
        raise ValueError("Statement must contain recognisable date and amount columns.")
    rows = []
    for _, row in frame.iterrows():
        dt = pd.to_datetime(row[date_col], errors="coerce", dayfirst=True)
        amount = pd.to_numeric(row[amount_col], errors="coerce")
        if pd.isna(dt) or pd.isna(amount):
            continue
        direction = str(row.get("direction", "")).strip().lower()
        if not direction:
            if "paid out" in amount_col or "withdrawn" in amount_col:
                direction = "out"
            else:
                direction = "in"
        rows.append({"date": dt.date().isoformat(), "direction": direction, "amount": float(abs(amount)), "reference": str(row.get("receipt no.", row.get("receipt", "")))})
    return rows


def create_workbook(
    records: list[dict[str, Any]],
    output_path: str | Path,
    *,
    template_path: str | Path | None = None,
) -> Path:
    """Create a workbook using the supplied template when available."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    if template_path and Path(template_path).exists():
        workbook = load_workbook(template_path)
    else:
        from openpyxl import Workbook
        workbook = Workbook()
        workbook.active.title = "Sales"
        for name in ("Purchases", "Expenses"):
            workbook.create_sheet(name)
    sheet = workbook["Sales"] if "Sales" in workbook.sheetnames else workbook.active
    headers = ["Date", "Item", "Quantity", "Unit Price", "Total", "Payment Method", "Invoice Number", "Customer/Supplier"]
    if sheet.max_row == 1 and all(sheet.cell(1, col).value is None for col in range(1, len(headers) + 1)):
        for col, header in enumerate(headers, start=1):
            sheet.cell(1, col, header)
    for record in records:
        values = [
            record.get("date") or record.get("document_date"),
            record.get("item"),
            record.get("quantity"),
            record.get("unit_price") or record.get("price"),
            record.get("total"),
            record.get("payment_method") or record.get("payment"),
            record.get("invoice_number"),
            record.get("supplier") or record.get("customer"),
        ]
        sheet.append(values)
    workbook.save(output)
    return output


def parse_date(value: Any) -> datetime | None:
    """Shared convenience parser for workbook-facing code."""
    try:
        return pd.to_datetime(value, errors="coerce", dayfirst=True).to_pydatetime()
    except (TypeError, ValueError, AttributeError):
        return None
