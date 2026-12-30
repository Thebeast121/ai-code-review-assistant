# AI code review assistant

Reviews your git changes or source files with Claude. It reports bugs, security holes and other real
defects, each with a file, a line, a severity and a suggested fix. Use it from the terminal or a local web page.

## Set up

Needs Python 3.10 or later, and git.

```powershell
uv venv --python 3.13 .venv
uv pip install --python .venv\Scripts\python.exe -e ".[dev]"
```

Then give it access to the Claude API, in one of two ways:

- Sign in with Anthropic's command line tool: `ant auth login`
  ([install it](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart)).
- Or create an API key in the [Claude Console](https://platform.claude.com) and set it as `ANTHROPIC_API_KEY`.

Either way, use is billed to your Claude Console account.

## Use

Run `.venv\Scripts\activate` first, or write `.venv\Scripts\codereview` in full.

| Command | What it reviews |
| --- | --- |
| `codereview` | Uncommitted changes in this folder, new files included |
| `codereview --staged` | Staged changes only |
| `codereview --base main` | Everything changed since `main` |
| `codereview src app.py` | Those files and folders, in full |
| `codereview serve` | Opens the web page |

Useful options:

- `--dry-run` lists what would be sent, and sends nothing.
- `--focus "the new cache"` points the review at something.
- `--format markdown -o review.md` saves the review. `--format json` is for scripts.
- `--fail-on high` exits with 1 when something that severe is found, for hooks and CI.
- `--effort low` is quicker and cheaper. `--model` picks another Claude model.

Exit codes: 0 for done, 1 when `--fail-on` matched, 2 for an error.

### Review before each commit

Put this in `.git/hooks/pre-commit` of a project:

```sh
#!/bin/sh
"/path/to/.venv/Scripts/codereview" --staged --effort low --fail-on high
```

## What gets sent

The code under review goes to the Claude API. Files that usually hold secrets (`.env`, keys, credentials), lock
files, binaries and files over 400 KB are left out, and listed as not reviewed. The check is by file name, so a
password written inside ordinary source code is sent.

If Claude's safety checks decline a request, the API may retry it on another Claude model. The end of the review
names the model that answered.

## Tests

```powershell
.venv\Scripts\python -m pytest
```

The tests use a local stand-in for the API, so they need no key and cost nothing.
