"""Tests for floorreport.page (US3: standalone HTML page)."""

import re
import unittest

from floorreport.core import summarize
from floorreport.page import render_page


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


SAMPLE_ATTEMPTS = [
    attempt(story="S1", model="m1", verdict="PASS", n=1,
            started="2026-12-26T14:00:00Z", ended="2026-12-26T14:01:00Z",
            reason="clean run"),
    attempt(story="S2", model="m2", verdict="FAIL", n=1,
            started="2026-12-26T14:00:00Z", ended="2026-12-26T14:02:00Z"),
    attempt(story="S2", model="m2", verdict="RETRY", n=2,
            started="2026-12-26T14:02:00Z", ended="2026-12-26T14:03:00Z",
            reason="flaky network & timeout"),
    attempt(story="S2", model="m2", verdict="PASS", n=3,
            started="2026-12-26T14:03:00Z", ended="2026-12-26T14:04:00Z"),
    attempt(story="S3", model="m1", verdict="FAIL", n=1,
            started="2026-12-26T14:00:00Z", ended="2026-12-26T14:00:30Z",
            reason="bad fixture"),
    attempt(story="S3", model="m1", verdict="RETRY", n=2,
            started="2026-12-26T14:00:30Z", ended="2026-12-26T14:01:30Z"),
]


def row_pattern(story, verdict):
    return f'<tr data-story="{story}" data-verdict="{verdict}">'


class DocumentSkeletonTests(unittest.TestCase):
    def setUp(self):
        self.doc = render_page(summarize(SAMPLE_ATTEMPTS), SAMPLE_ATTEMPTS)

    def test_starts_with_doctype_any_case(self):
        self.assertTrue(
            self.doc.lstrip().lower().startswith("<!doctype html>"),
            self.doc[:80],
        )

    def test_declares_utf8_charset(self):
        self.assertRegex(
            self.doc.lower(),
            r'<meta[^>]*charset="utf-8"[^>]*>',
        )

    def test_has_title(self):
        self.assertRegex(self.doc.lower(), r"<title>.+</title>")

    def test_self_contained_no_external_urls_or_assets(self):
        lowered = self.doc.lower()
        self.assertNotIn("http://", lowered)
        self.assertNotIn("https://", lowered)
        self.assertNotIn("<script", lowered)
        self.assertNotIn("<link", lowered)

    def test_returns_string(self):
        self.assertIsInstance(self.doc, str)


class RateTests(unittest.TestCase):
    def test_rates_appear_as_whole_percentages(self):
        # S1 first pass; S2 and S3 never.
        attempts = [
            attempt(story="S1", n=1),
            # S2: FAIL then RETRY then PASS -> first pass no
            attempt(story="S2", verdict="FAIL", n=1),
            attempt(story="S2", verdict="RETRY", n=2),
            attempt(story="S2", verdict="PASS", n=3),
            # S3: RETRY -> never passes, first pass no
            attempt(story="S3", verdict="RETRY", n=1),
        ]
        doc = render_page(summarize(attempts), attempts)
        self.assertIn("33%", doc)  # 1 of 3 stories first-pass
        self.assertIn("40%", doc)  # 2 of 5 attempts are rework

    def test_zero_rates_render_as_zero_percent(self):
        attempts = [attempt(story="S1", verdict="FAIL", n=1)]
        doc = render_page(summarize(attempts), attempts)
        self.assertIn("0%", doc)

    def test_rates_are_whole_percentages_without_decimals(self):
        summary = {
            "stories": 3,
            "attempts": 3,
            "landed": 1,
            "seconds": 0,
            "first_pass_rate": 2 / 3,
            "rework_rate": 0.4,
            "by_model": {},
        }
        doc = render_page(summary, SAMPLE_ATTEMPTS[:3])
        self.assertIn("67%", doc)
        self.assertIn("40%", doc)
        self.assertNotIn("66.7", doc)
        self.assertNotIn("40.0%", doc)


