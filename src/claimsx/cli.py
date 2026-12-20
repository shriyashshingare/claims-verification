"""CLI: claims-verification claims.csv books.csv --regime ibc --cutoff 2026-06-30
                              [--fx USD=83.4 --fx EUR=90.1] [--bar-date 2026-09-30]"""
import argparse
from datetime import date
from pathlib import Path

import pandas as pd

from .report import workbook
from .verify import regime, summary, verify


def main() -> None:
    ap = argparse.ArgumentParser(prog="claims-verification")
    ap.add_argument("claims", type=Path)
    ap.add_argument("books", type=Path)
    ap.add_argument("--regime", choices=["ibc", "chapter11"], default="ibc")
    ap.add_argument("--cutoff", type=date.fromisoformat, required=True)
    ap.add_argument("--bar-date", type=date.fromisoformat)
    ap.add_argument("--fx", action="append", default=[], help="CCY=rate to base currency")
    ap.add_argument("--matter", default="In the matter of the Corporate Debtor")
    ap.add_argument("-o", "--out", type=Path, default=Path("output/claims_register.xlsx"))
    a = ap.parse_args()
    rules = regime(a.regime)
    fx = {k: float(v) for k, v in (x.split("=") for x in a.fx)}
    ds = verify(pd.read_csv(a.claims), pd.read_csv(a.books), a.cutoff, rules, fx, a.bar_date)
    workbook(ds, rules, a.out, a.matter, a.cutoff)
    for r in summary(ds, rules):
        print(f"{r['class']:<28} {r['claims']:>3} claims  claimed {r['claimed']:>16,.2f}  "
              f"admitted {r['admitted']:>16,.2f}")
    for d in ds:
        vs = f"{d.voting_share}%" if d.voting_share is not None else ""
        print(f"  {d.claim_id:<6} {d.status:<20} {vs:>7}  {d.claimant}")
    print(f"→ {a.out}")


if __name__ == "__main__":
    main()
