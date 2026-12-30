import json
import subprocess

import pytest
from fake_api import FakeAPI, finding

from codereview import cli, engine, sources
from codereview.web import create_app

BUGGY = "def average(values):\n    return sum(values) / len(values)\n"


def git(cwd, *args):
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false", *args],
        cwd=cwd, check=True, capture_output=True,
    )


@pytest.fixture
def repo(tmp_path, monkeypatch):
    git(tmp_path, "init", "-b", "main")
    (tmp_path / "app.py").write_text("\n".join(f"x{i} = {i}" for i in range(1, 41)) + "\n", newline="\n")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "first")
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def api(monkeypatch):
    fake = FakeAPI().start()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", fake.url)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    yield fake
    fake.stop()


def edit(repo, old, new):
    path = repo / "app.py"
    path.write_text(path.read_text().replace(old, new), newline="\n")


# ------------------------------------------------------------ collecting code


def test_diff_lines_carry_new_file_numbers(repo):
    edit(repo, "x30 = 30\n", "x30 = 0\nextra = 1\n")
    file = sources.collect_changes(repo).files[0]
    rendered = sources.number_diff(file.diff)
    assert "   30 | +x30 = 0" in rendered
    assert "   31 | +extra = 1" in rendered
    assert "      | -x30 = 30" in rendered
    assert "   32 |  x31 = 31" in rendered


def test_diff_content_that_looks_like_headers(repo):
    edit(repo, "x5 = 5\n", "++ b/fake\n-- a/fake\n")
    edit(repo, "x6 = 6\n", "")
    file = sources.collect_changes(repo).files[0]
    assert "    5 | +++ b/fake" in sources.number_diff(file.diff)
    assert "    6 | +-- a/fake" in sources.number_diff(file.diff)


def test_uncommitted_includes_untracked_but_staged_does_not(repo):
    (repo / "new file é.py").write_text(BUGGY)
    edit(repo, "x1 = 1", "x1 = 100")
    git(repo, "add", "app.py")
    edit(repo, "x40 = 40", "x40 = 400")
    assert {f.path for f in sources.collect_changes(repo).files} == {"app.py", "new file é.py"}
    staged = sources.collect_changes(repo, staged=True).files
    assert [f.path for f in staged] == ["app.py"]
    assert "x40 = 400" not in staged[0].render()


def test_base_covers_commits_and_working_tree(repo):
    git(repo, "checkout", "-b", "feature")
    (repo / "b.py").write_text("b = 1\n")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "second")
    edit(repo, "x1 = 1", "x1 = 2")
    assert {f.path for f in sources.collect_changes(repo, base="main").files} == {"app.py", "b.py"}


@pytest.mark.parametrize("base", ["nope", "--output=owned.txt"])
def test_bad_base_is_rejected(repo, base):
    with pytest.raises(sources.SourceError):
        sources.collect_changes(repo, base=base)
    assert not (repo / "owned.txt").exists()


def test_repo_without_commits_and_subfolder_scope(tmp_path):
    git(tmp_path, "init")
    (tmp_path / "outside.py").write_text("o = 1\n")
    inner = tmp_path / "inner"
    inner.mkdir()
    (inner / "a.py").write_text("a = 1\n")
    (inner / "b.py").write_text("b = 1\n")
    git(tmp_path, "add", "inner/a.py", "outside.py")
    assert {f.path for f in sources.collect_changes(inner).files} == {"a.py", "b.py"}


def test_deleted_file_is_reviewed(repo):
    (repo / "app.py").unlink()
    file = sources.collect_changes(repo).files[0]
    assert file.content is None and "-x1 = 1" in file.diff


def test_secrets_binaries_and_lock_files_are_left_out(repo):
    (repo / ".env").write_text("KEY=hunter2")
    (repo / "server.pem").write_text("hunter2")
    (repo / ".env.example").write_text("KEY=")
    (repo / "package-lock.json").write_text("{}")
    (repo / "data.bin").write_bytes(b"\0\1")
    (repo / "node_modules").mkdir()
    (repo / "node_modules" / "x.js").write_text("x")
    for source in (sources.collect_changes(repo, paths=[".env", "server.pem", ".env.example"]),
                   sources.collect_files(["."], repo)):
        assert "hunter2" not in "".join(f.render() for f in source.files)
        assert dict(source.skipped)[".env"] == "may contain secrets"
        assert ".env.example" in {f.path for f in source.files}
    assert {f.path for f in source.files} == {"app.py", ".env.example"}
    assert dict(source.skipped)["data.bin"] == "binary"


def test_missing_path_and_non_repo(tmp_path):
    with pytest.raises(sources.SourceError, match="No such file"):
        sources.collect_files(["missing.py"], tmp_path)


