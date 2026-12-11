# CodeGraph AI

Understand a repository as a living graph. CodeGraph AI indexes source files, extracts symbols and relationships, visualizes dependencies, computes change-impact blast radius, and answers codebase questions grounded in `file:line` source citations.

## What's included
- `docs/PROJECT_REQUIREMENTS.md` — product requirements, UX, architecture, data model, milestones and acceptance criteria.
- `docs/IMPLEMENTATION_PLAN.md` — implementation details, API contracts, threat model and deployment runbooks.
- `frontend/` — Next.js App Router application with an animated landing page and full interactive workspace:
  - **Repository Overview**: indexed counts, language breakdown, connectivity hotspots, and parser diagnostics.
  - **Graph Explorer**: Dagre-powered hierarchical graph (`Folders` → `Modules` → `File Internals` → `Symbol Flow` ego-graph) that stays clean and readable from 7-node demos to large repositories, plus a synchronized keyboard-accessible symbol outline.
  - **Symbol Inspector**: metadata, signature, docstring, redacted source code excerpt, and clickable inbound/outbound/test relationships.
  - **Impact Analysis**: configurable reverse-dependency traversal (depth 1–5) highlighting direct, transitive, and connected test nodes in a focused blast-radius graph.
  - **GraphRAG Assistant**: citation-grounded Q&A with clickable `file:line` evidence chips and retrieved graph paths.
  - **Authentication & Repository Intake**: GitHub OAuth login gating repository creation/persistence, with live stage-by-stage job polling (`queued` → `cloning` → `parsing` → `building_graph` → `completed`).
- `backend/` — FastAPI service with:
  - Python AST parser + TypeScript/JavaScript structural parser + cross-file import/call/inheritance/test resolution.
  - **Neon PostgreSQL (`DATABASE_URL`)** persistence (with local SQLite fallback) storing users, sessions, repositories, analysis jobs, graphs, source chunks, and Q&A history scoped per authenticated user.
  - GitHub OAuth 2.0 authentication (`/api/v1/auth/github/login`, `/callback`, `/exchange`, `/me`, `/logout`).
  - GraphRAG retrieval and grounded synthesis (uses Groq `GROQ_API_KEY` / `llama-3.3-70b-versatile` when configured, or a deterministic citation-validated evidence synthesizer out of the box).
  - Security controls: canonical GitHub HTTPS URL & Git ref validation, DNS/IP SSRF blocking, `core.symlinks=false` shallow cloning, file/byte ceilings, and secret redaction.
- `cloudflare/` — Cloudflare Worker + Durable Object Container gateway configuration for deploying the FastAPI Docker image.

## Quick start

### Backend (local FastAPI)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```
Open http://localhost:8000/docs.

Run backend tests:
```bash
cd backend
pytest -v
```

### Frontend
```bash
cd frontend
npm install
cp .env.example .env.local
npm run dev
```
Open http://localhost:3000.

When `NEXT_PUBLIC_API_URL=http://localhost:8000` is configured (or entered in Workspace **Settings**), the frontend connects directly to the live FastAPI backend. Without a backend, the workspace cleanly runs in **Demo data** mode using the built-in illustrative sample graph.

## Deploy
- **Frontend (Vercel)**: import `frontend/` as the Vercel project root and set `NEXT_PUBLIC_API_URL` to your deployed API URL.
- **Backend (Cloudflare Containers)**: deploy `backend/Dockerfile` through the Cloudflare Container gateway in `cloudflare/`. See `docs/IMPLEMENTATION_PLAN.md`.

## Security note
Only analyze repositories you own or are authorized to inspect. Never commit GitHub tokens, database credentials, or model API keys. Static analysis cannot fully resolve dynamic dispatch, reflection, or runtime-generated imports; impact results and AI explanations disclose these limitations.
