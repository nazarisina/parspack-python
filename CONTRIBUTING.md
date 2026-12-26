# Contributing

Thanks for helping. This is an unofficial project, not affiliated with Parspack.

## Setup

The workflow tool is [uv](https://docs.astral.sh/uv/):

```bash
uv sync                    # creates .venv with the dev and docs groups
uv run pytest              # tests (no network; the live suite is opt-in)
uv run ruff check . && uv run ruff format --check .
uv run mypy                # strict, on src/parspack and codegen
uv run mkdocs build --strict
```

Without uv: `python -m venv .venv`, activate it, then
`pip install -e . pytest pytest-asyncio respx pytest-cov pytest-examples mypy ruff pyyaml types-PyYAML jinja2`
(and `mkdocs-material "mkdocstrings[python]" mkdocs-static-i18n` for the docs).

## Generated code

Most of the package is generated from the vendored API reference in `spec/` by the generator
in `codegen/`:

- `src/parspack/_generated/`, `src/parspack/_async/resources/`, `src/parspack/types/<product>/`
- the whole of `src/parspack/_sync/` (derived from `_async/` by `codegen/unasync.py`)
- `tests/generated/` and `docs/*/reference/`

Do not edit these files by hand. Change the hand-written async code in `src/parspack/_async/`,
the templates in `codegen/templates/`, or the configuration in `codegen/config/`, then run:

```bash
uv run python -m codegen           # regenerate
uv run python -m codegen --check   # CI: fails when the output is stale
```

- `codegen/config/naming.toml`: method names (rules and per-operation overrides).
- `codegen/config/overrides.toml`: corrections to response shapes and model fields.
- `codegen/config/names.lock.json`: the published names. A generator change that renames a
  method fails until you run `python -m codegen --accept-renames`, which records the rename
  and keeps the old name as a deprecated alias.

## Refreshing the spec

```bash
uv run python scripts/refresh_spec.py --from ../parspack-mcp
```

copies the reference and the catalog, records the source commit and hashes in
`spec/VERSION.json`, and regenerates. Note the new pin in `CHANGELOG.md`.

## Tests

- Unit tests per runtime module in `tests/unit/`; the 490 operations run on both clients in
  `tests/operations/`; helpers in `tests/helpers/` (sync and async).
- Every `python` block of the READMEs and `docs/` runs against the fake API; Persian pages
  must carry exactly the code blocks of their English twins.
- Tests never use the network and never a real token. The sentinel token is
  `tok_SENTINEL_0123456789abcdef`.
- The live suite (`pytest -m live`) needs `PARSPACK_LIVE_TOKEN` and only sends GET requests.

## Docs

English pages live in `docs/en/`, Persian in `docs/fa/` (same file names). Keep code blocks
identical in both languages; translate only the prose.

## Pull requests

Keep changes focused, add tests, and update `CHANGELOG.md` under `[Unreleased]`.