# ------------------------------------------------------------ reviewing


def test_request_shape_and_result(api):
    source = sources.from_text(BUGGY, "app.py")
    result = engine.review(source, focus="the maths")
    body, headers = api.requests[0]
    assert body["model"] == "claude-opus-5-5"
    assert body["output_config"]["effort"] == "high"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["fallbacks"] == "default"
    assert "server-side-fallback-2026-07-01" in headers["anthropic-beta"]
    prompt = body["messages"][0]["content"]
    assert "    2 |     return sum(values) / len(values)" in prompt and "the maths" in prompt
    assert result.findings[0].line == 2
    assert result.cost_usd == pytest.approx(0.014)


def test_bad_locations_lose_their_line_and_order_is_by_severity(api):
    api.reply["findings"] = [
        finding(severity="low"), finding(line=999), finding(file="other.py", severity="critical"),
    ]
    findings = engine.review(sources.from_text(BUGGY, "app.py")).findings
    assert [(f.severity, f.line) for f in findings] == [("critical", None), ("high", None), ("low", 2)]


def test_large_reviews_are_split_without_losing_files(api, monkeypatch):
    files = [sources.ReviewFile(f"f{i}.py", content="x" * 100) for i in range(5)]
    monkeypatch.setattr(engine.make_batches, "__defaults__", (300,))
    result = engine.review(sources.ReviewInput(files))
    assert len(api.requests) == 3
    sent = "".join(body["messages"][0]["content"] for body, _ in api.requests)
    assert all(f"FILE: f{i}.py" in sent for i in range(5))
    assert len(result.findings) == 3


@pytest.mark.parametrize("setup, message", [
    ({"stop_reason": "refusal"}, "declined"),
    ({"stop_reason": "max_tokens"}, "cut off"),
    ({"reply": "not json"}, "could not be read"),
    ({"reply": {"summary": "s", "findings": [{"file": "a"}]}}, "incomplete"),
    ({"status": 401}, "ant auth login"),
    ({"status": 404}, "Model not found"),
    ({"status": 400}, "fake failure"),
])
def test_failures_are_explained(api, setup, message):
    for key, value in setup.items():
        setattr(api, key, value)
    with pytest.raises(engine.ReviewError, match=message):
        engine.review(sources.from_text(BUGGY))


# ------------------------------------------------------------ command line


def test_cli_formats_and_exit_codes(repo, api, capsys):
    edit(repo, "x2 = 2", "x2 = 1 / 0")
    assert cli.main([]) == 0
    assert "HIGH Division by zero" in capsys.readouterr().out
    assert cli.main(["--format", "json", "--fail-on", "high"]) == 1
    assert json.loads(capsys.readouterr().out)["findings"][0]["line"] == 2
    assert cli.main(["--fail-on", "critical"]) == 0
    assert cli.main(["app.py", "--format", "markdown", "-o", "review.md"]) == 0
    assert "## High: Division by zero" in (repo / "review.md").read_text(encoding="utf-8")


def test_dry_run_and_clean_tree_send_nothing(repo, api, capsys):
    assert cli.main([]) == 0
    assert "Nothing to review" in capsys.readouterr().err
    edit(repo, "x2 = 2", "x2 = 3")
    assert cli.main(["--dry-run"]) == 0
    assert "send  app.py" in capsys.readouterr().out
    assert api.requests == []


def test_terminal_escapes_from_the_model_are_removed(repo, api, capsys):
    api.reply["findings"] = [finding(title="bad \x1b[2J title")]
    cli.main(["app.py"])
    assert "\x1b" not in capsys.readouterr().out


# ------------------------------------------------------------ web page


def test_web_review_and_preview(repo, api):
    client = create_app().test_client()
    assert client.get("/").status_code == 200
    reply = client.post("/api/review", json={"mode": "paste", "code": BUGGY, "name": "app.py"})
    assert reply.json["counts"] == "1 high" and reply.json["findings"][0]["line"] == 2
    edit(repo, "x2 = 2", "x2 = 3")
    reply = client.post("/api/preview", json={"mode": "changes", "folder": str(repo)})
    assert [f["file"] for f in reply.json["files"]] == ["app.py"]
    assert client.post("/api/review", json={"mode": "paste", "code": " "}).status_code == 400


def test_web_refuses_other_sites(api):
    client = create_app().test_client()
    body = {"mode": "paste", "code": BUGGY}
    assert client.post("/api/review", json=body, headers={"Host": "evil.example"}).status_code == 403
    assert client.post("/api/review", data=json.dumps(body), content_type="text/plain").status_code == 415
    assert api.requests == []
