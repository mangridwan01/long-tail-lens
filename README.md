# Long-Tail Lens — Solana Token Due-Diligence Agent

**Track: AI Agents** — *Long Tail: a CoinGecko API Hackathon on Solana* (Superteam Earn).

Give the agent one Solana token mint address. It fetches the token's on-chain
market data from the CoinGecko API, runs a deterministic, fully documented
risk-scoring rule set over it, and produces a **sourced research memo**
(Markdown + a standalone HTML view) in which **every figure is footnoted to
the CoinGecko endpoint it came from and the time it was fetched**.

The agent is a research tool. It does not trade, does not connect to a
wallet, and never signs anything.

## Quickstart (for judges)

Requires Python 3.11+. **No third-party dependencies** — standard library only.

### 1. Offline demo — no API key, no network

```bash
python -m src.cli --demo
```

Runs the full pipeline on two bundled sample datasets (fixtures) and writes
four files to `samples/`:

- `samples/healthy_token_memo.md` / `.html` — an invented well-established token → **risk 5/100 (Low)**
- `samples/risky_token_memo.md` / `.html` — an invented thin, concentrated token → **risk 97/100 (Severe)**

Fixture memos are banner-labelled as offline demo data; the values are
invented and are **not** real market data. Fixtures can be regenerated with
`python tools/make_fixtures.py`.

### 2. Live — one real token

```bash
cp .env.example .env        # paste your CoinGecko API key into .env
python -m src.cli EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v --out samples/
```

(Any Solana mint address works; the example above is USD Coin.) The memo is
written as `memo_<first-8-of-mint>.md` / `.html`.

A real live memo ships in `samples/`: `memo_DezXAZ8z.md` / `.html` is the
agent's due-diligence memo for **Bonk**, fetched live from the CoinGecko API
— **risk 16/100 (Low)**.

### 3. Live data via a bundle file (no key in this project)

```bash
python -m src.cli --bundle path/to/bundle.json --out samples/
```

A *bundle* is one JSON document holding the six raw API responses for a
token (the same shape as the fixtures under `fixtures/`, labelled
`"mode": "live"`). In the author's workspace, live bundles are fetched by a
small connector helper that holds the CoinGecko credential in a secure
vault — the key never appears in a file, an environment variable, or this
repo — and the agent then ingests the bundle through exactly the same
normalizers as live mode. Judges do not need any of this: use your own key
via `.env` as in step 2.

### 4. Tests

```bash
python -m unittest discover -s tests -v
```

Six tests verify: fixture labelling, memo completeness, per-figure sourcing,
that the risky fixture scores worse than the healthy one, the expected
per-rule signals, and score determinism.

## How CoinGecko API is used

All market data comes from the CoinGecko API's **onchain endpoints for the
Solana network** (base: `https://pro-api.coingecko.com/api/v3` for
Pro/Analyst keys). For one token, the agent fetches a six-section bundle:

| Endpoint | Used for |
|---|---|
| `GET /onchain/networks/solana/tokens/{address}` | Price, market cap, FDV, 24h volume, total liquidity |
| `GET /onchain/networks/solana/tokens/{address}/info` | Token info, holder count, mint/freeze authority status |
| `GET /onchain/networks/solana/tokens/{address}/top_holders` | Holder concentration (largest wallet, top-10 share) |
| `GET /onchain/networks/solana/tokens/{address}/pools` | Pool list, reserves, pool ages, 24h buy/sell counts |
| `GET /onchain/networks/solana/tokens/{address}/trades` | Recent buy/sell pressure by USD volume |
| `GET /onchain/networks/solana/pools/{pool}/ohlcv/day` | Main-pool price history (24h change) |

Design rules that keep the output honest:

- **Grounding.** The report layer contains no numbers of its own — every
  figure in a memo is read from the fetched bundle, and the memo footnotes
  each figure's source endpoint and fetch timestamp.
- **Missing data is scored, not hidden.** If an endpoint does not expose a
  field (e.g. an authority), the rule takes a documented "unknown" penalty
  and the gap is listed in the memo's *Data gaps & caveats* section.
- **Key safety.** The API key is read from `COINGECKO_API_KEY` (environment
  or a local `.env` file), sent only as a request header, and never written
  to disk, logs, or the repo. `.env` is git-ignored; `.env.example` carries
  a placeholder only.

## How Solana is used

The subject of every memo is a **Solana token**, identified by its SPL mint
address, and every data section describes Solana on-chain state as indexed
by CoinGecko: SPL token supply and mint/freeze authority status, Solana DEX
pools (Raydium, Orca, …) and their reserves, Solana wallet holder
distribution, and Solana DEX trade flow. Solana integration is via on-chain
data — the agent is read-only by design (research, not execution).

## Risk scoring (summary)

Risk score 0–100 (higher = riskier), a pure function of the fetched bundle.
Full rule table with thresholds lives in `src/scoring.py`'s module docstring.

| Rule | Max points | Signal |
|---|---|---|
| Holder concentration | 25 | Top-10 share + largest single wallet |
| Liquidity depth | 20 | Total reserve across pools |
| Pool age | 10 | Age of the deepest pool |
| Authorities | 20 | Mint authority active +12, freeze authority active +8, unknown +5 each |
| Sell pressure | 15 | Sell share of recent trade volume; thin samples penalized |
| Market size | 10 | Market capitalisation |

Bands: 0–24 Low · 25–49 Moderate · 50–74 High · 75–100 Severe.

## Project layout

```
src/client.py    CoinGecko data layer (live client + fixture/bundle loaders, shared normalizers)
src/models.py    Normalized bundle model (TokenFacts) + per-figure provenance
src/scoring.py   Deterministic risk rules (documented thresholds)
src/report.py    Memo renderer (Markdown + standalone HTML)
src/cli.py       Entry point: live / --bundle / --fixture / --demo
fixtures/        Two invented sample bundles (healthy / risky), clearly labelled
samples/         Fixture memos from --demo, plus the live Bonk memo
tests/           End-to-end pipeline tests (stdlib unittest)
tools/           Fixture generator
```

## Screenshots

![CLI run: offline demo fixtures and the live Bonk bundle](docs/screenshot-cli.png)

*The CLI in action: the offline demo scores the healthy fixture **5/100
(Low)** and the risky fixture **97/100 (Severe)**; the `--bundle` run then
scores live Bonk data **16/100 (Low)**.*

![Live Bonk memo — verdict and headline figures](docs/screenshot-bonk-memo.png)

*Top of the live Bonk due-diligence memo (`samples/memo_DezXAZ8z.html`):
token identity, verdict, and headline figures — every figure is footnoted
to the CoinGecko endpoint it came from in the full memo.*

![Live Bonk memo — risk breakdown](docs/screenshot-bonk-breakdown.png)

*The memo's risk-breakdown table: each rule's points, the evidence behind
them, and the source endpoint — 16/100 total, band **Low**.*

## Attribution & disclaimer

Data provided by [CoinGecko API](https://www.coingecko.com/en/api).

This project was built for the Long Tail hackathon (December 2026). It is a
research tool only — **not financial advice**. A risk score summarizes the
listed on-chain rules; it is not a prediction of price or a guarantee of
safety, and the absence of a red flag means only that the fetched data did
not show one.