class RowTests(unittest.TestCase):
    def test_one_row_per_attempt_in_log_order(self):
        doc = render_page(summarize(SAMPLE_ATTEMPTS), SAMPLE_ATTEMPTS)
        expected = [
            row_pattern("S1", "PASS"),
            row_pattern("S2", "FAIL"),
            row_pattern("S2", "RETRY"),
            row_pattern("S2", "PASS"),
            row_pattern("S3", "FAIL"),
            row_pattern("S3", "RETRY"),
        ]
        positions = [doc.index(pattern) for pattern in expected]
        self.assertEqual(positions, sorted(positions))

    def test_row_attributes_in_order(self):
        doc = render_page(summarize(SAMPLE_ATTEMPTS), SAMPLE_ATTEMPTS)
        self.assertRegex(
            doc,
            r'<tr data-story="S1" data-verdict="PASS">',
        )

    def test_empty_attempts_renders(self):
        doc = render_page(summarize([]), [])
        self.assertIn("<!doctype html>", doc.lower())
        self.assertIn("0%", doc)


class EscapingTests(unittest.TestCase):
    def test_story_cannot_add_markup(self):
        attempts = [attempt(story='<b>"x"&', model="m1", verdict="PASS")]
        doc = render_page(summarize(attempts), attempts)
        self.assertIn("&lt;b&gt;", doc)
        self.assertIn("&amp;", doc)
        self.assertIn("&quot;x&quot;", doc)
        # No raw <b> added by the log value.
        self.assertNotIn("<b>", doc)

    def test_values_escaped_inside_attributes(self):
        attempts = [
            attempt(
                story='"><script>alert(1)</script>',
                verdict='"onmouseover="x',
            )
        ]
        doc = render_page(summarize(attempts), attempts)
        # Attribute breakout is neutralized: raw quotes and markup gone.
        self.assertNotIn('<script>alert(1)</script>', doc)
        self.assertIn("&lt;script&gt;", doc)
        # data-story value with a quote stays inside its attribute.
        self.assertIn('data-story="&quot;&gt;&lt;script&gt;', doc)
        self.assertIn('data-verdict="&quot;onmouseover=&quot;x"', doc)

    def test_reason_escaped(self):
        attempts = [attempt(story="S1", reason="<em>it's</em> & \"more\"")]
        doc = render_page(summarize(attempts), attempts)
        self.assertIn("&lt;em&gt;it&#x27;s&lt;/em&gt;", doc)
        self.assertIn("&amp;", doc)

    def test_model_escaped(self):
        attempts = [attempt(model='<model id="1">')]
        doc = render_page(summarize(attempts), attempts)
        self.assertIn("&lt;model id=&quot;1&quot;&gt;", doc)


class ReasonTests(unittest.TestCase):
    def test_reason_shown_when_present(self):
        doc = render_page(summarize(SAMPLE_ATTEMPTS), SAMPLE_ATTEMPTS)
        self.assertIn("clean run", doc)
        self.assertIn("flaky network &amp; timeout", doc)
        self.assertIn("bad fixture", doc)

    def test_missing_reason_renders_without_none(self):
        attempts = [
            attempt(story="S1", reason="with reason"),
            attempt(story="S2"),  # no reason key at all
        ]
        doc = render_page(summarize(attempts), attempts)
        self.assertIn("with reason", doc)
        # The None-valued row must not contain the word None.
        none_row = [
            line for line in doc.splitlines()
            if 'data-story="S2"' in line
        ]
        self.assertEqual(len(none_row), 1)
        self.assertNotIn("None", none_row[0])

    def test_empty_reason_renders_without_none(self):
        attempts = [attempt(story="S1", reason="")]
        doc = render_page(summarize(attempts), attempts)
        row = [l for l in doc.splitlines() if 'data-story="S1"' in l][0]
        self.assertNotIn("None", row)


class SummaryValuesTests(unittest.TestCase):
    def test_summary_numbers_shown(self):
        doc = render_page(summarize(SAMPLE_ATTEMPTS), SAMPLE_ATTEMPTS)
        self.assertIn("3", doc)  # stories
        self.assertIn("Floor Report", doc)

    def test_empty_summary_uses_zero_defaults(self):
        doc = render_page(
            {
                "stories": 0,
                "attempts": 0,
                "landed": 0,
                "seconds": 0,
                "first_pass_rate": 0.0,
                "rework_rate": 0.0,
                "by_model": {},
            },
            [],
        )
        self.assertIn("0%", doc)


if __name__ == "__main__":
    unittest.main()