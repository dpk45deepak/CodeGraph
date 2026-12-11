# CodeGraph AI — Implementation & Deployment Plan

## 1. Architecture

```text
Browser (Next.js on Vercel)
        |
        | HTTPS / JSON
        v
FastAPI API (Cloudflare Worker adapter or Container)
        |
        +--> Analysis coordinator / job status
        |         |
        |         v
        |    Isolated indexing worker (Cloudflare Container)
        |         |-- shallow clone GitHub repo
        |         |-- file filters + parser adapters
        |         |-- symbol + relationship extraction
        |         v
        +--> Graph repository / PostgreSQL
        +--> R2 (optional source archive / artifacts)
        +--> LLM adapter (P1) + embeddings / Vectorize (P1)
```

**Recommended production topology:** Cloudflare Worker as public API/gateway, Cloudflare Container for full FastAPI + repository parsing workload, Queues for asynchronous indexing, PostgreSQL (managed external provider) for relational graph data, R2 for artifacts. Cloudflare Containers support general Linux workloads and are a better fit for cloning/parsing repositories than assuming all native Python packages work inside Workers. A lightweight FastAPI app can also run directly on Python Workers using `workers.asgi`; validate each dependency and runtime constraint before choosing that path.

## 2. Repository structure

```text
codegraph-ai/
  docs/                         PRD + implementation plan
  frontend/                     Next.js App Router
    app/                         routes and global styles
    components/                  graph, sidebar, panels
    lib/                         API client and sample data
  backend/
    app/api/                     HTTP routes
    app/core/                    settings and config
    app/services/                repository intake, Python parser, graph service
    tests/                       API/parser tests
    worker.py                    Python Workers ASGI entrypoint
    Dockerfile                   container deployment
    wrangler.toml                Workers configuration (adapter option)
```

## 3. Frontend implementation

- Next.js App Router + TypeScript.
- Tailwind CSS for tokens and responsive layout.
- React Flow (`@xyflow/react`) for graph canvas; use custom node cards and edge labels.
- Framer Motion for panel transitions and controlled micro-interactions.
- Lucide icons for consistent iconography.
- TanStack Query is recommended when connecting real API/job polling.
- Keep sample graph in `lib/sample-data.ts`; label it as demo data.
- Keep graph canvas usable with 30–100 nodes; expand neighborhoods on demand rather than loading every node.

### Frontend environment
`NEXT_PUBLIC_API_URL=http://localhost:8000`

### Vercel deployment
1. Push repository to GitHub.
2. Import project in Vercel and set Root Directory to `frontend`.
3. Framework preset: Next.js; install/build commands default to package scripts.
4. Add `NEXT_PUBLIC_API_URL` pointing to deployed backend.
5. Add backend CORS origin for the production Vercel domain.
6. Deploy; verify `/`, graph page and API connectivity.

## 4. Backend implementation

### Parser adapter contract
Each language parser should implement:
- `parse_file(path, content) -> ParseResult`
- `ParseResult.nodes`: normalized symbol records.
- `ParseResult.edges`: normalized relationship records.
- `ParseResult.diagnostics`: syntax errors, unresolved references and parser warnings.

### Python MVP parser
- Uses Python `ast` (standard library).
- Extracts module, class, function and method nodes.
- Extracts import edges and basic same-module statically resolvable call edges.
- Stores source start/end lines and evidence lines.
- Does not execute repository code.

### JavaScript/TypeScript extension
Use Tree-sitter grammar packages or a dedicated parser service. Parse import/export declarations, class/function declarations, call expressions and test files. Normalize into the same graph schema. Do not assume Python Worker runtime supports every native Tree-sitter wheel; run parser in a Linux container if needed.

## 5. API contracts

### POST `/api/v1/analyses`
Request:
```json
{
  "repository_url": "https://github.com/psf/requests",
  "ref": "main"
}
```
Response `202`:
```json
{
  "job_id": "job_...",
  "repository_id": "repo_...",
  "status": "queued",
  "message": "Analysis accepted"
}
```

### GET `/api/v1/analyses/{job_id}`
```json
{
  "job_id": "job_...",
  "status": "completed",
  "stage": "completed",
  "progress": 100,
  "summary": {"files_indexed": 12, "symbols_found": 42, "edges_found": 31},
  "error": null
}
```

### GET `/api/v1/repositories/{repo_id}/graph`
```json
{
  "repository_id": "repo_...",
  "nodes": [{"id":"...","kind":"function","name":"login","qualified_name":"auth.login","file_path":"auth.py","start_line":10,"end_line":18}],
  "edges": [{"id":"...","source":"...","target":"...","kind":"calls","evidence_file":"auth.py","evidence_line":14,"confidence":0.85}]
}
```

### GET `/api/v1/repositories/{repo_id}/nodes/{node_id}/impact?depth=2`
Returns `root`, `direct`, `transitive`, `tests`, `truncated` and `limitations`.

## 6. LLM Q&A design (P1)

1. Parse user question; identify repository entities and intent (explain, trace, impact, compare).
2. Retrieve lexical symbol matches.
3. Expand graph neighborhood (callers/callees/importers/tests) with bounded depth.
4. Retrieve source chunks for those nodes; optionally semantic-search embeddings.
5. Rank evidence by exact symbol match, graph distance, path relevance and recency.
6. Build a compact context with file path, line range, snippet, node IDs and edge provenance.
7. Ask the model to answer only from supplied evidence.
8. Validate citation IDs/line ranges against retrieved evidence; remove unsupported citations and abstain if evidence is insufficient.
9. Return answer, citations, graph paths, confidence notes and limitations.

