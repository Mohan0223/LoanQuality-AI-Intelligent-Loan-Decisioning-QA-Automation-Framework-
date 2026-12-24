# Deployment readiness

Status: **DEMO/QA READY; PRODUCTION NOT READY**

## Green local gates

- Backend Ruff and strict MyPy pass.
- Frontend TypeScript/Vite production build passes.
- Review/evidence domain, persistence, and concurrency checks pass in the exercised scope.
- Axios was upgraded to 1.23.0; installation reported zero vulnerabilities.

## Production blockers

- Latest working-tree changes have not been validated by hosted CI.
- Human acceptance cases remain unexecuted.
- Full release, rollback, backup/restore, RPO/RTO, security, accessibility, visual, and load evidence is incomplete.
- Phase 15 ML is advisory-only and not integrated into decisions.
- Graph/Neo4j is explicitly skipped.

## Release rule

The application may be deployed only to an isolated QA/demo environment with synthetic data. Production deployment requires hosted CI on the release commit, documented migration/recovery evidence, human acceptance sign-off, and explicit approval to close the listed deferred items.

The guarded [`deploy-demo.yml`](../../.github/workflows/deploy-demo.yml) workflow now builds backend/frontend first and triggers Render/Vercel only when the corresponding deploy-hook secrets are configured. Missing hooks produce a build-only result and do not deploy.

The manual [`smoke-demo.yml`](../../.github/workflows/smoke-demo.yml) workflow checks deployed API health/version, frontend reachability, and the exact frontend-origin CORS preflight.
