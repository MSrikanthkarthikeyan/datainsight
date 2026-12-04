# Changelog

Project changes are recorded here as work completes. Dates use the user's local timezone (Asia/Kolkata).

## Unreleased

- Phase 6: added non-root Docker images for the Next.js and FastAPI services, Docker Compose, GitHub Actions CI, and release deployment/operations guidance.
- Phase 6: documented process-local dataset limits, request size boundaries, edge rate-limit requirement, backup/recovery steps, and free-tier hosting trade-offs.
- Phase 6: GitHub Actions passed API tests/lint, web lint/build, Docker Compose builds and startup, plus HTTP smoke probes for both services.
- Phase 6: added a bounded in-process sliding-window limiter for upload and expensive analysis calls, early declared upload-size rejection, and middleware tests (25 API tests pass).
- Phase 6: ran a 10-way local upload/EDA smoke; all 20 requests returned successfully. Timing is recorded in the roadmap as a workstation-only functional check.
- Phase 6: CI now exercises CSV upload and computed EDA through the built, running Compose services.
- Phase 5: added Supabase Auth, owner-scoped RLS workspaces, private dataset storage, sanitized persisted profiles/results, history, download/delete, and FastAPI bearer validation.
- Phase 5: provisioned the dedicated Supabase project and verified two migrations; 22 API tests, Ruff, ESLint, optimized build, and live auth gate pass.

- Phase 4: added evidence-only offline explanations, consent-gated Gemini, localhost-only Ollama, validated evidence references, and deterministic fallback.
- Phase 4: added API/dashboard integration; 21 API tests, Ruff, ESLint, and optimized build pass.

- Phase 3: added deterministic task selection, leakage-safe preprocessing and CV, holdout metrics and baselines, clustering, anomaly screening, chronological trend forecasts, and permutation importance.
- Phase 3: added five-mode analysis controls/results in the dashboard and 16 API tests; pytest, Ruff, ESLint, and optimized build pass.
- Phase 2: added automated EDA statistics, date coverage, category frequencies, Spearman associations, evidence IDs, and a lazy-loaded Plotly dashboard.
- Phase 2: added EDA unit/API coverage; 11 API tests pass along with Ruff, ESLint, production build, and live HTTP EDA smoke.
- Phase 1: implemented the Next.js upload workspace and FastAPI CSV/Excel/JSON inspection, profiling, cleaning preview/apply, bounded transient storage, and expiry cleanup.
- Phase 1: added API tests (9 passing), Ruff checks, ESLint, production build verification, and a live HTTP upload/cleaning smoke check.
- Phase 1: recorded current limits (single API worker, first worksheet only, scalar tabular JSON, short-lived multipart temp spool) and the unavailable interactive browser check.
- Phase 0: documented product scope, stack trade-offs, architecture, transient-data and explicit-consent boundaries, proposed persistence model, API outline, repository layout, and phase acceptance criteria.
- Phase 0: confirmed the workspace was empty before project documentation was added.
