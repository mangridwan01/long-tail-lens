"""Normalized internal model for a token research bundle.

The CoinGecko client (live or fixture) normalizes raw API responses into a
single :class:`TokenFacts` object. Every figure in a memo is read from this
object, and every object carries :class:`SourceNote` records so each figure
can be footnoted to the endpoint it came from and when it was fetched.

Authority convention (Solana SPL tokens):
  * ``None``        -> the authority is renounced (explicitly null in data)
  * a string        -> the authority is still active (that address can act)
  * ``UNKNOWN``     -> the data source did not expose the field at all

The live CoinGecko token-info endpoint (verified 2026-12-05) reports
authorities as the strings ``"yes"`` / ``"no"`` rather than an address or
null. The normalizer maps ``"no"`` to ``None`` and ``"yes"`` to a
descriptive active string, since the API does not expose the holder
address; any other string is kept as the authority address itself.
"""

from __future__ import annotations

from dataclasses import dataclass, field

UNKNOWN = "unknown"


@dataclass
class SourceNote:
    """Provenance for one fetched bundle section."""

    endpoint: str  # e.g. "GET /onchain/networks/solana/tokens/{address}"
    fetched_at: str  # ISO-8601 UTC timestamp
    mode: str  # "live" or "fixture"


@dataclass
class PoolFact:
    address: str
    name: str | None = None
    reserve_usd: float | None = None
    volume_h24_usd: float | None = None
    created_at: str | None = None  # ISO-8601
    buys_h24: int | None = None
    sells_h24: int | None = None


@dataclass
class TokenFacts:
    address: str
    mode: str  # "live" or "fixture"
    fetched_at: str  # ISO-8601 UTC timestamp of the bundle fetch
    name: str | None = None
    symbol: str | None = None
    decimals: int | None = None
    price_usd: float | None = None
    market_cap_usd: float | None = None
    fdv_usd: float | None = None
    total_supply: float | None = None
    volume_h24_usd: float | None = None
    total_reserve_usd: float | None = None
    holders_count: int | None = None
    # Each: {"address": str, "percentage": float} — share of supply, 0..100
    top_holders: list[dict] = field(default_factory=list)
    pools: list[PoolFact] = field(default_factory=list)
    mint_authority: str | None | object = UNKNOWN
    freeze_authority: str | None | object = UNKNOWN
    # Each: {"kind": "buy"|"sell", "volume_usd": float, "timestamp": str}
    trades: list[dict] = field(default_factory=list)
    price_change_h24_pct: float | None = None
    # Which section the 24h change came from: "pools" (the API's own
    # rolling-24h figure for the main pool) or "ohlcv" (derived from
    # candles when the pools section does not carry it).
    price_change_source: str | None = None
    sources: dict[str, SourceNote] = field(default_factory=dict)
    data_gaps: list[str] = field(default_factory=list)

    @property
    def main_pool(self) -> PoolFact | None:
        """The deepest pool (highest reserve) — the token's primary market."""
        if not self.pools:
            return None
        return max(self.pools, key=lambda p: p.reserve_usd or 0.0)

    @property
    def top1_share(self) -> float | None:
        if not self.top_holders:
            return None
        return max(h["percentage"] for h in self.top_holders)

    @property
    def top10_share(self) -> float | None:
        if not self.top_holders:
            return None
        top = sorted(self.top_holders, key=lambda h: h["percentage"], reverse=True)[:10]
        return sum(h["percentage"] for h in top)

    @property
    def sell_share_pct(self) -> float | None:
        """Share of recent trade volume (USD) that was sells, 0..100."""
        if not self.trades:
            return None
        total = sum(t["volume_usd"] for t in self.trades)
        if total <= 0:
            return None
        sells = sum(t["volume_usd"] for t in self.trades if t["kind"] == "sell")
        return 100.0 * sells / total
