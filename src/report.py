"""Memo generation.

Renders a :class:`TokenFacts` bundle + :class:`ScoreResult` as a Markdown
memo and a standalone HTML view. Grounding rule (from the project design):
**every figure printed here is read from the fetched bundle** — the report
layer contains no numbers of its own — and each section is footnoted to the
CoinGecko endpoint the figures came from and the fetch timestamp.
"""

from __future__ import annotations

import html

from .models import UNKNOWN, TokenFacts
from .scoring import ScoreResult

ATTRIBUTION = "Data provided by CoinGecko API (https://www.coingecko.com/en/api)."


def _usd(value: float | None, digits: int = 0) -> str:
    if value is None:
        return "n/a"
    return f"${value:,.{digits}f}"


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1f}%"


def _num(value) -> str:
    return "n/a" if value is None else f"{value:,}"


def _authority_text(value) -> str:
    if value is UNKNOWN:
        return "Not exposed by data source"
    if value is None:
        return "Renounced (none)"
    return f"Active — {value}"


def _source_lines(facts: TokenFacts) -> list[str]:
    """Numbered footnote list, in fixed section order."""
    order = ["token", "info", "top_holders", "pools", "trades", "ohlcv"]
    lines = []
    for idx, key in enumerate([k for k in order if k in facts.sources], start=1):
        note = facts.sources[key]
        lines.append(f"[{idx}] {note.endpoint} — fetched {note.fetched_at} ({note.mode} data)")
    return lines


def _source_index(facts: TokenFacts) -> dict[str, int]:
    order = ["token", "info", "top_holders", "pools", "trades", "ohlcv"]
    return {key: idx for idx, key in enumerate([k for k in order if k in facts.sources], start=1)}


def _verdict_line(score: ScoreResult) -> str:
    worst = max(score.components, key=lambda c: c.points / c.max_points if c.max_points else 0)
    return (f"Risk score **{score.total:.0f}/100 ({score.band})**. "
            f"Strongest risk signal: {worst.rule.lower()} — {worst.evidence}")


def render_markdown(facts: TokenFacts, score: ScoreResult) -> str:
    idx = _source_index(facts)
    ref = lambda key: f"[{idx[key]}]" if key in idx else ""  # noqa: E731
    main = facts.main_pool
    lines: list[str] = []
    lines.append(f"# Token Due-Diligence Memo — {facts.name or 'Unknown token'} "
                 f"({facts.symbol or '?'})")
    lines.append("")
    lines.append(f"- **Token (Solana mint):** `{facts.address}`")
    lines.append(f"- **Generated:** {facts.fetched_at} (bundle fetch time)")
    lines.append(f"- **Data mode:** {facts.mode}")
    if facts.mode == "fixture":
        lines.append("")
        lines.append("> ⚠️ **OFFLINE DEMO — FIXTURE DATA.** This memo was generated from a "
                     "bundled sample dataset, not from the live CoinGecko API. Do not "
                     "treat any figure below as real market data.")
    lines.append("")
    lines.append("## Verdict")
    lines.append("")
    lines.append(_verdict_line(score))
    lines.append("")
    lines.append("## Key figures")
    lines.append("")
    lines.append("| Figure | Value | Source |")
    lines.append("|---|---|---|")
    lines.append(f"| Price | {_usd(facts.price_usd, 6)} | {ref('token')} |")
    lines.append(f"| Market capitalisation | {_usd(facts.market_cap_usd)} | {ref('token')} |")
    lines.append(f"| Fully diluted valuation | {_usd(facts.fdv_usd)} | {ref('token')} |")
    lines.append(f"| 24h volume | {_usd(facts.volume_h24_usd)} | {ref('token')} |")
    lines.append(f"| Total liquidity (reserve) | {_usd(facts.total_reserve_usd)} | {ref('token')} |")
    lines.append(f"| 24h price change (main pool) | {_pct(facts.price_change_h24_pct)} | {ref(facts.price_change_source or 'ohlcv')} |")
    lines.append(f"| Holders (total) | {_num(facts.holders_count)} | {ref('info')} |")
    lines.append(f"| Largest holder | {_pct(facts.top1_share)} | {ref('top_holders')} |")
    lines.append(f"| Top-10 holders combined | {_pct(facts.top10_share)} | {ref('top_holders')} |")
    lines.append(f"| Sell share of recent trade volume | {_pct(facts.sell_share_pct)} | {ref('trades')} |")
    lines.append(f"| Mint authority | {_authority_text(facts.mint_authority)} | {ref('info')} |")
    lines.append(f"| Freeze authority | {_authority_text(facts.freeze_authority)} | {ref('info')} |")
    lines.append("")
    lines.append("## Risk breakdown")
    lines.append("")
    lines.append("| Rule | Points | Evidence | Source |")
    lines.append("|---|---|---|---|")
    for c in score.components:
        lines.append(f"| {c.rule} | {c.points:g}/{c.max_points:g} | {c.evidence} | {ref(c.source)} |")
    lines.append(f"| **Total** | **{score.total:g}/100** | Band: **{score.band}** | |")
    lines.append("")
    lines.append("## Liquidity & pools")
    lines.append("")
    if facts.pools:
        lines.append("| Pool | Reserve | 24h volume | 24h buys/sells | Created |")
        lines.append("|---|---|---|---|---|")
        for p in sorted(facts.pools, key=lambda p: p.reserve_usd or 0, reverse=True):
            tx = "n/a" if p.buys_h24 is None else f"{p.buys_h24}/{p.sells_h24}"
            lines.append(f"| {p.name or p.address} | {_usd(p.reserve_usd)} | "
                         f"{_usd(p.volume_h24_usd)} | {tx} | {p.created_at or 'n/a'} |")
    else:
        lines.append("No pool data available.")
    lines.append("")
    lines.append(f"Main pool: `{main.address if main else 'n/a'}` {ref('pools')}")
    lines.append("")
    lines.append("## Holders")
    lines.append("")
    if facts.top_holders:
        top = sorted(facts.top_holders, key=lambda h: h["percentage"], reverse=True)[:10]
        for rank, h in enumerate(top, start=1):
            lines.append(f"{rank}. `{h['address']}` — {h['percentage']:.2f}%")
    else:
        lines.append("No holder data available.")
    lines.append("")
    lines.append(f"Source: {ref('top_holders')}")
    lines.append("")
    lines.append("## Trading activity")
    lines.append("")
    buys = sum(1 for t in facts.trades if t["kind"] == "buy")
    sells = sum(1 for t in facts.trades if t["kind"] == "sell")
    lines.append(f"Recent trades sampled: {len(facts.trades)} ({buys} buys, {sells} sells). "
                 f"Sell share by USD volume: {_pct(facts.sell_share_pct)}. {ref('trades')}")
    lines.append("")
    if facts.data_gaps:
        lines.append("## Data gaps & caveats")
        lines.append("")
        for gap in facts.data_gaps:
            lines.append(f"- {gap}")
        lines.append("- Scores penalize missing data (see scoring rules); absence of a "
                     "red flag in this memo means the data did not show one, not that none exists.")
        lines.append("")
    lines.append("## Sources")
    lines.append("")
    lines.extend(_source_lines(facts))
    lines.append("")
    lines.append("---")
    lines.append(ATTRIBUTION)
    lines.append("Research tool only — not financial advice. Scores summarize the listed "
                 "on-chain risk rules; they are not a prediction of price or safety.")
    lines.append("")
    return "\n".join(lines)


