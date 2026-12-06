"""Generate the two bundled offline fixtures.

The fixtures mirror the CoinGecko onchain API response shapes section by
section, but every value is invented for demonstration. They are labelled
``"_fixture": true`` and any memo built from them carries a fixture banner.

Run:  python tools/make_fixtures.py
"""

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "fixtures"
FETCHED_AT = "2026-12-05T02:30:00Z"


def holders(pcts: list[float], prefix: str) -> list[dict]:
    return [
        {"id": f"solana_{prefix}{i}", "type": "holder",
         "attributes": {"address": f"{prefix}{i:02d}HoLderWaLLetAddressxxxxxxxxxxxx",
                        "amount": str(int(pct * 1_000_000)), "percentage": pct}}
        for i, pct in enumerate(pcts)
    ]


def trades(spec: list[tuple[str, float]]) -> list[dict]:
    return [
        {"id": f"trade_{i}", "type": "trade",
         "attributes": {"kind": kind, "volume_in_usd": str(vol),
                        "timestamp": f"2026-12-05T0{1 + i % 2}:{(i * 7) % 60:02d}:00Z"}}
        for i, (kind, vol) in enumerate(spec)
    ]


def ohlcv(closes: list[float], volume: float) -> dict:
    rows = []
    base_ts = 1764810000  # fixed epoch for the fixture day
    for i, close in enumerate(closes):
        open_ = closes[i - 1] if i else close * 0.995
        rows.append([base_ts + i * 3600, open_, max(open_, close) * 1.01,
                     min(open_, close) * 0.99, close, volume])
    return {"data": {"id": "ohlcv", "type": "ohlcv",
                     "attributes": {"ohlcv_list": rows}}}


HEALTHY_ADDR = "Nstr7vTZ6wq3kYVn8sXm4pQdJf2aBcDeFgHiJkLmNoP"
RISKY_ADDR = "Mirg4xQp8sT2vWn5yZaBcDeFgHiJkLmNoPqRsTuVwXy"

healthy = {
    "_fixture": True,
    "_label": "Invented 'healthy' token — demonstration data only, not a real asset.",
    "address": HEALTHY_ADDR,
    "fetched_at": FETCHED_AT,
    "responses": {
        "token": {"data": {"id": f"solana_{HEALTHY_ADDR}", "type": "token", "attributes": {
            "address": HEALTHY_ADDR, "name": "Northstar Rewards", "symbol": "NSTR",
            "decimals": 9, "price_usd": "2.41", "market_cap_usd": "48200000",
            "fdv_usd": "60500000", "total_supply": "25100000",
            "total_reserve_in_usd": "3200000", "volume_usd": {"h24": "412000"}}}},
        "info": {"data": {"id": f"solana_{HEALTHY_ADDR}", "type": "token_info", "attributes": {
            "address": HEALTHY_ADDR, "name": "Northstar Rewards", "symbol": "NSTR",
            "gt_score": 82.4, "holders_count": 18432,
            "mint_authority": None, "freeze_authority": None,
            "description": "Fixture token info (invented)."}}},
        "top_holders": {"data": holders(
            [4.2, 3.9, 3.6, 3.3, 3.1, 2.9, 2.7, 2.5, 2.4, 2.4, 2.2, 2.0], "Nstr")},
        "pools": {"data": [
            {"id": "p1", "type": "pool", "attributes": {
                "address": "NstrPooL1111111111111111111111111111111111", "name": "NSTR / SOL",
                "reserve_in_usd": "2350000", "volume_usd": {"h24": "298000"},
                "pool_created_at": "2026-04-08T15:00:00Z",
                "transactions": {"h24": {"buys": 412, "sells": 388}}}},
            {"id": "p2", "type": "pool", "attributes": {
                "address": "NstrPooL2222222222222222222222222222222222", "name": "NSTR / USDC",
                "reserve_in_usd": "610000", "volume_usd": {"h24": "84000"},
                "pool_created_at": "2026-05-19T09:30:00Z",
                "transactions": {"h24": {"buys": 121, "sells": 104}}}},
            {"id": "p3", "type": "pool", "attributes": {
                "address": "NstrPooL3333333333333333333333333333333333", "name": "NSTR / SOL",
                "reserve_in_usd": "240000", "volume_usd": {"h24": "30000"},
                "pool_created_at": "2026-08-02T12:00:00Z",
                "transactions": {"h24": {"buys": 55, "sells": 61}}}}]},
        "trades": {"data": trades(
            [("buy", 14200), ("sell", 12800), ("buy", 18500), ("sell", 15900),
             ("buy", 22100), ("sell", 19400), ("buy", 11700), ("sell", 13200),
             ("buy", 16900), ("sell", 14800), ("buy", 20300), ("sell", 17600),
             ("buy", 13400), ("sell", 12100), ("buy", 15800), ("sell", 13900),
             ("buy", 19600), ("sell", 16400), ("buy", 12300), ("sell", 11700),
             ("buy", 17100), ("sell", 15200), ("buy", 14900), ("sell", 13500)])},
        "ohlcv": ohlcv([2.36, 2.37, 2.36, 2.38, 2.37, 2.39, 2.38, 2.39, 2.40, 2.39,
                        2.40, 2.41, 2.40, 2.41, 2.42, 2.41, 2.40, 2.41, 2.42, 2.41,
                        2.41, 2.42, 2.41, 2.41], 17200),
    },
}

