# DataInsight Architecture

## Phase 0 decision record

### Stack evaluation

| Area | Decision | Reason and trade-off |
| --- | --- | --- |
| Web | Next.js App Router + TypeScript | Fits the requested React stack and provides routing, server rendering, and a conventional deployable web app. The analysis UI will use client components only where interaction requires them. A plain Vite SPA would be simpler, but offers little benefit for the planned public SaaS shell. |
| UI | Tailwind CSS + shadcn/ui | Fast, accessible building blocks that remain source-owned and easy to customize. Avoid a heavy proprietary component system. |
| API | FastAPI | Python analytics libraries run natively and Pydantic gives typed request/response boundaries. Keep the service modular; do not split into microservices for the MVP. |
| Data analysis | Pandas + NumPy + SciPy | Broad compatibility and mature statistics. Polars is a possible future backend if measured workloads justify migration; supporting two dataframe engines now adds complexity without a demonstrated need. |
| ML | scikit-learn first; Statsmodels for selected statistical methods | A consistent pipeline API supports leakage-safe preprocessing and evaluation. XGBoost is deferred until benchmarked use cases justify its added native dependency and packaging cost. |
| Explanations | Provider-neutral adapter; Gemini and Ollama are optional | Enables hosted quality or local privacy without coupling analysis code to one provider. Do not add LangGraph in the MVP: a single grounded generation call is easier to audit; orchestration can be added when workflows need it. |
| Charts | Plotly | Good interactive analytical charts. Render only bounded, aggregated chart data in the browser; never send an unbounded raw table to the chart layer. |
| Persistence | Supabase Auth, Postgres, private Storage in Phase 5 | Gives managed auth and Postgres with RLS policies. Supabase remains an operational dependency for hosted persistent workspaces, while the local MVP must work without it. |
| Background work | Synchronous bounded jobs initially | Avoid Celery/Redis until measured job duration or concurrency requires a queue. Long-running upload/analysis will gain a job API and queue in the scalability phase. |

### System boundaries

```mermaid
flowchart LR
  Browser[Next.js browser UI] -->|file upload / typed API| API[FastAPI]
  API --> Ingest[Validation and parsing]
  Ingest --> Core[Deterministic analytics core]
  Core --> Result[Typed analysis result]
  Result --> UI[Dashboard and evidence]
  Result -->|explicit opt-in, minimized evidence only| LLM[Gemini adapter or local Ollama]
  LLM -->|narrative tied to evidence IDs| UI
  API -. Phase 5 .-> Auth[Supabase Auth]
  API -. Phase 5 .-> DB[Supabase Postgres / private Storage]
```

The analytics core must be importable and testable without FastAPI, Supabase, network access, or an LLM. LLM output is schema-validated and can only reference evidence IDs already present in the analysis result. If the provider fails, the computed report remains usable.

### MVP request flow

1. Browser validates file extension and size for user feedback; API repeats all security checks. Multipart parsing can briefly spool uploads to local temporary storage before the file is closed after inspection.
2. API parses CSV, Excel, or JSON with explicit row, column, byte, and parse-time limits. Reject unsupported encodings, malformed files, and suspicious archives safely.
3. A cleaning preview reports inferred types, nulls, duplicate rows, constant columns, likely identifiers, and parsing issues. No irreversible cleaning occurs without showing its effects.
4. The deterministic profiler emits summary statistics, associations, quality findings, and bounded chart specifications.
5. The analysis planner proposes eligible methods with rationale. A requested target is explicit for supervised learning. Unsupported methods are skipped with reasons, never substituted silently.
6. Evaluation uses leakage-safe pipelines and deterministic seeds. Results include holdout/CV strategy, metrics, baseline comparison, limitations, and model version/configuration.
7. Optional AI receives only minimized aggregate evidence and prompt context after explicit user opt-in. Raw rows and original files are excluded by default.

## MVP specification (Phases 1–4)

### Users and jobs to be done

