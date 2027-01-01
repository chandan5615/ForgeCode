# Contributing

Thanks for helping improve ForgeCode.

## Development setup

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --editable .
```

## Before opening a pull request

```bash
python -m unittest discover -s tests -v
forgecode --help
forgecode providers
```

Keep changes focused, add tests for behavior changes, and update user-facing
documentation. Do not include API keys, private repository content, generated
build artifacts, or local ForgeCode history.

## Pull requests

Explain the user impact, implementation approach, and validation performed.
The CI workflow runs the test suite across supported Python versions.
