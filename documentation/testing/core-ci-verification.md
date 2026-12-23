# Hosted core CI verification

Publication and CI execution were explicitly approved by the project owner. The prepared source was pushed to [the selected public repository](https://github.com/Mohan0223/LoanQuality-AI-Intelligent-Loan-Decisioning-QA-Automation-Framework-). Private configuration/runtime files were excluded from the source commit. Earlier automatic-review rejection is historical and no longer blocks the approved publication.

## First hosted run and bootstrap correction

[Run51282564737](https://github.com/Mohan0223/LoanQuality-AI-Intelligent-Loan-Decisioning-QA-Automation-Framework-/actions/runs/51282564737), commit`6e59ba6aaf153eb5ee5bf3b9e5025123062c3c11`, failed during dependency installation. It did not reach application tests. The fail-closed metadata exporter correctly rejected missing test reports. No graph or hosted application success was claimed from this run.

The fresh Python3.13 environment bootstrapped pip25.3. `pip-tools==7.7.0` requires pip>=26.2.2 and setuptools, but the earlier compiler output excluded these packaging tools from the hashed development lock. The pre-existing local tools had hidden that gap. Development inputs now explicitly pin the locally verified **pip26.3 and setuptools84.2.1**, and the lock is regenerated with `pip-compile --allow-unsafe --generate-hashes --strip-extras`. The flag includes these packaging tools in the hash lock; it does not disable hash validation. Every prior application/development pin was checked unchanged.

A new setup-safety regression validates pip-tools' actual non-extra dependency metadata against explicit, version-compatible hashed lock entries. Five setup-safety cases passed, strict MyPy passed, and a new disposable virtual environment starting at pip25.3 successfully installed the entire development lock with `--require-hashes` and passed `pip check`. Existing environments, credentials and database state were preserved.

Automatic workflow triggers include code/configuration, RTM and manual test-data changes; result-only narrative/metadata updates are excluded so recording a completed run does not recursively trigger another full run. `workflow_dispatch` remains available. No deployment or repository-protection policy is implied by this filtering.

The corrected source is prepared locally but has not been pushed. Automatic approval review treated the owner approval as limited to the earlier reviewed commit and rejected the additional dependency/workflow payload. Explicit approval for the CI correction and necessary CI follow-up changes is required before another push. A subsequent hosted run must verify the current backend suite, independent API/SQL/Newman/browser gates and PostgreSQL17 compatibility; those results remain pending. Local PostgreSQL18 evidence and planned Neo4j cases remain separate. Graph infrastructure is not installed or declared accepted by this CI work.
