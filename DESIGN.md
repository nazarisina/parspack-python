# parspack (Python SDK): design

Status: design, ready to implement. Target: `v0.1.0`.
Distribution name `parspack`, import name `parspack`, repo `nazarisina/parspack-python`, MIT.
Unofficial: not affiliated with or endorsed by Parspack.

This document is the implementation spec. Where it says "must", the behaviour is covered by a test listed in section 9. Facts about the API and the spec were measured against the monorepo at `C:/Users/Administrator/projects/parspack-mcp` on 2026-12-26 (section 2).

Contents

1. Product definition
2. Inputs and measured facts
3. Architecture and module tree
4. Code generation
5. Naming (namespaces, methods, parameters, models)
6. Public API
7. Runtime behaviour (requests, retries, errors, pagination, safety, auth, logging)
8. Helpers
9. Testing
10. Tooling, project layout, Python versions
11. Docs
12. CI and release
13. Milestones and build order
14. Demo script
15. Appendix A: naming configuration; Appendix B: the full name map (490 operations)

---

## 1. Product definition

### 1.1 Users

| User | What they do | What they need from the SDK |
|---|---|---|
| DevOps scripts | cron jobs, one-off maintenance, CI steps | one import, a token from the environment, iterate over everything, clear exceptions, nothing destructive by accident |
| Django / FastAPI backends | provision and query resources inside a web app | async client, typed models, timeouts, retries, injected `httpx` client, no global state |
| Ansible and other automation | idempotent modules | sync client, Python 3.9, `upsert`-style helpers, stable method names, structured errors |
| Data and reporting | pull lists into pandas, cost and usage reports | auto-pagination, `.model_dump()`, raw access when a model is missing |
| AI agents writing Python | generate and run code against the API | predictable names, docstrings, the same safety gates as the MCP server and CLI, an operation catalog they can inspect |

### 1.2 Goals

1. Every operation of the merged spec (490 operations, 6 products) is a typed method on both `Parspack` (sync) and `AsyncParspack` (async).
2. Wire-level parity with `parspack-mcp` and `parspack-cli`: same operation ids, same parameter handling, same classification (read-only, destructive, billable, argument gates), same retry rules.
3. Safe by default: destructive and billable calls raise `SafetyError` until the caller enables them.
4. The spec is inaccurate in places. A wrong schema must never make a successful API call fail in the SDK.
5. Typed: `py.typed`, `mypy --strict` clean for the package and for user code that uses it.
6. Method names are stable across releases (a lock file enforces this).

### 1.3 Non-goals

- No CLI (that is `parspack-cli`) and no MCP server.
- No interactive confirmation prompts. A library raises; it does not ask.
- No writing of the CLI config file. Profiles are read only.
- No client-side validation of request values (enum membership, formats). The API validates; the SDK reports its 422 as `ValidationError`.
- No caching, no ORM-style objects with methods (`vm.delete()`), no webhooks.
- No hand-written per-endpoint code. Anything endpoint-specific comes from the generator plus two config files.
- No support for Python older than 3.9 or pydantic v1.

---

## 2. Inputs and measured facts

### 2.1 Vendored inputs

Both files come from `packages/core` of the monorepo and are copied unmodified into `spec/`.

| File | Source | Role |
|---|---|---|
| `spec/all-api.openapi.yaml` | `packages/core/specs/all-api.openapi.yaml` (OpenAPI 3.0.3, 3.2 MB) | response schemas, response examples, long descriptions |
| `spec/operations.json` | `packages/core/generated/operations.json` (719 kB) | the operation catalog: ids, params, mirrors, pagination, classification, `returns` |
| `spec/VERSION.json` | written by `scripts/refresh_spec.py` | pin: source repo, commit, date, sha256 of both files, operation count |

`generated/` is git-ignored in the monorepo, so `operations.json` is not in its history. The refresh script must run `npm run generate -w @parspack/core` in the monorepo checkout first (section 4.7).

Values on 2026-12-26 (the refresh script records these; the generator refuses to run when they do not match `VERSION.json`):

- spec sha256 `79c4314b018ac9b6c800c80502601ee990fa1c490e69ca34dc72e92772c88dc9`
- catalog sha256 `c00830e531270b13b9395dfc00a437313a2022f5f6ad16f9e4d6976b51c54ce8`
- monorepo `main` at `b9e13697c662d558754c036e1dab9c5fe856b9f2` (the working tree was on branch `test/hardening`; the script records whatever `git rev-parse HEAD` returns)

### 2.2 Catalog format (what the generator reads)

`operations.json` is `{specFile, specTitle, operationCount, ruleItemVocabulary, operations: OperationDef[]}`. Each `OperationDef` (see `packages/core/src/types.ts`):

```
name          "server_list_all_vms"        the operation id used everywhere in this SDK
product       server | cdn | ssl | domain | hosting | paas
group, tag    "Cloud Server", "VMs"
operationId   "listAllVMs"                 the spec's id (not unique across products)
method, path  "GET", "/api/public/v1/vms"
server        "https://my.parspack.com/cserver"
summary, description, returns?, deprecated
pagination?   {page: "page", perPage?: "per_page"}
security      [{type:"bearer"}] (+ {type:"apiKey", in:"header", name:"x-api-key"} for PaaS)
params        [{name, wire, in: path|query|header|body, required}]
mirrors       [{body, path, type?}]        body keys filled from a path argument
inputSchema   JSON Schema of the arguments (rule_items already corrected)
readOnly, destructive, billable, argGate?  {arg, destructive[], billable[]}
```

### 2.3 Measured facts that shape the design

| Fact | Value | Consequence |
|---|---|---|
| Operations | 490: server 44, cdn 108, ssl 11, domain 34, hosting 162, paas 131 | 75 namespaces (Appendix B) |
| Methods | GET 235, POST 126, PUT 80, DELETE 49, PATCH 0 | |
| Classification | read-only 229, destructive 71, billable 31, neither-but-writing 156, mutating GET 6, arg-gated 2 | the default client can call 229 + 156 operations |
| `components.schemas` | none; every schema is inline (Scribe output) | model names are derived, not read (section 5.5) |
| Response schemas | derived from examples; 5257 schema nodes, 230 arrays without `items`, enums that contradict their own example | models are lenient: all fields optional, no enums on responses, fallback parsing (section 7.5) |
| Success responses | 464 JSON, 25 `text/plain`, 1 operation with no 2xx response (`server_retrieve_a_reserved_ip_action`), 5 `oneOf` | overrides file (section 4.5) |
| `text/plain` 204 | 10 cserver deletes and firewall edits | return `None` |
| `text/plain` 200 | 15 chost order and quote operations whose example is JSON inside a string | untyped payload |
| Request bodies | 212, all `application/json` | JSON only |
| Parameters | path 558, query 217, body 598, header 87 | |
| Header parameter | only `namespace`, optional, on 87 PaaS operations | client option `paas_namespace` |
| Query `cluster_id` | on 56 PaaS operations | plain keyword argument, no client default |
| Invalid Python identifiers | `template-slug` (2 operations); keyword `from` (4) | renamed with a wire mapping (section 5.4) |
| Mirrors | 25 operations | body twin of a path parameter is filled automatically |
| DELETE with a body | 7 operations | DELETE sends JSON only when it has fields |
| Pagination declared | 28 operations (`page` + `per_page` 23, `page` only 4, `page` + `perpage` 1) | plus adaptive paging for lists the spec does not mark (section 7.6) |
| Auth | bearer on all; PaaS also accepts `x-api-key` | section 7.8 |
| Deprecated | `paas_charge_the_wallet` | `DeprecationWarning` |

Envelopes. The brief names three styles; the spec shows five families, and the runtime handles all of them:

| Family | Products | Success shape | Error shape |
|---|---|---|---|
| A (DigitalOcean) | server | `{vms:[…], links:{pages:{next,last}}, meta:{total}}`, `{vm:{…}}`, `{action:{…}}`, 204 | `{id, message}`; the gateway also returns `{success:false, message, code, error_code}` |
| B (CDN) | cdn | `{success, message, data}`, lists add `meta:{current_page,last_page,per_page,total}`; logs nest it: `{data:{records:[…], meta:{…}}}` | `{success:false, message, errors:[]}`; 422 `{message, errors:{field:[…]}}`; 500 `{message}` |
| C (chost) | domain, hosting | `{status:"success", message, code?, data}`; the domain list adds Laravel `links` + `meta` | `{status:"error", message, errors?:{field:[…]}}` |
| D (SSL) | ssl | `{message, code, data, status:true}`; lists nest a Laravel paginator: `data:{current_page, data:[…], last_page, next_page_url, total}` | `{message, code, status:false, response_code?, errors?}` |
| E (PaaS) | paas | `{success, data, message?}`; lists under `data`, `data.items`, `data.result`, … | `{success:false, message, errors:{field:[…]} or {Error:…}, data:[]}` |

Other quirks carried over from live testing and from core:

- Always send `Accept: application/json`; Hosting and Domains answer 404 without it.
- CDN 403 with message `service hasn't access to this action` is a plan limit, not an auth problem.
- Laravel validation rejects `true`/`false` in query strings; booleans are sent as `1`/`0`.
- POST and PUT always carry a JSON object, `{}` when there are no fields.
- Never follow redirects: the token would travel with them.
- The cserver spec documents its rate-limit body (`{"id":"too_many_requests"}`) under status 422.
- `rule_items` is an array of OR-groups, each an array of AND items `{field, operation, value}`; `country_code` 105 is Iran. The spec types it as "array of string"; the catalog already carries the corrected schema.

---

## 3. Architecture and module tree

### 3.1 Layers

```
user code
   │
resources (generated)        client.server.vms.list(...)      thin: collect arguments, call _execute
   │
client shell (async source, sync derived)   _execute loop, paginator, raw, helpers
   │
core (pure, no I/O, shared)  build request · safety gate · retry policy · error mapping
                             response shape · page info · lenient parsing · redaction · config
   │
httpx.Client / httpx.AsyncClient
```

"One transport layer" means: every decision is made in the pure core, which sync and async import as-is. The only code that differs between the two clients is the I/O shell (send, sleep, iterate). That shell is written once, as async code under `src/parspack/_async/`, and the sync twin under `src/parspack/_sync/` is produced by a token-rewriting step (`codegen/unasync.py`, section 4.6). Both are committed. Nothing is hand-written twice.

### 3.2 Module tree

```
parspack-python/
├── pyproject.toml  uv.lock  mkdocs.yml  .gitattributes  .gitignore
├── README.md  README.fa.md  LICENSE  CHANGELOG.md  CONTRIBUTING.md  SECURITY.md
├── spec/
│   ├── all-api.openapi.yaml          vendored
│   ├── operations.json               vendored
│   └── VERSION.json
├── scripts/
│   └── refresh_spec.py
├── codegen/                          dev-only package, not shipped
│   ├── __main__.py                   python -m codegen [--check] [--accept-renames]
│   ├── load.py                       read + verify inputs, cache the parsed YAML
│   ├── ir.py                         dataclasses of the intermediate representation
│   ├── shapes.py                     response shape per operation
│   ├── naming.py                     namespaces, methods, lock check
│   ├── params.py                     Python parameter names and type expressions
│   ├── models.py                     collect, name, merge and type response models
│   ├── emit.py                       Jinja2 rendering
│   ├── unasync.py                    _async -> _sync
│   ├── cases.py                      test cases + example bodies (independent URL builder)
│   ├── docsgen.py                    API reference pages
│   ├── config/
│   │   ├── naming.toml               tags, entity aliases, method overrides (Appendix A)
│   │   ├── overrides.toml            spec corrections (section 4.5)
│   │   └── names.lock.json           operation id -> SDK path, committed
│   └── templates/
│       ├── registry.py.j2  names.py.j2
│       ├── resource.py.j2  product.py.j2  client_products.py.j2
│       ├── types_module.py.j2
│       └── reference.md.j2
├── src/parspack/
│   ├── __init__.py                   public exports, __version__
│   ├── _version.py
│   ├── py.typed
│   ├── _config.py                    ClientConfig, environment, CLI profiles, token resolution
│   ├── _operation.py                 Operation, Param, Mirror, ArgGate, ResponseShape
│   ├── _request.py                   build_request (pure), query encoding, path quoting
│   ├── _safety.py                    gate(), call_risk(), deny globs
│   ├── _retry.py                     RetryPolicy, parse_retry_after, backoff
│   ├── _errors.py                    exception hierarchy, error_from_response, hints
│   ├── _response.py                  APIResponse, envelope helpers, unwrap, extract_list
│   ├── _pagination.py                PageInfo, page_info(), next-page decision, Page
│   ├── _models.py                    ParspackModel, Ack, parse_lenient
│   ├── _logging.py                   logger, redact(), redact_body()
│   ├── _types.py                     RequestOptions, Product, JSON aliases
│   ├── _helpers_core.py              pure matching and diffing used by the helpers
│   ├── _generated/                   GENERATED
│   │   ├── registry.py               OPERATIONS: Dict[str, Operation]
│   │   └── names.py                  SDK_PATHS: Dict[str, str] (both directions)
│   ├── _async/
│   │   ├── client.py                 AsyncParspack                      (hand-written)
│   │   ├── transport.py              the execute loop                   (hand-written)
│   │   ├── paginator.py              AsyncPaginator                     (hand-written)
│   │   ├── raw.py                    AsyncRawAPI                        (hand-written)
│   │   ├── helpers.py                wait_for_action, find_*, upsert…   (hand-written)
│   │   ├── _products.py              product accessors mixin            GENERATED
│   │   └── resources/<product>/__init__.py, <namespace>.py              GENERATED
│   ├── _sync/                        GENERATED from _async by unasync (same file names)
│   └── types/
│       ├── __init__.py               re-exports Page, Ack, shared types
│       ├── shared.py                 hand-written: Action, RuleItem, match/result models
│       └── <product>/__init__.py, <namespace>.py                        GENERATED models + param TypedDicts
├── tests/                            section 9
├── docs/en  docs/fa                  section 11
└── examples/demo.py                  section 14
```

Rules for the tree:

- Every generated file starts with `# Code generated by codegen from spec/ (see spec/VERSION.json). DO NOT EDIT.`
- `src/parspack/__init__.py` imports only the client classes, errors and small types. Resource modules and model modules are imported lazily (section 6.2) so `import parspack` stays fast.
- Private modules start with `_`. The public surface is `parspack` (top level) and `parspack.types`.

---

## 4. Code generation

### 4.1 Decision: a custom generator (Python + Jinja2)

Generated code is committed. CI regenerates it and fails when the tree differs.

Why not openapi-generator (or openapi-python-client, datamodel-code-generator alone):

1. The spec has no component schemas and its response schemas are example-derived. Stock generators emit strict models named `InlineResponse200137`, with enums and required fields that real responses violate. We need lenient models, derived names and merging, which no stock template gives.
2. Namespacing is by product (`x-tagGroups`) then tag. Stock generators group by first tag only and collide across products (two `listBackups`, two SSL tags, `/api/public/v1/...` used by both cserver and SSL with different servers).
3. Parity with the MCP server and CLI needs things outside OpenAPI: classification flags, argument gates, mirrors, the corrected `rule_items`, pagination hints, Laravel query encoding. They live in core's catalog.
4. Five envelope families and three pagination styles need a runtime the generator's templates know about.
5. Sync and async from one source, `mypy --strict` clean output, and Python 3.9 syntax are easier to guarantee in 1,500 lines of our own generator than by patching a Java tool's templates. It also keeps the toolchain to Python only.

Why the catalog is an input next to the spec: the catalog is itself generated from the same spec by core's generator, which already solves parameter folding (Scribe's `a[b]` keys), mirrors, naming of operation ids and classification. Re-implementing that in Python would produce a second, drifting definition of "which operation is destructive". The SDK generator therefore takes operation identity, request parameters and safety flags from the catalog, and response schemas and examples from the YAML. A consistency check ties the two together (section 4.3, step 1).

### 4.2 Running it

```
uv run python -m codegen                  regenerate everything
uv run python -m codegen --check          regenerate into a temp dir, compare, exit 1 on any difference
uv run python -m codegen --accept-renames update names.lock.json after an intended rename
uv run python scripts/refresh_spec.py --from ../parspack-mcp
```

Generator dependencies (dev group only): `pyyaml`, `jinja2`, `ruff` (pinned exactly, because its formatter output is part of the committed result), `tomli` on Python < 3.11.

The generator must be deterministic: sorted iteration everywhere, `newline="\n"` on every write, no timestamps in output. `.gitattributes` sets `* text=auto eol=lf` so the check passes on Windows.

### 4.3 Pipeline

```
spec/*.yaml ─┐                                             ┌─ _generated/registry.py, names.py
spec/*.json ─┼─ 1 load ─ 2 IR ─ 3 shapes ─ 4 naming ─ 5 params ─ 6 models ─ 7 emit ─┼─ _async/resources/**, types/**
config/*.toml┘                                             │                         └─ _async/_products.py
names.lock ───────────────────────────────── check ────────┘
                                   8 unasync:  _async/** -> _sync/**
                                   9 cases:    tests/generated/cases.json, examples.json
                                  10 docsgen:  docs/*/reference/*.md
                                  11 format:   ruff format + ruff check --fix on generated paths
```

