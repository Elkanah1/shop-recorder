"""Shop recorder. Start with:  streamlit run app.py"""
import os
import re
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

import agent
from books import expense_types, item_list, load_statement, make_workbook, names_used
from checks import FIELDS, KINDS, PAYMENTS, check_row, find_duplicates, match_mpesa, number

HERE = Path(__file__).parent
TEMPLATE = HERE / "books" / "Template.xlsx"
DATA = HERE / "data"  # everything about the shop stays in this folder
PHOTOS, STATE = DATA / "photos", DATA / "state.json"

st.set_page_config(page_title="Shop recorder", layout="wide")
state = agent.load_json(STATE, None)

if state is None:
    st.title("Shop recorder")
    st.write("Which shop and month are you recording?")
    with st.form("setup"):
        name = st.text_input("Shop name")
        today = date.today()
        year, month = st.columns(2)
        y = year.number_input("Year", 2020, 2100, today.year)
        m = month.selectbox("Month", range(1, 13), today.month - 1, format_func=lambda n: date(2000, n, 1).strftime("%B"))
        if st.form_submit_button("Start", type="primary"):
            if name.strip():
                agent.save_json(STATE, {"name": name.strip(), "month": date(int(y), m, 1).isoformat(), "documents": {}, "items": {}})
                st.rerun()
            st.error("Type the shop's name.")
    st.stop()

documents, saved_items = state["documents"], state["items"]
save = lambda: agent.save_json(STATE, state)
approved = {n: d["rows"] for n, d in documents.items() if d["status"] == "approved"}
items = item_list(approved, saved_items)
month = date.fromisoformat(state["month"])
shop = {"name": state["name"], "month": month, "expense_types": expense_types(TEMPLATE),
        "prices": {n: number(v["price"]) for n, v in items.items()},
        "customers": names_used(approved, ["sale"]),
        "suppliers": sorted({r["party"] for rs in approved.values() for r in rs if r["kind"] != "sale" and r["party"]})}

st.title(shop["name"])
st.caption(f"{month:%B %Y} · The AI records, you check against the paper.")
with st.sidebar:
    st.header("AI key")
    api_key = st.text_input("Claude API key", type="password", help="Kept only while this page is open. It is not saved.") or os.environ.get("ANTHROPIC_API_KEY")
    st.caption("Photos are sent to Anthropic to be read. Make sure the shop owner agrees.")
    st.divider()
    with st.expander("Start another shop or month"):
        st.write("Your present work moves to its own folder and is not deleted. Download your Excel file first.")
        if st.button("Start new", disabled=not st.checkbox("I am ready")):
            folder = re.sub(r"[^\w -]", "_", f"saved {state['name']} {state['month'][:7]}")
            target, n = HERE / folder, 2
            while target.exists():
                target, n = HERE / f"{folder} {n}", n + 1
            DATA.rename(target)
            st.session_state.clear()
            st.rerun()
    used = [sum(d["tokens"][k] for d in documents.values()) for k in (0, 1)]
    if any(used):
        st.caption(f"Used so far: {used[0]:,} input and {used[1]:,} output tokens.")

waiting = [n for n, d in documents.items() if d["status"] == "waiting"]
for col, label, value in zip(st.columns(3), ("Photos read", "Waiting for you", "Lines approved"), (len(documents), len(waiting), sum(map(len, approved.values())))):
    col.metric(label, value)
add_tab, check_tab, mpesa_tab, excel_tab = st.tabs(["1. Add photos", "2. Check", "3. M-Pesa", "4. Excel"])

