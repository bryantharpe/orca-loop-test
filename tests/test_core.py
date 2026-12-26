"""Tests for floorreport.core (US1: load and summarize attempts)."""

import json
import tempfile
import unittest
from pathlib import Path

from floorreport.core import load_attempts, summarize


def attempt(
    story="S1",
    model="m1",
    verdict="PASS",
    started="2026-12-26T14:00:00Z",
    ended="2026-12-26T14:01:00Z",
    n=1,
    **extra,
):
    record = {
        "story": story,
        "model": model,
        "verdict": verdict,
        "started": started,
        "ended": ended,
        "attempt": n,
    }
    record.update(extra)
    return record


class LoadAttemptsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "log.jsonl"

    def write(self, text):
        self.path.write_text(text, encoding="utf-8")
        return self.path

    def test_returns_list_of_dicts_in_file_order(self):
        first = attempt(story="S1", n=1)
        second = attempt(story="S2", n=1)
        path = self.write(
            json.dumps(first) + "\n" + json.dumps(second) + "\n"
        )
        result = load_attempts(path)
        self.assertIsInstance(result, list)
        self.assertEqual(result, [first, second])

    def test_keeps_extra_keys(self):
        record = attempt(reason="flaky network")
        path = self.write(json.dumps(record) + "\n")
        result = load_attempts(path)
        self.assertEqual(result, [record])
        self.assertEqual(result[0]["reason"], "flaky network")

    def test_skips_blank_lines(self):
        first = attempt(story="S1")
        second = attempt(story="S2")
        path = self.write(
            json.dumps(first) + "\n"
            + "\n"
            + json.dumps(second) + "\n"
            + "   \n"
        )
        self.assertEqual(load_attempts(path), [first, second])

    def test_blank_lines_count_toward_line_numbers(self):
        path = self.write("\n\n" + json.dumps(attempt()) + "\n\nnot json\n")
        with self.assertRaises(ValueError) as ctx:
            load_attempts(path)
        self.assertIn("line 5", str(ctx.exception))

    def test_non_object_json_raises_value_error(self):
        for text in ('"S1"\n', "42\n", "null\n", "[1, 2]\n"):
            with self.subTest(text=text):
                path = self.write(text)
                with self.assertRaises(ValueError) as ctx:
                    load_attempts(path)
                self.assertIn("line 1", str(ctx.exception))

    def test_invalid_json_raises_value_error_with_line_number(self):
        path = self.write(
            json.dumps(attempt(story="S1")) + "\n"
            + "{broken json\n"
        )
        with self.assertRaises(ValueError) as ctx:
            load_attempts(path)
        self.assertIn("line 2", str(ctx.exception))

    def test_missing_required_key_raises_value_error(self):
        required = {
            "story": "S1",
            "attempt": 1,
            "model": "m1",
            "verdict": "PASS",
            "started": "2026-12-26T14:00:00Z",
            "ended": "2026-12-26T14:01:00Z",
        }
        for key in required:
            with self.subTest(missing=key):
                record = {k: v for k, v in required.items() if k != key}
                path = self.write(json.dumps(record) + "\n")
                with self.assertRaises(ValueError) as ctx:
                    load_attempts(path)
                self.assertIn("line 1", str(ctx.exception))

    def test_empty_file_returns_empty_list(self):
        path = self.write("")
        self.assertEqual(load_attempts(path), [])

    def test_all_blank_file_returns_empty_list(self):
        path = self.write("\n\n\n")
        self.assertEqual(load_attempts(path), [])


class SummarizeEmptyTests(unittest.TestCase):
    def test_empty_list(self):
        result = summarize([])
        self.assertEqual(result["stories"], 0)
        self.assertEqual(result["attempts"], 0)
        self.assertEqual(result["landed"], 0)
        self.assertEqual(result["seconds"], 0)
        self.assertEqual(result["first_pass_rate"], 0.0)
        self.assertEqual(result["rework_rate"], 0.0)
        self.assertEqual(result["by_model"], {})

    def test_rate_types_are_float(self):
        result = summarize([])
        self.assertIsInstance(result["first_pass_rate"], float)
        self.assertIsInstance(result["rework_rate"], float)


