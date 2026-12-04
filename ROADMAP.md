# DataInsight Roadmap

Status: **Phases 0–5 complete. Phase 6 is in progress.** Phases 1–4 form the first functional MVP; each phase has its own plan, build, verification, and documentation review before moving forward.

## Phase 0 — Product and architecture

**Deliverables:** MVP scope, stack review, architecture, data model, repository structure, roadmap, and living project documentation.

**Acceptance:** architecture keeps deterministic analytics separate from LLM providers; documents upload/privacy boundaries, leakage controls, provisional limits, API direction, persistence model, and phase gates.

**Status:** complete.

## Phase 1 — Dataset upload and profiling foundation

**Build delivered:** Next.js App Router and FastAPI workspace; CSV, XLS, XLSX, and tabular JSON parsing; upload, row, column, and cell limits; schema inference; duplicate/missingness profile; first 30 row preview; cleaning preview/apply (duplicate rows, fully empty rows, text trimming); responsive upload experience; TTL-backed transient in-memory dataset IDs; safe structured API errors.

**Verification:** 9 API tests pass; Ruff passes; Next.js ESLint and production build pass; live HTTP smoke confirms page response, health, CSV upload/profile, and cleaning preview. Interactive browser verification was unavailable because the browser relay returned Access denied. One Starlette deprecation warning remains for the test client's httpx transport.

**Limitations:** the in-memory dataset registry requires one API worker; multipart parser may briefly spool request bytes to local temporary storage; only the first worksheet is imported; JSON is limited to scalar tabular shapes; visual browser interaction still needs a pass when the browser relay is available.

**Status:** complete.

## Phase 2 — Automated EDA and dashboard

**Build delivered:** Deterministic numeric summaries (mean, median, spread, quartiles, IQR flags), category frequencies, date coverage, Spearman associations, explicit quality/distribution findings, and bounded histogram/category chart payloads. Added lazy-loaded Plotly charts, numeric tables, date coverage, association display, and evidence IDs to the dashboard.

**Verification:** 11 API tests pass; Ruff and ESLint pass; optimized Next.js build passes; live HTTP smoke confirms upload → EDA returns numeric summaries, a date range, chart bins, association, and findings. Interactive browser relay remains unavailable (Access denied).

**Limitations:** associations are descriptive and not causal; very high-cardinality text is omitted from category summaries; only the first four numeric and four category chart specs are returned; AI narratives and ML task planning follow in later phases.

**Status:** complete.

## Phase 3 — Analysis planning and model execution

**Plan:** define task eligibility, target selection, baseline metrics, split strategy, minimum data constraints, and reproducibility config.

**Build:** deterministic planner for classification, regression, clustering, anomaly detection, and constrained forecasting. Compare a small justified scikit-learn candidate set to a baseline. Pipelines prevent preprocessing leakage. Record split/CV details, metrics, warnings, and feature explanations (permutation importance initially; SHAP only when safe and useful).

**Acceptance:** planner rationale is inspectable; tests catch leakage-prone fitting boundaries, class imbalance, tiny data, missing target, and time ordering; results are reproducible; unsupported plans give reasons; metrics are task-appropriate and include limitations.

**Build delivered:** guided classification/regression with target selection, training-only CV model selection and a final holdout, dummy baselines, macro-F1/balanced accuracy or MAE/RMSE/R², and permutation importance. Added numeric clustering (K-means/silhouette), anomaly screening (Isolation Forest), and date/value forecasting with chronological holdout against a last-value baseline. All paths use fixed seeds, named identifier exclusion and explicit precondition messages; the dashboard explains model rationale and limitations.

**Verification:** 16 API tests pass including endpoint smoke, task metrics, unsupported targets, class support, forecasting, and clustering; Ruff, ESLint and optimized Next build pass. One Starlette/httpx test-client deprecation warning remains.

**Limitations:** synchronous work is capped at 100,000 rows and 40 features; forecasts use a straight-line trend without seasonal modeling or confidence intervals; permutation importance is not causal; SHAP is deferred until a supported explanation use case needs it.

**Status:** complete.

## Phase 4 — Grounded AI insights

**Plan:** define evidence schema, minimization, provider configuration, prompt injection defenses, response schema, and consent interaction.

**Build:** provider interface for Gemini and Ollama; offline/no-provider flow; explicit external-provider consent; send only aggregate selected evidence by default; validate structured narrative references and reject unsupported claims; allow users to ask constrained follow-up questions answered from the analysis result.

**Acceptance:** AI cannot create or modify metric values; each claim links to a known evidence ID or is rejected; consent-off makes no provider request; provider failures preserve all deterministic dashboard functionality; prompts and responses do not log raw records.

**Build delivered:** Added `/api/v1/analyses/explain` with offline deterministic summaries, localhost-only Ollama support, and Gemini REST support. The API recomputes EDA/ML from the transient dataset, sends only bounded aggregate evidence, checks Gemini consent server-side, validates every returned evidence reference, and falls back to deterministic claims on provider errors. Added dashboard controls with Gemini consent and a computed evidence disclosure.

**Verification:** 21 API tests pass including consent-off request blocking, invalid evidence fallback, and evidence minimization; Ruff, ESLint and optimized Next build pass. One Starlette/httpx test-client deprecation warning remains.

