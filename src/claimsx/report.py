"""List-of-creditors workbook: Summary by class, Register (one row per claim), Exceptions."""
from __future__ import annotations

from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .verify import Decision, summary

FILL = {"Admitted": "E3F4E8", "Partially admitted": "FFF4D6", "Rejected": "FDE2E1",
        "Under verification": "E8ECF4"}
NUM = "#,##0.00"


def workbook(ds: list[Decision], rules: dict, out: Path, matter: str, cutoff) -> Path:
    wb = Workbook()
    s = wb.active
    s.title = "Summary"
    s.append([f"{matter}: claims verified as at {rules['cutoff_name']} {cutoff}"])
    s["A1"].font = Font(bold=True, size=13)
    s.append([rules["label"], None, None, None, None, f"Amounts in {rules['base_currency']}"])
    s.append([])
    s.append(["Class", "No. of claims", "Amount claimed", "Amount admitted", "Rejected",
              "Under verification"])
    first = s.max_row + 1
    for r in summary(ds, rules):
        s.append([r["class"], r["claims"], r["claimed"], r["admitted"], r["rejected"],
                  r["pending"]])
    last = s.max_row
    s.append(["Total", f"=SUM(B{first}:B{last})", f"=SUM(C{first}:C{last})",
              f"=SUM(D{first}:D{last})", f"=SUM(E{first}:E{last})", f"=SUM(F{first}:F{last})"])
    for c in s[4] + s[s.max_row]:
        c.font = Font(bold=True)

    g = wb.create_sheet("Register")
    head = ["Claim ID", "Claimant", "Class claimed", "Class admitted", "CCY", "FX rate",
            "Principal claimed", "Interest claimed", "Per books", "Principal admitted",
            "Interest admitted", f"Total claimed ({rules['base_currency']})",
            f"Total admitted ({rules['base_currency']})", "Priority portion", "Status",
            "Voting share %", "Related party", "Reasons / remarks"]
    g.append(head)
    for d in ds:
        g.append([d.claim_id, d.claimant, rules["classes"].get(d.claimed_class, d.claimed_class),
                  rules["classes"].get(d.admitted_class, d.admitted_class), d.currency,
                  float(d.fx_rate), float(d.principal_claimed), float(d.interest_claimed),
                  float(d.principal_per_books) if d.principal_per_books is not None else None,
                  float(d.principal_admitted), float(d.interest_admitted),
                  float(d.total_claimed_base), float(d.total_admitted_base),
                  float(d.priority_portion) or None, d.status,
                  float(d.voting_share) if d.voting_share is not None else None,
                  "Yes" if d.related_party else "", "; ".join(d.reasons)])
        g.cell(g.max_row, 15).fill = PatternFill("solid", fgColor=FILL[d.status])
    e = wb.create_sheet("Exceptions")
    e.append(["Claim ID", "Claimant", "Status", "Issue"])
    for d in ds:
        for r in d.reasons:
            e.append([d.claim_id, d.claimant, d.status, r])
    for ws in wb.worksheets:
        for row in ws.iter_rows(min_row=2):
            for c in row:
                if isinstance(c.value, float) or (isinstance(c.value, str)
                                                  and c.value.startswith("=SUM(C")):
                    c.number_format = NUM
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(
                60, max(11, max(len(str(c.value or "")) for c in col[1:] or col) + 2))
    for c in g[1] + e[1]:
        c.font, c.alignment = Font(bold=True), Alignment(wrap_text=True)
    g.freeze_panes = "C2"
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out