risky = {
    "_fixture": True,
    "_label": "Invented 'risky' token — demonstration data only, not a real asset.",
    "address": RISKY_ADDR,
    "fetched_at": FETCHED_AT,
    "responses": {
        "token": {"data": {"id": f"solana_{RISKY_ADDR}", "type": "token", "attributes": {
            "address": RISKY_ADDR, "name": "Moonshot Mirage", "symbol": "MIRG",
            "decimals": 9, "price_usd": "0.000052", "market_cap_usd": "52000",
            "fdv_usd": "52000", "total_supply": "999800000",
            "total_reserve_in_usd": "6200", "volume_usd": {"h24": "18400"}}}},
        "info": {"data": {"id": f"solana_{RISKY_ADDR}", "type": "token_info", "attributes": {
            "address": RISKY_ADDR, "name": "Moonshot Mirage", "symbol": "MIRG",
            "gt_score": 12.7, "holders_count": 212,
            "mint_authority": "MirgMintAuth111111111111111111111111111111",
            "freeze_authority": "MirgFreezeAuth1111111111111111111111111111",
            "description": "Fixture token info (invented)."}}},
        "top_holders": {"data": holders(
            [41.0, 12.5, 8.0, 6.0, 4.5, 3.5, 3.0, 2.2, 1.8, 1.5, 1.1, 0.9], "Mirg")},
        "pools": {"data": [
            {"id": "p1", "type": "pool", "attributes": {
                "address": "MirgPooL1111111111111111111111111111111111", "name": "MIRG / SOL",
                "reserve_in_usd": "5100", "volume_usd": {"h24": "15900"},
                "pool_created_at": "2026-12-03T10:14:00Z",
                "transactions": {"h24": {"buys": 96, "sells": 231}}}},
            {"id": "p2", "type": "pool", "attributes": {
                "address": "MirgPooL2222222222222222222222222222222222", "name": "MIRG / USDC",
                "reserve_in_usd": "1100", "volume_usd": {"h24": "2500"},
                "pool_created_at": "2026-12-04T08:40:00Z",
                "transactions": {"h24": {"buys": 14, "sells": 39}}}}]},
        "trades": {"data": trades(
            [("sell", 820), ("sell", 640), ("buy", 310), ("sell", 905),
             ("sell", 480), ("buy", 260), ("sell", 730), ("sell", 590),
             ("buy", 190), ("sell", 860), ("sell", 515), ("buy", 240),
             ("sell", 670), ("sell", 445), ("buy", 205), ("sell", 780),
             ("sell", 560), ("buy", 175), ("sell", 695), ("sell", 430),
             ("buy", 220), ("sell", 610), ("sell", 385), ("buy", 150)])},
        "ohlcv": ohlcv([0.000071, 0.000069, 0.000070, 0.000066, 0.000067, 0.000064,
                        0.000065, 0.000062, 0.000063, 0.000060, 0.000061, 0.000058,
                        0.000059, 0.000057, 0.000056, 0.000057, 0.000055, 0.000054,
                        0.000055, 0.000053, 0.000052, 0.000053, 0.000052, 0.000052], 760),
    },
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, bundle in (("healthy_token", healthy), ("risky_token", risky)):
        path = OUT / f"{name}.json"
        path.write_text(json.dumps(bundle, indent=2), encoding="utf-8")
        print(f"wrote {path}")


if __name__ == "__main__":
    main()