with add_tab:
    photos = st.file_uploader("Receipts and sales pages (JPG or PNG)", type=["jpg", "jpeg", "png", "webp"], accept_multiple_files=True, key=f"photos_{st.session_state.get('round', 0)}")
    if photos and not api_key:
        st.warning("Type your Claude API key on the left first.")
    if st.button(f"Record {len(photos or [])} photos", type="primary", disabled=not photos or not api_key):
        PHOTOS.mkdir(parents=True, exist_ok=True)
        bar, failed, skipped = st.progress(0.0), [], []
        for i, photo in enumerate(photos, 1):
            bar.progress(i / len(photos), f"Reading {photo.name}")
            data = photo.getvalue()
            if any((PHOTOS / n).exists() and (PHOTOS / n).read_bytes() == data for n in documents):
                skipped.append(photo.name)
                continue
            stem, ext = re.sub(r"[^\w -]", "_", Path(photo.name).stem) or "photo", Path(photo.name).suffix.lower()
            name, n = f"{stem}{ext}", 2
            while name in documents:
                name, n = f"{stem} {n}{ext}", n + 1
            (PHOTOS / name).write_bytes(data)
            try:
                result = agent.read_live(PHOTOS / name, shop, api_key)
            except Exception as error:
                (PHOTOS / name).unlink(missing_ok=True)
                kind = type(error).__name__
                failed.append(f"{photo.name}: " + {"AuthenticationError": "the API key was not accepted.", "APIConnectionError": "no internet connection.",
                                                   "RateLimitError": "too many photos at once. Wait a minute and try again.",
                                                   "UnidentifiedImageError": "this is not a picture I can open."}.get(kind, f"{kind}: {error}"))
                if kind in ("AuthenticationError", "APIConnectionError", "PermissionDeniedError"):
                    break
                continue
            documents[name] = {"rows": result["rows"], "tokens": result["tokens"], "status": "waiting", "reason": "", "version": 0}
            save()
        st.session_state["report"] = (failed, skipped)
        if not failed:
            st.session_state["round"] = st.session_state.get("round", 0) + 1  # empties the photo box
        st.rerun()
    for text in (st.session_state.get("report") or ([], []))[0]:
        st.error(text)
    if already := (st.session_state.get("report") or ([], []))[1]:
        st.info("Already added, so skipped: " + ", ".join(already))
    if waiting:
        st.success(f"{len(waiting)} photos are recorded. Go to 2. Check.")

with check_tab:
    if not documents:
        st.write("Add photos first.")
    else:
        repeats = find_duplicates({n: d["rows"] for n, d in documents.items() if d["status"] != "left out"})
        marks = {"waiting": "⏳", "approved": "✅", "left out": "🚫"}
        names = list(documents)
        if "next" in st.session_state:
            st.session_state["document"] = st.session_state.pop("next")
        elif st.session_state.get("document") not in names:
            st.session_state["document"] = waiting[0] if waiting else names[0]
        if not waiting:
            st.success("Everything is checked. You can still open a photo here to change it.")
        name = st.selectbox("Photo", names, key="document", format_func=lambda n: f"{marks[documents[n]['status']]} {n} ({documents[n]['status']})")
        doc = documents[name]
        if (PHOTOS / name).exists():
            st.image(agent.shrink(PHOTOS / name), width=620)
        for note in dict.fromkeys(r.get("note") for r in doc["rows"] if r.get("note")):
            st.info(f"Note on the paper: {note}")
        st.write("**Compare with the paper. Click a box to correct it.**")
        frame = pd.DataFrame(doc["rows"], columns=FIELDS).astype(object)
        frame = frame.where(frame.notna(), None)
        for f in ("quantity", "unit_price", "total"):
            frame[f] = pd.to_numeric(frame[f], errors="coerce")
        edited = st.data_editor(frame, key=f"edit_{name}_{doc['version']}", num_rows="dynamic", hide_index=True, width="stretch", column_config={
            "kind": st.column_config.SelectboxColumn("Type", options=KINDS), "date": st.column_config.TextColumn("Date", help="Year-month-day, for example 2027-01-05"),
            "item": st.column_config.TextColumn("Item or expense type"), "description": "Description",
            "quantity": st.column_config.NumberColumn("Qty", width="small"), "unit_price": st.column_config.NumberColumn("Price", width="small"),
            "total": st.column_config.NumberColumn("Total", width="small"), "paid_by": st.column_config.SelectboxColumn("Paid by", options=PAYMENTS),
            "party": "Supplier or customer", "invoice_no": "eTIMS invoice no."})
        rows = []
        for i, r in enumerate(edited.to_dict("records")):
            row = {f: (None if pd.isna(r[f]) or r[f] == "" else r[f]) for f in FIELDS}
            if any(v is not None for v in row.values()):
                row = {f: v.strip() if isinstance(v, str) else v for f, v in row.items()}
                rows.append(row)
        original = {tuple(str(o.get(f)) for f in ("item", "total")): o for o in doc["rows"]}
        must_fix = False
        for i, row in enumerate(rows, 1):
            before = original.get((str(row["item"]), str(row["total"])), {})
            row["unsure"], row["note"] = before.get("unsure"), before.get("note")
            for level, text in check_row(row, shop):
                must_fix |= level == "fix"
                (st.error if level == "fix" else st.warning)(f"Line {i}: {text}")
        if any(r["kind"] == "expense" and r["item"] not in shop["expense_types"] for r in rows):
            st.caption("Expense types: " + ", ".join(shop["expense_types"]))
        if name in repeats:
            st.warning(f"This may be the same paper as {repeats[name][0]}: it has {repeats[name][1]}.")
        st.caption("To add a line, click the empty row at the bottom. To delete a line, tick the box at its left edge, then click the bin above the table.")

        def finish(status):
            doc.update(rows=rows, status=status, version=doc["version"] + 1)
            save()
            left = [n for n in names if documents[n]["status"] == "waiting"]
            st.session_state["next"] = left[0] if left else name
            st.rerun()

        yes, no = st.columns(2)
        if yes.button("Correct, save it", type="primary", disabled=must_fix or not rows, width="stretch"):
            finish("approved")
        if no.button("Leave this paper out", width="stretch"):
            finish("left out")

