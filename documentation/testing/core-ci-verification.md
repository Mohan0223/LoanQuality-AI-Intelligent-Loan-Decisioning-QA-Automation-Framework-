# Hosted core CI verification

Publication and CI execution were explicitly approved by the project owner. The prepared source was pushed to [the selected public repository](https://github.com/Mohan0223/LoanQuality-AI-Intelligent-Loan-Decisioning-QA-Automation-Framework-). Private configuration/runtime files were excluded from the source commit. Earlier automatic-review rejection is historical and no longer blocks the approved publication.

## First hosted run and bootstrap correction

[Run51282564737](https://github.com/Mohan0223/LoanQuality-AI-Intelligent-Loan-Decisioning-QA-Automation-Framework-/actions/runs/51282564737), commit`6e59ba6aaf153eb5ee5bf3b9e5025123062c3c11`, failed during dependency installation. It did not reach application tests. The fail-closed metadata exporter correctly rejected missing test reports. No graph or hosted application success was claimed from this run.

The fresh Python3.13 environment bootstrapped pip25.3. `pip-tools==7.7.0` requires pip>=26.2.2 and setuptools, but the earlier compiler output excluded these packaging tools from the hashed development lock. The pre-existing local tools had hidden that gap. Development inputs now explicitly pin the locally verified **pip26.3 and setuptools84.2.1**, and the lock is regenerated with `pip-compile --allow-unsafe --generate-hashes --strip-extras`. The flag includes these packaging tools in the hash lock; it does not disable hash validation. Every prior application/development pin was checked unchanged.

A new setup-safety regression validates pip-tools' actual non-extra dependency metadata against explicit, version-compatible hashed lock entries. Five setup-safety cases passed, strict MyPy passed, and a new disposable virtual environment starting at pip25.3 successfully installed the entire development lock with `--require-hashes` and passed `pip check`. Existing environments, credentials and database state were preserved.

Automatic workflow triggers include code/configuration, RTM and manual test-data changes; result-only narrative/metadata updates are excluded so recording a completed run does not recursively trigger another full run. `workflow_dispatch` remains available. No deployment or repository-protection policy is implied by this filtering.

The owner explicitly approved the correction and necessary CI follow-ups. The corrected source was pushed as `fdd7c67e55b480e79b77300bd4935a56ec46288f`. The earlier publication-review block is resolved; no new approval was assumed.

## Verified successful hosted run

[Run51285631480](https://github.com/Mohan0223/LoanQuality-AI-Intelligent-Loan-Decisioning-QA-Automation-Framework-/actions/runs/51285631480) completed **successfully** on Windows2025 using Python3.13.12, Node24.17.0 and actual PostgreSQL17.12. The approved publication, clean hash-locked setup, reference migrations/seeds, every required test step, schema validation, metadata export/upload and project-owned PostgreSQL shutdown passed.

The uploaded `core-qa-summary` artifact was downloaded and inspected. It contains **only `summary.json`**,614 bytes compressed, with these verified counts and report hashes:

| Required positive suite | Passed | Failures / errors / skips |
| --- | --- | --- |
| Backend |491 |0 /0 /0 |
| Independent live HTTP |59 |0 /0 /0 |
| Independent PostgreSQL |30 |0 /0 /0 |
| Newman requests |27 |0 /0 /0 |
| Edge browser |37 |0 /0 /0 |

The added backend case is the bootstrap-lock regression. The Newman journey made150 assertions; its separate negative probe made151 assertions with exactly one intentionally failed assertion. The Edge regression passed37 cases and its separate public diagnostic probe failed exactly once as required. These intentional failures are excluded from positive suite counts. Seven Node reporter checks and25 framework/evidence checks passed. Both current-schema drift checks passed and the owned PostgreSQL cluster stopped successfully.

[Machine-readable evidence](core-ci-results.json) preserves the source commit, run/artifact IDs, uploaded aggregate report metadata and bounded verification details. No raw authenticated reports, bodies, cookies, mail, screenshots, traces or videos were uploaded as artifacts. Downloaded job logs were retained only in ignored local storage; a JWT-shaped-value scan found zero matches. This is a bounded check, not a comprehensive secret guarantee.

The actual hosted audit still reports **zero critical, five high and five moderate** legacy development-tool findings. The explicitly documented critical-level gate passed; the remaining findings are unresolved. This run establishes the hosted CI requirement's scoped implementation and PostgreSQL17 compatibility, alongside earlier local PostgreSQL18 evidence. It does not establish human acceptance, production/security readiness, full manual-review resolution or graph completion. All130 human cases remain NOT_RUN; Neo4j remains uninstalled.

## Repeat verification of published traceability

[Run51329527154](https://github.com/Mohan0223/LoanQuality-AI-Intelligent-Loan-Decisioning-QA-Automation-Framework-/actions/runs/51329527154) also completed **successfully**, testing commit `de92f7bd571fc1d981897a48fcabfa00839181f7`, which includes the published CI evidence and scoped RTM update. Every required job step passed, including fresh dependency/database setup, backend, API/SQL/Newman, Edge regression and diagnostic probe, schema validation, metadata export/upload and owned-cluster shutdown.

Artifact `17662156637` was downloaded and verified to contain only `summary.json` (612 bytes compressed). Its source commit matches the tested commit and its positive counts are again backend491, HTTP59, database30, Newman27 and browser37, with zero failures, errors or skips in every positive suite. The machine-readable record preserves this second uploaded summary and its report hashes separately from the first successful run.

This final evidence-only documentation update does not change the tested implementation or canonical test data and is outside the workflow's automatic path filters. The acceptance and Neo4j limitations above remain in effect.