class SummarizeTests(unittest.TestCase):
    def test_counts_and_rates(self):
        attempts = [
            # S1 passes on attempt 1
            attempt(story="S1", model="gpt5", verdict="PASS", n=1,
                    started="2026-12-26T14:00:00Z", ended="2026-12-26T14:01:00Z"),
            # S2 fails twice then passes on attempt 3
            attempt(story="S2", model="claude", verdict="FAIL", n=1,
                    started="2026-12-26T14:00:00Z", ended="2026-12-26T14:02:00Z"),
            attempt(story="S2", model="claude", verdict="RETRY", n=2,
                    started="2026-12-26T14:02:00Z", ended="2026-12-26T14:03:00Z"),
            attempt(story="S2", model="claude", verdict="PASS", n=3,
                    started="2026-12-26T14:03:00Z", ended="2026-12-26T14:04:00Z"),
            # S3 never passes
            attempt(story="S3", model="gpt5", verdict="FAIL", n=1,
                    started="2026-12-26T14:00:00Z", ended="2026-12-26T14:00:30Z"),
            attempt(story="S3", model="gpt5", verdict="RETRY", n=2,
                    started="2026-12-26T14:00:30Z", ended="2026-12-26T14:01:30Z"),
        ]
        result = summarize(attempts)
        self.assertIsInstance(result["stories"], int)
        self.assertIsInstance(result["attempts"], int)
        self.assertIsInstance(result["landed"], int)
        self.assertIsInstance(result["seconds"], int)
        self.assertEqual(result["stories"], 3)
        self.assertEqual(result["attempts"], 6)
        self.assertEqual(result["landed"], 2)
        # 60 + 120 + 60 + 60 + 30 + 60 = 390
        self.assertEqual(result["seconds"], 390)
        # S1 first pass (1 of 3 stories)
        self.assertAlmostEqual(result["first_pass_rate"], 1 / 3)
        # 3 of 6 attempts have attempt number above 1
        self.assertAlmostEqual(result["rework_rate"], 3 / 6)
        self.assertEqual(result["by_model"], {
            "gpt5": {"attempts": 3, "passes": 1},
            "claude": {"attempts": 3, "passes": 1},
        })

    def test_first_pass_rate_bounds(self):
        all_pass = [attempt(story="S1", verdict="PASS", n=1)]
        self.assertEqual(summarize(all_pass)["first_pass_rate"], 1.0)
        none_pass = [attempt(story="S1", verdict="FAIL", n=1)]
        self.assertEqual(summarize(none_pass)["first_pass_rate"], 0.0)

    def test_first_pass_rate_ignores_later_passes(self):
        # Story passes, but not on attempt 1.
        attempts = [
            attempt(story="S1", verdict="FAIL", n=1,
                    started="2026-12-26T14:00:00Z",
                    ended="2026-12-26T14:01:00Z"),
            attempt(story="S1", verdict="PASS", n=2,
                    started="2026-12-26T14:01:00Z",
                    ended="2026-12-26T14:02:00Z"),
        ]
        result = summarize(attempts)
        self.assertEqual(result["first_pass_rate"], 0.0)
        self.assertEqual(result["landed"], 1)
        self.assertEqual(result["rework_rate"], 0.5)

    def test_rework_rate_bounds(self):
        one_shot = [attempt(story="S1", n=1)]
        self.assertEqual(summarize(one_shot)["rework_rate"], 0.0)

    def test_by_model_empty_when_no_attempts(self):
        self.assertEqual(summarize([])["by_model"], {})

    def test_load_then_summarize_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "log.jsonl"
            lines = [
                attempt(story="S1", model="m1", verdict="PASS", n=1,
                        started="2026-12-26T14:00:00Z",
                        ended="2026-12-26T14:01:00Z"),
                attempt(story="S2", model="m2", verdict="RETRY", n=1,
                        started="2026-12-26T15:00:00Z",
                        ended="2026-12-26T15:00:40Z"),
                attempt(story="S2", model="m2", verdict="PASS", n=2,
                        started="2026-12-26T15:01:00Z",
                        ended="2026-12-26T15:02:00Z"),
            ]
            path.write_text(
                "\n".join(json.dumps(line) for line in lines) + "\n",
                encoding="utf-8",
            )
            attempts = load_attempts(path)
            result = summarize(attempts)
            self.assertEqual(result["stories"], 2)
            self.assertEqual(result["attempts"], 3)
            self.assertEqual(result["landed"], 2)
            # 60 + 40 + 60 = 160
            self.assertEqual(result["seconds"], 160)
            self.assertEqual(result["first_pass_rate"], 0.5)
            self.assertAlmostEqual(result["rework_rate"], 1 / 3)
            self.assertEqual(result["by_model"], {
                "m1": {"attempts": 1, "passes": 1},
                "m2": {"attempts": 2, "passes": 1},
            })


if __name__ == "__main__":
    unittest.main()