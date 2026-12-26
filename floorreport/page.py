"""Render a standalone HTML report page from a summary and attempt log."""

from __future__ import annotations

import html

_STYLE = """
body { font-family: system-ui, sans-serif; margin: 2rem; color: #222; }
h1 { font-size: 1.4rem; }
.summary p { margin: 0.2rem 0; }
.summary .rate { font-weight: bold; }
table { border-collapse: collapse; width: 100%; margin-top: 1rem; }
th, td { border: 1px solid #ccc; padding: 0.4rem 0.6rem; text-align: left; }
thead th { background: #f0f0f0; }
td.reason { font-style: italic; }
"""


def _escape(value) -> str:
    """HTML-escape any log-derived value, including inside attributes."""
    return html.escape("" if value is None else str(value), quote=True)


def _pct(rate) -> str:
    """Format a rate in [0, 1] as a whole percentage such as 67%."""
    return f"{round(float(rate) * 100)}%"


def _row(attempt: dict) -> str:
    """One table row per attempt, in log order."""
    reason = attempt.get("reason")
    reason_cell = _escape(reason) if reason else ""
    return (
        '<tr data-story="{story}" data-verdict="{verdict}">'
        "<td>{story}</td>"
        "<td>{model}</td>"
        "<td>{verdict}</td>"
        "<td>{attempt}</td>"
        "<td>{started}</td>"
        "<td>{ended}</td>"
        '<td class="reason">{reason}</td>'
        "</tr>"
    ).format(
        story=_escape(attempt.get("story")),
        model=_escape(attempt.get("model")),
        verdict=_escape(attempt.get("verdict")),
        attempt=_escape(attempt.get("attempt")),
        started=_escape(attempt.get("started")),
        ended=_escape(attempt.get("ended")),
        reason=reason_cell,
    )


def _model_rows(by_model: dict) -> str:
    rows = []
    for model in sorted(by_model):
        entry = by_model[model]
        rows.append(
            "<tr>"
            f"<td>{_escape(model)}</td>"
            f"<td>{entry.get('attempts', 0)}</td>"
            f"<td>{entry.get('passes', 0)}</td>"
            "</tr>"
        )
    return "\n".join(rows)


def render_page(summary: dict, attempts: list[dict]) -> str:
    """Render one complete, self-contained HTML document as a string.

    summary is the dict produced by core.summarize; attempts is the list
    of log records in file order. Every value taken from the log is
    HTML-escaped, including inside attributes.
    """
    rows = "\n".join(_row(attempt) for attempt in attempts)
    model_rows = _model_rows(summary.get("by_model") or {})
    return (
        "<!doctype html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '<meta charset="utf-8">\n'
        "<title>Floor Report</title>\n"
        f"<style>{_STYLE}</style>\n"
        "</head>\n"
        "<body>\n"
        "<h1>Floor Report</h1>\n"
        '<section class="summary">\n'
        f"<p>Stories: {_escape(summary.get('stories', 0))}</p>\n"
        f"<p>Attempts: {_escape(summary.get('attempts', 0))}</p>\n"
        f"<p>Landings: {_escape(summary.get('landed', 0))}</p>\n"
        f"<p>Total seconds: {_escape(summary.get('seconds', 0))}</p>\n"
        f'<p class="rate">First-pass rate: '
        f"{_pct(summary.get('first_pass_rate', 0.0))}</p>\n"
        f'<p class="rate">Rework rate: '
        f"{_pct(summary.get('rework_rate', 0.0))}</p>\n"
        "</section>\n"
        "<h2>Per-model</h2>\n"
        "<table>\n"
        "<thead><tr><th>Model</th><th>Attempts</th><th>Passes</th></tr></thead>\n"
        f"<tbody>\n{model_rows}\n</tbody>\n"
        "</table>\n"
        "<h2>Attempts</h2>\n"
        "<table>\n"
        "<thead><tr><th>Story</th><th>Model</th><th>Verdict</th>"
        "<th>Attempt</th><th>Started</th><th>Ended</th><th>Reason</th>"
        "</tr></thead>\n"
        f"<tbody>\n{rows}\n</tbody>\n"
        "</table>\n"
        "</body>\n"
        "</html>\n"
    )