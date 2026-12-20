# Claims Verification

Automates the first pass of **creditor claims verification** in insolvency proceedings, under India's **IBC (CIRP)** or the **US Chapter 11** rules. Claims are tested against the debtor's books, interest is recomputed to the cut-off date, foreign currency is converted, duplicates are caught, classes are applied, and the result is a list-of-creditors workbook with reasons for every decision and **CoC/voting shares**.

## What it checks
| Check | Behaviour |
|---|---|
| Claimant ↔ books | Name normalisation (Pvt/Private/Ltd/Limited/LLC…) and fuzzy matching. Non-exact matches are noted for review |
| Principal | Lower of claim and book balance, unless independent evidence is flagged. Invoices not in the books are listed |
| Interest | Recomputed as simple interest at the contractual rate **up to the cut-off** (ICD or petition date), capped at the amount claimed. Disallowed if no rate is evidenced |
| FX | Converted at the cut-off rate supplied. A missing rate holds the claim as *under verification* |
| Duplicates | The same invoice reference across claims (even under name variants) leads to rejection, with the original claim cited |
| Evidence | No supporting documents means *under verification*, with clarification sought |
| Timeliness | IBC: flags claims filed more than 90 days after ICD. Ch.11: flags claims after the `--bar-date` |
| **IBC classes** | Financial / operational / workmen / other. **Voting share among admitted financial creditors, excluding related parties** |
| **Ch.11 classes** | Secured / §503(b)(9) admin (goods received within 20 days, otherwise reclassified GUC) / §507(a)(4) priority wages (capped and time-windowed, remainder GUC) / general unsecured |

Regime parameters (caps, windows, voting classes) live in `regimes.yaml`. Statutory amounts change periodically, so **confirm current values for a live matter**.

## Quick start
```bash
pip install -e ".[dev]"
claims-verification examples/ibc_claims.csv examples/ibc_books.csv --regime ibc \
  --cutoff 2026-06-30 --fx EUR=92.5 -o output/claims_register.xlsx
```
```
Financial creditor     3 claims  claimed 872,000,000.00  admitted 859,884,931.51
Operational creditor   4 claims  claimed  30,375,000.00  admitted  23,875,000.00
  C01  Admitted            72.06%  State Bank of Bharat
  C02  Partially admitted  27.94%  Horizon Finance Ltd
  C05  Rejected                    Acme Steel Private Limited   (duplicate of C04)
```

## Output workbook
**Summary** (by class, live totals) · **Register** (one row per claim: claimed vs admitted, FX, priority portion, status colour, voting %, reasons) · **Exceptions** (every remark, one per row, ready to track as a to-do list).

> A decision-support tool for the resolution professional or claims agent. Final admission remains a professional judgement.

## Tests
`pytest -q` runs 6 tests: name normalisation, interest maths, all 9 IBC sample outcomes, voting shares excluding a related party, the missing-FX hold, Chapter 11 wage-priority cap, the §503(b)(9) window, interest to the petition date, the bar date, and the workbook.
