# Core manual-review domain verification

Date: 23 December 2026. Status: **LOCAL DOMAIN STEP VERIFIED; FEATURE INCOMPLETE**.

This is the preserved first domain-step record. The subsequent [persistence verification](core-review-persistence-verification.md) documents migration 0007 and the transactional service; statements below about pending migration describe the earlier step. The domain now permits revision zero to represent genuinely missing KYC, which remains ineligible for approval.

Implemented [resolution guards](../../backend/app/services/manual_review.py) and [49 focused cases](../../backend/tests/test_manual_review.py), following [ADR 0006](../architecture/adr-0006-assigned-manual-resolution.md). No dependency, database, API registration, existing decision or notification template changed. No account or standing grant was created.

From `backend` in PowerShell:

```powershell
& '.venv/Scripts/python.exe' -m pytest tests/test_manual_review.py -q -o 'cache_dir=D:/Automated Loan Decisioning QA Framework/.local/manual-review-pytest-cache' --junitxml=reports/core-review-domain.xml
& '.venv/Scripts/python.exe' -m mypy
& '.venv/Scripts/python.exe' -m ruff check app tests
& '.venv/Scripts/python.exe' -m ruff format --check app tests
```

Observed: **49 passed in 0.17 seconds**, zero failures/errors/skips. Strict MyPy passed all 70 source files; backend Ruff lint/format checks passed all 70 files. JUnit remains in ignored `backend/reports/core-review-domain.xml`.

Adjacent regression: `tests/test_decision_engine.py` and `tests/test_manual_review.py` passed together: **138 cases in 0.32 seconds**, zero failures/errors/skips, retained in ignored `backend/reports/core-review-and-engine.xml`. This includes the same 49 review cases, so these counts are not additive. The nine manual-workbook evidence checks also passed. Canonical CSV and workbook validation confirmed 130 NOT_RUN human cases and one existing actual defect; only the derived RTM workbook was rebuilt. RTM now has 58 PARTIAL and 26 PLANNED requirements, with no accepted whole requirement.

The initial invocation failed before collection because this Windows/Pytest configuration rejected the relative cache directory containing `..`. The absolute path above corrected it. This startup failure is not counted as an application test result. No database startup/cleanup was necessary.

Coverage includes both outcomes and staff roles; active/verified/read/assignment checks; self-review/base-admin denial; grant scope/revocation/exact expiry; original references; stale/resolved/terminal states; approval evidence; strict input and fixed private errors. These are pure checks. All facts require a coordinated locked reload before any write.

Hosted run51329527154 tested source `de92f7bd571fc1d981897a48fcabfa00839181f7` before this local addition. Its historical success does not certify this step. Migration, simultaneous database races, HTTP authorization/privacy, UI, delivery and new hosted verification remain pending. FR-REV-001/002 are not accepted; all 130 human cases remain NOT_RUN. Graph remains deferred.
