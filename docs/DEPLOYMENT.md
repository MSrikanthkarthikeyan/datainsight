# Deployment and Operations

## Runtime shape

Deploy `apps/web` and `apps/api` as separate containers. The API is deliberately configured for exactly one worker and one replica: uploaded DataFrames are held in RAM with a 30-minute TTL. Restarting or sleeping the API expires active analyses. Do not enable autoscaling or multiple workers until dataset state is moved to a shared, owner-scoped store and jobs have idempotent persistence.

The API upload cap defaults to 20 MiB, with maximum 250,000 rows, 200 columns, and 5,000,000 cells. Supervised model runs cap at 100,000 rows and 40 predictors. The API rejects declared oversized upload bodies before multipart parsing, limits uploads to 10/minute per caller, and limits ML/explain requests to 30/minute per caller. Authenticated callers are keyed by a one-way digest of their bearer token; anonymous development traffic is keyed by the ASGI peer address. Set host request-body limits as well because chunked requests can omit `Content-Length`. Multipart parsing can use temporary disk before the route applies its file-byte cap. The in-process limiter is bounded and protects one API process only; configure trusted edge/WAF request-size and rate limits for distributed protection and as a first layer against chunked/unauthenticated traffic before public launch.

## Container build

The Dockerfiles use Python 3.12 and Node 22, run as non-root users, and include health checks for both the API and web app; Next.js uses standalone output. Build from the repository root with Docker Compose for local use. For a public host, build the API from `apps/api` and web from `apps/web`, then configure the variables below. `NEXT_PUBLIC_*` values are compiled into the web build and require a rebuild when changed.

### API environment

Use the names in `apps/api/.env.example`. Set `DATAINSIGHT_ALLOWED_ORIGINS` to the exact HTTPS web origin(s), comma-separated. Set `DATAINSIGHT_SUPABASE_URL` and `DATAINSIGHT_SUPABASE_PUBLISHABLE_KEY` to enable verified authentication. `GEMINI_API_KEY` is optional and must remain server-side. Never use a Supabase secret/service-role key in the browser or API configuration for this product.

### Web build environment

Set `NEXT_PUBLIC_API_URL` to the public HTTPS API URL and set `NEXT_PUBLIC_SUPABASE_URL` plus `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` to the same Supabase project. The publishable key is designed for browser exposure and depends on correctly applied RLS policies.

## Free-tier and paid hosting

The Docker images are portable to any container host. Render currently supports free web services, but free instances sleep after 15 minutes, take around a minute to wake, and have ephemeral filesystems; this can interrupt active in-memory dataset sessions. Supabase Free can pause a project after a week with low database activity. Treat this combination as a demo or preview environment, not a dependable business service. See [Render free service limits](https://render.com/docs/free), [Supabase project pausing](https://supabase.com/docs/guides/platform/free-project-pausing), and [Supabase pricing](https://supabase.com/pricing).

Vercel Hobby is described as personal, non-commercial use and is not a suitable hosting plan for a revenue-generating DataInsight deployment. For a commercial launch, select paid always-on compute and a database/storage plan with backups, region, retention, and support appropriate for customer data. See [Vercel Hobby plan](https://vercel.com/docs/plans/hobby).

## Database migrations

Migrations are committed under `supabase/migrations`. Apply them to a reviewed target project before deploying web authentication. In this workspace they were applied to the attached Supabase project and confirmed through migration history and security advisors. The local Supabase CLI/Docker replay path was not verified here. For a new project, use Supabase CLI in a trusted CI/release environment or apply migrations through the Supabase dashboard SQL editor, then verify RLS and Storage policies before enabling sign-up.

## Backups and recovery

The database stores project metadata, sanitized profiles, and computed analysis results; uploaded originals live in the private `business-datasets` bucket. Before public use, configure a plan with suitable database backup retention, decide whether users can recover deleted uploads, and rehearse restoring both database metadata and object storage. Free Supabase does not include automatic backups. Keep an export of migration SQL outside the hosted project. To recover a transient analysis after an API restart, re-upload its dataset and rerun the analysis; saved result history remains in Supabase.

## Health and incident checks

- Probe `GET /api/v1/health` for API liveness. Container orchestration also uses this endpoint.
- Check `/login` and the workspace root for web health, then confirm the Supabase Auth URL and API URL are reachable.
- For an upload/analysis outage, preserve request IDs and error codes, avoid collecting raw rows or tokens in logs, and have the user re-upload if process memory was lost.
- Rotate the Gemini key or Supabase publishable key through its provider if exposed; publishable key rotation must be coordinated with both web and API environment settings.
- Disable external explanations by removing the Gemini key while investigating provider issues; deterministic analytics remain available.

## Release checklist

1. Apply migrations and verify RLS plus private Storage policies on the target project.
2. Set exact CORS origins, request-body caps, trusted-edge rate limits, HTTPS, and secret values.
3. Configure database and object backup/restore expectations and retention.
4. Deploy one API worker/replica; verify API and web health checks.
5. Run an authenticated upload → profile → EDA/ML → save → reload → delete flow with a non-sensitive fixture account.
6. Review provider consent behavior and confirm no raw rows, uploaded files, tokens, or secrets appear in application logs.
