"""Collects the code to review: git changes, whole files, or pasted text."""

from __future__ import annotations

import fnmatch
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

MAX_FILE_BYTES = 400_000
# Changed files up to this size are sent whole, so the model sees the code around the diff.
MAX_CONTEXT_BYTES = 60_000

# Git's built-in empty tree: lets us diff a repository that has no commits yet.
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"

SKIP_DIRS = {
    ".git", ".hg", ".svn", ".venv", "venv", "node_modules", "__pycache__", "dist", "build",
    "target", "vendor", ".tox", ".mypy_cache", ".pytest_cache", ".next", ".idea", ".vscode",
}
SECRET_PATTERNS = [
    ".env", ".env.*", "*.env", "*.pem", "*.key", "*.pfx", "*.p12", "*.jks", "*.keystore",
    "id_rsa*", "id_dsa*", "id_ecdsa*", "id_ed25519*", ".netrc", "_netrc", ".npmrc", ".pypirc",
    ".git-credentials", "credentials", "credentials.*", "secrets.*", "*.tfstate", "*.tfstate.*",
    "*.tfvars", ".bash_history",
]
SECRET_DIRS = {".ssh", ".aws", ".gnupg"}
NOISE_PATTERNS = [
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "uv.lock", "cargo.lock",
    "composer.lock", "gemfile.lock", "go.sum", "*.min.js", "*.min.css", "*.map", "*.svg",
]
EXAMPLE_ENV = {".env.example", ".env.sample", ".env.template"}


class SourceError(Exception):
    """A problem with what the user asked to review."""


@dataclass
class ReviewFile:
    path: str
    content: str | None = None  # full text, with real line numbers
    diff: str | None = None  # unified diff, when reviewing changes

    @property
    def size(self) -> int:
        return len(self.render())

    def render(self) -> str:
        parts = [f"===== FILE: {self.path} ====="]
        if self.diff is not None:
            parts += ["--- changes (line number in the new file, then +/-/space) ---", number_diff(self.diff)]
        if self.content is not None:
            label = "full new version, for context" if self.diff is not None else "contents"
            parts += [f"--- {label} ---", number_lines(self.content)]
        return "\n".join(parts)

    def valid_lines(self) -> set[int]:
        """Line numbers a finding may point at."""
        if self.content is not None:
            return set(range(1, len(self.content.split("\n")) + 1))
        return {n for n, _ in _walk_diff(self.diff or "") if n}


@dataclass
class ReviewInput:
    files: list[ReviewFile] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)  # (path, reason)
    description: str = ""


def number_lines(text: str) -> str:
    return "\n".join(f"{i:>5} | {line}" for i, line in enumerate(text.split("\n"), 1))


