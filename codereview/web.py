"""A small web page for running reviews, served to this computer only."""

from __future__ import annotations

import threading
import webbrowser

from flask import Flask, jsonify, request

from . import render
from .engine import EFFORTS, ReviewError, review
from .sources import SourceError, collect_changes, collect_files, from_text

LOCAL_HOSTS = {"127.0.0.1", "localhost"}


def create_app() -> Flask:
    app = Flask(__name__, static_folder="static", static_url_path="/static")
    app.config["MAX_CONTENT_LENGTH"] = 4_000_000

    @app.before_request
    def local_only():
        # This server can read local files, so other websites must not be able to call it.
        # The Host check stops DNS rebinding. Requiring JSON makes browsers ask permission
        # (which is never given) before sending a cross-site POST.
        if request.host.rsplit(":", 1)[0] not in LOCAL_HOSTS:
            return jsonify(error="This page is only available on this computer."), 403
        if request.method == "POST" and not request.is_json:
            return jsonify(error="Expected JSON."), 415
        return None

    @app.after_request
    def harden(response):
        response.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/")
    def index():
        return app.send_static_file("index.html")

    def collect(data: dict):
        mode = data.get("mode")
        if mode == "paste":
            return from_text(str(data.get("code") or ""), str(data.get("name") or "").strip() or "pasted-code")
        folder = str(data.get("folder") or "").strip().strip('"')
        if not folder:
            raise SourceError("Enter a folder.")
        if mode == "files":
            return collect_files(["."], folder)
        if mode == "staged":
            return collect_changes(folder, staged=True)
        if mode == "base":
            base = str(data.get("base") or "").strip()
            if not base:
                raise SourceError("Enter a branch or commit to compare with.")
            return collect_changes(folder, base=base)
        if mode == "changes":
            return collect_changes(folder)
        raise SourceError("Choose what to review.")

    @app.post("/api/preview")
    def preview():
        try:
            source = collect(request.get_json())
        except (SourceError, OSError) as exc:
            return jsonify(error=str(exc)), 400
        return jsonify(
            files=[{"file": f.path, "characters": f.size} for f in source.files],
            skipped=[{"file": f, "reason": r} for f, r in source.skipped],
        )

    @app.post("/api/review")
    def run_review():
        data = request.get_json()
        effort = data.get("effort", "high")
        if effort not in EFFORTS:
            return jsonify(error="Unknown effort level."), 400
        try:
            source = collect(data)
            result = review(source, effort=effort, focus=str(data.get("focus") or ""))
        except (SourceError, OSError) as exc:
            return jsonify(error=str(exc)), 400
        except ReviewError as exc:
            return jsonify(error=str(exc)), 502
        return jsonify(
            **result.to_dict(), counts=render.counts(result), footer=render.footer(result),
            markdown=render.to_markdown(result),
        )

    return app


def serve(port: int = 8765, open_browser: bool = True) -> None:
    url = f"http://127.0.0.1:{port}"
    print(f"Code review assistant: {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(1, webbrowser.open, [url]).start()
    create_app().run(host="127.0.0.1", port=port, threaded=True)
