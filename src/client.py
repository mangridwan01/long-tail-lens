"""CoinGecko data layer.

Two ways to obtain a normalized :class:`TokenFacts` bundle for a Solana token:

* **Live** — :class:`CoinGeckoClient` calls the CoinGecko API's onchain
  endpoints for network ``solana`` (plus the token-info endpoint). The API key
  comes from the ``COINGECKO_API_KEY`` environment variable (or a ``.env``
  file); it is sent as a request header and never written anywhere else.
* **Fixture (offline demo)** — :func:`load_fixture` reads a bundled JSON file
  whose structure mirrors the live responses section-for-section, then runs
  it through *the same normalizers* as live data. Fixtures are labelled
  ``mode="fixture"`` end to end so a memo can never mistake them for live data.
* **Bundle file** — :func:`load_bundle` reads the same JSON shape from any
  file. In the author's workspace, live bundles are produced by the
  CoinGecko connector helper (registered credential, key never in a file)
  and labelled ``mode="live"``; see the README's quickstart.

Endpoints used (paths relative to the API host, e.g.
``https://pro-api.coingecko.com/api/v3``):

* ``GET /onchain/networks/solana/tokens/{address}``          — price/market
* ``GET /onchain/networks/solana/tokens/{address}/info``     — token info
* ``GET /onchain/networks/solana/tokens/{address}/top_holders``
* ``GET /onchain/networks/solana/tokens/{address}/pools``
* ``GET /onchain/networks/solana/tokens/{address}/trades``
* ``GET /onchain/networks/solana/pools/{pool}/ohlcv/day``    — main-pool history
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .models import UNKNOWN, PoolFact, SourceNote, TokenFacts

NETWORK = "solana"
DEFAULT_HOST = "https://pro-api.coingecko.com/api/v3"
PUBLIC_HOST = "https://api.coingecko.com/api/v3"

SECTION_ENDPOINTS = {
    "token": "/onchain/networks/solana/tokens/{address}",
    "info": "/onchain/networks/solana/tokens/{address}/info",
    "top_holders": "/onchain/networks/solana/tokens/{address}/top_holders",
    "pools": "/onchain/networks/solana/tokens/{address}/pools",
    "trades": "/onchain/networks/solana/tokens/{address}/trades",
    "ohlcv": "/onchain/networks/solana/pools/{pool_address}/ohlcv/day",
}


def _utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _f(value) -> float | None:
    """Best-effort float from CoinGecko's string-encoded numbers."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _i(value) -> int | None:
    f = _f(value)
    return int(f) if f is not None else None


def load_env_file(path: Path | None = None) -> None:
    """Minimal .env loader (no third-party dependency).

    Only sets variables that are not already present in the environment.
    """
    path = path or Path(__file__).resolve().parent.parent / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


# --------------------------------------------------------------------------
# Normalization — shared by live responses and fixtures.
# --------------------------------------------------------------------------