def _walk_diff(diff: str):
    """Yields (new-file line number or None, text) for each hunk line."""
    new_line = old_left = new_left = 0
    for line in diff.split("\n"):
        if line.startswith("\\"):  # "\ No newline at end of file"
            continue
        if old_left <= 0 and new_left <= 0:
            match = re.match(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
            if match:
                old_left = int(match[1]) if match[1] is not None else 1
                new_line = int(match[2])
                new_left = int(match[3]) if match[3] is not None else 1
                yield None, line
            continue
        if line.startswith("-"):
            old_left -= 1
            yield None, line
        else:
            if not line.startswith("+"):
                old_left -= 1
            new_left -= 1
            yield new_line, line
            new_line += 1


def number_diff(diff: str) -> str:
    return "\n".join(f"{n if n else '':>5} | {line}" for n, line in _walk_diff(diff))


def skip_reason(path: str) -> str | None:
    parts = [p.lower() for p in re.split(r"[\\/]", path)]
    name = parts[-1]
    if name in EXAMPLE_ENV:
        return None
    if SECRET_DIRS & set(parts[:-1]) or any(fnmatch.fnmatchcase(name, p) for p in SECRET_PATTERNS):
        return "may contain secrets"
    if any(fnmatch.fnmatchcase(name, p) for p in NOISE_PATTERNS):
        return "generated or lock file"
    return None


def _read_text(path: Path) -> tuple[str | None, str | None]:
    """Returns (text, None) or (None, reason it was skipped)."""
    try:
        if path.stat().st_size > MAX_FILE_BYTES:
            return None, f"larger than {MAX_FILE_BYTES // 1000} KB"
        data = path.read_bytes()
    except OSError as exc:
        return None, f"unreadable ({exc.strerror or exc})"
    if b"\0" in data:
        return None, "binary"
    if not data.strip():
        return None, "empty"
    return data.decode("utf-8", errors="replace").replace("\r\n", "\n"), None


# ---------------------------------------------------------------- git changes


def _git(cwd: Path, *args: str, check: bool = True) -> str:
    try:
        proc = subprocess.run(
            ["git", "-c", "core.fsmonitor=false", "-c", "core.quotepath=false", *args],
            cwd=cwd, capture_output=True,
        )
    except FileNotFoundError as exc:
        raise SourceError("git is not installed or not on PATH.") from exc
    if proc.returncode != 0:
        if not check:
            return ""
        raise SourceError(proc.stderr.decode("utf-8", "replace").strip() or f"git {args[0]} failed")
    return proc.stdout.decode("utf-8", "replace").replace("\r\n", "\n")


def _commit(cwd: Path, ref: str) -> str:
    """Resolves a ref to a commit, or '' if there is none."""
    if ref.startswith("-"):
        raise SourceError(f"Invalid git ref: {ref}")
    return _git(cwd, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False).strip()


def collect_changes(
    cwd: str | os.PathLike = ".", *, staged: bool = False, base: str | None = None,
    paths: list[str] | None = None,
) -> ReviewInput:
    """Git changes under `cwd`: uncommitted by default, staged only, or everything since `base`."""
    root = Path(cwd).resolve()
    if not root.is_dir():
        raise SourceError(f"Not a folder: {root}")
    if staged and base:
        raise SourceError("Choose either staged changes or a base branch, not both.")
    if _git(root, "rev-parse", "--is-inside-work-tree", check=False).strip() != "true":
        raise SourceError(f"{root} is not inside a git repository. Name files or folders to review instead.")

    if base:
        base_commit = _commit(root, base)
        if not base_commit:
            raise SourceError(f"Unknown git ref: {base}")
        target = _git(root, "merge-base", base_commit, "HEAD", check=False).strip()
        if not target:
            raise SourceError(f"{base} and HEAD have no common history.")
        description = f"changes since {base}"
    else:
        target = _commit(root, "HEAD") or EMPTY_TREE
        description = "staged changes" if staged else "uncommitted changes"

    # --relative limits the diff to `root` and gives paths relative to it.
    diff_cmd = ["diff", "--relative", "--no-color", "--no-ext-diff", "--no-textconv", "--no-renames"]
    if staged:
        diff_cmd.append("--cached")
    diff_cmd.append(target)
    pathspec = ["--", *(paths or ["."])]

    result = ReviewInput(description=description)
    names = [n for n in _git(root, *diff_cmd, "--name-only", "-z", *pathspec).split("\0") if n]
    for name in names:
        reason = skip_reason(name)
        if reason:
            result.skipped.append((name, reason))
            continue
        # Options must come before the revision's pathspec separator.
        diff = _git(root, *diff_cmd, "-U8", "--", f":(literal){name}")
        if "\n@@ " not in diff:
            result.skipped.append((name, "binary, empty, or mode change only"))
        elif len(diff) > MAX_FILE_BYTES:
            result.skipped.append((name, f"diff larger than {MAX_FILE_BYTES // 1000} KB"))
        else:
            result.files.append(ReviewFile(name, _context_for(root, name, staged, diff), diff))

    if not staged:
        others = _git(root, "ls-files", "--others", "--exclude-standard", "-z", *pathspec)
        for name in filter(None, others.split("\0")):
            _add_file(result, root / name, name)
    return result


def _context_for(root: Path, name: str, staged: bool, diff: str) -> str | None:
    if "\n--- /dev/null\n" in diff.split("\n@@ ")[0] + "\n":
        return None  # a new file: the diff already shows all of it
    if staged:
        text = _git(root, "show", f":./{name}", check=False)
        return text if text and len(text) <= MAX_CONTEXT_BYTES else None
    path = root / name
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_CONTEXT_BYTES:
        return None
    return _read_text(path)[0]


# ---------------------------------------------------------------- whole files


def _add_file(result: ReviewInput, path: Path, label: str) -> None:
    reason = skip_reason(label)
    if path.is_symlink():
        reason = reason or "symbolic link"
    if not reason and path.is_dir():
        reason = "nested git repository"
    text = None
    if not reason:
        text, reason = _read_text(path)
    if reason:
        result.skipped.append((label, reason))
    else:
        result.files.append(ReviewFile(label, content=text))


def collect_files(targets: list[str], cwd: str | os.PathLike = ".") -> ReviewInput:
    """Whole files, and every reviewable file under any folder named."""
    root = Path(cwd).resolve()
    result = ReviewInput(description="full files")
    seen: set[Path] = set()

    def add(path: Path) -> None:
        key = path.resolve()
        if key in seen:
            return
        seen.add(key)
        label = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()
        _add_file(result, path, label)

    for target in targets:
        path = Path(os.path.normpath(root / target))
        if path.is_file():
            add(path)
        elif path.is_dir():
            for folder, dirs, names in os.walk(path):
                dirs[:] = sorted(d for d in dirs if d.lower() not in SKIP_DIRS)
                for name in sorted(names):
                    add(Path(folder) / name)
        else:
            raise SourceError(f"No such file or folder: {target}")
    return result


def from_text(code: str, name: str = "pasted-code") -> ReviewInput:
    if not code.strip():
        raise SourceError("There is no code to review.")
    if len(code) > MAX_FILE_BYTES:
        raise SourceError(f"Pasted code is larger than {MAX_FILE_BYTES // 1000} KB.")
    return ReviewInput([ReviewFile(name, content=code)], description="pasted code")
