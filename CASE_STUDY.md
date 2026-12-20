# Case Study — Claims Verification

**Upwork job type:** Insolvency / restructuring support · bankruptcy claims analysis · financial data verification
**Typical brief:** "We're a claims agent / IP firm handling hundreds of creditor claims. We need them reconciled to the debtor's books, interest recalculated to the cut-off and a classified register with reasons."

## Problem
Claims verification is high-stakes and repetitive. Hundreds of claims arrive in mixed currencies, with name variants, duplicate invoices and inflated interest, and every admission or rejection needs a documented reason and a correct effect on voting.

## Solution
A rules engine that does the mechanical 80%: book matching, interest recomputation to the cut-off, FX, duplicate detection and classification under IBC or Chapter 11. Professionals get a register where each claim carries its reasons, and an exceptions list for the judgement calls.

## Engineering highlights
- **Domain-built:** written by a restructuring practitioner with hands-on IBC/CIRP claims and creditor-verification experience, with the regime logic (related-party exclusion from CoC voting, §503(b)(9), §507(a)(4) caps, no post-cut-off interest) captured in configuration.
- **Audit trail by design:** every adjustment produces a human-readable reason.
- **Decimal money** and deterministic rounding, so figures reproduce exactly on review.

## Demo results
- 9-claim IBC sample: 4 admitted, 2 partially admitted, 2 rejected (a duplicate under a name variant, and no liability in the books), 1 held for documents. CoC voting split 72.06% / 27.94% with the promoter entity excluded.
- Chapter 11 sample: wage priority capped at the statutory amount, late-delivered goods reclassified from §503(b)(9) to GUC.
- 6 automated tests.

## Stack
Python, pandas, Decimal, rapidfuzz, PyYAML, openpyxl, GitHub Actions