def _normalize(address: str, sections: dict, mode: str, fetched_at: str) -> TokenFacts:
    facts = TokenFacts(address=address, mode=mode, fetched_at=fetched_at)
    facts.sources = {
        key: SourceNote(endpoint="GET " + path.format(address=address, pool_address="{main_pool}"),
                        fetched_at=fetched_at, mode=mode)
        for key, path in SECTION_ENDPOINTS.items()
        if key in sections
    }

    token_attrs = (sections.get("token") or {}).get("data", {}).get("attributes", {}) or {}
    facts.name = token_attrs.get("name")
    facts.symbol = token_attrs.get("symbol")
    facts.decimals = _i(token_attrs.get("decimals"))
    facts.price_usd = _f(token_attrs.get("price_usd"))
    facts.market_cap_usd = _f(token_attrs.get("market_cap_usd"))
    facts.fdv_usd = _f(token_attrs.get("fdv_usd"))
    facts.total_supply = _f(token_attrs.get("total_supply"))
    facts.total_reserve_usd = _f(token_attrs.get("total_reserve_in_usd"))
    facts.volume_h24_usd = _f((token_attrs.get("volume_usd") or {}).get("h24"))

    info_attrs = (sections.get("info") or {}).get("data", {}).get("attributes", {}) or {}
    if facts.name is None:
        facts.name = info_attrs.get("name")
    if facts.symbol is None:
        facts.symbol = info_attrs.get("symbol")
    # Holder count. Verified live 2026-12-05: the real API nests it at
    # info.holders.count (info.holders is an object that also carries a
    # distribution_percentage breakdown); a flat holders_count also works.
    holders_raw = info_attrs.get("holders")
    if isinstance(holders_raw, dict):
        facts.holders_count = _i(holders_raw.get("count"))
    elif holders_raw is not None:
        facts.holders_count = _i(holders_raw)
    if facts.holders_count is None:
        facts.holders_count = _i(info_attrs.get("holders_count"))
    # Mint/freeze authority. Verified live 2026-12-05: the real API returns
    # the strings "yes" / "no" (NOT null-vs-address as the fixtures assumed).
    # Map onto the model convention: "no" or JSON null -> renounced (None);
    # "yes" -> still active (the API does not expose the holder address);
    # any other string is taken as the authority address itself; a field
    # absent entirely means the source does not expose it (UNKNOWN).
    for field_name in ("mint_authority", "freeze_authority"):
        if field_name not in info_attrs:
            setattr(facts, field_name, UNKNOWN)
            continue
        raw_value = info_attrs[field_name]
        if raw_value is None or raw_value == "no":
            setattr(facts, field_name, None)
        elif raw_value == "yes":
            setattr(facts, field_name, "active (address not exposed by API)")
        else:
            setattr(facts, field_name, raw_value)
    if facts.mint_authority is UNKNOWN:
        facts.data_gaps.append("Mint authority not exposed by the token-info response.")
    if facts.freeze_authority is UNKNOWN:
        facts.data_gaps.append("Freeze authority not exposed by the token-info response.")
    if facts.holders_count is None:
        facts.data_gaps.append("Total holder count not exposed; concentration uses top holders only.")

    # Top holders. Verified live 2026-12-05: the real API returns `data` as
    # a single object whose attributes.holders is the list, and each entry
    # carries address/percentage at its top level (percentage as a string).
    # Fixtures instead use a data list of {attributes: {...}} entries. Both
    # shapes are accepted.
    holders_data = (sections.get("top_holders") or {}).get("data", []) or []
    if isinstance(holders_data, dict):
        holder_entries = (holders_data.get("attributes", {}) or {}).get("holders", []) or []
    else:
        holder_entries = holders_data
    for h in holder_entries:
        if not isinstance(h, dict):
            continue
        attrs = h.get("attributes", h) or {}
        pct = _f(attrs.get("percentage"))
        if pct is not None:
            facts.top_holders.append({"address": attrs.get("address", "?"), "percentage": pct})
    if not facts.top_holders:
        facts.data_gaps.append("No top-holder data returned.")

    pools_data = (sections.get("pools") or {}).get("data", []) or []
    main_pool_h24: float | None = None
    main_pool_reserve = -1.0
    for p in pools_data:
        attrs = p.get("attributes", {}) or {}
        txns = (attrs.get("transactions") or {}).get("h24", {}) or {}
        reserve = _f(attrs.get("reserve_in_usd"))
        facts.pools.append(PoolFact(
            address=attrs.get("address", "?"),
            name=attrs.get("name"),
            reserve_usd=reserve,
            volume_h24_usd=_f((attrs.get("volume_usd") or {}).get("h24")),
            created_at=attrs.get("pool_created_at"),
            buys_h24=_i(txns.get("buys")),
            sells_h24=_i(txns.get("sells")),
        ))
        # The pools section also carries the API's own rolling-24h price
        # change per pool (verified live 2026-12-05); keep the deepest
        # pool's figure as the preferred 24h-change source.
        if (reserve or 0.0) > main_pool_reserve:
            main_pool_reserve = reserve or 0.0
            main_pool_h24 = _f((attrs.get("price_change_percentage") or {}).get("h24"))
    if not facts.pools:
        facts.data_gaps.append("No pools returned.")

    trades_data = (sections.get("trades") or {}).get("data", []) or []
    for t in trades_data:
        attrs = t.get("attributes", {}) or {}
        vol = _f(attrs.get("volume_in_usd"))
        kind = attrs.get("kind")
        if vol is not None and kind in ("buy", "sell"):
            facts.trades.append({"kind": kind, "volume_usd": vol,
                                 # live API names it block_timestamp
                                 "timestamp": attrs.get("block_timestamp") or attrs.get("timestamp")})

    # OHLCV rows are [ts, o, h, l, c, v]. Verified live 2026-12-05: the API
    # returns them NEWEST FIRST, so sort ascending before use. The 24h
    # change compares the last close with the close ~24h earlier (the
    # previous daily candle for /day data; the first row when the whole
    # window is shorter than 24h, as in the hourly fixtures).
    ohlcv_list = ((sections.get("ohlcv") or {}).get("data", {}).get("attributes", {}) or {}).get("ohlcv_list", [])
    rows = sorted(
        (row for row in ohlcv_list if isinstance(row, list) and len(row) >= 5),
        key=lambda r: r[0],
    )
    if len(rows) >= 2:
        last_ts, last_close = rows[-1][0], rows[-1][4]
        base_close = rows[0][4]
        for row in reversed(rows[:-1]):
            if row[0] <= last_ts - 86400:
                base_close = row[4]
                break
        if base_close:
            facts.price_change_h24_pct = 100.0 * (last_close - base_close) / base_close
            facts.price_change_source = "ohlcv"
    # Prefer the API's own rolling-24h figure for the main pool when the
    # pools section carries it: a daily candle's close-to-close change is
    # measured from midnight UTC, not from 24h ago.
    if main_pool_h24 is not None:
        facts.price_change_h24_pct = main_pool_h24
        facts.price_change_source = "pools"

    if "ohlcv" in facts.sources and facts.main_pool is not None:
        facts.sources["ohlcv"] = SourceNote(
            endpoint=f"GET /onchain/networks/solana/pools/{facts.main_pool.address}/ohlcv/day",
            fetched_at=fetched_at, mode=mode)

    return facts


