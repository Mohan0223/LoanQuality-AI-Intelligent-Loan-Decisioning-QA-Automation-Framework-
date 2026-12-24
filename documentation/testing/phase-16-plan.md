# Phase 16 — Advanced QA

Status: **STARTED / TEST PLAN GATE**.

This phase expands validation beyond the completed core. It does not change business decisions or introduce production credentials.

## Work packages

- Contract: OpenAPI operation/response shape and error-envelope checks.
- Accessibility: keyboard navigation, labels, focus order, contrast and screen-reader names.
- Visual: deterministic screenshots at the supported viewport matrix with reviewed diffs.
- Security: authorized negative tests, redaction checks, CSRF/replay/ownership boundaries and dependency audit.
- Load: bounded synthetic baseline with explicit concurrency, timeout, resource and stop conditions.

## Evidence rules

Every result must identify source revision, environment, browser/tool version, test count, failures, and artifact hashes. No screenshots, traces, tokens, passwords, document bodies or raw personal data may be committed. A diagnostic failure is not a product failure unless the test contract says so.

## Entry and exit

Entry requires the existing core test harness and isolated synthetic accounts. Exit requires reproducible positive/negative results, zero unresolved critical findings in declared scope, and explicit limitations for unexecuted hosted or human scenarios.