**Prompt rules:** distinguish observed facts from inference; never claim a call edge unless parser evidence supports it; explain unresolved dynamic dispatch; cite every repository-specific claim; do not send secrets or entire files by default.

## 7. Security and abuse prevention

- Accept only canonical `https://github.com/{owner}/{repo}` URLs for public repo MVP; reject credentials, alternate ports, IP literals and redirects to non-allowlisted hosts.
- Resolve and validate DNS/IP at connection time to mitigate SSRF; re-check redirects; block private, loopback, link-local and metadata IP ranges.
- Use `git` argument arrays (never shell interpolation), shallow clone, timeout, max repository size and file count.
- Run clone/parser in an ephemeral isolated container with no privileged access and restricted egress.
- Never execute project code, install its dependencies or run its build scripts.
- Redact likely secrets before LLM context construction; support user deletion and retention policies.
- Apply rate limits, request size limits, authentication and per-user quotas before public launch.

## 8. Cloudflare deployment paths

### Path A — Python Workers (lightweight API)
Cloudflare documents FastAPI support through the ASGI adapter:
```python
from fastapi import FastAPI
from workers import asgi
app = FastAPI()
Default = asgi.entrypoint(app)
```
The included `worker.py` is this entrypoint. Use `uv run pywrangler dev` and `uv run pywrangler deploy` from `backend/` after configuring a Cloudflare account. The included `wrangler.toml` is a starter; confirm current pywrangler configuration and package support before production deployment. This path is suitable for API endpoints only when dependencies and execution constraints fit Workers.

### Path B — Cloudflare Containers (recommended for indexing)
The included `Dockerfile` runs conventional FastAPI with Uvicorn. Build and deploy it using Cloudflare's current Containers workflow and a Worker/Durable Object container router. Container deployments require Docker and are available on Workers Paid plans. See official docs:
- https://developers.cloudflare.com/containers/
- https://developers.cloudflare.com/containers/get-started/
- https://developers.cloudflare.com/containers/guides/deploy/

The `cloudflare/worker.ts` and `cloudflare/wrangler.jsonc` files provide a named Durable Object Container gateway that forwards requests to the FastAPI image on port 8000. From `cloudflare/`, run `npm install`, authenticate with `npx wrangler login`, then run `npm run deploy`. Ensure Docker is running and Containers are available on your Cloudflare Workers Paid plan. The first deployment can take several minutes to provision. Review resource limits and restrict public API access/rate limits before production.

## 9. Environment variables

Backend:
- `APP_ENV` — `development` or `production`.
- `CORS_ORIGINS` — comma-separated trusted frontend origins.
- `MAX_REPO_FILES` — file count ceiling.
- `MAX_FILE_BYTES` — per-file ceiling.
- `CLONE_TIMEOUT_SECONDS` — clone timeout.
- `GITHUB_TOKEN` — optional server-side token only; never expose to frontend.
- `DATABASE_URL` — PostgreSQL connection string when persistence is added.
- `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` — P1 provider adapter.

Frontend:
- `NEXT_PUBLIC_API_URL` — public API origin.

## 10. Testing plan

- Unit: URL validation, file filtering, Python AST extraction, edge provenance, impact traversal.
- Integration: create analysis against a tiny fixture repo; poll job; fetch graph; search symbol; impact traversal.
- Security: malformed URLs, redirect to private IP, oversized repo, symlink traversal, huge files, invalid refs, shell metacharacters.
- UI: landing render, sample graph render, selection, search, filters, reduced-motion, responsive panel behavior.
- Deployment smoke: Vercel page loads; backend health endpoint responds; CORS preflight succeeds; analysis endpoint rejects invalid URL.

## 11. Suggested build milestones

| Milestone | Deliverable |
|---|---|
| M1 | UI shell, sample graph, responsive layout |
| M2 | FastAPI health + Python parser + graph API |
| M3 | GitHub intake, async job state, impact analysis |
| M4 | Persist graph in PostgreSQL; add auth and repository ownership |
| M5 | Tree-sitter JS/TS parser + test mapping |
| M6 | GraphRAG Q&A, citation validation and eval set |
| M7 | Cloudflare container/queue deployment, monitoring and hardening |

## 12. Definition of done
A milestone is complete only when code, tests, documented configuration and a deploy smoke test exist. A UI mock or a sample graph is not evidence that repository ingestion or AI Q&A is implemented.

## 13. MVP limitations to address before public launch

- The starter stores jobs and graphs in process memory. A restart loses them; multiple container instances do not share state. Add PostgreSQL/object storage and a durable queue before multi-instance production.
- The current clone route is an MVP for trusted/demo use. Before exposing it publicly, add authentication, per-user quotas, strict outbound network egress controls, redirect/DNS revalidation against private IP ranges, clone size/time enforcement, and isolated per-job containers. A hostname regex alone is not a complete SSRF defense.
- `BackgroundTasks` runs work in the API process. Move cloning and parsing to a dedicated queue worker for reliable retries and horizontal scaling.
- The graph currently indexes Python only. The frontend's TypeScript/Python language text is illustrative; do not infer TypeScript parser support from the sample dashboard.
- The UI includes a graph sample and an analysis form. It does not yet poll a live job, replace sample nodes with API graph data, or provide working AI chat. These are follow-up implementation tasks.
- No LLM provider or API key is bundled. GraphRAG Q&A is specified, not implemented.