1. **Load and verify.** Compare sha256 of both inputs with `VERSION.json`. Parse the YAML with `yaml.CSafeLoader` when available (cache the parsed document under `.cache/` keyed by sha256). Check `operationCount == len(operations) == 490` (the number comes from `VERSION.json`, not a constant). For every catalog operation, find the spec operation by `(method, server + path)`; fail when one is missing or when the spec has an operation the catalog lacks.
2. **IR.** One `OpIR` per operation: the catalog fields, the raw spec operation, the success response (first of 200, 201, 202, then any 2xx; core's `successBody` rule), its schema and its example.
3. **Shapes.** Section 4.4.
4. **Naming.** Section 5. Then compare with `names.lock.json` (section 5.3).
5. **Params.** Section 5.4.
6. **Models.** Section 5.5.
7. **Emit.** Jinja2 templates, `trim_blocks`, `lstrip_blocks`, `keep_trailing_newline`.
8. **Unasync.** Section 4.6.
9. **Cases.** Section 9.3. This step must not import anything from `src/parspack`.
10. **Docs.** Section 11.3.
11. **Format.**

### 4.4 Response shape

The catalog's `returns` string has a fixed grammar (produced by `describeReturns` in core's generator). The SDK reads the shape from it, so the SDK, the MCP server and the CLI agree on where the payload is.