**Limitations:** generated advice remains a suggestion for human review; provider response validation enforces evidence IDs but cannot prove prose is semantically faithful. No provider key is configured in this workspace, so live Gemini generation was not exercised. Ollama needs a separately installed local model.

**Status:** complete.

## Phase 5 — Authentication and persistent workspaces

**Plan:** finalize ownership, retention/deletion, RLS, Storage access, migration and backup decisions.

**Build:** Supabase authentication, projects, private dataset storage, saved analysis results/history, deletion flow, and downloadable report.

**Acceptance:** multi-user isolation verified at the DB and Storage policies; service secrets stay server-side; users can export/delete their work; reloading a project restores its analysis history.

**Build delivered:** Created a dedicated free-tier-compatible Supabase project in `ap-south-1`; added cookie-based Next.js sign-up/sign-in, PKCE email confirmation, session refresh proxy, private file storage, saved projects/datasets, persisted sanitized profiles and analysis results, history view, JSON report exports, dataset downloads, and deletion. Applied two migrations for owner-scoped Postgres RLS, explicit authenticated grants, and private Storage policies. FastAPI validates user tokens with Supabase Auth when configured and scopes transient datasets by verified user; local mode remains available with auth disabled.

**Verification:** 22 API tests pass including user ownership boundaries; Ruff, ESLint, and optimized Next build pass. Live API check returned 200 for health and 401 for upload without a token; Supabase Data API returned zero projects for an anonymous request. Migrations are present in the connected project and verified through table inspection, migration history, and a clean Supabase security-advisor result.

**Limitations:** sign-up and email confirmation were not exercised with a real mailbox/account. Cross-user isolation was validated through RLS policy inspection/advisors and transient-store tests; a second authenticated account test remains for Phase 6. Dataset restore currently supports download and re-upload; saved result history can be viewed after reload.

**Status:** complete.

## Phase 6 — Public-release readiness

**Build:** security review, dependency/update process, automated test and CI pipeline, resource limits, observability without sensitive data, rate limiting, accessibility/performance work, Docker deployment, backup/restore and incident guidance.

**Acceptance:** documented deployment from a clean checkout; health/readiness checks; migration procedure; security and privacy review; representative load and failure tests; no critical secrets or data in logs.

**Delivered so far:** non-root web/API Dockerfiles with health checks, standalone Next.js output, Compose, GitHub Actions API/web checks plus clean Compose startup and upload→EDA flow probes, per-caller in-process rate limits for upload/ML/explain requests, early rejection of oversized declared upload requests, environment examples, and deployment/operations docs covering migration, hosting trade-offs, backups, recovery, and incident response.

**Verification:** API suite passes (25 tests), including throttling and early size rejection, and Ruff passes; web ESLint and optimized production build pass; GitHub Actions passed API/web jobs, Compose image builds, clean stack startup, service HTTP probes, and an actual upload→EDA request through the running containers. A local concurrency smoke passed 10 simultaneous 1,000-row uploads and 10 EDA calls (all 200; upload p50/p95 0.049/0.058 s, EDA p50/p95 0.074/0.085 s on this workstation). This is a functional smoke, not a capacity benchmark. `git diff --check` passes. Docker is not installed locally, so CI provides container verification.

**Open before public launch:** exercise real signup/email and second-account RLS/Storage isolation; configure provider-level request-body and rate limits; run authenticated end-to-end and representative load/failure checks; finalize backup restore rehearsal. The API must remain one worker/replica until dataset state is shared. The application limiter is process-local and does not replace edge controls.

**Status:** in progress.

## Phase 7 — Expansion

Possible work, prioritized by customer evidence: SQL connectors, scheduled refresh and alerts, billing/quotas, team collaboration, integrations, scalable job queue, tenant administration, stronger model evaluation, audit tools, and additional deployments. No feature enters this phase without measurable user value and operational ownership.

## Progress log

| Date | Phase | Result |
| --- | --- | --- |
| 2026-12-03 | 0 | Created initial specification, stack assessment, architecture, data model, repository proposal, and gated roadmap. |
| 2026-12-03 | 1 | Built upload/profile/cleaning flow. 9 API tests, Ruff, ESLint, production build, and live HTTP upload smoke pass. |
| 2026-12-03 | 2 | Added computed EDA, bounded Plotly chart payloads, and evidence-backed findings. 11 API tests, lint/build, and live API smoke pass. |
| 2026-12-03 | 3 | Added supervised model selection, clustering, anomaly detection, constrained forecasting, evaluation baselines, and permutation importance. 16 API tests, Ruff, ESLint, and production build pass. |
| 2026-12-03 | 4 | Added consent-gated Gemini, localhost Ollama, offline evidence summaries, response validation, and dashboard controls. 21 API tests, Ruff, ESLint, and production build pass. |
| 2026-12-03 | 5 | Added Supabase Auth, RLS-backed private workspaces and file storage, persisted analysis history, delete/export, and API token ownership checks. 22 API tests, Ruff, ESLint, build, live auth gate, and Supabase security advisor pass. |
| 2026-12-04 | 6 | Added Dockerfiles, Compose, GitHub Actions, deployment/operations docs, request guards, and per-process rate limits. API tests (25), Ruff, web ESLint/build, CI container upload→EDA flow, and local 10-way upload/EDA smoke pass. Hosted auth isolation, edge controls, capacity, and restore rehearsal remain open. |