Small retailers and online sellers need to answer questions such as “What changed in sales?”, “Which products or periods are unusual?”, and “Can we estimate next month?” without writing SQL or Python. The product should show what it found, why a method was selected, how reliable the result is, and a practical next action.

### In-scope capabilities

- Upload CSV, XLSX/XLS (within documented parser support), and JSON records.
- Inspect schema and preview; report data quality and let users choose safe cleaning actions.
- Profile numeric, categorical, date, and boolean columns; compute missingness, distributions, quantiles, cardinality, duplicates, and sensible associations.
- Generate a concise EDA dashboard with evidence-bound findings and interactive charts.
- Offer guided supervised analysis (classification/regression after target selection), clustering, anomaly screening, and time-series forecasting only when preconditions are met.
- Compare eligible models to a baseline using appropriate holdout or cross-validation, show metrics and limitations, and expose feature importance/explanation where supported.
- Generate optional natural-language summaries grounded in computed result IDs, with provider and data-sharing consent visible.

### Out of scope until later phases

- SQL database connectors, streaming ingestion, scheduled monitoring/alerts, team collaboration, billing, enterprise SSO, arbitrary agent execution, and automatic actions in third-party systems.
- Persistent dataset storage or authentication before Phase 5.
- Claims of causal effect, guaranteed forecast accuracy, or “AI knows the best action.” Recommendations are hypotheses with evidence and caveats.

### Quality and safety requirements

- API has configurable conservative upload limits (initial implementation: 20 MiB, 250,000 rows, 200 columns, and 5 million cells). Profile may sample large data only when the sampling method is disclosed. These limits must be configurable and documented.
- Never execute uploaded code, spreadsheet macros, SQL text, or formulas. Treat all cell contents as untrusted text.
- Detect target leakage risks; fit imputers, encoders, scalers, feature selection, and resampling inside each training fold only.
- Keep identifiers out of default predictors; warn on high-cardinality and suspiciously target-derived columns.
- Use deterministic seeds and preserve analysis configuration in the result.
- Return stable, typed error codes without leaking stack traces or file contents.
- Bound CPU, memory, cardinality, chart points, and request duration. No unbounded synchronous model run.
- External LLM use defaults off, requires explicit consent, sends only summarized evidence, and indicates provider/model in the result.

## Repository layout

```text
.
├── apps/
│   ├── web/                 # Next.js App Router, feature modules, accessible UI
│   └── api/                 # FastAPI app and Python package
│       ├── app/api/         # HTTP routes and schemas
│       ├── app/analytics/   # ingest, profiling, planning, modeling, insights
│       ├── app/services/    # orchestration and provider adapters
│       └── tests/           # API and analytics tests
├── docs/                    # ADRs and operational notes
├── infra/                   # Docker Compose and deployment assets
├── scripts/                 # Safe developer utilities
├── .env.example
├── ARCHITECTURE.md
├── CHANGELOG.md
├── README.md
└── ROADMAP.md
```

## Data model

Phases 1–4 are stateless: uploaded bytes and parsed frames live only for a bounded request/job lifetime. The initial API contract is versioned and typed (`DatasetProfile`, `CleaningPlan`, `AnalysisPlan`, `AnalysisRun`, `Evidence`, `ChartSpec`, `Insight`). It must not expose arbitrary dataframe objects or Python serialization.

Phase 5 persistence proposal (Postgres; UUID primary keys, UTC timestamps):

| Entity | Important fields | Relations / constraints |
| --- | --- | --- |
| `profiles` | `id` (auth user UUID), `display_name`, timestamps | 1:1 with `auth.users`; RLS owner-only |
| `projects` | `id`, `owner_id`, `name`, timestamps | Many projects per owner; RLS owner-only |
| `datasets` | `id`, `project_id`, `owner_id`, `name`, `storage_path`, `format`, `size_bytes`, `row_count`, `schema_json`, `checksum`, `created_at`, `deleted_at` | Private bucket path scoped by owner/project; never store raw rows in Postgres |
| `analysis_runs` | `id`, `dataset_id`, `owner_id`, `status`, `engine_version`, `config_json`, `result_json`, `started_at`, `finished_at`, `error_code` | Immutable completed result snapshot; RLS through owner_id; avoid sensitive row data in logs |
| `consents` | `id`, `owner_id`, `analysis_run_id`, `provider`, `model`, `scope`, `granted_at`, `revoked_at` | Audit explicit external AI consent; consent is scoped to the request/run |

