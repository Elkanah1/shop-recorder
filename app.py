from __future__ import annotations

import calendar
import json
import os
from datetime import date
from pathlib import Path
from typing import Any

import streamlit as st

from agent import read_document, review_after_validation
from books import create_workbook, read_mpesa_statement
from checks import find_possible_duplicates, reconcile_mpesa, validate_row

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
TEMPLATE = BASE_DIR / "books" / "Template.xlsx"

st.set_page_config(page_title="Shop Recorder", page_icon="🧾", layout="wide")
st.title("Shop recorder")
st.caption("AI reads the paper. Python checks the figures. You approve every entry.")

with st.sidebar:
    st.header("Recording period")
    shop_name = st.text_input("Shop name", value="My shop")
    today = date.today()
    selected_month = st.selectbox("Month", list(range(1, 13)), index=today.month - 1, format_func=lambda m: calendar.month_name[m])
    selected_year = st.number_input("Year", min_value=2000, max_value=2100, value=today.year)
    api_key = st.text_input("Anthropic API key", type="password", help="Used to read photos. It is not written to the shop data files.")
    if api_key:
        os.environ["ANTHROPIC_API_KEY"] = api_key
    normal_price_text = st.text_area("Normal selling prices (optional JSON)", value="{}", help='Example: {"Bread": 70, "Milk": 65}')
    try:
        normal_prices = json.loads(normal_price_text or "{}")
        if not isinstance(normal_prices, dict):
            raise ValueError
    except (json.JSONDecodeError, ValueError):
        st.error("Normal selling prices must be a JSON object.")
        normal_prices = {}

period_key = f"{shop_name.strip()}_{int(selected_year)}_{int(selected_month):02d}"
if "records" not in st.session_state:
    st.session_state.records = []
if "papers" not in st.session_state:
    st.session_state.papers = []

st.subheader("1. Add receipt or sales-book photos")
uploads = st.file_uploader("Choose JPG, PNG or WebP images", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True)
if st.button("Read uploaded papers", type="primary", disabled=not uploads):
    for upload in uploads or []:
        try:
            media_type = upload.type or "image/jpeg"
            image_bytes = upload.getvalue()
            extracted = read_document(image_bytes, media_type, api_key=api_key or None)
            st.session_state.papers.append({"name": upload.name, "bytes": image_bytes, "media_type": media_type, "extracted": extracted})
            rows = extracted.get("rows", [])
            for row in rows:
                if not isinstance(row, dict):
                    continue
                row = dict(row)
                row.setdefault("date", extracted.get("document_date"))
                row.setdefault("supplier", extracted.get("supplier"))
                row.setdefault("invoice_number", extracted.get("invoice_number"))
                row.setdefault("payment_method", extracted.get("payment_method"))
                row["source_paper"] = upload.name
                st.session_state.records.append(row)
            st.success(f"Read {upload.name}: {len(rows)} row(s) extracted.")
        except Exception as exc:
            st.error(f"Could not read {upload.name}: {exc}")

st.divider()
st.subheader("2. Review and approve extracted entries")
if not st.session_state.records:
    st.info("No extracted rows yet. Upload a photo and select Read uploaded papers.")
else:
    duplicate_pairs = find_possible_duplicates(st.session_state.records)
    for idx, original in enumerate(st.session_state.records):
        with st.expander(f"Entry {idx + 1}: {original.get('item') or 'Unclear item'} — {original.get('source_paper', 'paper')}", expanded=True):
            left, right = st.columns([1, 2])
            with left:
                paper_name = original.get("source_paper")
                paper = next((p for p in st.session_state.papers if p["name"] == paper_name), None)
                if paper:
                    st.image(paper["bytes"], caption=paper_name, use_container_width=True)
            with right:
                editable = {k: v for k, v in original.items() if k not in {"source_paper", "approved"}}
                edited = st.data_editor([editable], key=f"edit_{idx}", num_rows="fixed", use_container_width=True)
                updated = dict(edited.iloc[0].to_dict()) if hasattr(edited, "iloc") else dict(editable)
                updated["source_paper"] = paper_name
                issues = validate_row(updated, month=int(selected_month), year=int(selected_year), normal_prices=normal_prices)
                if issues:
                    st.warning("; ".join(issues))
                else:
                    st.success("Automated checks passed. Please still compare with the paper.")
                if any(idx in pair for pair in duplicate_pairs):
                    st.warning("Possible duplicate: compare this paper with the other flagged entry.")
                approve = st.checkbox("I compared this entry with the original paper and approve it", value=bool(original.get("approved")), key=f"approve_{idx}")
                if st.button("Save review", key=f"save_{idx}"):
                    updated["approved"] = approve
                    updated["validation_issues"] = issues
                    st.session_state.records[idx] = updated
                    st.success("Review saved.")
                if issues and paper and st.button("Ask AI to take one more look", key=f"retry_{idx}"):
                    try:
                        second = review_after_validation(paper["bytes"], paper["media_type"], "; ".join(issues), api_key=api_key or None)
                        st.json(second)
                        st.caption("Compare this second look with the source; it does not approve or replace the entry automatically.")
                    except Exception as exc:
                        st.error(f"Second look failed: {exc}")

st.divider()
st.subheader("3. Compare M-Pesa statement")
statement_file = st.file_uploader("Upload an M-Pesa CSV or Excel statement", type=["csv", "xlsx", "xls"], key="mpesa")
if statement_file and st.button("Reconcile M-Pesa"):
    try:
        statement = read_mpesa_statement(statement_file)
        mpesa_records = [r for r in st.session_state.records if str(r.get("payment_method") or r.get("payment") or "").lower() in {"mpesa", "m-pesa"}]
        result = reconcile_mpesa(mpesa_records, statement)
        st.write(f"Matched: {len(result['matched'])}")
        st.write(f"Unmatched recorded payments: {len(result['unmatched_records'])}")
        st.write(f"Unmatched statement lines: {len(result['unmatched_statement'])}")
        with st.expander("View reconciliation details"):
            st.json(result)
    except Exception as exc:
        st.error(f"Could not process statement: {exc}")

st.divider()
st.subheader("4. Generate the Excel workbook")
approved = [r for r in st.session_state.records if r.get("approved") is True]
st.write(f"Approved entries: {len(approved)} of {len(st.session_state.records)}")
if st.button("Build Excel workbook", disabled=not approved):
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        safe_name = "".join(c for c in shop_name if c.isalnum() or c in "-_ ").strip().replace(" ", "_") or "shop"
        output = DATA_DIR / f"{safe_name}_{int(selected_year)}_{int(selected_month):02d}.xlsx"
        create_workbook(approved, output, template_path=TEMPLATE if TEMPLATE.exists() else None)
        st.success("Workbook created. Download it below.")
        st.download_button("Download Excel workbook", data=output.read_bytes(), file_name=output.name, mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    except Exception as exc:
        st.error(f"Could not create workbook: {exc}")

st.caption("Practice project only. Automated checks can miss incorrect names, invoice numbers, and other transcription errors. Human comparison is essential.")
