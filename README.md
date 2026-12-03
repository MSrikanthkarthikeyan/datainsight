# DataInsight

DataInsight is an AI-assisted business analytics platform for small businesses. It profiles uploaded datasets, computes verifiable statistics and models, then turns those results into clear business actions. The analytics engine is authoritative; an LLM may explain computed evidence but never supplies metrics or silently receives user data.

## Current status

**Phases 1–5 complete; Phase 6 is in progress.** See [ROADMAP.md](ROADMAP.md) for acceptance criteria and progress.

## Product principles

- Computed values come from deterministic statistical and ML code.
- Model choice follows the column types, row count, target, and question; unsupported data receives an explanation instead of a guess.
- LLM providers are optional. External processing requires explicit per-analysis consent.
- Uploaded frames used by live analysis are transient in API memory; originals and saved results can be persisted in the authenticated Supabase workspace.
- Reproducibility, clear limitations, and understandable explanations take priority over model breadth.

## Stack

- Web: Next.js App Router, React, TypeScript, Tailwind CSS, shadcn/ui, Plotly.js.
- API and jobs: Python, FastAPI, Pandas, NumPy, SciPy, scikit-learn; Statsmodels when a statistical method benefits from it.
- Persistence (Phase 5): Supabase Auth, Postgres, and private Storage with Row Level Security.
- Optional explanations: provider adapter for Gemini or a locally hosted Ollama endpoint.
- Delivery: Docker Compose for local development; deployment targets selected for the actual workload and data residency needs.

## Developer workflow

Prerequisites: Node.js 22, Python 3.12+, and Docker (optional for native development).

```text
apps/web/       Next.js UI
apps/api/       FastAPI and analytics modules
infra/          Docker and deployment configuration
docs/           Product and engineering decisions
```

## Run locally

### Docker Compose

Copy `.env.example` to `.env` and `apps/api/.env.example` to `apps/api/.env`. Set matching Supabase URL and publishable keys if hosted authentication is required. From the repository root run:

```sh
docker compose up --build
```

Open http://localhost:3000. The API health check is at http://localhost:8000/api/v1/health. Compose runs a single API process because uploaded frames live in process memory.

### Native development

Open two terminals from the repository root.

```powershell
# Terminal 1: API
cd apps/api
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
Copy-Item .env.example .env
# Fill DATAINSIGHT_SUPABASE_URL and DATAINSIGHT_SUPABASE_PUBLISHABLE_KEY to enable hosted auth
python -m uvicorn app.main:app --reload --port 8000 --env-file .env
```

```powershell
# Terminal 2: web app
cd apps/web
npm install
Copy-Item .env.local.example .env.local
# Set NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY to the same project
npm run dev
```

Open http://localhost:3000. The API health endpoint is http://localhost:8000/api/v1/health and its interactive schema is at http://localhost:8000/docs.

The API holds parsed frames in process memory for 30 minutes and clears them on expiry or process shutdown. Multipart uploads can briefly use the server’s local temporary-file spool before parsing; the upload is closed after inspection and is not saved as a dataset file. This first implementation is intended for a single API worker. Do not run multiple API workers until transient dataset state is moved to shared storage. Upload limits and allowed browser origins are configurable with `DATAINSIGHT_MAX_UPLOAD_BYTES`, `DATAINSIGHT_MAX_ROWS`, `DATAINSIGHT_MAX_COLUMNS`, `DATAINSIGHT_MAX_CELLS`, `DATAINSIGHT_DATASET_TTL_SECONDS`, and `DATAINSIGHT_ALLOWED_ORIGINS`.

Predictive analysis is also bounded and synchronous: supervised modeling supports up to 100,000 rows and 40 predictor columns, compares two candidates against a baseline, and evaluates once on a holdout. Forecasts are straight-line trends without seasonal modeling or confidence intervals. Clusters and anomaly flags are exploratory review aids. These results are not business guarantees.

AI explanations are optional. Offline summaries make no provider call. Ollama must be configured to a localhost URL. Gemini requires a server-side `GEMINI_API_KEY`, and the user must enable the per-request consent checkbox. Providers receive bounded aggregate evidence only; they do not receive the uploaded file or raw rows. Set `DATAINSIGHT_GEMINI_MODEL` (default `gemini-3.5-flash-lite`), `DATAINSIGHT_OLLAMA_URL` (default `http://localhost:11434`), and `DATAINSIGHT_OLLAMA_MODEL` (default `llama3.2`) on the API process. Provider failures fall back to deterministic evidence-linked summaries.

To verify the implementation:

```powershell
# From apps/api
python -m pytest

# From apps/web
npm run lint
npm run build
```

No secrets belong in source control. The committed env examples contain only safe defaults/placeholders.

## Deployment

The application ships as separate web and API containers. Set the environment variables in the examples for the relevant service; `NEXT_PUBLIC_*` values are embedded in the web build. See [deployment and operations](docs/DEPLOYMENT.md) for a Render blueprint, alternative hosting guidance, resource boundaries, migrations, backups, and incident recovery.

GitHub Actions runs API tests and lint, web lint and production build, and Docker image builds on pushes and pull requests. The CI workflow is a quality gate; deployment remains an explicit provider configuration.

## Documentation

- [Architecture and data model](ARCHITECTURE.md)
- [Phased plan and acceptance criteria](ROADMAP.md)
- [Change history](CHANGELOG.md)

## Security note

Do not upload regulated or highly sensitive data to a public deployment until its hosting region, retention, deletion, access policies, and subprocessors have been reviewed. Phase 1–4 local development is not a claim of production compliance.


The Supabase migrations live in `supabase/migrations/`. Phase 5 provisions owner-scoped projects, dataset metadata, analysis runs, and the private `business-datasets` Storage bucket. The web client uses the publishable key under Row Level Security. FastAPI validates each hosted-mode bearer token through Supabase Auth and scopes its transient dataset IDs to the verified user. To use the attached development project, copy its URL and publishable key into `apps/web/.env.local` and `apps/api/.env`; the committed examples intentionally contain blanks/placeholders.
