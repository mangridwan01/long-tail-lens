"""Command-line entry point.

Usage:
    python -m src.cli <SOLANA_MINT_ADDRESS>            # live (needs API key)
    python -m src.cli --bundle path/to/bundle.json     # bundle JSON file
    python -m src.cli --fixture fixtures/healthy_token.json
    python -m src.cli --demo                           # both bundled fixtures

Output: a Markdown memo and/or a standalone HTML view. Live mode reads the
CoinGecko key from COINGECKO_API_KEY (environment or .env). Bundle mode
needs no key: the bundle is a JSON document in the fixture shape, produced
for example by the CoinGecko connector helper in the author's workspace.
Fixture/demo mode needs no key and no network.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR))

from src.client import CoinGeckoClient, load_bundle, load_fixture  # noqa: E402
from src.report import render_html, render_markdown  # noqa: E402
from src.scoring import score_token  # noqa: E402


def _write_memos(facts, formats: list[str], out_dir: Path, stem: str) -> list[Path]:
    score = score_token(facts)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    if "md" in formats:
        path = out_dir / f"{stem}.md"
        path.write_text(render_markdown(facts, score), encoding="utf-8")
        written.append(path)
    if "html" in formats:
        path = out_dir / f"{stem}.html"
        path.write_text(render_html(facts, score), encoding="utf-8")
        written.append(path)
    print(f"{facts.symbol or facts.address}: risk score {score.total:g}/100 "
          f"({score.band}) [{facts.mode}] -> {', '.join(str(p) for p in written)}")
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Solana token due-diligence agent")
    parser.add_argument("mint", nargs="?", help="Solana token mint address (live mode)")
    parser.add_argument("--fixture", help="Path to an offline fixture JSON bundle")
    parser.add_argument("--bundle", help="Path to a bundle JSON file (fixture shape; "
                                         "live bundles come from the connector helper)")
    parser.add_argument("--demo", action="store_true",
                        help="Run both bundled fixtures and write memos to samples/")
    parser.add_argument("--format", choices=["md", "html", "both"], default="both")
    parser.add_argument("--out", help="Output directory (default: samples/ for demo, "
                                      "current directory otherwise)")
    args = parser.parse_args(argv)
    formats = ["md", "html"] if args.format == "both" else [args.format]

    if args.demo:
        out_dir = Path(args.out) if args.out else APP_DIR / "samples"
        for name in ("healthy_token", "risky_token"):
            facts = load_fixture(APP_DIR / "fixtures" / f"{name}.json")
            _write_memos(facts, formats, out_dir, f"{name}_memo")
        return 0

    if args.fixture:
        facts = load_fixture(args.fixture)
        out_dir = Path(args.out) if args.out else Path(".")
        stem = Path(args.fixture).stem + "_memo"
        _write_memos(facts, formats, out_dir, stem)
        return 0

    if args.bundle:
        facts = load_bundle(args.bundle)
        out_dir = Path(args.out) if args.out else Path(".")
        stem = f"memo_{facts.address[:8]}"
        _write_memos(facts, formats, out_dir, stem)
        return 0

    if args.mint:
        client = CoinGeckoClient()
        if not client.api_key:
            print("warning: no COINGECKO_API_KEY set — using the public host, "
                  "which is rate-limited and may reject onchain calls.",
                  file=sys.stderr)
            from src.client import PUBLIC_HOST
            client.host = PUBLIC_HOST
        try:
            facts = client.fetch_bundle(args.mint)
        except RuntimeError as e:
            print(f"error: {e}", file=sys.stderr)
            print("hint: live mode needs a CoinGecko API key in COINGECKO_API_KEY "
                  "(see .env.example). Offline demo: python -m src.cli --demo",
                  file=sys.stderr)
            return 1
        out_dir = Path(args.out) if args.out else Path(".")
        stem = f"memo_{args.mint[:8]}"
        _write_memos(facts, formats, out_dir, stem)
        return 0

    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
