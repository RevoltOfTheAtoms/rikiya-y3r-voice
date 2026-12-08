# Contributing

Bug reports and pull requests are welcome.

## Before you open a pull request

1. Install the dev tools: `pip install -e ".[dev]"`.
2. Run `ruff check .`, `ruff format --check .` and `pytest`. CI runs the same checks.
3. Add a line to `CHANGELOG.md` under `[Unreleased]`.

## Rules

- Never commit game audio, models, datasets or anything extracted from the games. `.gitignore` only tracks the
  listed paths; a new top-level file needs a `!/name` line there.
- Keep audio at its source sample rate. No downsampling.
- The fix steps are gain-only: they keep length and sample rate.
- A change to a fix step or a default changes the approved sound. Explain what you heard and measured
  (`python -m rikiya_voice hiss|natural|shout|vmatch`) in the pull request.

Security issues: see [SECURITY.md](SECURITY.md).
