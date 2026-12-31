"""Run with:  python -m pytest   (uses a stand-in for the AI, so it is free)"""
import copy
from datetime import date
from pathlib import Path
from types import SimpleNamespace as NS

from openpyxl import Workbook, load_workbook
from PIL import Image

import agent
from books import expense_types, item_list, load_statement, make_workbook
from checks import check_row, find_duplicates, match_mpesa

TEMPLATE = Path(__file__).parent / "books" / "Template.xlsx"
SHOP = {"name": "Test Shop", "month": date(2027, 1, 1), "expense_types": expense_types(TEMPLATE), "prices": {"Soap": 100.0}, "customers": [], "suppliers": []}
SALE = dict(kind="sale", date="2027-01-05", item="Soap", description=None, quantity=2, unit_price=None, total=200, paid_by="Cash", party=None, invoice_no=None)
BUY = {**SALE, "kind": "purchase", "quantity": 10, "unit_price": 60, "total": 600, "paid_by": "Credit", "party": "Supplier A", "invoice_no": "A-1"}
COST = {**SALE, "kind": "expense", "item": "Transport", "description": "Rider", "quantity": 1, "unit_price": None, "total": 300}
levels = lambda row: [level for level, _ in check_row(row, SHOP)]


def test_checks():
    assert levels(SALE) == levels({**SALE, "item": "New thing", "total": 75}) == levels(BUY) == []
    assert levels({**SALE, "unit_price": 90, "total": 180}) == ["look"]
    assert levels({**SALE, "unsure": "total is smudged"}) == ["look"]
    for change in (dict(total=180), dict(date="2027-02-01"), dict(date=None), dict(item=None), dict(quantity=0), dict(paid_by=None), dict(paid_by="Credit")):
        assert "fix" in levels({**SALE, **change}), change
    assert "type 90.00 in the Price box" in check_row({**SALE, "total": 180}, SHOP)[0][1]
    assert "fix" in levels({**COST, "item": "Unknown"})


def test_duplicates():
    found = find_duplicates({"a": [BUY], "b": [{**BUY, "invoice_no": "a 1"}], "c": [{**BUY, "invoice_no": "A-7"}], "d": [{**BUY, "invoice_no": "A-2", "date": "2027-01-09"}]})
    assert set(found) == {"b", "c"}


def test_workbook(tmp_path):
    papers = {"1": [BUY], "2": [SALE, {**SALE, "item": "Haircut", "total": 500, "paid_by": "Credit", "party": "=Customer"}], "3": [COST]}
    items = item_list(papers, {})
    assert items["Soap"] == dict(track="Yes", price=100, cost=60, opening=None) and items["Haircut"]["track"] is None
    for _ in range(2):
        assert make_workbook(TEMPLATE, tmp_path / "x.xlsx", SHOP, papers, items) == 4
    wb = load_workbook(tmp_path / "x.xlsx")
    assert [wb["Sales"][f"B{r}"].value for r in (6, 7, 8)] == ["Soap", "Haircut", None]
    assert wb["Debts"]["A6"].value == wb["Sales"]["F7"].value == "'=Customer" and wb["Debts"]["G6"].value == "Supplier A"
    assert wb["Expenses"]["D6"].value == 300


def test_statements(tmp_path):
    text = "Some title,,\n\nReceipt No.,Completion Time,Details,Transaction Status,Paid In,Withdrawn,Balance\nX1,2027-01-05 10:22:01,Payment,Completed,\"1,200.00\",,5\nX2,06/01/2027 11:00,Fee,Completed,,-30.00,5\n"
    lines = load_statement("a.csv", text.encode())
    assert [(l["code"], l["date"], l["direction"], l["amount"]) for l in lines] == [("X1", "2027-01-05", "in", 1200), ("X2", "2027-01-06", "out", 30)]
    assert len(match_mpesa({"p": [{**SALE, "total": 1200, "paid_by": "M-Pesa"}]}, lines)[0]) == 1
    try:
        load_statement("a.csv", b"a,b\n1,2")
        assert False
    except ValueError:
        pass


class FakeClient:
    def __init__(self, replies):
        self.replies, self.requests, self.messages = list(replies), [], self

    def create(self, **request):
        self.requests.append(copy.deepcopy(request))
        return NS(content=[NS(type="tool_use", id="t", input={"rows": self.replies.pop(0)})], stop_reason="tool_use", usage=NS(input_tokens=1, output_tokens=1))


def test_agent_looks_again_and_photo_is_shrunk(tmp_path):
    Image.new("RGB", (4000, 3000), "white").save(tmp_path / "p.jpg")
    client = FakeClient([[{**SALE, "total": 20}], [SALE]])
    result = agent.read_live(tmp_path / "p.jpg", SHOP, client=client)
    assert result["rows"][0]["total"] == 200 and len(client.requests) == 2
    assert len(agent.shrink(tmp_path / "p.jpg")) < 1_000_000
