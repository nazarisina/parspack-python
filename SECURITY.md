# Security policy

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub's
[private vulnerability reporting](https://github.com/nazarisina/parspack-python/security/advisories/new)
for this repository. Do not open a public issue.

Include the affected version, a description, and steps to reproduce. **Never include a real
Parspack API token, API key, or other credential** in a report, a log or a test case; use a
placeholder such as `tok_SENTINEL_0123456789abcdef`.

You can expect an acknowledgement within a week. Fixes are released as patch versions and
noted in `CHANGELOG.md`.

## Scope

This SDK is unofficial and not affiliated with Parspack. Vulnerabilities in the Parspack
platform or its APIs should be reported to Parspack, not here.

In scope, for example:

- a credential appearing in a log record, exception message, `repr`, pickled exception or
  `PreparedRequest`;
- a credential sent to an origin other than the configured product base URLs;
- a destructive or billable operation sent despite the safety options that should refuse it.

## Supported versions

Only the latest release receives fixes.
