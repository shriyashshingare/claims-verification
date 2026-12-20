from datetime import date
from decimal import Decimal
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

from claimsx.report import workbook
from claimsx.verify import norm_name, regime, simple_interest, verify

EX = Path(__file__).parents[1] / "examples"
ICD = date(2026, 6, 30)


def ibc():
    return {d.claim_id: d for d in verify(pd.read_csv(EX / "ibc_claims.csv"),
                                          pd.read_csv(EX / "ibc_books.csv"), ICD,
                                          regime("ibc"), {"EUR": 92.5})}


def test_helpers():
    assert norm_name("Acme Steels Pvt. Ltd.") == norm_name("ACME STEELS PRIVATE LIMITED") \
        == "acme steels"
    assert simple_interest(Decimal("100000"), 0.12, date(2026, 1, 1), date(2026, 12, 31)) \
        == Decimal("11967.12")


def test_ibc_decisions():
    d = ibc()
    assert d["C01"].status == "Admitted"
    assert d["C02"].interest_admitted == Decimal("17884931.51")  # 272 days at 12%
    assert d["C04"].principal_admitted == Decimal("9500000.00")
    assert any("INV-3" in r for r in d["C04"].reasons)
    assert d["C05"].status == "Rejected" and "duplicate of claim C04" in d["C05"].reasons[-1]
    assert d["C06"].total_admitted_base == Decimal("13875000.00")  # EUR 150k at 92.5
    assert d["C07"].status == "Under verification"
    assert d["C08"].status == "Rejected"
    assert d["C09"].status == "Admitted" and "late" in d["C09"].reasons[0]


def test_ibc_voting_excludes_related_party():
    d = ibc()
    assert d["C03"].voting_share is None and d["C03"].status == "Admitted"
    assert (d["C01"].voting_share, d["C02"].voting_share) == (Decimal("72.06"),
                                                               Decimal("27.94"))
    assert d["C04"].voting_share is None  # operational creditors don't vote in the CoC


def test_missing_fx_rate_holds_claim():
    d = {x.claim_id: x for x in verify(pd.read_csv(EX / "ibc_claims.csv"),
                                       pd.read_csv(EX / "ibc_books.csv"), ICD, regime("ibc"))}
    assert d["C06"].status == "Under verification" and "EUR/INR" in d["C06"].reasons[0]


def test_chapter11_rules():
    petition = date(2026, 9, 1)
    claims = pd.DataFrame([
        dict(claim_id="W1", claimant="Jane Roe", class_claimed="priority_wages", currency="USD",
             principal=21000, interest_claimed=0, filed_date="2026-10-01", documents=1,
             debt_date="2026-08-15"),
        dict(claim_id="A1", claimant="Steel Supply Co", class_claimed="admin_503b9",
             currency="USD", principal=50000, interest_claimed=0, filed_date="2026-10-01",
             documents=1, debt_date="2026-07-01"),
        dict(claim_id="A2", claimant="Bolt Partners LLC", class_claimed="admin_503b9",
             currency="USD", principal=8000, interest_claimed=0, filed_date="2026-10-01",
             documents=1, debt_date="2026-08-25"),
        dict(claim_id="L1", claimant="Lender One Inc", class_claimed="secured", currency="USD",
             principal=1000000, interest_claimed=150000, interest_rate=0.08,
             interest_from="2026-01-01", filed_date="2026-12-05", documents=3),
    ])
    books = pd.DataFrame({"creditor": ["Jane Roe", "Steel Supply Company", "Bolt Partners",
                                       "Lender One"],
                          "balance": [21000, 50000, 8000, 1000000], "invoice_refs": [None] * 4})
    d = {x.claim_id: x for x in verify(claims, books, petition, regime("chapter11"),
                                       bar_date=date(2026, 11, 30))}
    assert d["W1"].priority_portion == Decimal("17150.00")
    assert d["A1"].admitted_class == "general_unsecured"  # outside 20-day window
    assert d["A2"].admitted_class == "admin_503b9"
    assert d["L1"].interest_admitted == Decimal("53260.27")  # 243 days, to petition date only
    assert "after bar date" in d["L1"].reasons[0]


def test_register_workbook(tmp_path):
    ds = list(ibc().values())
    wb = load_workbook(workbook(ds, regime("ibc"), tmp_path / "r.xlsx", "Matter", ICD))
    assert wb["Register"].max_row == 10
    assert wb["Summary"].cell(wb["Summary"].max_row, 3).value.startswith("=SUM(")
    assert wb["Exceptions"].max_row > 5
