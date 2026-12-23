# Phase 9 verification record

Date: **16 December 2026**. Scope: manual QA deliverables, agent-guided exploration and the expiry wording correction. The Phase 8 **599** automated passes remain the prior baseline; they are not new Phase 9 executions or manual passes.

## Artifacts and human execution

[The manual guide](phase-9-manual-testing.md) explains the editable workbooks, canonical CSVs, environment, entry/exit criteria, design techniques, evidence rules and bug lifecycle. The pack has **104 NOT_RUN human cases**, 84 requirement-level charters plus 20 focused cases, four exploration charters and an empty human execution log. All 84 RTM requirements map to actual defined planned case IDs. Requirement-level planning coverage does not imply complete focused coverage or acceptance.

One actual defect is recorded, **BUG-09-001**, S4/P2, VERIFIED by agent observation; human acceptance/closure remain pending. No sample bugs are entered as discoveries. FR-QA-001 advances to PARTIAL. RTM implementation totals are **55 PARTIAL, 29 PLANNED**; no whole requirement is accepted. Human actual/date/evidence fields remain blank, including the case associated with the observed defect.

## Observed agent session

Successful session: **EXP09-9ae6540aec4a**, 16:42:31–16:46:39 UTC. Microsoft Edge **159.0.4402.55**, headless, desktop1280x900, isolated test API8001/UI5173. [Sanitized journal](../../qa/reports/phase9-exploration/EXP09-9ae6540aec4a/journal.json) explicitly records `AGENT_GUIDED_INTERACTIVE`, `human_manual_execution=false`, setup classification, source fingerprint and per-action timestamps. Accounts were registered/verified/signed in through scripted UI setup; these setup actions are not human test results.

An owned generated identity PDF expired UTC yesterday was uploaded. Effective status was Expired, while the current card claimed “Content removed; metadata retained” and document history claimed “Content removed.” Reload reproduced the wording. Guarded SQL returned only metadata/flags: **purged=false**, **encrypted_content_present=true**. Download returned **410** before and after the fix. Expiry blocks download but does not prove retention purge.

The correction changes both display locations in `frontend/src/pages/KycPage.tsx` to **Download unavailable**, preserving the metadata qualifier on the current card. [Before](../../qa/reports/phase9-exploration/EXP09-9ae6540aec4a/expired-evidence-before.png) and [after](../../qa/reports/phase9-exploration/EXP09-9ae6540aec4a/expired-evidence-after.png) captures retain the evidence; the after image was visually inspected. The new wording, Expired badge, disabled download and unchanged storage flags were observed after page reload. Backend behavior was not changed. [Source fingerprints](manual/exploration-build.json) identify the application source before/after; their exact scope excludes dependencies/tests/docs and is stated in the file.

A separately registered applicant B requested A's case endpoint and received **404**, with only `Not Found`; B's UI showed its own empty application list. This session did not attempt B's direct document endpoint and does not claim the complete owner matrix. Both generated accounts and their related records were removed by guarded run-scoped cleanup; the journal records `SCOPED_CLEANUP_COMPLETED` for two accounts. Owned API/Vite processes exited successfully.

The first session, **EXP09-d5212c3097bb**, stopped on an input/terminal harness failure before any account setup or application action. Its journal is preserved. It is neither an application defect nor a passing test. The harness now uses a private append-only command queue, and future stdout is ASCII-escaped JSON to avoid terminal encoding artifacts. UTF-8 saved evidence preserves the observed text. Snapshot URL is read from the actual DOM after inspection in future sessions. Transient loading observations are not classified as defects.

## Reproducible checks

```powershell
& 'D:/Anaconda/python.exe' scripts/build_manual_workbooks.py
& 'backend/.venv/Scripts/python.exe' -m ruff check --config backend/pyproject.toml scripts/build_manual_workbooks.py scripts/run_exploratory_session.py scripts/run_frontend_tests.py qa/exploration/interactive.py
& 'backend/.venv/Scripts/python.exe' -m ruff format --check --config backend/pyproject.toml scripts/build_manual_workbooks.py scripts/run_exploratory_session.py scripts/run_frontend_tests.py qa/exploration/interactive.py
Push-Location frontend
npm.cmd run build
Pop-Location
# Requires the project's isolated PostgreSQL target and free owned ports:
& './scripts/setup-local.ps1' -PythonExe 'D:/Anaconda/python.exe'
& 'backend/.venv/Scripts/python.exe' scripts/run_frontend_tests.py --phase phase9 --match kyc
```

The runner now accepts `--phase phase9` to keep fresh report names separate from prior phases. It continues to collect the existing browser suite; `--match kyc` selects the four KYC cases. It uses an independent QA interpreter, fresh fixture/temp scope and ephemeral signing/rate controls, and stops only its owned servers. Interactive exploration can be started with the backend interpreter and `scripts/run_exploratory_session.py`; use its newly emitted command-file path, append one JSON action per line, observe completion before dependent actions, and finish with `{"action":"finish"}` to trigger guarded cleanup. It has no unattended success criterion or manual-pass output.

## Final observed results

- **4 KYC browser cases passed**, 29 deselected, zero failures/errors/skips, 16.630 seconds. [HTML](../../qa/reports/phase9-browser-targeted.html) and [JUnit](../../qa/reports/phase9-browser-targeted.xml) are retained locally.
- **9 manual-evidence validator regressions passed**, zero failures/errors/skips. [Tests](../../scripts/tests/test_manual_workbooks.py) reject formula payloads, duplicate/undefined IDs, unexecuted cases with actual results, unsupported PASS claims, missing defects, and agent observations entered into the human log. [Run output](../../qa/reports/phase9-manual-validator.txt) is retained.
- Frontend TypeScript/Vite build passed, **2,364 modules**; scoped Ruff lint/format checks and canonical CSV/workbook ZIP/XML validation passed. No dependency was added or upgraded.
- Initial browser run: **3 passed, 1 failed** because the screenshot naming check rejected `phase9`. The failed HTML/XML are preserved with a unique run suffix. Adding Phase 9 to the existing report-label allowlists corrected the harness; the four-case rerun above passed. This was not classified as a product defect.
- Guarded read-only handoff checks found **zero account/session/loan/finance/KYC/control/decision fixtures** in both databases. Each retains migration head **0006_policy_publication_keys**, 28 application tables, five roles, 25 permissions, five products and one checksum-checked seed policy; 18 runtime privileges and three immutable triggers passed per database. Owned ports8001/5173 were free, and the project PostgreSQL cluster was stopped with data/keys preserved.
- A bounded scan of **19 Phase 9 artifacts**, including failed reports, exploration journals, canonical CSVs and workbook XML, found no known configured/test password/key/URL or JWT-shaped matches. This is not a comprehensive secret audit; private local mailbox state was excluded deliberately.

[Machine-readable results and handoff counts](manual/verification-summary.json) preserve the scoped evidence. No full Phase 8 gate rerun, human execution, Excel GUI validation, three-browser result, accessibility audit or coverage percentage is claimed for this copy/documentation change.