Before Phase 5, review Supabase RLS policies for every table and Storage operation, key handling, deletion semantics, backup/retention expectations, and data residency. Service role keys stay server-side and never reach browser bundles.

## API shape (initial proposal)

- `POST /api/v1/datasets/inspect` — multipart file, returns transient dataset ID, schema, preview, quality summary.
- `POST /api/v1/datasets/{id}/cleaning-preview` — proposed cleaning actions and before/after counts.
- `POST /api/v1/analyses/eda` — computed numeric/category/date summaries, associations, bounded chart bins, and evidence-backed findings.
- `POST /api/v1/analyses/ml` — deterministic planner and execution for supervised, unsupervised, anomaly, and forecasting tasks.
- `POST /api/v1/analyses/explain` — offline summary or optional provider call with explicit Gemini consent and aggregate evidence only.
- `GET /api/v1/health` — liveness/readiness distinction.

The contract evolves with each phase. No route accepts arbitrary code or free-form SQL. The first implementation keeps dataset frames in a process-local in-memory registry and therefore runs as a single API worker; TTL cleanup runs every 15 seconds and process shutdown clears the registry. EDA caps interactive charts at eight, distributions at 24 bins, numeric associations at the 12 eligible numeric fields with the strongest computed correlations, and returned associations at eight.

## Decisions to revisit with evidence

- Move long model runs to a queue when synchronous latency/SLO or concurrency measurements require it.
- Adopt Polars when representative benchmarks show a material improvement without loss of needed behavior.
- Add XGBoost where it outperforms the scikit-learn candidates on supported datasets and the packaging cost is justified.
- Add LangGraph only for multi-step stateful workflows with observable value over ordinary service orchestration.
- Consider DuckDB for local SQL analytics/interchange if actual workloads need it; it is not required for the first CSV-to-insight loop.


### Implemented AI boundary (Phase 4)

The explanation endpoint recomputes its requested analysis from the server-side transient dataset; clients cannot submit fabricated metrics as facts. The provider adapter receives only bounded summary/evidence strings and never a file or row payload. Gemini is blocked unless per-request consent is true. Ollama URLs are restricted to localhost to avoid forwarding data to an arbitrary network service. Provider responses are capped, parsed as JSON, and every returned claim must cite known evidence IDs; invalid output falls back to a deterministic evidence summary. This validation checks references, not the semantic truth of prose, so generated recommendations remain suggestions for review.


### Persistence and hosted auth (Phase 5)

The Supabase project stores `projects`, `datasets`, and immutable `analysis_runs`. Dataset profiles stored in Postgres omit sample values; original files use the private `business-datasets` bucket under `{user_id}/{project_id}/{dataset_id}/{filename}`. Storage and table policies derive ownership from `auth.uid()` and never use user-editable metadata claims. Only authenticated roles receive table grants, and every exposed table has RLS enabled.

The Next.js app stores Auth sessions in cookies using `@supabase/ssr`; `src/proxy.ts` refreshes claims and applies the no-cache headers required for refreshed sessions. The browser only receives the publishable key. In hosted mode, FastAPI validates each bearer token against Supabase Auth's `/auth/v1/user` endpoint and binds transient dataset IDs to that verified user. With Supabase variables omitted, the local ephemeral MVP remains usable without authentication. No service-role key is used by this app.

Persistent deletion removes the user's Storage object and then deletes its dataset row; database cascade removes analysis history. Analysis exports contain computed results and configuration as downloadable JSON.
