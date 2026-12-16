# AGENTS.md

Notes for coding agents. The rules, the file layout and the release steps are in [CONTRIBUTING.md](CONTRIBUTING.md)
and apply to agents as written. What the project is: [README.md](README.md). How it runs: [docs/PIPELINE.md](docs/PIPELINE.md).

## Checks

```bash
pip install -e ".[dev]"
ruff check . && ruff format --check .
pytest
```

Both must pass before a change is done.

## For agents in particular

- The working folder also holds game audio, models and tools. Never add them to git, even when asked to "commit
  everything": only the paths `.gitignore` whitelists belong in the repo.
- Do not change approved defaults or fix-step parameters unless the maintainer asks.
- Do not push, tag or publish a release unless the maintainer asks.
