"""Tests for floorreport.text.render_text."""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from floorreport.core import load_attempts, summarize
from floorreport.text import render_text


FIXTURE_LOG = """\
{"story": "S1", "attempt": 1, "model": "dev-agent", "verdict": "PASS", "started": "2026-12-26T14:00:00Z", "ended": "2026-12-26T14:01:00Z"}
{"story": "S2", "attempt": 1, "model": "dev-agent", "verdict": "FAIL", "started": "2026-12-26T14:01:00Z", "ended": "2026-12-26T14:02:00Z"}
{"story": "S2", "attempt": 2, "model": "dev-agent", "verdict": "PASS", "started": "2026-12-26T14:02:00Z", "ended": "2026-12-26T14:02:30Z"}
{"story": "S3", "attempt": 2, "model": "dev-agent", "verdict": "FAIL", "started": "2026-12-26T14:02:30Z", "ended": "2026-12-26T14:02:50Z"}
{"story": "S3", "attempt": 3, "model": "dev-agent", "verdict": "PASS", "started": "2026-12-26T14:02:50Z", "ended": "2026-12-26T14:03:05Z"}
"""


def load_attempts_from_string(content: str) -> list[dict]:
    with tempfile.NamedTemporaryFile(
        "w", suffix=".jsonl", delete=False, encoding="utf-8"
    ) as handle:
        handle.write(content)
        path = handle.name
    try:
        return load_attempts(path)
    finally:
        os.unlink(path)


def _summary(**overrides) -> dict:
    summary = {
        "stories": 0,
        "attempts": 0,
        "landed": 0,
        "seconds": 0,
        "first_pass_rate": 0.0,
        "rework_rate": 0.0,
        "by_model": {},
    }
    summary.update(overrides)
    return summary


class RenderTextTests(unittest.TestCase):
    def test_acceptance_first_six_lines(self):
        summary = _summary(
            stories=3,
            landed=2,
            attempts=5,
            first_pass_rate=2 / 3,
            rework_rate=0.4,
            seconds=185,
            by_model={"dev-agent": {"attempts": 4, "passes": 2}},
        )
        lines = render_text(summary).split("\n")
        self.assertEqual(lines[:6], [
            "Stories: 3",
            "Landed: 2",
            "Attempts: 5",
            "First-pass rate: 67%",
            "Rework rate: 40%",
            "Time: 3m 05s",
        ])

    def test_time_below_one_hour(self):
        summary = _summary(seconds=185)
        self.assertIn("Time: 3m 05s", render_text(summary))
        summary = _summary(seconds=0)
        self.assertIn("Time: 0m 00s", render_text(summary))
        summary = _summary(seconds=59 * 60 + 59)
        self.assertIn("Time: 59m 59s", render_text(summary))

    def test_time_one_hour_or_more(self):
        # 1h 2m 5s = 3725s
        summary = _summary(seconds=3725)
        self.assertIn("Time: 1h 02m 05s", render_text(summary))
        summary = _summary(seconds=24 * 3600 + 30)
        self.assertIn("Time: 24h 00m 30s", render_text(summary))

    def test_model_lines_sorted_with_pluralization(self):
        summary = _summary(
            by_model={
                "zeta-model": {"attempts": 2, "passes": 0},
                "dev-agent": {"attempts": 1, "passes": 1},
                "Alpha": {"attempts": 3, "passes": 2},
            }
        )
        lines = render_text(summary).split("\n")
        self.assertEqual(lines[6:], [
            "  Alpha: 3 attempts, 2 passes",
            "  dev-agent: 1 attempt, 1 pass",
            "  zeta-model: 2 attempts, 0 passes",
        ])

    def test_singular_counts(self):
        summary = _summary(by_model={"solo": {"attempts": 1, "passes": 0}})
        self.assertIn("  solo: 1 attempt, 0 passes", render_text(summary))

    def test_rates_rounded_to_whole_percent(self):
        summary = _summary(first_pass_rate=2 / 3, rework_rate=0.4)
        lines = render_text(summary).split("\n")
        self.assertEqual(lines[3], "First-pass rate: 67%")
        self.assertEqual(lines[4], "Rework rate: 40%")

    def test_no_trailing_whitespace_or_final_newline(self):
        summary = _summary(by_model={"dev-agent": {"attempts": 2, "passes": 1}})
        text = render_text(summary)
        self.assertFalse(text.endswith("\n"))
        for line in text.split("\n"):
            self.assertEqual(line, line.rstrip())

    def test_prints_nothing(self):
        summary = _summary()
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            render_text(summary)
        self.assertEqual(buffer.getvalue(), "")

    def test_end_to_end_from_log(self):
        summary = summarize(load_attempts_from_string(FIXTURE_LOG))
        text = render_text(summary)
        lines = text.split("\n")
        self.assertEqual(lines[0], "Stories: 3")
        self.assertEqual(lines[2], "Attempts: 5")
        self.assertEqual(lines[5], "Time: 3m 05s")
        self.assertEqual(lines[6], "  dev-agent: 5 attempts, 3 passes")


if __name__ == "__main__":
    unittest.main()