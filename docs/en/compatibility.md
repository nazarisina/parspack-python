# Compatibility

## With parspack-mcp and parspack-cli

The SDK is generated from the same vendored API reference and operation catalog as
`parspack-mcp` and `parspack-cli`, and follows the same rules:

- **Operation ids** are the catalog's (`server_list_all_vms`). `client.request`,
  `client.paginate`, `client.prepare` and `deny_operations` accept them, and every method's
  docstring names its id.
- **Risk flags** (read-only, destructive, billable) and the argument gates are the catalog's,
  so a call refused by the CLI without `--yes`/`--allow-*` is refused by the SDK without the
  matching option.
- **Deny patterns** use the same syntax (`*` and `?` globs, case-insensitive) and also match
  SDK paths (`cdn.cache.*`).
- **Profiles**: the SDK reads the CLI's `config.json` (never writes it), so after
  `parspack login` both tools use the same token.
- **Credentials** per product, and the PaaS API key, are resolved in the same order.

## Versioning

Semantic versioning. Before 1.0 a minor release may rename methods; the old name keeps working
as a deprecated alias for at least one minor release. The API reference the SDK was generated
from is recorded in `CHANGELOG.md` for every release.

## Python

CPython 3.9 to 3.14, on Linux, macOS and Windows.
