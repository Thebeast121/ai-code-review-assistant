"""Command line entry point."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import render
from .engine import DEFAULT_MODEL, EFFORTS, SEVERITIES, ReviewError, make_batches, review
from .sources import SourceError, collect_changes, collect_files


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="codereview",
        description="Review code with Claude. With no arguments, reviews uncommitted changes in this folder. "
        "Run `codereview serve` for the web page.",
    )
    parser.add_argument("paths", nargs="*", help="files or folders to review in full")
    parser.add_argument("--staged", action="store_true", help="review staged changes only")
    parser.add_argument("--base", metavar="REF", help="review everything changed since this branch or commit")
    parser.add_argument("--changes", action="store_true", help="with paths: review only their uncommitted changes")
    parser.add_argument("--focus", default="", metavar="TEXT", help="something to pay particular attention to")
    parser.add_argument("--format", choices=["text", "markdown", "json"], default="text")
    parser.add_argument("-o", "--output", metavar="FILE", help="write the review to a file")
    parser.add_argument("--fail-on", choices=SEVERITIES, help="exit with 1 if anything this severe is found")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--effort", choices=EFFORTS, default="high", help="more effort costs more (default: high)")
    parser.add_argument("--dry-run", action="store_true", help="list what would be sent, and send nothing")
    return parser


def _serve(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="codereview serve", description="Open the web page on this computer.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    from .web import serve

    serve(args.port, open_browser=not args.no_browser)
    return 0


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["serve"]:
        return _serve(argv[1:])
    args = build_parser().parse_args(argv)
    try:
        return _run(args)
    except (SourceError, ReviewError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


def _run(args: argparse.Namespace) -> int:
    if args.paths and not (args.changes or args.staged or args.base):
        source = collect_files(args.paths)
    else:
        source = collect_changes(staged=args.staged, base=args.base, paths=args.paths)

    if args.dry_run:
        for file in source.files:
            print(f"send  {file.path}  ({file.size:,} characters)")
        for path, reason in source.skipped:
            print(f"skip  {path}  ({reason})")
        total = sum(f.size for f in source.files)
        requests = len(make_batches(source.files))
        print(f"{len(source.files)} file(s), {total:,} characters, {requests} request(s). Nothing was sent.")
        return 0

    if not source.files:
        for path, reason in source.skipped[:20]:
            print(f"skipped {path}: {reason}", file=sys.stderr)
        print(f"Nothing to review ({source.description}).", file=sys.stderr)
        return 0

    result = review(
        source, model=args.model, effort=args.effort, focus=args.focus,
        progress=lambda text: print(text, file=sys.stderr, flush=True),
    )
    if args.format == "json":
        text = json.dumps(result.to_dict(), indent=2, ensure_ascii=False)
    elif args.format == "markdown":
        text = render.to_markdown(result)
    else:
        color = not args.output and sys.stdout.isatty() and "NO_COLOR" not in os.environ
        text = render.to_text(result, color)

    if args.output:
        try:
            Path(args.output).write_text(text.rstrip("\n") + "\n", encoding="utf-8")
        except OSError as exc:
            print(text)  # the review has been paid for: don't lose it
            raise SourceError(f"Could not write {args.output}: {exc.strerror or exc}") from exc
        print(f"Wrote {args.output}: {render.counts(result)}", file=sys.stderr)
    else:
        print(text)

    if args.fail_on:
        limit = SEVERITIES.index(args.fail_on)
        if any(SEVERITIES.index(f.severity) <= limit for f in result.findings):
            return 1
    return 0