def render_html(facts: TokenFacts, score: ScoreResult) -> str:
    """Standalone HTML view of the same memo (no external assets)."""
    idx = _source_index(facts)
    ref = lambda key: f"<sup>[{idx[key]}]</sup>" if key in idx else ""  # noqa: E731
    e = html.escape
    fixture_banner = ""
    if facts.mode == "fixture":
        fixture_banner = ('<p style="background:#fff3cd;border:1px solid #e0a800;'
                          'padding:8px"><strong>OFFLINE DEMO — FIXTURE DATA.</strong> '
                          "Generated from a bundled sample dataset, not the live API.</p>")
    rows = "\n".join(
        f"<tr><td>{e(c.rule)}</td><td>{c.points:g}/{c.max_points:g}</td>"
        f"<td>{e(c.evidence)}</td><td>{ref(c.source)}</td></tr>"
        for c in score.components)
    sources = "<br>\n".join(e(line) for line in _source_lines(facts))
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Due-Diligence Memo — {e(facts.symbol or facts.address)}</title>
<style>
body {{ font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 760px; padding: 0 1rem; color: #1a1a1a; }}
table {{ border-collapse: collapse; width: 100%; margin: 1rem 0; }}
td, th {{ border: 1px solid #ccc; padding: 6px 8px; text-align: left; font-size: 0.92rem; }}
code {{ background: #f2f2f2; padding: 1px 4px; overflow-wrap: anywhere; }}
.verdict {{ background: #f6f8fa; border-left: 4px solid #57606a; padding: 10px 14px; }}
footer {{ color: #555; font-size: 0.85rem; margin-top: 2rem; }}
</style>
</head>
<body>
<h1>Token Due-Diligence Memo — {e(facts.name or 'Unknown token')} ({e(facts.symbol or '?')})</h1>
<p><strong>Token (Solana mint):</strong> <code>{e(facts.address)}</code><br>
<strong>Generated:</strong> {e(facts.fetched_at)} &middot; <strong>Data mode:</strong> {e(facts.mode)}</p>
{fixture_banner}
<div class="verdict"><strong>Verdict:</strong> Risk score <strong>{score.total:.0f}/100 ({e(score.band)})</strong>.<br>
Price {_usd(facts.price_usd, 6)} &middot; Market cap {_usd(facts.market_cap_usd)} &middot;
Liquidity {_usd(facts.total_reserve_usd)} &middot; Top-10 holders {_pct(facts.top10_share)} &middot;
Sell share {_pct(facts.sell_share_pct)}</div>
<h2>Risk breakdown</h2>
<table>
<tr><th>Rule</th><th>Points</th><th>Evidence</th><th>Source</th></tr>
{rows}
<tr><td><strong>Total</strong></td><td><strong>{score.total:g}/100</strong></td>
<td>Band: <strong>{e(score.band)}</strong></td><td></td></tr>
</table>
<h2>Sources</h2>
<p>{sources}</p>
<footer>{e(ATTRIBUTION)}<br>
Research tool only — not financial advice. See the Markdown memo for the full
key-figures table, pool list, holder list and data gaps.</footer>
</body>
</html>
"""
