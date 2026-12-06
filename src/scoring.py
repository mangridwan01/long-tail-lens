"""Deterministic, explainable risk scoring.

The score is a **risk score from 0 (lowest observed risk) to 100 (highest)**.
It is a pure function of the fetched data — no randomness, no model calls —
so the same bundle always produces the same score, and every point can be
traced to a documented rule below.

Rules (max points in brackets). A rule whose input data is missing does not
silently pass: it contributes an "unknown" penalty (roughly half its maximum)
and the gap is listed in the memo's Data Gaps section.

1. **Holder concentration [25]** — share of supply held by the largest wallets.
   Top-10 combined share: >=80% -> 18, >=60% -> 13, >=40% -> 8, >=30% -> 5,
   >=20% -> 2, else 0. Single largest holder: >=30% -> +7, >=20% -> +5,
   >=10% -> +3, >=5% -> +1, else 0. (Component capped at 25.)
2. **Liquidity depth [20]** — total reserve across pools, USD:
   <10k -> 20, <50k -> 15, <250k -> 10, <1M -> 5, else 0.
3. **Pool age [10]** — age of the main (deepest) pool at fetch time:
   <1 day -> 10, <7 days -> 7, <30 days -> 4, <90 days -> 2, else 0.
4. **Authorities [20]** — SPL mint/freeze authority status:
   mint authority still active -> +12; freeze authority still active -> +8;
   each one not exposed by the data source -> +5 (unknown is not "safe").
5. **Sell pressure [15]** — sell share of recent trade volume (USD):
   >=70% -> 15, >=60% -> 10, >=55% -> 5, else 0. Fewer than 10 trades in the
   sample adds +5 (activity too thin to read), capped at 15.
6. **Market size [10]** — market capitalisation, USD:
   <100k -> 10, <1M -> 6, <10M -> 3, else 0.

Bands: 0-24 Low, 25-49 Moderate, 50-74 High, 75-100 Severe.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from .models import UNKNOWN, TokenFacts


@dataclass
class Component:
    rule: str
    points: float
    max_points: float
    evidence: str
    source: str  # bundle section key, for memo footnoting


@dataclass
class ScoreResult:
    total: float
    band: str
    components: list[Component] = field(default_factory=list)


def _band(total: float) -> str:
    if total < 25:
        return "Low"
    if total < 50:
        return "Moderate"
    if total < 75:
        return "High"
    return "Severe"


def _pool_age_days(facts: TokenFacts) -> float | None:
    main = facts.main_pool
    if main is None or not main.created_at:
        return None
    try:
        created = datetime.strptime(main.created_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        fetched = datetime.strptime(facts.fetched_at, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None
    return max(0.0, (fetched - created).total_seconds() / 86400.0)


def score_token(facts: TokenFacts) -> ScoreResult:
    components: list[Component] = []

    # 1 — Holder concentration [25]
    top10, top1 = facts.top10_share, facts.top1_share
    if top10 is None:
        components.append(Component("Holder concentration", 12, 25,
                                    "No top-holder data — concentration unknown.", "top_holders"))
    else:
        pts = 18 if top10 >= 80 else 13 if top10 >= 60 else 8 if top10 >= 40 else \
            5 if top10 >= 30 else 2 if top10 >= 20 else 0
        if top1 is not None:
            pts += 7 if top1 >= 30 else 5 if top1 >= 20 else 3 if top1 >= 10 else \
                1 if top1 >= 5 else 0
        components.append(Component(
            "Holder concentration", min(pts, 25), 25,
            f"Top 10 wallets hold {top10:.1f}% of supply; largest single wallet {top1:.1f}%.",
            "top_holders"))

    # 2 — Liquidity depth [20]
    reserve = facts.total_reserve_usd
    if reserve is None:
        components.append(Component("Liquidity depth", 10, 20,
                                    "Total reserve not reported.", "token"))
    else:
        pts = 20 if reserve < 10_000 else 15 if reserve < 50_000 else \
            10 if reserve < 250_000 else 5 if reserve < 1_000_000 else 0
        components.append(Component("Liquidity depth", pts, 20,
                                    f"Total reserve across pools is ${reserve:,.0f}.", "token"))

    # 3 — Pool age [10]
    age = _pool_age_days(facts)
    if age is None:
        components.append(Component("Pool age", 5, 10,
                                    "Main pool creation time unknown.", "pools"))
    else:
        pts = 10 if age < 1 else 7 if age < 7 else 4 if age < 30 else 2 if age < 90 else 0
        components.append(Component("Pool age", pts, 10,
                                    f"Main pool is {age:.1f} days old.", "pools"))

    # 4 — Authorities [20]
    auth_pts, auth_notes = 0.0, []
    for label, value in (("Mint", facts.mint_authority), ("Freeze", facts.freeze_authority)):
        if value is UNKNOWN:
            auth_pts += 5
            auth_notes.append(f"{label} authority not exposed by data source (+5)")
        elif value is None:
            auth_notes.append(f"{label} authority renounced (+0)")
        else:
            auth_pts += 12 if label == "Mint" else 8
            auth_notes.append(f"{label} authority still active (+{12 if label == 'Mint' else 8})")
    components.append(Component("Authorities", auth_pts, 20, "; ".join(auth_notes) + ".", "info"))

    # 5 — Sell pressure [15]
    sell = facts.sell_share_pct
    if sell is None:
        components.append(Component("Sell pressure", 7, 15,
                                    "No usable recent trades.", "trades"))
    else:
        pts = 15 if sell >= 70 else 10 if sell >= 60 else 5 if sell >= 55 else 0
        note = f"Sells are {sell:.1f}% of recent trade volume across {len(facts.trades)} trades."
        if len(facts.trades) < 10:
            pts = min(15, pts + 5)
            note += " Fewer than 10 trades sampled (+5, thin activity)."
        components.append(Component("Sell pressure", pts, 15, note, "trades"))

    # 6 — Market size [10]
    mcap = facts.market_cap_usd
    if mcap is None:
        components.append(Component("Market size", 5, 10,
                                    "Market capitalisation not reported.", "token"))
    else:
        pts = 10 if mcap < 100_000 else 6 if mcap < 1_000_000 else 3 if mcap < 10_000_000 else 0
        components.append(Component("Market size", pts, 10,
                                    f"Market capitalisation is ${mcap:,.0f}.", "token"))

    total = round(sum(c.points for c in components), 1)
    return ScoreResult(total=total, band=_band(total), components=components)
