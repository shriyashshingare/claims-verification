"""Verify creditor claims against the debtor's books and the regime's rules."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from importlib import resources

import pandas as pd
import yaml
from rapidfuzz import fuzz, process

D0 = Decimal("0")
SUFFIX = re.compile(r"\b(pvt|private|ltd|limited|llc|inc|corp|corporation|co|company|plc|llp|"
                    r"the)\b\.?", re.I)


def regime(name: str) -> dict:
    return yaml.safe_load(resources.files("claimsx").joinpath("regimes.yaml").read_text())[name]


def q(x) -> Decimal:
    return Decimal(str(x or 0)).quantize(Decimal("0.01"), ROUND_HALF_UP)


def norm_name(s: str) -> str:
    s = SUFFIX.sub(" ", s.lower())
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


@dataclass
class Decision:
    claim_id: str
    claimant: str
    claimed_class: str
    admitted_class: str
    currency: str
    principal_claimed: Decimal
    interest_claimed: Decimal
    principal_per_books: Decimal | None
    principal_admitted: Decimal = D0
    interest_admitted: Decimal = D0
    fx_rate: Decimal = Decimal("1")
    priority_portion: Decimal = D0
    status: str = "Under verification"
    reasons: list[str] = field(default_factory=list)
    related_party: bool = False
    voting_share: Decimal | None = None

    @property
    def total_claimed_base(self) -> Decimal:
        return q((self.principal_claimed + self.interest_claimed) * self.fx_rate)

    @property
    def total_admitted_base(self) -> Decimal:
        return q((self.principal_admitted + self.interest_admitted) * self.fx_rate)


def simple_interest(principal: Decimal, rate: float, start: date, end: date) -> Decimal:
    days = max(0, (end - start).days)
    return q(principal * Decimal(str(rate)) * days / 365)


def verify(claims: pd.DataFrame, books: pd.DataFrame, cutoff: date, rules: dict,
           fx: dict[str, float] | None = None, bar_date: date | None = None) -> list[Decision]:
    claims = claims.astype(object).where(pd.notna(claims), None)  # blank cells → None
    fx = {k.upper(): v for k, v in (fx or {}).items()}
    base = rules["base_currency"]
    book_names = {norm_name(n): n for n in books["creditor"]}
    book_bal = books.groupby("creditor")["balance"].sum().to_dict()
    book_refs = books.groupby("creditor")["invoice_refs"].apply(
        lambda s: {r.strip() for x in s.dropna() for r in str(x).split(";") if r.strip()}
    ).to_dict()
    seen_refs: dict[str, str] = {}
    out: list[Decision] = []

    for c in claims.to_dict("records"):
        ccy = str(c.get("currency") or base).upper()
        cls = str(c["class_claimed"]).strip()
        d = Decision(str(c["claim_id"]), c["claimant"], cls, cls, ccy, q(c["principal"]),
                     q(c.get("interest_claimed")), None,
                     related_party=str(c.get("related_party", "")).lower() in ("1", "true",
                                                                                "yes", "y"))
        # --- currency: convert at the cut-off rate
        if ccy != base:
            if ccy not in fx:
                d.reasons.append(f"no {ccy}/{base} rate at cut-off")
                out.append(d)
                continue
            d.fx_rate = Decimal(str(fx[ccy]))
        # --- class must exist in the regime
        if cls not in rules["classes"]:
            d.status = "Rejected"
            d.reasons.append(f"unknown class '{cls}'")
            out.append(d)
            continue
        # --- timeliness
        filed = pd.Timestamp(c["filed_date"]).date()
        if bar_date and filed > bar_date:
            d.reasons.append(f"filed after bar date {bar_date}")
        elif rules.get("late_claim_days") and (filed - cutoff).days > rules["late_claim_days"]:
            d.reasons.append(f"filed {(filed - cutoff).days} days after cut-off (late)")
        # --- match claimant to books
        hit = process.extractOne(norm_name(c["claimant"]), list(book_names),
                                 scorer=fuzz.token_sort_ratio)
        book_name = book_names[hit[0]] if hit and hit[1] >= 85 else None
        if book_name:
            d.principal_per_books = q(book_bal[book_name] / float(d.fx_rate))
            if hit[1] < 100:
                d.reasons.append(f"matched to books as '{book_name}' ({hit[1]:.0f}%)")
        # --- duplicate invoices across claims
        refs = {r.strip() for r in str(c.get("invoice_refs") or "").split(";") if r.strip()}
        dup = sorted(r for r in refs if r in seen_refs)
        for r in refs:
            seen_refs.setdefault(r, d.claim_id)
        if dup:
            d.status = "Rejected"
            d.reasons.append(f"duplicate of claim {seen_refs[dup[0]]} (refs {', '.join(dup)})")
            out.append(d)
            continue
        # --- evidence
        if int(c.get("documents") or 0) == 0:
            d.reasons.append("no supporting documents; sought clarification")
            out.append(d)
            continue
        # --- principal admitted: lower of claim and books, unless evidenced beyond books
        if d.principal_per_books is None:
            if str(c.get("evidence_beyond_books", "")).lower() in ("1", "true", "yes", "y"):
                d.principal_admitted = d.principal_claimed
                d.reasons.append("not in books; admitted on independent evidence")
            else:
                d.status = "Rejected"
                d.reasons.append("no liability in books and no independent evidence")
                out.append(d)
                continue
        else:
            unknown = refs - book_refs.get(book_name, set())
            d.principal_admitted = min(d.principal_claimed, d.principal_per_books)
            if d.principal_claimed > d.principal_per_books:
                d.reasons.append(f"principal restricted to book balance "
                                 f"{d.principal_per_books:,.2f}")
            if unknown:
                d.reasons.append(f"invoices not in books: {', '.join(sorted(unknown))}")
        # --- interest recomputed to the cut-off at the contractual rate, capped at the claim
        if c.get("interest_rate") and c.get("interest_from"):
            start = pd.Timestamp(c["interest_from"]).date()
            calc = simple_interest(d.principal_admitted, float(c["interest_rate"]), start,
                                   cutoff)
            d.interest_admitted = min(calc, d.interest_claimed)
            if d.interest_claimed > calc:
                d.reasons.append(f"interest recomputed to {rules['cutoff_name']}: {calc:,.2f}")
        elif d.interest_claimed > 0:
            d.reasons.append("interest disallowed: no contractual rate evidenced")
        # --- regime-specific classification
        if "priority_wage_cap" in rules and cls == "priority_wages":
            cap = Decimal(str(rules["priority_wage_cap"])) / d.fx_rate
            earned = pd.Timestamp(c.get("debt_date") or cutoff).date()
            in_window = (cutoff - earned).days <= rules["priority_wage_window_days"]
            pri = min(d.principal_admitted, q(cap)) if in_window else D0
            d.priority_portion = pri
            if pri < d.principal_admitted:
                d.reasons.append(f"priority limited to {pri:,.2f}; balance general unsecured")
        if cls == "admin_503b9":
            recv = pd.Timestamp(c.get("debt_date") or cutoff).date()
            if (cutoff - recv).days > rules["admin_503b9_window_days"]:
                d.admitted_class = "general_unsecured"
                d.reasons.append("goods received outside 20-day window → general unsecured")
        d.status = ("Admitted" if d.principal_admitted + d.interest_admitted
                    == d.principal_claimed + d.interest_claimed else "Partially admitted")
        out.append(d)

    # --- voting shares
    voters = [d for d in out if d.status.startswith(("Admitted", "Partially"))
              and d.admitted_class in rules["voting_classes"]
              and not (d.related_party and rules.get("exclude_related_party_from_voting"))]
    total = sum((d.total_admitted_base for d in voters), D0)
    for d in voters:
        d.voting_share = (d.total_admitted_base / total * 100).quantize(Decimal("0.01")) \
            if total else D0
    for d in out:
        if d.related_party and d.admitted_class in rules["voting_classes"] and \
                rules.get("exclude_related_party_from_voting"):
            d.reasons.append("related party: no voting right in CoC")
    return out


def summary(ds: list[Decision], rules: dict) -> list[dict]:
    rows = []
    for key, label in rules["classes"].items():
        grp = [d for d in ds if d.admitted_class == key]
        if grp:
            rows.append({"class": label, "claims": len(grp),
                         "claimed": float(sum((d.total_claimed_base for d in grp), D0)),
                         "admitted": float(sum((d.total_admitted_base for d in grp), D0)),
                         "rejected": sum(d.status == "Rejected" for d in grp),
                         "pending": sum(d.status == "Under verification" for d in grp)})
    return rows