| `returns` matches | kind | `path` | Return type of the method |
|---|---|---|---|
| ``^a list under `(.+?)`( \(paginated\))?$`` | `list` | group 1, e.g. `vms`, `data`, `data.records`, `data.data` | `Page[Model]` |
| `^a JSON array$` | `list` | `""` | `Page[Model]` |
| ``^an object under `data` \(`` | `object` | `data` | `Model` |
| ``^`(\w+)` \(`` | `object` | group 1, e.g. `vm`, `action` | `Model` |
| `^an object \(` | `object` | `""` (whole body) | `Model` |
| `^a status message$` | `status` | | `Ack` |
| `^no content$` | `none` | | `None` |
| absent | `unknown` | | `Any` |

Anything else fails the generator (a new grammar form needs a decision).

Adjustments after the table:

- An operation whose path ends with a path parameter is never `list` for naming and never gets an `_iter` method; if `returns` said list, the kind stays `list` only for parsing (`Page`), and the method is a plain call.
- `overrides.toml` can replace the shape of any operation.
- The payload schema is the success schema navigated along `path` (`properties.<key>` per segment, then `items` for lists). `oneOf` at any level is replaced by the merge of its variants (section 5.5 merge rule). When navigation fails or reaches a schema without properties, the payload type is `Any` for objects and `Page[Any]` for lists.

Measured distribution on the pinned catalog: list 123 (8 of them on an item path; 114 read-only GET lists get `_iter`), object 147 (127 under `data`, 18 under a named key, 2 whole-body), status 194, none 10, unknown 16 (15 `text/plain` JSON strings and the operation without a 2xx response). List paths seen: `vms`-style keys, `data`, `data.data`, `data.records`, `data.items`, `data.result` and about 15 other `data.<key>` forms, one of which (`data.current-parameters`) is not an identifier, so paths are split on `.` and used as plain dict keys.

### 4.5 `overrides.toml`: correcting the spec

One file, four tables. Every key must match an existing operation id or schema location, otherwise the generator fails (so overrides cannot go stale silently). Initial content:

```toml
[responses]
# No 2xx response in the spec; it returns the same {action:{…}} as the VM action lookup.
server_retrieve_a_reserved_ip_action = { like = "server_retrieve_a_vm_action" }
# text/plain examples that are JSON: chost envelope, payload under data, no schema.
# (15 operations: the 6 domain order/invoice operations and the 9 hosting order/quote operations
#  listed by `python -m codegen --list-unknown`.)
domain_register_domain = { kind = "object", path = "data" }
# … one line per remaining operation of that group

[fields]
# Response fields whose example-derived type is known to be wrong. Key: "<Model>.<field>".
"Vm.id"          = "Union[str, int]"
"Vm.status"      = "str"
"Zone.id"        = "Union[str, int]"
"Host.id"        = "Union[str, int]"
"Size.price_monthly" = "float"

[shared]
# Fields that use a hand-written type from parspack.types.shared, by field name and product.
"cdn.rule_items" = "List[List[RuleItem]]"

[params]
# Request-side corrections. Key: "<operation id>.<argument>".
# (none needed for v0.1: the catalog already corrects rule_items)
```

The generator also applies these global rules to every response field, with no override needed:

- A field named `id`, or ending in `_id` or `uuid`, whose schema type is `string` or `integer` is typed `Union[str, int]`.
- `integer` and `number` are both typed `float` when the field name contains `price`, `cost`, `amount` or `usage`; otherwise `integer` is `int` and `number` is `float`.
- Response enums are ignored for typing (the values go into the field description).

### 4.6 Unasync

`codegen/unasync.py` rewrites every `.py` under `src/parspack/_async/` into `src/parspack/_sync/`. It works on tokens (`tokenize`), not regexes over raw text, so strings and comments that mention `await` are untouched except through the explicit name map.

Token rules: drop `async` before `def`, `for`, `with`; drop `await`.

Name map (whole identifiers and dotted paths):

```
AsyncParspack -> Parspack            AsyncRawAPI -> RawAPI           AsyncPaginator -> Paginator
AsyncTransport -> SyncTransport      AsyncAPIResource -> APIResource
Async<Name>Resource -> <Name>Resource   (every generated resource class)
httpx.AsyncClient -> httpx.Client    AsyncIterator -> Iterator       AsyncIterable -> Iterable
Awaitable[X] -> X                    __aenter__ -> __enter__         __aexit__ -> __exit__
__aiter__ -> __iter__                __anext__ -> __next__           StopAsyncIteration -> StopIteration
aclose -> close                      _async -> _sync (in import paths)
anyio.sleep -> time.sleep            run_concurrently -> run_sequentially
```

`_async/_compat.py` holds the two things that cannot be token-mapped: `run_concurrently(thunks)` (an `anyio` task group; `anyio` is always installed because `httpx` depends on it) and its sync twin `run_sequentially`. Docstrings use the placeholder ``|await| `` in examples, mapped to `await ` / empty.

### 4.7 Refreshing the spec

`scripts/refresh_spec.py --from <monorepo>`:

1. In the monorepo: `npm ci` (if `node_modules` is missing) and `npm run generate -w @parspack/core`.
2. Copy the two files into `spec/`.
3. Write `VERSION.json`: `{source_repo, commit, dirty, copied_at (UTC date), spec_sha256, catalog_sha256, operation_count, spec_title}`.
4. Run `python -m codegen`. New operations get names from the algorithm; renamed or removed ones stop the run with a list (section 5.3).
5. Print a summary: operations added, removed, renamed, classification changes.

The script never commits.

---

## 5. Naming

### 5.1 Products

| Catalog product id | Client attribute | Notes |
|---|---|---|
| `server` | `client.server` | |
| `cdn` | `client.cdn` | |
| `ssl` | `client.ssl` | |
| `domain` | `client.domains` | the tag `Domain` is hoisted: its methods sit on `client.domains` itself |
| `hosting` | `client.hosting` | |
| `paas` | `client.paas` | |

Product ids (`domain`, not `domains`) are used in operation ids, `base_urls`, `product_tokens` and `products`.

### 5.2 Algorithm

Inputs per operation: `product`, `tag`, `name` (catalog id), `method`, `path`, `is_list` (kind is `list` and the path does not end with a path parameter), and `naming.toml` (Appendix A).

Step 1, namespace. `ns = tags["<product>|<tag>"]`. Every tag must be mapped; an unmapped tag fails the generator. `""` means the product root. Several tags may map to one namespace (SSL Orders and SSL Order Processing both map to `orders`). A method override of the form `"namespace.method"` moves one operation to another namespace.

Step 2, method name. For each namespace, with `ops` = its operations:

```python
FILLER = {"a","an","the","all","new","existing","specific","my"}
VERB_MAP = {"retrieve":"get","show":"get","fetch":"get","store":"create","destroy":"delete"}
PREP = {"for","of","to","from","in"}
VERBS = {list get create update delete add remove set check install uninstall activate deactivate
         upgrade reset change generate transfer restore find send renew retry register modify convert
         toggle start download deploy validate switch sync run restart redeploy power rate put roll
         preview pause upload prepare charge claim parse complete disconnect process reload verify
         reissue initiate}
CREATE_VERBS = {"create","add","initiate"}
UPDATE_VERBS = {"update","modify","change","edit"}
DELETE_VERBS = {"delete","remove"}
NO_SING = {"dns","cms","https","hsts","tls","ns","os","cors","sms"}
IRREGULAR = {"statuses":"status","aliases":"alias"}

def sing(t):                                  # naive singular of one token
    if t in IRREGULAR: return IRREGULAR[t]
    if t in NO_SING or len(t) <= 2 or t.endswith(("ss","us","is")): return t
    if t.endswith("ies"): return t[:-3] + "y"
    if t.endswith(("sses","xes","zes","ches","shes")): return t[:-2]
    if t.endswith("s"): return t[:-1]
    return t

def entities(product, ns):                    # token lists, longest first
    extra = [[sing(w) for w in phrase.split()] for phrase in naming.entities.get(f"{product}.{ns}", [])]
    base  = [[sing(w) for w in ns.split("_")]] if ns else []
    return sorted(extra + base, key=len, reverse=True)       # stable sort: extra before base on ties

def base_of(path):      return re.sub(r"/\{[^}/]+\}$", "", path)
def last_static(path):  # last segment that is not a {param}, lower-cased, non-alphanumerics removed
    ...

def root_path(ops, ents):
    if len(ops) == 1: return base_of(ops[0].path)
    scored = []
    for p in {base_of(o.path) for o in ops}:
        n = count(o for o in ops if o.path == p or base_of(o.path) == p)
        seg = sing(last_static(p))
        if n >= 2 and any("".join(e) == seg or e[-1] == seg for e in ents):
            scored.append((p, n))
    # most operations first, then shortest path, then lexicographic
    return min(scored, key=lambda x: (-x[1], len(x[0]), x[0]))[0] if scored else None

def strip_entity(tokens, ents):               # tokens exclude the verb
    s = [sing(t) for t in tokens]
    for ent in ents:
        for i in range(len(s) - len(ent), -1, -1):            # last occurrence first
            if s[i:i+len(ent)] == ent:
                start, end = i, i + len(ent)
                if end == len(s) and start > 0 and tokens[start-1] in PREP:
                    start -= 1                                 # "... for vm", "... to firewall"
                return tokens[:start] + tokens[end:]
    return tokens

def method_name(o, ops, ents, R):
    if o.name in naming.methods: return naming.methods[o.name]            # (override)
    t = [w for w in o.name[len(o.product)+1:].split("_") if w not in FILLER]
    verb, rest = t[0], t[1:]
    if verb == "index": verb = "list" if o.is_list else "get"
    verb = VERB_MAP.get(verb, verb)
    if verb == "list" and rest[:1] == ["of"]: rest = rest[1:]
    toks = [verb] + rest
    if o.method == "GET" and len(toks) > 1 and toks[-1] == "list":        # "... list" -> "list ..."
        toks = ["list"] + toks[(1 if toks[0] in VERBS else 0):-1]
    elif o.method == "GET" and toks[0] not in VERBS:                       # noun-first GET
        toks = ["list" if o.is_list else "get"] + toks
    verb, rest = toks[0], toks[1:]
    stripped = strip_entity(rest, ents)
    o.full = "_".join([verb] + rest)                                       # kept for collisions
    on_root = R is not None and o.path == R
    on_item = R is not None and o.path != R and base_of(o.path) == R
    item_has = lambda m: any(x.method == m and x.path != R and base_of(x.path) == R for x in ops)
    if len(ops) == 1 and o.method == "GET":            return "list" if o.is_list else "get"
    if o.method == "GET" and on_root and o.is_list:    return "list"
    if o.method == "GET" and on_item:                  return "get"
    if o.method == "POST" and on_root and verb in CREATE_VERBS:           return "create"
    if o.method in ("PUT","PATCH") and on_item and verb in UPDATE_VERBS:  return "update"
    if o.method in ("PUT","PATCH") and on_root and verb in UPDATE_VERBS \
       and not stripped and not item_has(o.method):                       return "update"
    if o.method == "DELETE" and on_item and verb in DELETE_VERBS:         return "delete"
    if o.method == "DELETE" and on_root and verb in DELETE_VERBS \
       and not stripped and not item_has("DELETE"):                       return "delete"
    return "_".join([verb] + stripped)                                     # (words)
```

Names returned by the eight path rules are "path" names; the last line gives "words" names.

Step 3, collisions inside a namespace, in this order:

1. Every "words" name that is shared by two or more operations is replaced by that operation's `full` name (the entity is not stripped).
2. Every name still shared and produced by rule 1 gets the suffix `_v<N>`, with N from the `/v<N>/` segment of its path.
3. Anything still shared fails the generator with the list of operations; the fix is a method override.

Step 4, validity. The generator fails when a method name is a Python keyword, ends with `_iter`, starts with `_`, equals `with_options`, or (in the root namespace of a product) equals a sub-namespace name. No current name does.

Step 5, the `_iter` twin. Every operation that is read-only, GET and `is_list` gets a second method `<name>_iter` (114 operations).

Result on the pinned spec: 490 names, 0 collisions, 121 from path rules, 300 from words, 69 from overrides. Worked examples are in section 5.6 (placed after section 14).

### 5.3 The name lock

`codegen/config/names.lock.json` maps every operation id to its SDK path (`"server_list_all_vms": "server.vms.list"`). It is committed and seeded from Appendix B.

- Computed name equals the lock: fine.
- Operation not in the lock: added (new operation).
- Computed name differs from the lock, or a locked operation disappeared: the generator stops and prints the difference. `--accept-renames` updates the lock; for a rename it also records `{"old": "...", "new": "...", "since": "<version>"}` under `renamed`, and the generator emits the old method as a thin alias that raises `DeprecationWarning`. Aliases are removed by deleting the entry, in a minor release before 1.0 and a major one after.

This makes a method rename an explicit, reviewed act, even when it would be caused by an upstream summary change.

### 5.4 Parameters

Order and kinds in a generated signature:

1. Path parameters, in path order, positional-or-keyword, required: `get(self, id: str)`, `list(self, zone_uuid: str)`.
2. `*`
3. Required query and body parameters, keyword-only, no default.
4. Optional query and body parameters, keyword-only, default `None`.
5. Header parameters (only `namespace`), keyword-only, default `None`.
6. `request_options: Optional[RequestOptions] = None`.

`None` means "not sent". To send an explicit JSON `null`, use `request_options={"extra_body": {...}}`.

Python name of a parameter: the catalog `name` converted with

```python
def py_name(name):
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", name)
    s = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", s)
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_").lower()
    return s + "_" if keyword.iskeyword(s) else s
```

so `applicationServiceKind` → `application_service_kind`, `cmsInstallation_uuid` → `cms_installation_uuid`, `template-slug` → `template_slug`, `from` → `from_`, `adminPassword` → `admin_password`. `type` and `id` are kept (legal identifiers). The generator fails when two parameters of one operation get the same Python name (none do today). The registry keeps `py_name → (wire, location)`; `client.request()` accepts either the Python name or the catalog name.

Mirrors are not parameters: a body key that repeats a path parameter never appears in the signature and is filled by the request builder.

Type expression from the catalog `inputSchema` property:

| Schema | Type |
|---|---|
| `string` | `str` |
| `integer` | `int` |
| `number` | `float` |
| `boolean` | `bool` |
| `["string","integer"]` and other type lists | `Union[...]` of the members |
| with `enum` | `Union[Literal[v1, v2, …], <base>]` (completion without blocking values the spec missed) |
| `array` of scalars | `Sequence[<scalar>]` |
| `array` of objects | `Sequence[<Op><Arg>Item]`, a generated `TypedDict` |
| `object` with properties | `<Op><Arg>`, a generated `TypedDict` (`total=False`, `Required[...]` on required keys), nested to depth 6 |
| `object` without properties, or no type | `Dict[str, Any]` / `Any` |
| `anyOf` | `Union[...]` |
| rule groups (the 4 `rule_items` arguments) | `Sequence[Sequence[RuleItem]]` from `parspack.types.shared` |
| path parameter | its schema type; `Union[str, int]` when the schema is `string` and the name is `id` or ends with `_id` |

`<Op>` is `Pascal(namespace singular) + Pascal(method)`, for example `VmCreateBackupPolicy`. TypedDicts live next to the models in `parspack/types/<product>/<namespace>.py`. Keys of a TypedDict keep their wire spelling (they are sent as-is).

Docstrings: the summary, the cleaned description (first 600 characters), one line per parameter from the schema description, the return type, the flags (`Destructive`, `Billable`, `Has side effects despite GET`, `Deprecated`, gated argument values), and a footer `Operation: server_list_all_vms · GET /api/public/v1/vms`.

### 5.5 Models

Base rules (section 7.5 gives the runtime side): every field is `Optional[...] = None`; unknown fields are kept; no enums; names are derived.

Entity name of a namespace: `Pascal(sing of each token of ns)` (`vms` → `Vm`, `dns_records` → `DnsRecord`, `ssh_keys` → `SshKey`); the root namespace of `domain` is `Domain`; `naming.toml [models]` may rename (initial entries: `cdn.zones = "Zone"`, `hosting.emails = "EmailAccount"`, `cdn.load_balancers = "LoadBalancer"`, `paas.applications = "Application"`).

Candidate name of the payload model of an operation:

| Method | Name |
|---|---|
| `list`, `get`, `create`, `update` | `<Entity>` |
| other, GET | `<Entity>` + `Pascal(m)`, where `m` is the method name without a leading `list_` or `get_`; for `list` kind the last token is singularised (`vms.list_backups` → `VmBackup`, `vms.get_daily_traffic_usage` → `VmDailyTrafficUsage`, `firewall.list_rules` and `firewall.get_rule` → `FirewallRule`) |
| other, not GET | `<Entity>` + `Pascal(method)` + `Result` (`vm_actions.reset_password` → `VmActionResetPasswordResult`) |

Nested objects: `<Parent>` + `Pascal(property)`, singularised for array items (`Vm.image` → `VmImage`, `Vm.networks.v4[]` → `VmNetworksV4`).

Merge rule. Models are scoped per product. Within a product, all candidates with the same name are merged into one class: the union of their properties; when a property appears with different types, `int` + `float` → `float`, `str` + `int` → `Union[str, int]`, object + object → recursive merge, list + list → list of the merged item, anything else → `Any`. The same rule merges `oneOf` variants. Merging is safe because every field is optional.

Special cases:

- An object whose property names are all non-identifiers made of digits is a map: `Dict[str, <merged value type>]`.
- A property name that is not a valid identifier, is a keyword, starts with `model_`, or shadows a `BaseModel` attribute (`copy`, `dict`, `json`, `schema`, `validate`, `construct`, `fields`) becomes `py_name(name)` (plus `_` when still reserved) with `Field(alias="<wire>")`.
- Arrays without `items` are `List[Any]`.
- Field descriptions (and the example-derived enum values, as "Seen values: …") go into `Field(description=...)`.

Module placement: a model is written to the `types/<product>/<namespace>.py` of the first operation (catalog order) that produced its name; `types/<product>/__init__.py` re-exports every model lazily (module `__getattr__`), so `from parspack.types.server import Vm` works without importing the other namespaces.

---

## 6. Public API

### 6.1 Clients

```python
class Parspack:
    def __init__(
        self,
        token: Optional[str] = None,
        *,
        profile: Optional[str] = None,
        product_tokens: Optional[Mapping[str, str]] = None,
        paas_api_key: Optional[str] = None,
        paas_namespace: Optional[str] = None,
        base_urls: Optional[Mapping[str, str]] = None,
        read_only: Optional[bool] = None,
        allow_destructive: Optional[bool] = None,
        allow_billing: Optional[bool] = None,
        deny_operations: Optional[Sequence[str]] = None,
        products: Optional[Sequence[str]] = None,
        timeout: Union[float, httpx.Timeout, None] = None,      # default 30 s
        max_retries: Optional[int] = None,                      # default 3
        retry_base_delay: float = 0.5,
        retry_max_delay: float = 30.0,
        lang: Optional[str] = None,                             # Accept-Language, default "en"
        user_agent: Optional[str] = None,                       # prefix
        proxy: Optional[str] = None,
        http_client: Optional[httpx.Client] = None,
        strict_models: bool = False,
        trust_env: bool = True,
    ) -> None: ...

    # generated accessors (lazy)
    server: ServerProduct;  cdn: CdnProduct;  ssl: SslProduct
    domains: DomainsProduct;  hosting: HostingProduct;  paas: PaasProduct

    raw: RawAPI
    config: ClientConfig                       # frozen; token is masked in repr
    operations: Mapping[str, Operation]        # the registry, by operation id

    def request(self, operation_id: str, /, *, request_options: Optional[RequestOptions] = None,
                **params: Any) -> APIResponse: ...
    def paginate(self, operation_id: str, /, *, request_options: Optional[RequestOptions] = None,
                 **params: Any) -> Paginator[Any]: ...
    def prepare(self, operation_id: str, /, **params: Any) -> PreparedRequest: ...   # never sends
    def with_options(self, *, read_only=..., allow_destructive=..., allow_billing=...,
                     deny_operations=..., timeout=..., max_retries=..., lang=...,
                     paas_namespace=..., strict_models=...) -> "Parspack": ...
    # helpers, section 8
    def wait_for_action(...) -> Action: ...
    def find_vm(...) -> List[VmMatch]: ...
    def resolve_vm(...) -> Any: ...
    def find_zone(...) -> List[ZoneMatch]: ...
    def resolve_zone(...) -> Any: ...
    def upsert_dns_record(...) -> DnsUpsertResult: ...
    def account_overview(...) -> AccountOverview: ...

    def close(self) -> None: ...
    def __enter__(self) -> "Parspack": ...
    def __exit__(self, *exc: object) -> None: ...
```

`AsyncParspack` has the same constructor (with `http_client: Optional[httpx.AsyncClient]`), the same attributes with `Async…` types, `async` methods, `aclose()`, `__aenter__`/`__aexit__`. `request` and the helpers are coroutines; `paginate` and every `*_iter` method are plain functions that return an `AsyncPaginator` (so the safety gate runs at the call site).

Constructor rules:

- `http_client` given: the SDK uses it and never closes it; `proxy` together with `http_client` raises `ConfigError`. Per-request settings (headers, timeout, no redirects) are applied on each request, so the injected client needs no special configuration.
- `http_client` absent: the SDK creates one with `timeout`, `proxy`, `trust_env`, `follow_redirects=False`, and closes it in `close()`.
- `with_options` returns a new client object that shares the transport (and does not own it). It is the way to enable a risky call for one statement:
  `client.with_options(allow_destructive=True).server.vms.delete(vm_id)`.
- Clients are safe to share between threads (sync) and tasks (async): configuration is immutable and there is no per-call state on the object.
- A missing token is not an error at construction. The first request that needs credentials raises `MissingTokenError` naming the sources that were tried.

### 6.2 Resources

```python
client.server.vms.list(per_page=50)                  -> Page[Vm]
client.server.vms.list_iter()                        -> Paginator[Vm]
client.server.vms.get("63e1-971a-654f-6bac")         -> Vm
client.server.vms.create(region="thr1", size="s-1vcpu-1gb", image="ubuntu-24-04")   # billable
client.server.vm_actions.create(vm_id, type="reboot")                               -> Action
client.cdn.zones.list()                              -> Page[Zone]
client.cdn.dns_records.list(zone_uuid="…")           -> Page[DnsRecord]
client.cdn.dns_records.create(zone_uuid, host="www", type="A", ttl=3600, proxy="direct",
                              record={"content": "1.2.3.4"})                        -> Ack
client.hosting.emails.create(host_id, …)             -> Ack
client.paas.applications.list()                      -> Page[Application]
client.domains.list()                                -> Page[Domain]
client.domains.contacts.list()                       -> Page[DomainContact]
```

Generated shape (async source; the sync twin is derived):

```python
class AsyncVmsResource(AsyncAPIResource):
    async def get(self, id: Union[str, int], *, request_options: Optional[RequestOptions] = None) -> Vm:
        """Retrieve an Existing VM. …"""
        return await self._client._execute(
            "server_retrieve_an_existing_vm", {"id": id}, cast_to=Vm, options=request_options)

    def list_iter(self, *, page: Optional[int] = None, per_page: Optional[int] = None,
                  name: Optional[str] = None,
                  request_options: Optional[RequestOptions] = None) -> AsyncPaginator[Vm]:
        return self._client._paginate(
            "server_list_all_vms", {"page": page, "per_page": per_page, "name": name},
            item_type=Vm, options=request_options)
```

- `AsyncAPIResource` holds `_client` only.
- A product class (`AsyncServerProduct`) exposes its namespaces as `functools.cached_property` that import the namespace module on first access; `client.server` is itself a cached property from the generated `_products.py` mixin. Model modules are imported by the resource modules, so nothing of a product is imported until it is used.
- Budget: `import parspack` under 150 ms on CI hardware, checked by a test that runs `python -X importtime` in a subprocess and fails above 400 ms (generous to avoid flakiness).

### 6.3 Return types

| Kind | Sync return | Notes |
|---|---|---|
| object | the model (`Vm`), or `Any` when the spec has no usable schema | `Any` returns are the unwrapped payload (section 7.5) |
| list | `Page[Model]` | first page only; use `*_iter` for everything |
| status | `Ack` | `ok: bool`, `message: Optional[str]`, `code: Optional[Union[str,int]]`, `data: Any`, `raw: Any` |
| none | `None` | |

```python
class Page(Generic[T]):               # plain generic class, not a pydantic model
    items: List[T]
    page: Optional[int];  per_page: Optional[int];  last_page: Optional[int]
    total: Optional[int]; has_next: Optional[bool]   # None = the response did not say
    raw: Any                                         # the full decoded body
    response: APIResponse
    def __iter__(self) -> Iterator[T]: ...           # this page only
    def __len__(self) -> int: ...
    def __getitem__(self, i: int) -> T: ...

class Paginator(Generic[T]):
    def __iter__(self) -> Iterator[T]: ...                         # all items, all pages
    def pages(self, *, max_pages: Optional[int] = None) -> Iterator[Page[T]]: ...
    def to_list(self, *, limit: Optional[int] = None) -> List[T]: ...
    def first(self) -> Optional[T]: ...

class AsyncPaginator(Generic[T]):
    def __aiter__(self) -> AsyncIterator[T]: ...
    def pages(self, *, max_pages: Optional[int] = None) -> AsyncIterator[Page[T]]: ...
    async def to_list(self, *, limit: Optional[int] = None) -> List[T]: ...
    async def first(self) -> Optional[T]: ...
```

Limits live on the paginator, not on the `*_iter` signature, so they can never collide with an API parameter.

### 6.4 Escape hatches

```python
resp = client.request("server_list_all_vms", per_page=5)        # or "server.vms.list"
resp.status_code; resp.headers; resp.request_id; resp.attempts; resp.elapsed
resp.json()        # decoded body, envelope included
resp.data          # unwrapped payload (section 7.5)
resp.parse()       # what the typed method would return
resp.operation     # the Operation, or None for raw calls

client.raw.get("/api/public/v1/sizes", product="server", params={"per_page": 5})
client.raw.post(path, product="cdn", json={...})
client.raw.request("PATCH", path, product="paas", json={...}, headers={...}, timeout=10)
```

`client.request`:

- accepts the catalog id or the SDK path;
- accepts Python names or catalog names for arguments; arguments the operation does not declare are passed through (query string for GET, JSON body otherwise), exactly as core does, so an incomplete spec never blocks a call;
- missing required arguments raise `InvalidRequestError` (a `ParspackError` and a `ValueError`);
- goes through the safety gate, retries, error mapping and logging like a typed method.

`client.raw`:

- needs `product=` (uses that product's base URL and credentials), or an absolute URL whose origin equals one of the configured product base URLs. Any other host raises `InvalidRequestError`: the token is never sent to an unknown origin.
- Safety: the `(method, path)` is matched against the registry (path templates compiled to regexes, per product). A match uses that operation's classification, argument gate included. No match: GET is allowed; any other method is blocked by `read_only`; DELETE needs `allow_destructive`; `deny_operations` cannot match (there is no id), which the docs state.
- No retries except on connection errors, because idempotency is unknown.

`client.prepare(operation_id, **params)` returns the `PreparedRequest` (`method`, `url`, `headers` with credentials replaced by `[REDACTED]`, `json`, `risk`) without sending and without gating. It is used by the docs and by tests.

```python
class RequestOptions(TypedDict, total=False):
    timeout: Union[float, httpx.Timeout]
    max_retries: int
    extra_headers: Mapping[str, str]
    extra_query: Mapping[str, Any]
    extra_body: Mapping[str, Any]
    idempotent: bool            # True lets a POST be retried like a PUT; the caller vouches for it
```

### 6.5 The operation catalog

```python
@dataclass(frozen=True)
class Operation:
    id: str;  sdk_path: str;  product: str;  tag: str
    method: str;  path: str;  server: str;  summary: str
    params: Tuple[Param, ...];  mirrors: Tuple[Mirror, ...]
    read_only: bool;  destructive: bool;  billable: bool
    arg_gate: Optional[ArgGate];  deprecated: bool
    pagination: Optional[Pagination];  shape: ResponseShape
    accepts_api_key: Optional[str]          # header name ("x-api-key") or None
```

`parspack.OPERATIONS` and `client.operations` expose it read-only. Agents and tests use it to answer "what would this call do" without calling it.

### 6.6 Exports of `parspack`

`Parspack`, `AsyncParspack`, `APIResponse`, `Page`, `Paginator`, `AsyncPaginator`, `Ack`, `Operation`, `OPERATIONS`, `RequestOptions`, `ClientConfig`, `__version__`, and every exception of section 7.4.

---

## 7. Runtime behaviour

### 7.1 Building a request (`_request.py`, pure)

Port of core's `buildRequest`. Input: `Operation`, the argument dict, `ClientConfig`, `RequestOptions`. Steps:

1. Drop arguments whose value is `None`.
2. Required check (typed methods cannot miss one; `client.request` can): raise `InvalidRequestError("Missing required argument(s): …")`.
3. Path: each `{wire}` is replaced by `quote(str(value).strip(), safe="")`. A value that is not `str` or `int`, or is empty, `.` or `..`, raises `InvalidRequestError`.
4. Query (`in: query`, plus undeclared arguments of a GET, plus `extra_query`), Laravel encoding:
   - list → repeat with `key[]`
   - dict → `key[sub]`, recursively
   - bool → `1` / `0`
   - everything else → `str(value)`
5. Body (`in: body`, plus undeclared arguments of a non-GET, plus `extra_body`): a JSON object keyed by wire name.
6. Mirrors (non-GET only): for each `{body, path, type}` whose body key is absent, copy the path argument; coerce a numeric string to a number when `type` is `integer` or `number`, a number to a string when `type` is `string`.
7. Headers, in this order: `Accept: application/json`; `Accept-Language: <lang>`; `User-Agent`; declared header parameters (`namespace`: the argument, else `config.paas_namespace`); credentials (section 7.8); `extra_headers` (which cannot override `Authorization` or `x-api-key`; trying raises `InvalidRequestError`).
8. Body presence: GET never has one. POST, PUT, PATCH always send a JSON object (`{}` when empty) with `Content-Type: application/json`. DELETE sends one only when it has at least one field.
9. URL: `base_url(product) + path + "?" + query`. `base_url` is `config.base_urls[product]` or the operation's `server`, without a trailing slash.

`User-Agent`: `[<user_agent> ]parspack-python/<version> python/<major.minor> httpx/<version>`.

### 7.2 The execute loop (`_async/transport.py`)

```
op = registry[operation_id]
gate(op, args, config)                          # section 7.7, raises SafetyError
req = build_request(op, args, config, options)  # raises MissingTokenError / InvalidRequestError
if op.deprecated: warnings.warn(DeprecationWarning)
for attempt in 0..:
    log request (redacted)
    try:    resp = await http.send(req, follow_redirects=False, timeout=…)
    except httpx.TimeoutException / httpx.TransportError as exc:
        delay = policy.on_exception(op, exc, attempt)
        if delay is None: raise APITimeoutError / APIConnectionError from exc
        await sleep(delay); continue
    log response
    if resp.is_success: return APIResponse(...)           # 2xx
    delay = policy.on_status(op, resp.status_code, retry_after, attempt)
    if delay is not None: await sleep(delay); continue
    raise error_from_response(op, resp, attempts=attempt + 1)
```

The loop is about 40 lines; everything it calls is in the pure core. `sleep` and the clock are injectable through private constructor arguments (`_sleep`, `_now`) for tests.

### 7.3 Retries (`_retry.py`)

Defaults: `max_retries=3` (up to 4 attempts), `retry_base_delay=0.5`, `retry_max_delay=30`. Same rules as core's `isRetryable`, plus connection errors, which core does not retry.

| Condition | read-only GET | PUT, DELETE | POST, PATCH, mutating GET | billable (any method) |
|---|---|---|---|---|
| 429 | retry | retry | no | no |
| 503 | retry | retry | no | no |
| 502, 504 | retry | no (the request may have been applied) | no | no |
| `httpx.ConnectError`, `httpx.ConnectTimeout` (nothing was sent) | retry | retry | retry | retry |
| other timeouts and transport errors | retry | no | no | no |
| any other status | no | no | no | no |

`RequestOptions.idempotent=True` moves a POST or PATCH into the PUT column; it never applies to billable operations.

Delay: `Retry-After` when present (seconds or HTTP date), otherwise `ceiling/2 + random() * ceiling/2` with `ceiling = min(retry_max_delay, retry_base_delay * 2**attempt)`. When `Retry-After` exceeds `retry_max_delay` the call is not retried and `RateLimitError.retry_after` carries the value.

Timeout default: `httpx.Timeout(30.0, connect=10.0)`.

### 7.4 Errors (`_errors.py`)

```
ParspackError
├── ConfigError                     bad option, unreadable CLI config file
│   └── MissingTokenError           no credentials for the product
├── InvalidRequestError (also ValueError)   bad arguments, detected before sending
├── SafetyError                     blocked by a safety option; nothing was sent
├── APIConnectionError              no HTTP response
│   └── APITimeoutError
├── APIError                        an HTTP response that is not 2xx
│   ├── BadRequestError             400
│   ├── AuthenticationError         401
│   ├── PermissionDeniedError       403
│   │   └── PlanLimitError          403 from CDN, "service hasn't access to this action"
│   ├── NotFoundError               404
│   ├── ConflictError               409
│   ├── ValidationError             422        (.errors)
│   ├── RateLimitError              429        (.retry_after)
│   └── ServerError                 500–599
├── ResponseValidationError         strict_models=True and a response did not fit its model
├── ActionFailedError               wait_for_action: the action ended in an error state (.action)
├── WaitTimeoutError                wait_for_action: still pending (.action)
├── LookupFailedError               resolve_*: nothing matched
│   └── AmbiguousMatchError         resolve_*: several matched (.candidates)
└── PartialFailureError             upsert_dns_record: a later step failed (.result, __cause__)
```

`parspack.ValidationError` is the API's 422 and is unrelated to `pydantic.ValidationError`; the docs say so next to the class.

`APIError` attributes:

| Attribute | Content |
|---|---|
| `status` | HTTP status (int) |
| `body` | decoded JSON, or the text, or `None` when empty; credentials scrubbed |
| `message` | the API's message (`body["message"]`, else `body["error"]`, else the reason phrase) |
| `code` | machine code when the API gives one: `id` (cserver), `response_code` (SSL), `error_code` (gateway), `code` when it is a string (chost) |
| `request_id` | first of the response headers `x-request-id`, `x-correlation-id`, `request-id`, `x-ray-id`, `cf-ray`; `None` otherwise (the spec documents none) |
| `hint` | what to do next (table below) |
| `operation_id`, `sdk_path`, `method`, `url` | what was called; `url` without the query string |
| `headers` | response headers (`httpx.Headers`) |
| `attempts` | number of HTTP attempts |

`str(error)` is `"<operation id>: HTTP <status> <message> (<hint>)"`. The exception does not keep the `httpx.Request` (it holds the token); it is picklable.

Mapping, in order (first match wins):

| # | Condition | Class | Hint |
|---|---|---|---|
| 1 | body is an object with `id == "too_many_requests"` (any status; cserver documents it under 422) | `RateLimitError` | as 429 |
| 2 | 400 | `BadRequestError` | Check argument names and types against the method signature. |
| 3 | 401 | `AuthenticationError` | The token is missing, invalid or expired, or the request IP is not on the token's allowlist. Check `PARSPACK_API_TOKEN` or the profile; create a new token in the Parspack panel if needed. For CDN, "Token has not access to this action" means the token lacks this route's permission. |
| 4 | 403, product `cdn`, message matches `/hasn'?t access to this action/i` | `PlanLimitError` | Not available on this zone's CDN plan (common on the free plan for logs, ModSecurity and antivirus). Upgrade the plan; this is not a token problem. |
| 5 | 403 | `PermissionDeniedError` | The token lacks the permission for this route, the product is not active on this account, or the request IP is not on the allowlist. |
| 6 | 404 | `NotFoundError` | An id in the path does not exist or belongs to another account. List the resources first, or use `find_vm` / `find_zone`. |
| 7 | 405 | `APIError` | The API does not accept this method on this path; the vendored spec may be out of date. |
| 8 | 409 | `ConflictError` | The resource is in a state that does not allow this (for example an action is still running). Wait and retry. |
| 9 | 422 | `ValidationError` | Fix the listed fields. |
| 10 | 424 | `APIError` | The CDN DNS backend failed to apply the change. Retry later. |
| 11 | 429 | `RateLimitError` | Rate limited. Wait `retry_after` seconds; avoid tight loops. |
| 12 | 460 | `APIError` | PaaS: GitHub is not authorised for this account. Connect GitHub in the panel. |
| 13 | 300–399 | `APIError` | Redirect to `<Location>` not followed. |
| 14 | 500 | `ServerError` | Server error. The request may be invalid in a way the API does not report; check the arguments, then retry later. |
| 15 | 502, 503, 504, other 5xx | `ServerError` | The API is temporarily unavailable. Retry later. |
| 16 | anything else | `APIError` | none |

`ValidationError.errors: Dict[str, List[str]]` is normalised from the body's `errors`:

- object of `field: [messages]` → as is (messages coerced to `str`);
- object of `field: "message"` or `field: {"message": …}` (PaaS `Error`) → one-element lists;
- list of strings → `{"_": [...]}`;
- absent or empty → `{}`.

`RateLimitError.retry_after: Optional[float]` in seconds.

HTTP 2xx never raises, whatever the envelope says. Two documented cases return success with a warning inside the payload (`cdn.orders.create` with `status: "payment_pending"`, SSL lists with an empty `data`); the docs show how to read them. `Ack.ok` reflects the envelope (`success` is true, or `status` is `"success"`/true, or no flag at all).

### 7.5 Parsing responses (`_response.py`, `_models.py`)

Decoding: empty body → `None`; JSON → decoded; otherwise the text. A `text/plain` body that parses as JSON is treated as JSON (the chost order endpoints).

Unwrapping, by the operation's shape:

- `object` with `path`: follow the path; when a segment is missing, fall back to `unwrap(body)`.
- `list` with `path`: follow the path; when it is missing or not an array, fall back to `extract_list(body)`; when that finds nothing, `items = []` and the body stays available as `Page.raw`.
- `status`: build `Ack` from the envelope; `Ack.data` is `unwrap(body)` when the body carries more than the envelope.
- `none`: `None` (a body, if any, is ignored).
- `unknown`: `unwrap(body)`.

`unwrap(body)` (the CLI's rule): if `body["data"]` is a dict or a list, return it; else if exactly one key is not an envelope key and its value is a dict or list, return that value; else the body. Envelope keys: `success, status, message, code, links, meta, errors, error_code`.

`extract_list(body)` (core's rule): a top-level array; `body.data` when it is an array; `body.data.data`; the single array inside `body.data`; the single top-level array that is not `errors` or `links`.

Models:

```python
class ParspackModel(pydantic.BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True, defer_build=True,
                              coerce_numbers_to_str=True, arbitrary_types_allowed=False)
```

`parse_lenient(model, data, *, strict, where)`:

1. `model.model_validate(data)`. This is the normal path.
2. On `pydantic.ValidationError`: if `strict`, raise `ResponseValidationError` (message names the operation and the failing locations). Otherwise build the object without failing: for each declared field, validate its value alone with a cached `TypeAdapter`; a value that validates is used, a value that does not is kept as received; nested models and lists of models recurse; then `model.model_construct(**values)` (extras included). Log one WARNING per `(model, field)` per process: `response did not match the spec-derived model: Vm.size.price_monthly (expected int)`.
3. `data` that is not a dict where a model is expected is returned as is.

So a wrong schema costs one log line, never an exception. `strict_models=True` exists for the SDK's own tests and for users who prefer to fail.

### 7.6 Pagination (`_pagination.py`)

`page_info(body) -> PageInfo(has_next, total, current, last, per_page)`, checked on the body and then on `body["data"]` when that is a dict (first object that yields something wins):

| Order | Signal | `has_next` |
|---|---|---|
| 1 | `meta.current_page` and `meta.last_page` (CDN, chost; also directly on the object for a Laravel paginator: SSL `data.current_page`, `data.last_page`) | `current < last` |
| 2 | `links.pages` (cserver) | `bool(links.pages.next)` |
| 3 | `links.next` present (chost domain list) | `bool(links.next)` |
| 4 | `next_page_url` present (Laravel) | `bool(next_page_url)` |
| 5 | only `meta.total` / `total` | unknown |

Paginator loop (port of core's `listAll`, without its page cap):

```
page_arg = op.pagination.page if declared else "page"
per_arg  = op.pagination.per_page if declared else None
page = args.get(page_arg) or 1
loop:
    resp = execute(op, {**args, page_arg: page}) if (declared or page > 1) else execute(op, args)
    items = extract by shape (section 7.5)
    yield Page
    if not items: stop
    if items == previous page's items: stop          # the API ignores the page parameter
    info = page_info(body)
    more = info.has_next                      if info.has_next is not None
      else (seen < info.total)                if info.total is not None and declared
      else (len(items) >= args[per_arg])      if per_arg and args.get(per_arg)
      else declared                           # declared but no signal: go on until an empty page
    if not more: stop
    page += 1
```

Consequences:

- Operations the spec does not mark as paginated still continue when the response itself says there is another page (rule `has_next`). `hosting.addon_domains.list` is such a case.
- An undeclared operation with no paging signal makes exactly one request.
- `max_pages` and `limit` stop early. There is no default cap; the duplicate-page check prevents endless loops.
- A failure on a later page raises the error; pages already yielded stay with the caller.
- `Page.has_next`, `total`, `last_page`, `page`, `per_page` come from `PageInfo`.

### 7.7 Safety (`_safety.py`)

Same semantics as core's gating and the CLI: the default client reads and performs ordinary writes; destructive and billable calls need an explicit option.

| Option | Default | Effect |
|---|---|---|
| `read_only` | `False` | `True`: only side-effect-free GET operations (`Operation.read_only`). The 6 mutating GETs are blocked too. |
| `allow_destructive` | `False` | `False`: the 71 destructive operations and destructive argument values raise. |
| `allow_billing` | `False` | `False`: the 31 billable operations and billable argument values raise. |
| `deny_operations` | `[]` | names or globs (`*`, `?`), case-insensitive, matched against the operation id and against the SDK path; always wins. |
| `products` | all | operations of other products raise. |

`gate(op, args, config)`, first failure raises `SafetyError`:

1. deny list → reason `denied`
2. product not enabled → `product_disabled`
3. `read_only` and not `op.read_only` → `read_only`
4. `risk.destructive` and not `allow_destructive` → `destructive`
5. `risk.billable` and not `allow_billing` → `billable`

`call_risk(op, args)`: the operation's flags, plus the argument gate: when `op.arg_gate` exists and `str(args[arg]).strip().lower()` is in its `destructive` (or `billable`) list, that flag is set. Gates today:

- `server_initiate_a_vm_action`, argument `type`: destructive `power_off, restore, rebuild, password_reset, disable_backups`; billable `enable_backups, resize, snapshot, change_backup_policy`.
- `server_initiate_a_reserved_ip_action`, argument `type`: destructive `unassign`.

`SafetyError` attributes: `operation_id`, `sdk_path`, `reason`, `risk` (`{"read_only", "destructive", "billable"}` booleans), and a message that names the option to set, for example:
`server_destroy_an_existing_vm is destructive and was not sent. Pass allow_destructive=True to the client, or use client.with_options(allow_destructive=True) for this call.`

Deny patterns must match `^[a-z0-9_.*?]+$` (after lower-casing); anything else raises `ConfigError` at construction.

Environment interaction (when `trust_env=True`). The environment may tighten the client freely and may loosen it only when the code did not decide:

| Setting | Resolution |
|---|---|
| `read_only` | `True` if the argument is `True` or `PARSPACK_READ_ONLY` is true |
| `deny_operations` | union of the argument and `PARSPACK_DENY_OPERATIONS` |
| `products` | intersection of the argument (if given) and `PARSPACK_PRODUCTS` (if set) |
| `allow_destructive` | the argument when it is not `None`; else `PARSPACK_ALLOW_DESTRUCTIVE`; else `False` |
| `allow_billing` | the argument when it is not `None`; else `PARSPACK_ALLOW_BILLING`; else `False` |

Boolean env values: `true, 1, yes, on` / `false, 0, no, off, ""` (case-insensitive); anything else raises `ConfigError`.

The gate runs before credentials are resolved and before any I/O, in typed methods, `request`, `paginate`, `*_iter` (at call time), `raw` and helpers.

### 7.8 Credentials and configuration (`_config.py`)

Token resolution, first hit wins:

1. the `token` argument;
2. `PARSPACK_API_TOKEN`;
3. the CLI config file: profile `profile` argument, else `PARSPACK_PROFILE`, else the file's `active`, else `default`.

Steps 2 and 3 are skipped when `trust_env=False`. Every token is cleaned as the CLI does: strip, drop a leading `Bearer ` (case-insensitive).

CLI config file (read-only compatibility with `parspack-cli`):

- Path: `$PARSPACK_CONFIG_DIR/config.json` when set; else on Windows `%APPDATA%\parspack\config.json` (`~\AppData\Roaming` when `APPDATA` is unset); else `$XDG_CONFIG_HOME/parspack/config.json` (default `~/.config/parspack/config.json`), macOS included.
- Format: `{"active": "name", "profiles": {"name": {"token": "...", "products": [...], "saved_at": "..."}}}`. Only `token` is used. Entries without a string `token` are ignored.
- The file is read lazily, once, only when steps 1 and 2 gave nothing. A missing file is not an error. A file that exists but is not valid JSON raises `ConfigError` (with the path, without content). A named `profile` that does not exist raises `ConfigError` listing the profile names.
- The SDK never writes this file.

Per-request credentials (core's `authHeaders` order), for an operation of product P:

1. `product_tokens[P]` or `PARSPACK_<P>_TOKEN` → `Authorization: Bearer …`
2. PaaS only: `paas_api_key` or `PARSPACK_PAAS_API_KEY` → `x-api-key: …`
3. the shared token → `Authorization: Bearer …`
4. none → `MissingTokenError("No credentials for the <P> API. Pass token=…, set PARSPACK_API_TOKEN, or run `parspack login`.")`

Other environment variables (only with `trust_env=True`, only when the argument is `None`): `PARSPACK_BASE_URL_<PRODUCT>` (must be http or https), `PARSPACK_LANG`, `PARSPACK_TIMEOUT_MS`, `PARSPACK_MAX_RETRIES`, `PARSPACK_PAAS_NAMESPACE`. Arguments always win over these.

`ClientConfig` is a frozen dataclass holding the resolved values. Its `repr`, and `repr(client)`, show tokens as the CLI's mask (`abcd…wxyz`, at most 4 + 4 characters; short tokens fully starred).

### 7.9 Logging and redaction (`_logging.py`)

- Logger name `parspack`. The library adds a `NullHandler` and nothing else.
- DEBUG: `→ <operation id> <METHOD> <url>` with the body; `← <operation id> HTTP <status> in <ms> ms (<bytes> bytes)`.
- INFO: `retrying <operation id> after HTTP <status> in <s> s (attempt i/n)`.
- WARNING: lenient-parse mismatches (section 7.5), deprecated operations.

Redaction is applied to every log message and to every exception message and `body`:

1. `redact(text, secrets)`: every credential the client holds (4+ characters) is replaced by `[REDACTED]`.
2. `redact_body(value)`: in logged request bodies, values of keys matching `pass(word|wd|phrase)?$|secret|token|private_?key|api_?key` (case-insensitive) become `[REDACTED]`.
3. Headers are never logged except `Accept-Language` and `namespace`.

The token never appears in `repr`, logs, exception text, `PreparedRequest` or pickles of exceptions. Tests assert this with a sentinel token (section 9.2).

---

## 8. Helpers

Hand-written in `_async/helpers.py` (sync derived), using only public operations, so every call goes through the gate, retries and logging. Pure logic (matching, ranking, DNS diffing) is in `_helpers_core.py` and is ported from `packages/core/src/curated.ts` and `resolve.ts`; behaviour must match those files.

| Helper | Signature | Behaviour |
|---|---|---|
| `wait_for_action` | `(action_id, *, vm_id=None, reserved_ip=None, timeout=300.0, poll_interval=5.0, on_poll=None) -> Action` | Polls `server_retrieve_an_action` (or the VM / reserved-IP variant; passing both raises `InvalidRequestError`). Done: `completed, complete, success, succeeded, successful, done, finished`. Failed: `errored, error, failed, failure, canceled, cancelled, aborted, timeout` → `ActionFailedError`. Deadline → `WaitTimeoutError`. `timeout` is clamped to 1–3600 s, `poll_interval` to 1–120 s. `on_poll(status, waited_seconds)`. |
| `find_vm` | `(query, *, max_pages=20) -> List[VmMatch]` | Lists VMs (`per_page=100`), matches by id, IP (v4/v6), exact name, partial name; when nothing matched and the query looks like an IP, also checks reserved IPs. Ordered `id, ip, name, reserved_ip, name_partial`. |
| `resolve_vm` | `(query) -> Vm` | A value shaped like a VM id (`^(?:[0-9a-f]{4}(?:-[0-9a-f]{4}){3}\|\d+)$`) is fetched directly. Otherwise `find_vm`: exactly one non-partial match, else `AmbiguousMatchError` (with candidates) or `LookupFailedError`. |
| `find_zone` | `(query) -> List[ZoneMatch]` | Lists CDN zones; `query` may be a uuid, domain, subdomain or URL (normalised: lower-case, scheme, path, port and trailing dot removed). Match kinds `uuid, domain, parent_zone, partial`; ordered by kind, then longest domain. |
| `resolve_zone` | `(query) -> Zone` | A uuid is returned without listing. Otherwise the best non-partial match; a subdomain resolves to its parent zone, the most specific one winning. |
| `upsert_dns_record` | `(zone, host, type, *, content=None, records=None, ttl=None, proxy=None, mode="replace") -> DnsUpsertResult` | See below. |
| `account_overview` | `(*, products=None, max_items=50) -> AccountOverview` | One list call per product (the probes below), concurrently in async and sequentially in sync. A product that fails is reported with its error and HTTP status; the others are complete. Never raises for a per-product API error. |

Overview probes (from core's `PROBES`): `server_list_all_vms {per_page:100}`, `cdn_get_service_list`, `ssl_list_all_ssl_orders {per_page:100}`, `domain_list_domains {perpage:100}`, `hosting_retrieve_client_hosts`, `paas_list_applications` (count = rows whose `metadata.name == metadata.applicationName`, or all rows when none).

`upsert_dns_record` (port of core's `upsertDnsRecord`):

1. Validate locally: `type` in `A, CNAME, NS, MX, TXT, SRV, CAA`; `ttl` and `proxy` against core's `DNS_TTLS` and `DNS_PROXY` lists; one of `content` / `records` given. Violations raise `InvalidRequestError`.
2. Resolve the zone (`resolve_zone`).
3. List current records (`cdn_index_dns_record`); find the entry with the same normalised host (`""` and trailing dot → `@`) and type.
4. No entry: `cdn_store_dns_record` once per record → action `created`.
5. `mode="append"`: add only missing contents (compared without trailing dot); update first when `ttl` or `proxy` changed → `appended`, `updated` or `unchanged`.
6. `mode="replace"`: identical set and settings → `unchanged`. Fewer desired than existing: the extras must be deleted with `cdn_delete_dns_record`, which is destructive; when `allow_destructive` is off, raise `SafetyError` before any write, with a message that names the records and suggests `mode="append"`. Otherwise delete extras, then update → `replaced`. More or equal: update the first N, store the rest → `updated`.
7. A failing step after at least one successful write raises `PartialFailureError` (`.result` holds the steps done; `__cause__` is the `APIError`).

Result types (pydantic models in `parspack.types.shared`): `Action` (`id, status, type, started_at, completed_at, resource_id, resource_type, region`), `VmMatch(match, vm)`, `ZoneMatch(match, zone)`, `DnsUpsertResult(action, zone_uuid, host, type, ttl, proxy, records, previous_records, steps)`, `AccountOverview(summary, products: Dict[str, ProductOverview])`, `ProductOverview(status: "ok"|"error"|"skipped", count, items, more_pages, error, http_status)`. `items` are the compact summaries of core's `vmSummary`, `zoneSummary`, `hostSummary`, `paasAppSummary` and the inline SSL/domain summaries.

Small extras in `parspack.types.shared`: `RuleItem` (TypedDict: `field`, `operation`, `value`), and the constant `COUNTRY_IRAN = 105`.

---

## 9. Testing

### 9.1 Layout

```
tests/
├── conftest.py                  sentinel token, env isolation, fake API fixture, no-network guard
├── fake_api.py                  respx router built from the registry + examples.json
├── generated/                   GENERATED: cases.json, examples.json
├── fixtures/live/               hand-kept realistic bodies (sanitised): vm_list, cdn_zones, dns_records,
│                                ddos_settings, ssl_orders, sizes, regions, hosts, paas_apps, domains
├── unit/
│   ├── test_request.py  test_query_encoding.py  test_retry.py  test_errors.py
│   ├── test_response.py  test_pagination.py  test_safety.py  test_config.py  test_profiles.py
│   ├── test_models.py  test_logging.py  test_raw.py  test_client.py  test_helpers_core.py
├── codegen/
│   ├── test_naming.py  test_shapes.py  test_params.py  test_models_gen.py  test_unasync.py
│   └── test_up_to_date.py
├── operations/
│   ├── test_operations_sync.py  test_operations_async.py  test_examples_parse.py
├── helpers/                     wait, find, resolve, upsert, overview (sync + async)
├── parity/test_async_parity.py
├── docs/test_docs_examples.py  test_docs_bilingual.py
├── packaging/test_import_time.py  test_public_api.py
└── live/                        opt-in, read-only
```

Rules: no test touches the network unless marked `live` (an autouse fixture installs a `respx` router with `assert_all_mocked=True`); every test runs with a clean environment (`monkeypatch` removes all `PARSPACK_*` variables and points `PARSPACK_CONFIG_DIR` at a temp dir); the token in tests is `tok_SENTINEL_0123456789abcdef`.

### 9.2 Unit tests (what each file must prove)

| Area | Cases |
|---|---|
| request | path quoting (`/`, spaces, unicode), rejection of empty / `.` / `..` / non-scalar path values; POST and PUT send `{}`; DELETE without fields sends no body, with fields sends JSON; GET never sends a body; mirrors copied and coerced; undeclared arguments pass through; `namespace` header from argument and from `paas_namespace`; `extra_*` options; `Authorization` cannot be overridden; header set (`Accept`, `Accept-Language`, `User-Agent`) |
| query encoding | lists `k[]`, nested dicts `k[a][b]`, booleans `1`/`0`, `None` dropped, order preserved |
| retry | every cell of the table in 7.3; `Retry-After` seconds and HTTP date; `Retry-After` above the cap is not retried; jitter bounds with an injected RNG; attempt count; `idempotent=True`; billable never retried on status |
| errors | every row of the mapping table, with the real error bodies of each envelope family from section 2.3; `ValidationError.errors` for the four body forms; `PlanLimitError` only for CDN + message; `code` extraction per family; `request_id` from each header; hints present; exceptions pickle and do not contain the sentinel token |
| response | `unwrap` and `extract_list` on each family; fallback when the shape path is missing; `text/plain` JSON; empty body; `Ack.ok` per family |
| pagination | the three styles of the brief plus the two extra: cserver `links.pages`, CDN `meta`, CDN nested `data.records` + `data.meta`, chost `links` + `meta` with `perpage`, SSL Laravel paginator; undeclared operation with a paging signal continues, without one stops after one request; empty page stops; duplicate page stops; `max_pages`, `limit`, `first`, `to_list`; error on page 2 |
| safety | defaults (a plain write passes, a destructive one and a billable one raise before any request: `respx` records zero calls); each option; gate order; deny globs on id and on SDK path; argument gates for every listed value, case and whitespace variants; mutating GETs under `read_only`; env tightening and loosening rules; `with_options`; `products` |
| config, profiles | token precedence; `Bearer ` prefix stripped; per-product tokens and PaaS API key order; config path on Windows, Linux, macOS (parametrised with fake env and home); `active` and `PARSPACK_PROFILE`; missing file; invalid JSON; unknown profile; `trust_env=False`; file is not read when a token is given (asserted with a file that would raise) |
| models | `parse_lenient` fast path; mismatch keeps the raw value, logs once, does not raise; `strict_models=True` raises `ResponseValidationError`; extras kept; aliases; numeric-key maps |
| logging | sentinel token absent from all records at DEBUG across a request, a retry and an error; secret-looking body keys masked; `repr(client)` and `repr(config)` masked |
| raw | origin check; classification by registry match (billable POST to `/api/public/v1/vms` on `server` is blocked); unknown DELETE needs `allow_destructive`; `read_only` |
| client | context managers; injected client is not closed, owned client is; `proxy` + `http_client` conflict; redirects not followed (302 → `APIError`) |

### 9.3 Generated operation tests (490 cases, twice)

`codegen/cases.py` writes two files:

`tests/generated/cases.json`, one entry per operation:

```json
{"id": "cdn_store_dns_record", "sdk_path": "cdn.dns_records.create",
 "args": {"zone_uuid": "zone-uuid-1", "host": "h", "type": "A", "ttl": 1, "proxy": "direct", "record": {}},
 "expect": {"method": "POST", "url": "https://my.parspack.com/cdnapi/external/api/v2/zones/zone-uuid-1/dns-records",
            "query": [], "json": {"host": "h", "type": "A", "ttl": 1, "proxy": "direct", "record": {}}},
 "risk": {"read_only": false, "destructive": false, "billable": false},
 "returns": "ack"}
```

- `args`: every path parameter (value `<name>-1` for strings, `1` for integers), every required parameter, and up to two optional query parameters; values from the schema (first enum value that is not gated, else by type: `"s"`, `1`, `True`, `[]`, `{}`).
- `expect` is computed by an independent 30-line URL and body builder inside `codegen/cases.py`. It must not import `parspack`. That independence is what makes these tests a cross-check instead of a tautology.

`tests/generated/examples.json`: the success example body of every operation (the schema's `example`, else a skeleton built from the schema as core's `skeleton` does; `null` for 204).

`tests/operations/test_operations_sync.py`, parametrised by case id:

1. Build a client with `allow_destructive=True, allow_billing=True, strict_models=True`.
2. Mock the exact URL with the example body.
3. Call `attrgetter(sdk_path)(client)(**args)`.
4. Assert method, URL, query pairs, JSON body, `Accept`, `Authorization`, absence of a body where expected.
5. Assert the return type matches `returns` (`model:<Name>`, `page:<Name>`, `ack`, `none`, `any`).
6. For operations with an `_iter` twin: call it and consume it; assert the first request equals the plain call's.
7. With a default client: assert the call raises `SafetyError` exactly when `risk` says destructive or billable, and that no request was sent.

`test_operations_async.py` runs the same cases on `AsyncParspack`. `test_examples_parse.py` asserts that every example parses into its model with `strict_models=True` and no lenient-fallback warning: the generated models and the spec's own examples must agree.

Total: 490 × 2 request tests + 490 parse tests, a few seconds with `respx`.

### 9.4 Codegen tests

- `test_naming.py`: the 26 worked examples of section 5.6 as explicit assertions; the whole of `names.lock.json` equals the algorithm's output; no collisions; `sing`, `strip_entity`, `root_path` unit cases; collision fallback on a synthetic namespace; lock behaviour (rename detected, alias emitted).
- `test_shapes.py`: each grammar form; an unknown form fails; overrides applied; a stale override fails.
- `test_params.py`: `py_name` table; type expressions for every row of the table in 5.4; mirrors hidden; signature order.
- `test_models_gen.py`: merge rule; map detection; aliasing; `oneOf` merge.
- `test_unasync.py`: each rewrite rule; idempotence; strings untouched.
- `test_up_to_date.py`: runs `python -m codegen --check` (also a CI step).

### 9.5 Model tests against realistic fixtures

`tests/fixtures/live/*.json` hold sanitised bodies captured during the live read-only tests of the monorepo (VM list, CDN zones, DNS records, DDoS settings, SSL orders, sizes, regions, hosts, PaaS applications, domains). Ids, IPs and domains are replaced by documentation values. Tests parse each with the matching model in lenient mode and assert the fields the helpers rely on (`Vm.networks.v4[].ip_address`, `Zone.uuid`, `Zone.target_domain`, `DnsRecord.records[].content`, …). A second, non-failing run in strict mode writes the mismatches to the test report; they feed `overrides.toml [fields]`.

If the captures are not at hand when implementing, build the fixtures from the spec examples and mark the file with `"source": "spec-example"`; replace them after the first live run.

### 9.6 Async parity

`tests/parity/test_async_parity.py`:

- the sets of public methods (with signatures, ignoring `async`) of every sync and async resource class are equal;
- for each helper and for the paginator, the sync and async versions produce the same sequence of HTTP requests and equal results against the fake API;
- `tests/helpers/` run every scenario in both modes through one parametrised fixture.

### 9.7 Live suite (opt-in)

`pytest -m live`, skipped unless `PARSPACK_LIVE_TOKEN` is set. The client is built with `read_only=True` and `trust_env=False`; a session-scoped assertion checks that every request made was a GET. It calls `account_overview`, the six probes, `server.sizes/regions/images`, and for the first CDN zone `dns_records.list`, `firewall.get_ddos_action`; it accepts `PermissionDeniedError` and `PlanLimitError` as valid outcomes (products the account lacks). It prints a spec-drift report (lenient-parse mismatches). It never runs in CI by default; a manually dispatched workflow can run it with a repository secret.

### 9.8 Docs examples

`pytest-examples` collects every fenced `python` block of `README.md`, `README.fa.md` and `docs/**/*.md`:

- lint check (ruff) on every block;
- run every block against the fake API with the sentinel token in `PARSPACK_API_TOKEN`; blocks tagged `test="skip"` are only linted (used for snippets that need real resources);
- `test_docs_bilingual.py`: each page under `docs/fa` has the same sequence of code blocks, byte for byte, as its `docs/en` twin, and so do the two READMEs. Persian pages cannot drift from the English ones in code.

### 9.9 Coverage

`pytest --cov=parspack --cov-branch`, `fail_under = 90`. Generated resources count (the operation tests execute every one). Excluded: `if TYPE_CHECKING`, `raise NotImplementedError`, `_sync/` hand-derived twins are measured like any file.

---

## 10. Tooling, project layout, Python versions

### 10.1 Python versions

Minimum: **3.9**. `requires-python = ">=3.9"`. Tested: 3.9, 3.10, 3.11, 3.12, 3.13 and 3.14.

Why 3.9 and not higher:

- Automation targets run on distribution Pythons. RHEL 9 and its clones ship 3.9 as the platform Python, and Ansible controllers on them use it. That audience is named in the brief.
- The cost is small and contained in the generator: generated code uses `Optional`, `Union`, `List`, `Dict` from `typing` (pydantic evaluates annotations at runtime, so `X | None` is not usable on 3.9), and `typing_extensions` supplies `TypedDict`, `Required`, `NotRequired`, `Literal`. Hand-written code uses `from __future__ import annotations`.

Why 3.14 is in the matrix although the brief says 3.9–3.13: it is the current release in December 2026 and the interpreter on the development machine (3.14.9), so it is tested first, not last.

If, at implementation time, a runtime dependency no longer publishes wheels for 3.9, the declared ranges below still resolve to older compatible releases on that interpreter. If a dev tool has dropped 3.9, give it an environment marker in the dev group; as a last resort run lint, types and docs on 3.13 only and keep 3.9 for the test job.

### 10.2 `pyproject.toml` (decisions)

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "parspack"
dynamic = ["version"]
description = "Unofficial, typed Python SDK for the Parspack public APIs (Cloud Server, CDN, SSL, Domains, Hosting, PaaS)."
readme = "README.md"
license = "MIT"
requires-python = ">=3.9"
dependencies = [
  "httpx>=0.27,<1",
  "pydantic>=2.6,<3",
  "typing-extensions>=4.7",
]
classifiers = ["Typing :: Typed", "Framework :: Pydantic :: 2", "Programming Language :: Python :: 3.9", "…3.14"]

[project.urls]
Homepage = "https://github.com/nazarisina/parspack-python"
Documentation = "https://nazarisina.github.io/parspack-python/"

[tool.hatch.version]
path = "src/parspack/_version.py"

[tool.hatch.build.targets.wheel]
packages = ["src/parspack"]

[tool.hatch.build.targets.sdist]
include = ["src", "spec", "codegen", "scripts", "tests", "README.md", "README.fa.md", "LICENSE", "CHANGELOG.md"]

[dependency-groups]
dev = ["pytest", "pytest-asyncio", "respx", "pytest-cov", "pytest-examples",
       "mypy", "ruff==<pin>", "pyyaml", "types-PyYAML", "jinja2", "tomli; python_version < '3.11'"]
docs = ["mkdocs-material", "mkdocstrings[python]", "mkdocs-static-i18n"]

[tool.ruff]
target-version = "py39"
line-length = 100
[tool.ruff.lint]
select = ["E", "F", "I", "B", "UP", "SIM", "RUF", "S", "T20"]
[tool.ruff.lint.per-file-ignores]
"src/parspack/_generated/**" = ["E501"]
"src/parspack/**/resources/**" = ["E501"]
"src/parspack/types/**" = ["E501"]
"tests/**" = ["S101", "S105", "S106"]

[tool.mypy]
strict = true
python_version = "3.9"
plugins = ["pydantic.mypy"]
files = ["src/parspack", "codegen"]

[tool.pytest.ini_options]
asyncio_mode = "auto"
markers = ["live: needs PARSPACK_LIVE_TOKEN; read-only calls against the real API"]
addopts = "-m 'not live' --strict-markers"

[tool.coverage.report]
fail_under = 90
```

- The wheel contains `src/parspack` only (runtime code, `py.typed`). The spec, the catalog and the generator are in the sdist and the repo, not in the wheel.
- `uv` is the workflow tool (`uv sync`, `uv run`, `uv build`, `uv.lock` committed). Nothing depends on `uv` at runtime; `pip install -e . && pip install <dev deps>` works as a fallback and `CONTRIBUTING.md` documents it.
- `mypy --strict` must pass on `src/parspack` (generated code included) and `codegen`. A typing smoke file `tests/typing/usage.py` (checked by mypy, not executed) asserts user-facing types with `assert_type`: `client.server.vms.get("x")` is `Vm`, `list()` is `Page[Vm]`, `list_iter()` is `Paginator[Vm]`, and the async equivalents.

---

## 11. Docs

### 11.1 READMEs

`README.md` (English) and `README.fa.md` (Persian). The Persian file wraps prose in `<div dir="rtl">` and keeps code blocks LTR (close the div before each fence, reopen after), as the monorepo does. Both open with the disclaimer:

> Unofficial. This project is not affiliated with, endorsed by, or supported by Parspack. "Parspack" is a trademark of its owner.

Sections, identical order in both: disclaimer, install, 30-second quickstart, authentication, safety defaults, pagination, errors, async, helpers, escape hatches, compatibility with `parspack-cli` profiles, links to the docs, contributing, license. Each links to the other language at the top.

### 11.2 Site

mkdocs-material with `mkdocs-static-i18n` (`docs_structure: folder`, languages `en` default and `fa`; Material renders `fa` right-to-left). Code blocks stay LTR through a two-line CSS rule (`[dir=rtl] pre, [dir=rtl] code { direction: ltr; text-align: left; }`).

```
docs/en/                     docs/fa/  (same files)
├── index.md                 what it is, disclaimer, install
├── quickstart.md
├── auth.md                  token sources, profiles, per-product tokens, PaaS API key, IP allowlist, 401 vs 403
├── safety.md                the four options, env rules, with_options, argument gates, list of gated values
├── pagination.md            Page, *_iter, pages(), limits, which lists page
├── errors.md                hierarchy, attributes, hints, PlanLimitError, ValidationError.errors
├── async.md                 AsyncParspack, gather, injected httpx client, FastAPI lifespan example
├── configuration.md         timeouts, retries, proxy, http_client, lang, user agent, logging, env variables
├── models.md                lenient models, strict_models, Any returns, model_dump, raw access
├── recipes/
│   ├── server.md            list and find VMs, create with wait_for_action, snapshots, firewalls
│   ├── cdn.md               zones, DNS upsert, origin and transform rules with rule_items (Iran = 105), purge
│   ├── ssl.md               order flow, challenge, certificate download
│   ├── domains.md           availability, pricing, register (billable), nameservers
│   ├── hosting.md           hosts, email accounts, databases, backups, PHP version
│   └── paas.md              applications, deployments, env vars, logs, namespace header
├── helpers.md
├── escape-hatches.md        request, paginate, raw, prepare, the operation catalog
├── compatibility.md         parity with parspack-mcp / parspack-cli, operation ids, deny patterns
└── reference/               GENERATED
    ├── index.md
    ├── client.md            mkdocstrings: Parspack, AsyncParspack, errors, Page, Paginator
    └── <product>.md         one table per namespace
```

### 11.3 Generated reference

`codegen/docsgen.py` writes `docs/en/reference/<product>.md` and the same file under `docs/fa/` (table content is identical; headings come from a small translation map). Per namespace: a table with the method (`client.cdn.dns_records.create`), its signature, HTTP method and path, operation id, flags (read-only, destructive, billable, paginated, deprecated), return type and summary. The class-level API reference uses `mkdocstrings` on the hand-written modules. These files are part of the up-to-date check.

`mkdocs build --strict` runs in CI. Publishing the site to GitHub Pages is a separate workflow that the owner enables.

---

## 12. CI and release

### 12.1 `ci.yml` (push and pull request)

| Job | Runs on | Steps |
|---|---|---|
| lint | ubuntu, 3.13 | `ruff check .`, `ruff format --check .` |
| types | ubuntu, 3.13 and 3.9 | `mypy` (the 3.9 run catches syntax and typing features newer than the floor) |
| generated | ubuntu and windows, 3.13 | `python -m codegen --check`; then `git diff --exit-code` |
| test | matrix: 3.9, 3.10, 3.11, 3.12, 3.13, 3.14 × ubuntu-latest, windows-latest | `uv sync --frozen`, `pytest --cov` (coverage gate on one cell, 3.13/ubuntu; the others run without the gate) |
| docs | ubuntu, 3.13 | `mkdocs build --strict` |
| build | ubuntu, 3.13 | `uv build`; `twine check dist/*`; install the wheel into an empty venv; `python -c "import parspack; parspack.Parspack(token='x')"`; assert the wheel contains `py.typed` and no `spec/` |

All jobs use `astral-sh/setup-uv` with caching and `permissions: contents: read`. Actions are pinned by commit SHA.

### 12.2 `release.yml` (on `release: published`)

1. Check that the tag (`vX.Y.Z`) equals `parspack.__version__` and that `CHANGELOG.md` has that heading.
2. Run the full `ci.yml` jobs (reusable workflow).
3. `uv build`.
4. Publish with `pypa/gh-action-pypi-publish` using Trusted Publishing: `permissions: id-token: write`, `environment: pypi`, no API token stored.
5. Attach the sdist and wheel to the GitHub release.

Owner setup, once: on PyPI add a pending publisher for project `parspack`, owner `nazarisina`, repository `parspack-python`, workflow `release.yml`, environment `pypi`; create the `pypi` environment in the repository.

### 12.3 Other workflows

- `live.yml`: `workflow_dispatch` only; runs `pytest -m live` with the secret `PARSPACK_LIVE_TOKEN`.
- `docs.yml`: `workflow_dispatch` and release; builds and deploys the site to GitHub Pages.

Versioning: SemVer. Before 1.0, a minor release may rename methods (with deprecated aliases, section 5.3). `CHANGELOG.md` follows Keep a Changelog and records the spec pin of each release.

---

## 13. Milestones and build order

### 13.1 v0.1.0 scope

In: everything in sections 4 to 12 except the items listed under "later". Concretely: generator and committed output; 490 operations on both clients; lenient models; pagination; errors; retries; safety; token sources including CLI profiles; logging with redaction; `request`, `paginate`, `raw`, `prepare`; the seven helpers; the test suite of section 9 with coverage at or above 90 %; READMEs in both languages; the docs site building; CI and the release workflow; `examples/demo.py`.

### 13.2 Build order for one focused session

Each step ends with its tests passing. Do not start a step before the previous one is green.

1. **Skeleton.** `pyproject.toml`, layout, `spec/` copied by `scripts/refresh_spec.py`, `uv sync`, empty package importable, `ruff` and `mypy` clean.
2. **Pure core.** `_operation`, `_request`, `_safety`, `_retry`, `_errors`, `_response`, `_pagination`, `_models`, `_logging`, `_config`, with their unit tests, against a five-operation hand-written registry fixture.
3. **Generator, part 1.** `load`, `ir`, `shapes`, `naming` with `naming.toml` from Appendix A and the lock seeded from Appendix B; `registry.py` and `names.py` emitted. `test_naming` green: the algorithm reproduces Appendix B exactly. If it does not, fix the implementation, not the lock.
4. **Async shell and unasync.** `transport`, `client`, `paginator`, `raw`; `unasync` produces `_sync`; `client.request` works against `respx` for any operation id.
5. **Generator, part 2.** `params`, `models`, resource and type emission; `cases.py`. The 490 × 2 operation tests and the example-parse tests green.
6. **Helpers** and their tests (sync and async), fake API.
7. **Docs**: READMEs, site pages, generated reference, docs example tests, bilingual test.
8. **CI and release workflows, demo script, CHANGELOG.** Full check: `ruff`, `mypy`, `pytest --cov`, `codegen --check`, `mkdocs build --strict`, `uv build`.

Expected generated size: about 80 resource modules per mode and about 80 type modules, 25–35 thousand lines in total. Keep templates simple; the formatter does the rest.

### 13.3 Later

| Version | Content |
|---|---|
| 0.2 | `dry_run` client mode (`"writes"` / `"all"`) returning `PreparedRequest`; more resolvers from core (`resolve_host`, `resolve_paas_app`, `resolve_firewall`, `resolve_ssh_key`, `resolve_domain`); `client.operations.search()` (port of core's search); field overrides from the first live drift reports |
| 0.3 | `parspack.testing`: the fake API as a public pytest fixture; price-quote helpers before billable calls (the CLI's quote flow); thread-pool `account_overview` for the sync client |
| 0.4 | hooks for metrics and tracing (request/response events), optional OpenTelemetry integration; per-product rate limiting |
| 1.0 | name lock frozen under SemVer; models tightened where live data confirmed the spec; an Ansible collection built on the SDK is a separate project |

---

## 14. Demo script

`examples/demo.py`, about 80 lines, read-only, for a 60–90 second terminal recording. It builds the client with `read_only=True`, so nothing in the video can change the account. It needs `PARSPACK_API_TOKEN` (or a `parspack login` profile). `--offline` runs it against the fake API for rehearsals (repo checkout only).

Scenes and what the viewer sees:

| # | Code shown | Terminal output |
|---|---|---|
| 1 | `from parspack import Parspack` · `client = Parspack(read_only=True)` · `print(client)` | `Parspack(token=abcd…wxyz, source=profile "default", read_only=True)`: the token comes from the CLI profile and is masked |
| 2 | `ov = client.account_overview()` · `print(ov.summary)` | `Cloud Server: 3 VMs · CDN: 2 zones · SSL: 1 certificate order · Domains: 4 domains · Hosting: 1 hosting service · PaaS: 2 applications` (a product the account lacks shows `error (HTTP 403)` and the script continues) |
| 3 | `for vm in client.server.vms.list_iter(per_page=100): print(f"{vm.name:24} {vm.status:8} {vm.vcpus} vCPU {vm.memory} MB")` | an aligned table of VMs; a caption notes that pagination happened behind the loop |
| 4 | `zone = client.resolve_zone("www.example.ir")` · `for r in client.cdn.dns_records.list(zone.uuid): print(r.type, r.host, [x.content for x in r.records], r.proxy)` | the subdomain resolved to its parent zone, then the zone's DNS records |
| 5 | `print(client.cdn.firewall.get_ddos_action(zone.uuid))` | a typed object: `action='challenge' trust_time=3600 ban_time=600` |
| 6 | `try: client.cdn.reports.list_access_log(zone.uuid)` · `except PlanLimitError as e: print(e.hint)` | `Not available on this zone's CDN plan … this is not a token problem.` |
| 7 | `try: client.server.vms.delete(vms[0].id)` · `except SafetyError as e: print(e)` | `server_destroy_an_existing_vm … was not sent.` A caption: blocked locally, zero requests |
| 8 | `async with AsyncParspack(read_only=True) as ac: sizes, regions, images = await asyncio.gather(ac.server.sizes.list(), ac.server.regions.list(), ac.server.images.list())` | `3 calls in 0.41 s` and the three counts |

The script prints a short header before each scene (`── 4. DNS records of example.ir ──`) so the recording needs no narration. Real names in the recording are replaced by the owner's test resources; the script reads the zone to show from `PARSPACK_DEMO_ZONE` and falls back to the first zone.

A notebook variant (`examples/demo.ipynb`) is optional and later: same cells, plus `pandas.DataFrame([vm.model_dump() for vm in ...])`.

---

## 5.6 Worked naming examples (referenced by section 9.4)

Catalog id (spec `operationId`) → SDK path, with the rule that decided. `R` is the namespace's root path.

| # | Operation | Trace | Result |
|---|---|---|---|
| 1 | `server_list_all_vms` (`listAllVMs`) GET `/api/public/v1/vms` | tag VMs → `vms`; R = `/api/public/v1/vms` (4 operations on it or its item path; `vms` → `vm` = entity); GET on R, list | `server.vms.list` (+ `list_iter`) |
| 2 | `server_retrieve_an_existing_vm` GET `…/vms/{id}` | GET on the item path | `server.vms.get` |
| 3 | `server_destroy_an_existing_vm` DELETE `…/vms/{id}` | `destroy` → `delete`; DELETE on the item path | `server.vms.delete` |
| 4 | `server_list_backups_for_a_vm` GET `…/vms/{id}/backups` | tokens `list backups for vm`; not R; entity `vm` at the end with `for` before it is stripped | `server.vms.list_backups` (+ iter) |
| 5 | `server_initiate_a_vm_action` POST `…/vms/{id}/actions` | tag VM Actions → `vm_actions`; R = `…/vms/{id}/actions` (`actions` → `action` = last entity token); POST on R, `initiate` is a create verb | `server.vm_actions.create` |
| 6 | `server_list_of_all_firewalls_for_a_user` GET `…/firewalls` | GET on R, list (the words would give `list_for_user`; the path rule wins) | `server.firewalls.list` |
| 7 | `server_add_vms_to_a_firewall` POST `…/firewalls/{firewall_id}/vms` | tokens `add vms to firewall`; trailing `to firewall` stripped | `server.firewalls.add_vms` |
| 8 | `server_create_new_reserved_ip` POST `…/reserved_ips` | `new` is filler; R = `…/reserved_ips` (`reservedips` → `reservedip` = `reserved`+`ip`); POST on R, `create` | `server.reserved_ips.create` |
| 9 | `cdn_get_service_list` (`getServiceList`) GET `…/zones` | tag Service → `zones`; trailing `list` moves to the front: `list service`; R = `…/zones`; GET on R, list | `cdn.zones.list` |
| 10 | `cdn_index_dns_record` GET `…/v2/zones/{zone_uuid}/dns-records` | tag Dns → `dns_records`; `index` → `list`; R = that path (`dnsrecords` → `dnsrecord`); GET on R, list | `cdn.dns_records.list` |
| 11 | `cdn_update_dns_record` PUT same path | PUT on R, verb `update`, nothing left after stripping `dns record`, no PUT on an item path | `cdn.dns_records.update` |
| 12 | `cdn_index_ddos_action` GET `…/zones/{zone_uuid}/ddos-actions` | tag Firewall → `firewall`; no path family matches the entity, so no R; `index` → `get` (not a list) | `cdn.firewall.get_ddos_action` |
| 13 | `cdn_show_firewall_rule` GET `…/firewalls/access-management/{access_management_id}` | `show` → `get`; entity `firewall` stripped from `firewall rule` | `cdn.firewall.get_rule` |
| 14 | `cdn_index_load_balance_servers` GET `…/load-balance-server` | namespace `load_balancers`, alias `load balance`; R = `…/load-balance`; this path is not R; words: `list` + `servers` | `cdn.load_balancers.list_servers` |
| 15 | `cdn_destroy_cache` DELETE `…/cache` | override (the path rule would say `delete`; it purges) | `cdn.cache.purge` |
| 16 | `cdn_data_index` GET `…/mod-security/data` | override (noun-first Scribe name) | `cdn.modsec.list_data` |
| 17 | `hosting_host_detail` (`hostDetail`) GET `…/hosting/hosts/{host_id}` | noun-first GET gets `get` in front; R = `…/hosting/hosts`; GET on the item path | `hosting.hosts.get` |
| 18 | `hosting_retrieve_client_hosts` GET `…/hosting/hosts` | GET on R, list | `hosting.hosts.list` |
| 19 | `hosting_email_account_messages_list` GET `…/hosts/email/{host_id}/log/message/{domain}` | namespace `emails`, alias `email account`; trailing `list` to the front; alias stripped | `hosting.emails.list_messages` |
| 20 | `hosting_update_cron_job_email` PUT `…/cronjobs` | PUT on R but `email` remains after stripping `cron job`, so the words name is used | `hosting.cron_jobs.update_email` |
| 21 | `hosting_add_user_to_database` POST `…/databases/users/add` | trailing `to database` stripped | `hosting.databases.add_user` |
| 22 | `hosting_get_databases_users` and `hosting_get_database_users` | both reduce to `get_users`; the collision rule would restore the full names; overrides choose clearer ones | `hosting.databases.list_all_users`, `…list_users` |
| 23 | `paas_list_backups` (`PaaS_listBackups`) and `hosting_list_backups` (`listBackups`) | same spec word, different products; each is GET on its R | `paas.backups.list`, `hosting.backups.list` |
| 24 | `ssl_get_countries_list` GET `/api/public/v1/countries` | tag General Information → `catalog`; trailing `list` to the front | `ssl.catalog.list_countries` |
| 25 | `domain_get_domain_whois_information` | root namespace, alias `domain` stripped | `domains.get_whois_information` |
| 26 | `paas_change_resources_v2_supports_disks` | override | `paas.applications.change_resources` |

---

## 15. Appendices

### Appendix A: `codegen/config/naming.toml` (initial content)

Tags (`"<product>|<tag>" = "<namespace>"`, `""` = product root):

```toml
[tags]
"server|Actions" = "actions"
"server|Firewalls" = "firewalls"
"server|Images" = "images"
"server|Regions" = "regions"
"server|Reserved IP Actions" = "reserved_ip_actions"
"server|Reserved IPs" = "reserved_ips"
"server|SSH Keys" = "ssh_keys"
"server|Sizes" = "sizes"
"server|Snapshots" = "snapshots"
"server|VM Actions" = "vm_actions"
"server|VMs" = "vms"
"server|VPCs" = "vpcs"
"cdn|Antivirus" = "antivirus"
"cdn|Bulklist" = "bulklists"
"cdn|Cache Management" = "cache"
"cdn|Country" = "countries"
"cdn|Dns" = "dns_records"
"cdn|Firewall" = "firewall"
"cdn|Load Balance" = "load_balancers"
"cdn|ModSec" = "modsec"
"cdn|Network" = "network"
"cdn|Optimization" = "optimization"
"cdn|Order" = "orders"
"cdn|Origin Rules" = "origin_rules"
"cdn|Page Rules" = "page_rules"
"cdn|Rate Limit Rule" = "rate_limit_rules"
"cdn|Report" = "reports"
"cdn|SSL" = "ssl"
"cdn|Service" = "zones"
"cdn|Service Settings" = "settings"
"cdn|Transform Rules" = "transform_rules"
"cdn|Upstream Errors" = "upstream_errors"
"ssl|General Information" = "catalog"
"ssl|SSL Certificate Management" = "certificates"
"ssl|SSL Order Processing" = "orders"
"ssl|SSL Orders" = "orders"
"domain|Domain" = ""
"domain|Availability" = "availability"
"domain|Contacts" = "contacts"
"domain|Orders" = "orders"
"domain|Pricing" = "pricing"
"hosting|Addon Domains" = "addon_domains"
"hosting|Hosting / Availability" = "availability"
"hosting|Backup Management" = "backups"
"hosting|CMS Manager" = "cms"
"hosting|Cron Jobs" = "cron_jobs"
"hosting|DNS Records Management" = "dns_records"
"hosting|Database Management" = "databases"
"hosting|Domain Pointers" = "domain_pointers"
"hosting|Email" = "emails"
"hosting|FTP Accounts" = "ftp_accounts"
"hosting|Host Management" = "hosts"
"hosting|Invoices" = "invoices"
"hosting|Logs" = "logs"
"hosting|Hosting / Orders" = "orders"
"hosting|PHP Setting" = "php"
"hosting|Hosting / Pricing" = "pricing"
"hosting|Retailers" = "retailers"
"hosting|SMTPIP" = "smtp_ips"
"hosting|Hosting / SSL" = "ssl"
"hosting|Scan" = "scans"
"hosting|Scripts" = "scripts"
"hosting|Settings" = "settings"
"hosting|Subdomains" = "subdomains"
"hosting|Translations" = "translations"
"paas|Applications" = "applications"
"paas|Account" = "account"
"paas|Backups" = "backups"
"paas|Billing" = "billing"
"paas|Catalog" = "catalog"
"paas|Environment" = "environment"
"paas|Jobs" = "jobs"
"paas|Networking" = "networking"
"paas|Registries" = "registries"
"paas|Source control" = "source_control"
"paas|System" = "system"
```

Entity aliases (`"<product>.<namespace>" = ["phrase", …]`; the namespace's own singular tokens are always an entity):

```toml
[entities]
"cdn.zones" = ["service"]
"cdn.cache" = ["cache management"]
"cdn.dns_records" = ["dns record"]
"cdn.load_balancers" = ["load balance"]
"cdn.modsec" = ["modsec"]
"cdn.orders" = ["order"]
"ssl.certificates" = ["ssl certificate"]
"ssl.orders" = ["ssl order"]
"domain." = ["domain"]
"hosting.emails" = ["email account"]
"hosting.cms" = ["cms"]
"hosting.php" = ["php"]
"hosting.ssl" = ["ssl"]
"hosting.scans" = ["scan"]
"hosting.pricing" = ["pricing"]
"paas.environment" = ["environment"]
```

Method overrides (`<operation id> = "<method>"`):

```toml
[methods]
server_reset_vm_password_using_otp = "reset_password"
cdn_destroy_cache = "purge"
cdn_index_dns_sec_status = "get_dnssec"
cdn_update_dns_sec_status = "update_dnssec"
cdn_set_zone_modsecrules = "set_rules"
cdn_data_index = "list_data"
cdn_data_store = "create_data"
cdn_data_show = "get_data"
cdn_data_update = "update_data"
cdn_data_delete = "delete_data"
cdn_index_modsec_custom_rule = "list_custom_rules"
cdn_index_order_packages = "get_packages"
cdn_order = "create"
cdn_index_ssl_certificate = "list_certificates"
ssl_get_available_ssl_products = "list_products"
ssl_get_states_provinces_list = "list_states"
ssl_reissue_certificate_with_new_csr = "reissue"
ssl_process_ssl_order_complete_workflow = "process"
ssl_show_challenge_verification_methods = "get_challenge"
ssl_reload_challenge_verification_method = "reload_challenge"
ssl_verify_domain_ownership_challenge = "verify_challenge"
domain_list_domains = "list"
domain_get_domain_details_by_hash = "get"
domain_renew_domain_invoice = "create_renew_invoice"
domain_domain_availability_check = "check"
domain_domain_transfer_availability_check = "check_transfer"
domain_domain_availability_bulk_check = "check_bulk"
domain_register_domain = "register"
domain_renew_domain = "renew"
domain_transfer_domain = "transfer"
domain_ir_transfer_domain = "transfer_ir"
domain_bulk_register_domain = "register_bulk"
hosting_multiple_host_new_domain_availability_check = "check_new_domain"
hosting_additional_host_domain_availability_check = "check_additional_domain"
hosting_get_host_daily_backup = "get_daily_status"
hosting_find_user_cms = "discover"
hosting_available_cms_versions = "list_available_versions"
hosting_get_theme_installed_list = "list_themes"
hosting_get_word_press_admin_url = "get_wp_admin_url"
hosting_host_info_databases = "get_stats"
hosting_get_databases_users = "list_all_users"
hosting_get_database_users = "list_users"
hosting_host_info_usage_metrics = "get_usage_metrics"
hosting_retrieve_client_multiple_hosts_in_a_group = "list_group"
hosting_host_invoices = "get"
hosting_generate_host_invoices = "generate"
hosting_daily_backup_order_cost = "get_daily_backup_cost"
hosting_daily_backup_order = "create_daily_backup"
hosting_wordpress_support_order = "create_wordpress_support"
hosting_active_memcached_extension = "activate_memcached"
hosting_deactivate_memcached_extension = "deactivate_memcached"
hosting_active_memcached_extension_information = "get_memcached"
hosting_show_all_services_pricing = "get_all"
hosting_show_host_plan = "list_host_plans"
hosting_show_retailer_plan = "list_retailer_plans"
hosting_activate_retailer_hosts = "activate_host"
hosting_suspend_retailer_hosts = "suspend_host"
hosting_terminate_retailer_hosts = "terminate_host"
hosting_wordpress_scan = "start_wordpress"
hosting_host_domains_smtpip = "get"
paas_put_delete_an_application = "delete_via_put"
paas_roll_back_an_application_image = "rollback_image"
paas_list_deployments_in_the_namespace = "list_deployments"
paas_change_resources_v2_supports_disks = "change_resources"
paas_list_buckets_available_for_a_backup = "list_available_buckets"
paas_list_zones_data_centers = "list_zones"
paas_delete_a_domain = "delete_domain_route"
paas_pod_metrics = "get_pod_metrics"
paas_show_healthcheck = "healthcheck"
```

### Appendix B: the name map (seed of `names.lock.json`)

Produced by a prototype of the section 5.2 algorithm run against the pinned catalog: 490 operations, 75 namespaces, 0 collisions. Format: `method` ← catalog id without its product prefix. `⁺` marks operations that also get `<method>_iter`. `ᵒ` marks names that come from an override. Product prefixes: `server_`, `cdn_`, `ssl_`, `domain_` (attribute `domains`), `hosting_`, `paas_`.

- `server.actions`: `get` ← retrieve_an_action; `list`⁺ ← list_actions
- `server.firewalls`: `list`⁺ ← list_of_all_firewalls_for_a_user; `create` ← create_a_new_firewall; `get` ← retrieve_an_existing_firewall; `update` ← update_a_firewall; `delete` ← delete_a_firewall; `add_vms` ← add_vms_to_a_firewall; `remove_vms` ← remove_vms_from_a_firewall; `add_rules` ← add_rules_to_firewall; `remove_rules` ← remove_rules_from_firewall
- `server.images`: `list`⁺ ← list_all_images
- `server.regions`: `list`⁺ ← list_all_data_center_regions
- `server.reserved_ip_actions`: `create` ← initiate_a_reserved_ip_action; `get` ← retrieve_a_reserved_ip_action
- `server.reserved_ips`: `list`⁺ ← list_reserved_ips; `create` ← create_new_reserved_ip; `get` ← retrieve_reserved_ip; `delete` ← delete_reserved_ip
- `server.ssh_keys`: `list`⁺ ← list_all_ssh_keys; `create` ← create_ssh_key; `get` ← retrieve_ssh_key; `update` ← update_ssh_key; `delete` ← delete_ssh_key
- `server.sizes`: `list`⁺ ← list_all_vm_sizes
- `server.snapshots`: `list`⁺ ← list_all_snapshots; `get` ← get_snapshot; `delete` ← delete_snapshot
- `server.vm_actions`: `list`⁺ ← list_vm_actions; `create` ← initiate_a_vm_action; `get` ← retrieve_a_vm_action; `reset_password` ← reset_vm_password_using_otp ᵒ
- `server.vms`: `list`⁺ ← list_all_vms; `create` ← create_a_new_vm; `get` ← retrieve_an_existing_vm; `delete` ← destroy_an_existing_vm; `list_backups`⁺ ← list_backups_for_a_vm; `get_daily_traffic_usage` ← retrieve_daily_traffic_usage_for_a_vm; `list_snapshots`⁺ ← list_snapshots_for_a_vm
- `server.vpcs`: `list`⁺ ← list_all_vpcs; `create` ← create_a_new_vpc; `get` ← retrieve_an_existing_vpc; `delete` ← delete_a_vpc; `list_member_resources`⁺ ← list_the_member_resources_of_a_vpc
- `cdn.antivirus`: `get_status` ← get_antivirus_status; `update_status` ← update_antivirus_status
- `cdn.bulklists`: `list`⁺ ← get_all_bulklist; `create` ← create_a_new_bulklist; `get` ← get_a_specific_bulklist; `update` ← update_a_bulklist; `delete` ← delete_a_bulklist
- `cdn.cache`: `update_ttl` ← update_cache_ttl; `update_rule` ← update_cache_rule; `update_per_user_agent` ← update_cache_per_user_agent; `get_settings` ← index_cache_settings; `list`⁺ ← index_cache; `purge` ← destroy_cache ᵒ; `get` ← show_cache_management
- `cdn.countries`: `list`⁺ ← index_countries
- `cdn.dns_records`: `get_dnssec` ← index_dns_sec_status ᵒ; `update_dnssec` ← update_dns_sec_status ᵒ; `list`⁺ ← index_dns_record; `create` ← store_dns_record; `update` ← update_dns_record; `delete` ← delete_dns_record
- `cdn.firewall`: `list_rules`⁺ ← index_firewall_rules; `create_rule` ← store_firewall_rule; `get_rule` ← show_firewall_rule; `update_rule` ← update_firewall_rule; `delete_rule` ← destroy_firewall_rule; `get_ip_reputation` ← index_ip_reputation; `update_ip_reputation` ← update_ip_reputation; `get_ddos_action` ← index_ddos_action; `update_ddos_action` ← update_ddos_action
- `cdn.load_balancers`: `list`⁺ ← index_load_balance; `create` ← store_load_balance; `get` ← show_load_balance; `update` ← update_load_balance; `delete` ← destroy_load_balance; `list_servers`⁺ ← index_load_balance_servers; `create_server` ← store_load_balance_server; `get_server` ← show_load_balance_server; `update_server` ← update_load_balance_server; `delete_server` ← destroy_load_balance_server
- `cdn.modsec`: `get_rules` ← index_modsec_rules; `set_rules` ← set_zone_modsecrules ᵒ; `list_data`⁺ ← data_index ᵒ; `create_data` ← data_store ᵒ; `get_data` ← data_show ᵒ; `update_data` ← data_update ᵒ; `delete_data` ← data_delete ᵒ; `list_custom_rules`⁺ ← index_modsec_custom_rule ᵒ; `create_custom_rule` ← store_modsec_custom_rule; `get_custom_rule` ← show_modsec_custom_rule; `update_custom_rule` ← update_modsec_custom_rule; `delete_custom_rule` ← delete_modsec_custom_rule
- `cdn.network`: `get_https_convertor` ← index_https_convertor; `update_https_convertor` ← update_https_convertor; `get_edge_to_upstream_connection` ← index_edge_to_upstream_connection; `update_edge_to_upstream_connection` ← update_edge_to_upstream_connection; `get_www_redirection` ← index_www_redirection; `update_www_redirection` ← update_www_redirection; `get_websocket` ← index_websocket; `update_websocket` ← update_websocket
- `cdn.optimization`: `get_status` ← get_optimization_status; `update_status` ← update_optimization_status
- `cdn.orders`: `get_ns_records` ← get_ns_records; `get_packages` ← index_order_packages ᵒ; `create` ← order ᵒ
- `cdn.origin_rules`: `list`⁺ ← index_origin_rules; `create` ← store_origin_rule; `get` ← show_origin_rule; `update` ← update_origin_rule; `delete` ← delete_origin_rule; `update_status` ← update_origin_rule_status
- `cdn.page_rules`: `list`⁺ ← index_page_rules; `create` ← store_page_rule; `get` ← show_page_rule; `update` ← update_page_rule; `delete` ← destroy_page_rule
- `cdn.rate_limit_rules`: `list`⁺ ← index_rate_limit_rule; `create` ← store_rate_limit_rule; `get` ← show_rate_limit_rule; `update` ← update_rate_limit_rule; `delete` ← delete_rate_limit_rule; `update_priority` ← update_priority_rate_limit_rule
- `cdn.reports`: `list_access_log`⁺ ← index_access_log; `list_security_log`⁺ ← index_security_log; `list_error_log`⁺ ← index_error_log; `list_waf_log`⁺ ← index_waf_log; `get_top_visitors`⁺ ← get_top_visitors; `get_monthly_traffic_usage` ← get_monthly_traffic_usage
- `cdn.ssl`: `get_min_tls_version` ← index_min_tls_version; `update_min_tls_version` ← update_min_tls_version; `list_certificates`⁺ ← index_ssl_certificate ᵒ; `get_hsts` ← index_hsts; `update_hsts` ← update_hsts
- `cdn.zones`: `list`⁺ ← get_service_list; `get` ← get_service; `delete` ← destroy_service
- `cdn.settings`: `update_developer_mode` ← update_developer_mode; `update_maintenance_mode` ← update_maintenance_mode; `update_query_string_status` ← update_query_string_status; `update_origin_offline` ← update_origin_offline
- `cdn.transform_rules`: `list`⁺ ← index_transform_rules; `create` ← store_transform_rule; `get` ← show_transform_rule; `update` ← update_transform_rule; `delete` ← delete_transform_rule; `update_status` ← update_transform_rule_status
- `cdn.upstream_errors`: `get` ← index_upstream_errors; `update` ← update_upstream_errors
- `ssl.catalog`: `list_products`⁺ ← get_available_ssl_products ᵒ; `list_countries`⁺ ← get_countries_list; `list_states`⁺ ← get_states_provinces_list ᵒ
- `ssl.certificates`: `get` ← get_ssl_certificate; `reissue` ← reissue_certificate_with_new_csr ᵒ
- `ssl.orders`: `process` ← process_ssl_order_complete_workflow ᵒ; `get_challenge` ← show_challenge_verification_methods ᵒ; `reload_challenge` ← reload_challenge_verification_method ᵒ; `verify_challenge` ← verify_domain_ownership_challenge ᵒ; `list`⁺ ← list_all_ssl_orders; `create` ← create_a_new_ssl_order
- `domains`: `get_features`⁺ ← get_domain_features; `get_invoice` ← get_domain_invoice; `update_lock` ← update_domain_lock; `get_name_servers` ← get_name_servers; `update_name_servers` ← update_name_servers; `list_private_name_servers`⁺ ← list_private_name_servers; `add_private_name_server` ← add_private_name_server; `update_private_name_server` ← update_private_name_server; `delete_private_name_server` ← delete_private_name_server; `get_whois_protection` ← get_whois_protection; `update_whois_protection` ← update_whois_protection; `get_whois_information` ← get_domain_whois_information; `update_whois_information` ← update_whois_information; `send_epp_code` ← send_domain_epp_code; `get_ir_renew_periods` ← get_ir_domain_renew_periods; `get_renew_periods` ← get_domain_renew_periods; `create_renew_invoice` ← renew_domain_invoice ᵒ; `retry_transfer` ← retry_transfer_domain; `retry_register` ← retry_register_domain; `list`⁺ ← list_domains ᵒ; `get` ← get_domain_details_by_hash ᵒ
- `domains.availability`: `check` ← domain_availability_check ᵒ; `check_transfer` ← domain_transfer_availability_check ᵒ; `check_bulk` ← domain_availability_bulk_check ᵒ
- `domains.contacts`: `list`⁺ ← get_contacts; `create` ← create_contact; `update` ← update_contact; `delete` ← delete_contact
- `domains.orders`: `register` ← register_domain ᵒ; `renew` ← renew_domain ᵒ; `transfer` ← transfer_domain ᵒ; `transfer_ir` ← ir_transfer_domain ᵒ; `register_bulk` ← bulk_register_domain ᵒ
- `domains.pricing`: `get` ← show_tld_pricing
- `hosting.addon_domains`: `get` ← get_host_addon_domain; `update` ← update_host_addon_domain; `delete` ← remove_host_addon_domain; `list`⁺ ← list_addon_domains; `create` ← add_addon_domain
- `hosting.availability`: `check_new_domain` ← multiple_host_new_domain_availability_check ᵒ; `check_additional_domain` ← additional_host_domain_availability_check ᵒ
- `hosting.backups`: `list`⁺ ← list_backups; `create` ← create_backup; `generate_download_link` ← generate_backup_download_link; `transfer_to_storage` ← transfer_backup_to_storage; `list_daily`⁺ ← list_daily_backup; `restore` ← restore_backup; `list_daily_for_suspended_host`⁺ ← list_daily_backup_for_suspended_host; `generate_daily_download_link_for_suspended_host` ← generate_daily_backup_download_link_for_suspended_host; `get_daily_status` ← get_host_daily_backup ᵒ
- `hosting.cms`: `install` ← install_cms; `discover` ← find_user_cms ᵒ; `list_available_versions`⁺ ← available_cms_versions ᵒ; `list`⁺ ← list_cms; `get_detail` ← get_cms_detail; `reset_admin_password` ← reset_cms_admin_password; `check_upgrade` ← check_cms_upgrade; `upgrade` ← upgrade_cms; `check_delete`⁺ ← check_delete_cms; `delete` ← delete_cms; `get_wp_admin_url` ← get_word_press_admin_url ᵒ; `install_plugin` ← install_plugin; `uninstall_plugin` ← uninstall_plugin; `activate_plugin` ← activate_plugin; `deactivate_plugin` ← deactivate_plugin; `upgrade_plugin` ← upgrade_plugin; `get_plugin_versions` ← plugin_versions; `activate_maintenance_mode` ← activate_maintenance_mode; `deactivate_maintenance_mode` ← deactivate_maintenance_mode; `get_maintenance_mode_status` ← get_maintenance_mode_status; `check_if_maintenance_mode_is_active` ← check_if_maintenance_mode_is_active; `list_themes`⁺ ← get_theme_installed_list ᵒ; `activate_theme` ← activate_theme; `upgrade_theme` ← upgrade_theme; `delete_theme` ← delete_theme
- `hosting.cron_jobs`: `list`⁺ ← list_cron_jobs; `create` ← create_cron_job; `update_email` ← update_cron_job_email; `delete` ← delete_cron_job; `get_status` ← get_cron_job_status; `update_status` ← update_cron_job_status
- `hosting.dns_records`: `list`⁺ ← list_dns_records; `create` ← create_dns_records; `delete` ← delete_dns_records
- `hosting.databases`: `get_stats` ← host_info_databases ᵒ; `list`⁺ ← get_databases; `create` ← create_database; `list_all_users`⁺ ← get_databases_users ᵒ; `add_user` ← add_user_to_database; `create_user` ← create_database_user; `download` ← download_database; `delete` ← delete_database; `list_users`⁺ ← get_database_users ᵒ; `delete_user` ← delete_database_user; `reset_user_password` ← reset_database_user_password; `change_user_privileges` ← change_database_user_privileges; `list_user_privileges` ← get_database_user_privileges_list
- `hosting.domain_pointers`: `list`⁺ ← list_domain_pointer; `create` ← add_domain_pointer; `delete` ← remove_domain_pointer
- `hosting.emails`: `list_messages` ← email_account_messages_list; `list`⁺ ← list_email_accounts; `create` ← create_email_account; `update` ← update_email_account; `delete` ← delete_email_account; `change_password` ← change_email_account_password
- `hosting.ftp_accounts`: `list`⁺ ← list_ftp_accounts; `create` ← create_ftp_account; `delete` ← delete_ftp_account
- `hosting.hosts`: `set_permissions` ← set_host_permissions; `check_email_dns_record` ← check_email_dns_record; `list_domains`⁺ ← list_host_all_domains; `get` ← host_detail; `delete` ← delete_host; `get_usage_metrics` ← host_info_usage_metrics ᵒ; `change_domain` ← change_host_domain; `get_docroot` ← get_docroot; `update_docroot` ← update_docroot; `reset` ← reset_host; `change_password` ← change_host_password; `get_usages` ← get_usages; `list`⁺ ← retrieve_client_hosts; `list_group`⁺ ← retrieve_client_multiple_hosts_in_a_group ᵒ
- `hosting.invoices`: `get` ← host_invoices ᵒ; `generate` ← generate_host_invoices ᵒ
- `hosting.logs`: `list`⁺ ← list_logs
- `hosting.orders`: `check_bulk_promotion_code` ← check_bulk_promotion_code; `create_host` ← create_host_order; `modify_host` ← modify_host; `modify_host_cost` ← modify_host_cost; `convert_to_retailer_host` ← convert_to_retailer_host_order; `get_daily_backup_cost` ← daily_backup_order_cost ᵒ; `create_daily_backup` ← daily_backup_order ᵒ; `create_wordpress_support` ← wordpress_support_order ᵒ; `create_smtp_ip` ← create_smtp_ip_order; `create_retailer` ← create_retailer_order; `modify_retailer_cost` ← modify_retailer_cost; `modify_retailer` ← modify_retailer; `create_retailer_host` ← create_retailer_host_order; `modify_retailer_host` ← modify_retailer_host; `convert_retailer_host_to_host` ← convert_retailer_host_to_host; `transfer_host_between_retailers` ← transfer_host_between_retailers
- `hosting.php`: `list_extensions`⁺ ← list_php_extensions; `add_extension` ← add_php_extension; `remove_extension` ← remove_php_extension; `activate_memcached` ← active_memcached_extension ᵒ; `deactivate_memcached` ← deactivate_memcached_extension ᵒ; `get_memcached`⁺ ← active_memcached_extension_information ᵒ; `update_memcached_ram` ← update_memcached_ram; `get_ini_settings` ← get_php_ini_settings; `change_ini_settings` ← change_php_ini_settings; `reset_ini_settings` ← reset_php_ini_settings; `get_versions`⁺ ← get_php_versions; `set_version` ← set_php_version
- `hosting.pricing`: `get_all` ← show_all_services_pricing ᵒ; `get_host`⁺ ← show_host_pricing; `get_smtp_ip` ← show_smtp_ip_pricing; `get_addon_domain` ← show_addon_domain_pricing; `get_free_host`⁺ ← show_free_host; `list_host_plans` ← show_host_plan ᵒ; `get_wordpress_support` ← show_wordpress_support_pricing; `get_host_order_price` ← get_host_order_price; `get_convert_retailer_host_to_host_order_price` ← get_convert_retailer_host_to_host_order_price; `get_retailer` ← show_retailer_pricing; `list_retailer_plans`⁺ ← show_retailer_plan ᵒ
- `hosting.retailers`: `list`⁺ ← list_retailers; `get_resource_details` ← retailer_resource_details; `get_dns` ← get_retailers_dns; `create_or_update_dns` ← create_or_update_retailers_dns; `list_hosts`⁺ ← list_retailer_hosts; `activate_host` ← activate_retailer_hosts ᵒ; `suspend_host` ← suspend_retailer_hosts ᵒ; `terminate_host` ← terminate_retailer_hosts ᵒ; `get_resource_details_by_service_id` ← retailer_resource_details_by_service_id
- `hosting.smtp_ips`: `get` ← host_domains_smtpip ᵒ
- `hosting.ssl`: `list_domains_status`⁺ ← list_of_domains_ssl_status; `install_free_certificate` ← install_ssl_free_certificate; `install_certificate` ← install_ssl_certificate; `uninstall_certificate` ← uninstall_ssl_certificate; `toggle_force` ← toggle_ssl_force; `get_status` ← get_ssl_status; `change_status` ← change_ssl_status
- `hosting.scans`: `get_current_status` ← get_current_scan_status; `start_wordpress` ← wordpress_scan ᵒ; `get_wordpress_result`⁺ ← get_wordpress_scan_result; `get_wordpress_report` ← get_wordpress_scan_report; `get_file_results`⁺ ← get_file_scan_results; `start_file` ← start_new_file_scan; `get_file_price` ← get_file_scan_price
- `hosting.scripts`: `install` ← install_script
- `hosting.settings`: `get` ← show_all_reseller_settings
- `hosting.subdomains`: `get` ← get_host_subdomain; `delete` ← remove_host_subdomain; `list`⁺ ← list_subdomains; `create` ← add_host_subdomain
- `hosting.translations`: `get` ← get_all
- `paas.applications`: `delete_via_put` ← put_delete_an_application ᵒ; `delete` ← delete_an_application; `generate_signed_upload_url` ← generate_a_signed_upload_url; `check_name_availability` ← check_application_name_availability; `list_delete_reasons`⁺ ← list_delete_reasons; `list_images`⁺ ← list_application_images; `update_parameters` ← update_application_parameters; `set_image_retention_limit` ← set_image_retention_limit; `rollback_image` ← roll_back_an_application_image ᵒ; `delete_image` ← delete_an_application_image; `get_ai_response`⁺ ← get_the_ai_response; `generate_ai_response` ← generate_an_ai_response; `list_deployments`⁺ ← list_deployments_in_the_namespace ᵒ; `get_source_code_info` ← get_source_code_info; `validate_file_path` ← validate_a_file_path; `deploy_uploaded_file` ← deploy_an_uploaded_file; `get_template_config_details`⁺ ← get_template_config_details; `change_image_tag` ← change_the_image_tag; `change_replica_count` ← change_replica_count; `generate_ci_cd_webhook` ← generate_the_ci_cd_webhook; `remove_ci_cd_webhook` ← remove_the_ci_cd_webhook; `get_ci_cd_webhook` ← get_the_ci_cd_webhook; `delete_service` ← delete_an_application_service; `switch_source_to_git` ← switch_the_source_to_git; `switch_source_to_binary_file` ← switch_the_source_to_a_binary_file; `deploy_from_file_path` ← deploy_from_a_file_path; `check_readiness` ← check_readiness; `sync_persistent_volumes` ← sync_persistent_volumes; `list_features` ← list_application_features; `run_feature_action` ← run_a_feature_action; `list_pods`⁺ ← list_pods; `get_pod_logs` ← get_pod_logs; `get_pod_metrics`⁺ ← pod_metrics ᵒ; `get_pod_metric_series` ← pod_metric_series; `restart_pod` ← restart_a_pod; `get_pod` ← get_a_pod; `list_events`⁺ ← list_events; `list_builds`⁺ ← list_builds; `redeploy_build` ← redeploy_a_build; `update_build_history_limit` ← update_the_build_history_limit; `list_deployment_names` ← list_deployment_names_for_an_application; `get_service_details` ← get_application_service_details; `validate_source` ← validate_an_application_source; `list`⁺ ← list_applications; `power_on` ← power_on_an_application; `power_off` ← power_off_an_application; `restart` ← restart_an_application; `create` ← create_an_application; `rate_ai_response` ← rate_an_ai_response; `update_source` ← update_application_source; `get_parameters`⁺ ← get_application_parameters; `get_upgrade_template`⁺ ← get_the_upgrade_template; `upgrade_template` ← upgrade_the_application_template; `list_services_for_template_upgrade`⁺ ← list_application_services_for_a_template_upgrade; `change_resources` ← change_resources_v2_supports_disks ᵒ
- `paas.account`: `list_namespaces`⁺ ← list_my_namespaces; `create_namespace` ← create_a_namespace; `delete_namespace` ← delete_a_namespace; `list_api_keys`⁺ ← list_api_keys; `create_api_key` ← create_an_api_key; `update_api_key` ← update_an_api_key; `delete_api_key` ← delete_an_api_key; `get_user_settings` ← get_user_settings
- `paas.backups`: `list`⁺ ← list_backups; `create` ← create_a_backup; `restore` ← restore_a_backup; `preview_restore` ← preview_a_restore; `pause_or_resume_schedule` ← pause_or_resume_the_backup_schedule; `set_schedule_count` ← set_the_backup_schedule_count; `delete` ← delete_a_backup; `list_available_buckets`⁺ ← list_buckets_available_for_a_backup ᵒ; `upload_to_cloud_storage` ← upload_a_backup_to_cloud_storage; `prepare_download` ← prepare_a_backup_download; `download` ← download_a_backup
- `paas.billing`: `get_credit` ← show_credit; `get_credit_chart` ← show_the_credit_chart; `charge_wallet` ← charge_the_wallet; `list_usage_by_namespace`⁺ ← list_usage_by_namespace; `list_usage_by_deployment` ← list_usage_by_deployment; `claim_gift` ← claim_a_gift
- `paas.catalog`: `list_active_templates`⁺ ← list_active_templates; `get_template` ← get_a_template; `list_active_clusters`⁺ ← list_active_clusters; `list_allowed_resource_values` ← list_allowed_resource_values; `list_plans`⁺ ← list_plans; `list_plans_for_template`⁺ ← list_plans_for_a_template; `list_template_categories`⁺ ← list_template_categories; `list_cost_plans_for_default_cluster`⁺ ← list_cost_plans_for_the_default_cluster; `list_cost_plans_for_cluster`⁺ ← list_cost_plans_for_a_cluster; `list_zones`⁺ ← list_zones_data_centers ᵒ; `get_template_total_cost`⁺ ← get_template_total_cost
- `paas.environment`: `get_variables`⁺ ← get_environment_variables; `update_variables` ← update_environment_variables; `delete_config_map` ← delete_a_config_map; `delete_secret` ← delete_a_secret; `parse_env_file` ← parse_an_env_file; `list_config_maps`⁺ ← list_config_maps; `list_secrets`⁺ ← list_secrets; `list_configs_and_secrets`⁺ ← list_configs_and_secrets; `create_or_update_config_map` ← create_or_update_a_config_map; `create_or_update_secret` ← create_or_update_a_secret
- `paas.jobs`: `list`⁺ ← list_jobs; `get` ← get_a_job; `get_logs`⁺ ← get_job_logs
- `paas.networking`: `check_whether_domain_exists` ← check_whether_a_domain_exists; `list_domains_of_service` ← list_domains_of_a_service; `list_services`⁺ ← list_services; `create_service` ← create_a_service; `add_or_change_service_ports` ← add_or_change_service_ports; `add_load_balancer_service` ← add_a_load_balancer_service; `delete_service` ← delete_a_service; `add_domain_route` ← add_a_domain_route; `update_domain_route` ← update_a_domain_route; `delete_domain_route` ← delete_a_domain ᵒ
- `paas.registries`: `list`⁺ ← list_registries; `create` ← create_a_registry; `get` ← get_a_registry; `delete` ← delete_a_registry
- `paas.source_control`: `start_github_redirect` ← start_the_github_redirect; `complete_github_callback` ← complete_the_github_callback; `list_github_repositories`⁺ ← list_github_repositories; `disconnect_github` ← disconnect_github; `list_github_branches`⁺ ← list_github_branches; `list_private_git_accounts`⁺ ← list_private_git_accounts; `create_private_git_account` ← create_a_private_git_account; `get_private_git_account` ← get_a_private_git_account; `update_private_git_account` ← update_a_private_git_account; `delete_private_git_account` ← delete_a_private_git_account; `list_private_git_branches`⁺ ← list_private_git_branches; `list_private_git_repositories`⁺ ← list_private_git_repositories
- `paas.system`: `healthcheck` ← show_healthcheck ᵒ
