"""End-to-end pipeline tests on the bundled fixtures (stdlib unittest).

Run from the app/ directory:  python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP_DIR))

from src.client import load_fixture  # noqa: E402
from src.report import render_html, render_markdown  # noqa: E402
from src.scoring import score_token  # noqa: E402


class FixturePipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.healthy = load_fixture(APP_DIR / "fixtures" / "healthy_token.json")
        cls.risky = load_fixture(APP_DIR / "fixtures" / "risky_token.json")
        cls.healthy_score = score_token(cls.healthy)
        cls.risky_score = score_token(cls.risky)

    def test_fixtures_are_labelled(self):
        for facts in (self.healthy, self.risky):
            self.assertEqual(facts.mode, "fixture")
            md = render_markdown(facts, score_token(facts))
            self.assertIn("FIXTURE DATA", md)

    def test_memos_are_complete(self):
        for facts, score in ((self.healthy, self.healthy_score),
                             (self.risky, self.risky_score)):
            md = render_markdown(facts, score)
            for section in ("## Verdict", "## Key figures", "## Risk breakdown",
                            "## Liquidity & pools", "## Holders",
                            "## Trading activity", "## Sources",
                            "Data provided by CoinGecko"):
                self.assertIn(section, md, f"{facts.symbol}: missing {section}")
            for component in score.components:
                self.assertIn(component.rule, md)
            html = render_html(facts, score)
            self.assertIn("<table>", html)
            self.assertIn("Risk breakdown", html)

    def test_every_figure_is_sourced(self):
        for facts in (self.healthy, self.risky):
            self.assertGreaterEqual(len(facts.sources), 5)
            for note in facts.sources.values():
                self.assertTrue(note.endpoint.startswith("GET /onchain/"))
                self.assertEqual(note.fetched_at, facts.fetched_at)

    def test_risky_scores_worse_than_healthy(self):
        self.assertGreater(self.risky_score.total, self.healthy_score.total)
        self.assertLessEqual(self.healthy_score.total, 25)   # Low band territory
        self.assertGreaterEqual(self.risky_score.total, 75)  # Severe band territory
        self.assertEqual(self.healthy_score.band, "Low")
        self.assertEqual(self.risky_score.band, "Severe")

    def test_expected_component_signals(self):
        healthy = {c.rule: c.points for c in self.healthy_score.components}
        risky = {c.rule: c.points for c in self.risky_score.components}
        self.assertEqual(healthy["Authorities"], 0)      # both renounced
        self.assertEqual(risky["Authorities"], 20)       # mint + freeze active
        self.assertGreater(risky["Holder concentration"], healthy["Holder concentration"])
        self.assertGreater(risky["Liquidity depth"], healthy["Liquidity depth"])

    def test_scores_are_deterministic(self):
        again = score_token(load_fixture(APP_DIR / "fixtures" / "risky_token.json"))
        self.assertEqual(again.total, self.risky_score.total)


if __name__ == "__main__":
    unittest.main()
