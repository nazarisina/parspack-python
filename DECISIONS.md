# Decisions

Choices made where DESIGN.md was ambiguous, silent, or could not be followed literally. Each
entry: what, why.

## Layout and naming

1. **`_compat.py` is shared, not `_async/_compat.py`.** `run_concurrently` (anyio task group)
   and `run_sequentially` live in `parspack/_compat.py`; unasync maps the first to the second.
   A module under `_async/` would itself be unasync'ed into `_sync/`, which makes no sense for
   a module whose job is to differ between the two.
2. **Resource class names** are `Async<Product><Namespace>Resource` (sync: drop `Async`),
   e.g. `AsyncCdnDnsRecordsResource`. The design does not name them; the product prefix keeps
   names unique across products (`hosting.ssl` vs `cdn.ssl`).
3. **Root namespace types module is `types/<product>/root.py`.** Operations that sit directly
   on a product (`client.domains.list`) need a module name; `root` is not a valid namespace
   name so it cannot collide.
4. **Generated client internals** are `_request_model`, `_request_page`, `_request_ack`,
   `_request_none`, `_request_any`, `_paginate` instead of one `_execute`; each has a precise
   return type, which keeps `mypy --strict` happy without casts in 490 generated methods.
5. **`Operation.model`** (extra field, `"<module under parspack.types>:<Class>"`) lets
   `APIResponse.parse()` and `client.request(...).parse()` return the typed model for any
   operation without importing every model module at start-up.
6. **Model naming singularises with a small table** (`MODEL_SINGULAR`, e.g. `sizes` → `Size`)
   on top of the naming algorithm's `sing`, which yields `Siz`. The method-naming algorithm
   itself is unchanged (it reproduces Appendix B exactly: 490/490).
7. **`[fields]` keys in `overrides.toml` are product-qualified** (`"server.Vm.id"`), because
   model names repeat across products (`Backup`, `Domain`).
8. **Field names that shadow pydantic or metaclass attributes** (`register`, `copy`, `json`,
   `schema`, ...) get a trailing underscore and an alias (`register_`, alias `register`).

## Generator

9. **The spec's own examples win over its declared types.** When a response example
   contradicts the declared schema of a field (e.g. CDN firewall `value_detail` declared
   `string`, example is an object), `fit_example` widens that node to `Any` before model
   generation. This is what makes all 490 examples parse with `strict_models=True` as section
   9.3 requires, without hand-written overrides.
10. **Unused-import pruning before ruff.** Ruff does not auto-fix F401 in `__init__.py`; the
    emitter prunes unused imports itself (tokenize-based), then runs `ruff check --fix` and
    `ruff format` in a temporary copy of the project so the output is deterministic.
11. **Generated docstrings carry no code examples**, so the `|await| ` placeholder of section
    4.6 is not used by the templates today; unasync still removes it from strings, so
    hand-written docstrings may use it.
12. **`scripts/refresh_spec.py` reads the monorepo commit from `.git` files directly** (no
    `git` subprocess), and has `--no-generate` / `--no-codegen` for environments where the
    generator should not run.

## Runtime

13. **A later page that is empty ends iteration without being yielded** (the first page is
    always yielded, even when empty, so `pages()` never returns nothing).
14. **Short tokens (≤ 12 characters) are fully starred** in masks, longer ones show 4 + 4
    characters; the design says "short tokens fully starred" without a threshold.
15. **Hand-written module docstrings are mode-neutral** ("Client for the Parspack public
    APIs"), because unasync renames identifiers in strings but cannot rewrite prose such as
    "asynchronous".

16a. **Operations whose payload is documented only by example have no model** (45 of the 286
    list/object operations, e.g. `ssl.orders.list`) and return plain dicts / `Page[Any]`.
    Section 5.5 builds models from schemas; inferring types from a single example would
    invent a contract the spec does not state.
16b. **`parspack.OPERATIONS` is a read-only `MappingProxyType`** over the generated registry
    (section 6.5), like `client.operations`.

16c. **`client.raw`'s origin check matches base URLs by prefix, longest first.** Domains and
    Hosting use the bare `https://my.parspack.com` base, so any absolute URL on that host is
    accepted (as a Domains call if no longer base matches). The token never leaves the
    Parspack host, which is the property section 6.4 protects.

## Tooling and tests

16. **mypy has no `python_version = "3.9"`.** mypy 2.x no longer accepts 3.9 as a target. CI
    runs the `types` job on a 3.9 interpreter as well (with the mypy the lockfile resolves for
    it), which is what catches newer syntax.
17. **The import-time test measures parspack's own modules** (sum of `-X importtime`
    self-times of `parspack*` modules < 400 ms). Total wall time is dominated by `httpx`, whose
    import cost depends on optional packages present in the environment (the docs tooling
    pulls in `rich`/`click`), which is outside the SDK's control.
18. **The test suite caches one SSL context per session.** `httpx` builds a fresh SSL context
    (loading certifi) per client, about 0.3 s on Windows; with ~3000 client constructions the
    suite took minutes. Requests never leave the process (respx), so sharing is harmless.
19. **Docs example lint ignores `S105`/`S106`** (placeholder tokens in examples are not
    secrets) and `T201` (printing is the point of an example).
20. **`tests/fixtures/live/*.json` are built from spec examples** (`"source": "spec-example"`),
    as section 9.5 allows, because no sanitised live captures were available (no live API
    access during the build).
21. **The docs site uses `autorefs: resolve_closest: true`.** Both languages render the
    mkdocstrings reference, so every object has two URLs; without this `mkdocs build --strict`
    fails on ambiguous cross-references.
22. **CI test cells other than 3.13/ubuntu skip `tests/docs` and the codegen up-to-date test**;
    those run in the `docs` and `generated` jobs and in the coverage cell, so the 12-cell
    matrix stays fast.
23. **Actions are pinned to the commit SHAs of their latest release tags** at build time
    (checkout v4.4.0, setup-uv v6.8.0, upload-artifact v4.6.2, download-artifact v4.3.0,
    gh-action-pypi-publish v1.14.3, configure-pages v5.0.0, upload-pages-artifact v3.0.1,
    deploy-pages v4.0.5, action-gh-release v2.6.2).
