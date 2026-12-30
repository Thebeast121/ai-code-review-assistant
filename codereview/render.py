"""Formats a review for the terminal or as Markdown."""

from __future__ import annotations

import re
import textwrap

from .engine import SEVERITIES, Finding, Review

COLORS = {"critical": "\033[1;31m", "high": "\033[31m", "medium": "\033[33m", "low": "\033[36m"}
BOLD, DIM, RESET = "\033[1m", "\033[2m", "\033[0m"


def location(finding: Finding) -> str:
    return f"{finding.file}:{finding.line}" if finding.line else finding.file


def counts(review: Review) -> str:
    found = [(s, sum(f.severity == s for f in review.findings)) for s in SEVERITIES]
    return ", ".join(f"{n} {s}" for s, n in found if n) or "no issues found"


def footer(review: Review) -> str:
    text = (
        f"{len(review.files_reviewed)} file(s), {review.input_tokens:,} tokens in, "
        f"{review.output_tokens:,} out, {', '.join(review.models)}"
    )
    if review.cost_usd is not None:
        text += f", about ${review.cost_usd:.2f}"
    return text


def _clean(text: str) -> str:
    """Removes control characters, so model output cannot drive the terminal."""
    return re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", text)


def _wrap(text: str, indent: str = "  ") -> str:
    out, fenced = [], False
    for line in _clean(text).split("\n"):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif fenced:
            out.append(indent + "  " + line)
        else:
            out.append(textwrap.fill(line, 96, initial_indent=indent, subsequent_indent=indent))
    return "\n".join(out)


def to_text(review: Review, color: bool = False) -> str:
    def paint(code: str, text: str) -> str:
        return f"{code}{text}{RESET}" if color else text

    lines = [paint(BOLD, f"Review of {review.description}: {counts(review)}"), "", _wrap(review.summary, "")]
    for f in review.findings:
        tag = paint(COLORS[f.severity], f.severity.upper())
        lines += [
            "", f"{tag} {paint(BOLD, _clean(f.title))}",
            paint(DIM, f"  {_clean(location(f))} ({_clean(f.category)})"), _wrap(f.explanation),
        ]
        if f.suggestion.strip():
            lines += ["  Fix:", _wrap(f.suggestion)]
    if review.skipped:
        lines += ["", f"Not reviewed ({len(review.skipped)}):"]
        lines += [f"  {_clean(path)}: {reason}" for path, reason in review.skipped[:20]]
        if len(review.skipped) > 20:
            lines.append(f"  ...and {len(review.skipped) - 20} more")
    lines += ["", paint(DIM, footer(review))]
    return "\n".join(lines)


def to_markdown(review: Review) -> str:
    lines = ["# Code review", "", f"**{counts(review).capitalize()}** in {review.description}.", "", review.summary]
    for f in review.findings:
        lines += [
            "", f"## {f.severity.capitalize()}: {f.title}", "", f"`{location(f)}` ({f.category})", "",
            f.explanation,
        ]
        if f.suggestion.strip():
            lines += ["", "**Suggested fix**", "", f.suggestion]
    if review.skipped:
        lines += ["", "## Not reviewed", ""] + [f"- `{p}`: {r}" for p, r in review.skipped]
    return "\n".join(lines + ["", "---", "", footer(review), ""])
