# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/). Before 1.0, a minor release may rename methods;
old names remain as deprecated aliases for at least one minor release.

Every release records the API reference it was generated from (`spec/VERSION.json`).

## [Unreleased]

## [0.1.0] - 2026-12-27

Spec pin: `nazarisina/parspack-mcp@b9e13697c662d558754c036e1dab9c5fe856b9f2`,
`all-api.openapi.yaml` sha256 `79c4314b018ac9b6c800c80502601ee990fa1c490e69ca34dc72e92772c88dc9`,
`operations.json` sha256 `c00830e531270b13b9395dfc00a437313a2022f5f6ad16f9e4d6976b51c54ce8`,
490 operations.

### Added

- `Parspack` and `AsyncParspack` clients with all 490 operations of the Parspack public APIs
  (Cloud Server, CDN, SSL, Domains, Hosting, PaaS), grouped by product and namespace.
- Lenient pydantic v2 response models generated from the API reference, `strict_models=True`
  for tests, `Ack` for status-only responses.
- Pagination: `Page`, `*_iter` paginators (sync and async), `client.paginate(...)`.
- Safety gates: `read_only`, `allow_destructive`, `allow_billing`, `deny_operations`,
  `products`, argument gates, environment tightening rules, `with_options`.
- Credentials: token argument, `PARSPACK_API_TOKEN`, `parspack-cli` profiles (read-only),
  per-product tokens, PaaS API key.
- Retries with exponential backoff, jitter and `Retry-After`; error hierarchy with hints.
- Logging on the `parspack` logger with credential and secret redaction.
- Escape hatches: `client.request`, `client.paginate`, `client.raw`, `client.prepare`,
  `client.operations` / `parspack.OPERATIONS`.
- Helpers: `wait_for_action`, `find_vm`, `resolve_vm`, `find_zone`, `resolve_zone`,
  `upsert_dns_record`, `account_overview`.
- Code generator (`python -m codegen`) with a name lock, and bilingual (English and Persian)
  documentation.

[Unreleased]: https://github.com/nazarisina/parspack-python/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/nazarisina/parspack-python/releases/tag/v0.1.0
