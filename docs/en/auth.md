# Authentication

## Where the token comes from

The first source that has a token wins:

1. the `token` argument: `Parspack(token="...")`;
2. the `PARSPACK_API_TOKEN` environment variable;
3. the `parspack` CLI config file: the profile named by `profile=`, else `PARSPACK_PROFILE`,
   else the file's active profile, else `default`.

Sources 2 and 3 are skipped with `trust_env=False`. A leading `Bearer ` is removed and
whitespace stripped, as the CLI does.

```python
from parspack import Parspack

client = Parspack(profile="default", trust_env=True)
print(client)
```

The CLI config file is `config.json` in `$PARSPACK_CONFIG_DIR` when set; otherwise
`%APPDATA%\parspack\` on Windows and `$XDG_CONFIG_HOME/parspack/` (default `~/.config/parspack/`)
elsewhere. The SDK only reads it, lazily, and only when no token was given.

## Per-product tokens

Each product API can use its own token. For an operation of product `P`, the SDK sends:

1. `product_tokens[P]` or `PARSPACK_<P>_TOKEN` (for example `PARSPACK_CDN_TOKEN`);
2. for PaaS only: `paas_api_key` or `PARSPACK_PAAS_API_KEY`, sent as the `x-api-key` header;
3. the shared token.

```python
from parspack import Parspack

client = Parspack(
    token="shared-token",
    product_tokens={"cdn": "cdn-only-token"},
    paas_api_key="paas-key",
)
```

## 401 versus 403

- `AuthenticationError` (HTTP 401): the token is missing, wrong or expired. Create a new one.
- `PermissionDeniedError` (HTTP 403): the token is valid but not allowed: the product is not
  enabled for the account, the token lacks a scope, or the API only accepts requests from
  allowed IP addresses. `PlanLimitError` (a subclass) means the CDN plan of the zone does not
  include the feature; it is not a token problem.

## Tokens never leak

The token is masked in `repr(client)` and `repr(client.config)`, replaced by `[REDACTED]` in
logs and exception messages, and never part of a `PreparedRequest`.