def load_fixture(path: str | Path) -> TokenFacts:
    """Load an offline fixture bundle through the same normalizers as live data."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    sections = raw["responses"]
    address = raw.get("address") or sections["token"]["data"]["attributes"]["address"]
    fetched_at = raw.get("fetched_at", "fixture")
    return _normalize(address, sections, mode="fixture", fetched_at=fetched_at)


def load_bundle(path: str | Path) -> TokenFacts:
    """Load a bundle JSON file through the same normalizers as live data.

    The bundle shape is the fixture shape: ``{"address", "fetched_at",
    "mode", "responses": {section: raw response}}``. Bundles produced by
    the CoinGecko connector helper (which fetches live data with the
    workspace's registered credential, so no key ever sits in a file here)
    carry ``mode="live"``; anything without a mode is treated as a fixture.
    """
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    sections = raw["responses"]
    address = raw.get("address") or sections["token"]["data"]["attributes"]["address"]
    fetched_at = raw.get("fetched_at", "fixture")
    mode = raw.get("mode", "fixture")
    return _normalize(address, sections, mode=mode, fetched_at=fetched_at)


# --------------------------------------------------------------------------
# Live client
# --------------------------------------------------------------------------

class CoinGeckoClient:
    def __init__(self, api_key: str | None = None, host: str | None = None):
        load_env_file()
        self.api_key = api_key if api_key is not None else os.environ.get("COINGECKO_API_KEY")
        self.host = (host or os.environ.get("COINGECKO_API_HOST") or DEFAULT_HOST).rstrip("/")

    def _get(self, path: str, params: dict | None = None) -> dict:
        url = self.host + path
        if params:
            query = "&".join(f"{k}={v}" for k, v in params.items())
            url = f"{url}?{query}"
        headers = {"accept": "application/json"}
        if self.api_key:
            # Pro/Analyst keys authenticate with x-cg-pro-api-key; demo keys
            # with x-cg-demo-api-key. Sending the pro header on the public
            # host is harmless, so one code path covers both.
            headers["x-cg-pro-api-key"] = self.api_key
        req = urllib.request.Request(url, headers=headers)
        delay = 2.0
        for attempt in range(4):
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                if e.code == 429 and attempt < 3:  # rate limited: back off
                    time.sleep(delay)
                    delay *= 2
                    continue
                raise RuntimeError(f"CoinGecko API error {e.code} for {path}") from e
        raise RuntimeError(f"CoinGecko API kept rate-limiting {path}")

    def fetch_bundle(self, address: str) -> TokenFacts:
        fetched_at = _utcnow()
        sections: dict[str, dict] = {}
        base = f"/onchain/networks/{NETWORK}/tokens/{address}"
        sections["token"] = self._get(base)
        for section in ("info", "top_holders", "pools", "trades"):
            try:
                sections[section] = self._get(f"{base}/{section}")
            except RuntimeError:
                sections[section] = {}  # a missing section becomes a data gap
        facts_partial = _normalize(address, sections, mode="live", fetched_at=fetched_at)
        main = facts_partial.main_pool
        if main is not None:
            try:
                sections["ohlcv"] = self._get(
                    f"/onchain/networks/{NETWORK}/pools/{main.address}/ohlcv/day",
                    params={"aggregate": 1},
                )
            except RuntimeError:
                sections["ohlcv"] = {}
        return _normalize(address, sections, mode="live", fetched_at=fetched_at)