with mpesa_tab:
    st.write("Add the M-Pesa statement to see what does not match. This step is optional.")
    file = st.file_uploader("M-Pesa statement (Excel or CSV)", type=["csv", "xlsx"])
    if file and approved:
        try:
            statement = load_statement(file.name, file.getvalue())
        except Exception as error:
            statement = None
            st.error(f"{error} Send Claude the column headings so the program can be adjusted.")
        if statement is not None:
            statement = [l for l in statement if l["date"][:7] == state["month"][:7]]
            matched, missing, extra = match_mpesa(approved, statement)
            st.success(f"{len(matched)} payments match.")
            st.write(f"**Recorded, but not on the statement ({len(missing)})**")
            st.dataframe(pd.DataFrame(missing), hide_index=True, width="stretch")
            st.write(f"**On the statement, but not recorded ({len(extra)})**")
            st.dataframe(pd.DataFrame(extra), hide_index=True, width="stretch")

with excel_tab:
    if not approved:
        st.write("Check some photos first.")
    else:
        if waiting:
            st.warning(f"{len(waiting)} photos are still waiting and will not be in the file.")
        everything = [r for rs in approved.values() for r in rs]
        for col, kind, label in zip(st.columns(3), KINDS, ("Sales", "Stock purchases", "Expenses")):
            col.metric(f"{label} (KSh)", f"{sum(number(r['total']) for r in everything if r['kind'] == kind):,.0f}")
        st.write("**Items.** For goods, fill in the cost and how many were on the shelf at the start of the month, or the profit will be wrong. For services, choose No.")
        table = pd.DataFrame([{"item": n, **v} for n, v in items.items()], columns=["item", "track", "price", "cost", "opening"])
        for f in ("price", "cost", "opening"):
            table[f] = pd.to_numeric(table[f], errors="coerce")
        table["track"] = table["track"].astype(object).where(table["track"].notna(), None)
        changed = st.data_editor(table, key=f"items_{len(items)}", hide_index=True, width="stretch", disabled=["item"], column_config={
            "item": "Item", "track": st.column_config.SelectboxColumn("Is it stock?", options=["Yes", "No"]), "price": st.column_config.NumberColumn("Selling price", min_value=0),
            "cost": st.column_config.NumberColumn("Cost each", min_value=0), "opening": st.column_config.NumberColumn("Quantity at start", min_value=0)})
        none = lambda v: None if pd.isna(v) else v
        new_items = {r["item"]: {k: none(r[k]) for k in ("track", "price", "cost", "opening")} for r in changed.to_dict("records")}
        unanswered = [n for n, v in new_items.items() if v["track"] is None]
        no_cost = [n for n, v in new_items.items() if v["track"] == "Yes" and v["cost"] is None]
        if unanswered:
            st.warning("Choose Yes or No for: " + ", ".join(unanswered) + ". Until then they count as No, with no cost.")
        if no_cost:
            st.warning("The cost is missing for: " + ", ".join(no_cost) + ". The profit will look too high.")
        filename = re.sub(r"[^\w -]", "_", shop["name"]).strip() + f" {month:%Y-%m}.xlsx"
        if st.button("Make the Excel file", type="primary"):
            state["items"] = {n: v for n, v in new_items.items()}
            save()
            try:
                st.session_state["made"] = make_workbook(TEMPLATE, DATA / filename, shop, approved, new_items)
            except PermissionError:
                st.error("Close the file in Excel, then try again.")
            except ValueError as error:
                st.error(str(error))
        if "made" in st.session_state and (DATA / filename).exists():
            st.success(f"{st.session_state['made']} lines are in the file.")
            st.download_button("Download the Excel file", (DATA / filename).read_bytes(), filename)
            st.caption("Each time you make the file it starts fresh, so add opening balances and month-end counts in Excel last.")
