# CodeGraph AI — Project Requirements Document (PRD)

**Version:** 1.0  
**Status:** Build-ready MVP specification  
**Product type:** AI-assisted repository intelligence and software architecture explorer

## 1. Product summary

CodeGraph AI converts a source repository into a navigable knowledge graph of files, modules, classes, functions, imports, calls, tests and dependency relationships. Developers can inspect the graph, trace execution paths, explore impact radius, and ask natural-language questions whose answers are supported by source citations.

**Product promise:** “Understand the blast radius before you change the code.”

### Problem
Large or unfamiliar repositories have architecture knowledge scattered across source files, docs and developer memory. Text search finds occurrences but does not reliably explain how components connect or what may be affected by a change.

### Solution
Combine static code analysis, a graph model, graph-guided retrieval and citation-grounded LLM synthesis. The graph narrows retrieval to relevant symbols and call paths; source snippets provide evidence; the model explains that evidence without inventing relationships.

## 2. Goals and non-goals

### Goals
1. Connect a public GitHub repository by URL for the MVP.
2. Clone and index supported source files with visible progress and actionable errors.
3. Extract symbols and relationships into a normalized graph.
4. Search symbols and inspect their source locations.
5. Visualize imports, calls and dependency neighborhoods.
6. Compute direct and transitive impact candidates for a selected symbol.
7. Answer questions using retrieved graph context and source citations.
8. Deploy the frontend to Vercel and backend to Cloudflare-compatible infrastructure.

### Non-goals for MVP
- Running or executing untrusted repository code.
- Guaranteeing complete call resolution for dynamic languages, reflection, dependency injection or runtime-generated imports.
- Replacing IDE navigation, code review or a full static-analysis suite.
- Automatically applying code changes or opening pull requests.
- Indexing private GitHub repositories before a secure GitHub App integration exists.

## 3. Target users and primary jobs

| Persona | Job to be done | Success signal |
|---|---|---|
| New team member | Learn the architecture of an unfamiliar repo | Finds the request path and core modules quickly |
| Maintainer | Estimate change impact | Sees dependent symbols and tests before editing |
| Reviewer | Understand a proposed change | Can inspect callers, imports and source evidence |
| Engineering lead | Identify coupling hotspots | Finds highly connected modules and ownership candidates |

## 4. Core user journeys

### Journey A — Analyze a repository
1. User opens the product and chooses **Analyze repository**.
2. Enters a GitHub HTTPS URL and optional branch/ref.
3. Backend validates host, URL and ref; creates an analysis job.
4. UI shows queued → cloning → parsing → graph-building → ready/failed states.
5. On completion, user lands on the repository overview with indexed file/symbol/edge counts and graph explorer.

### Journey B — Explore a symbol
1. User searches `AuthService.login` or selects a graph node.
2. Details panel shows qualified name, kind, file path, line range and relationships.
3. User switches between callers, callees, imports and tests.
4. Clicking a relationship highlights the path and opens the relevant source excerpt.

### Journey C — Change-impact analysis
1. User selects a function/class/module and chooses **Impact analysis**.
2. Backend traverses reverse call/import edges to a configurable depth.
3. UI shows direct dependents, transitive dependents, related tests and confidence/limitations.
4. User can open each result at its source location.

### Journey D — Ask the codebase
1. User asks a question in the assistant panel.
2. Backend identifies entities, retrieves graph neighborhood and source chunks.
3. LLM receives only bounded evidence and a strict citation contract.
4. Answer contains claims with `path:line-line` citations, graph path context and an explicit “not found” response when evidence is insufficient.

## 5. Functional requirements

### P0 — MVP
- **FR-001 Repository intake:** accept HTTPS GitHub repository URL and optional branch/ref.
- **FR-002 Validation:** reject unsupported hosts, malformed URLs, credential-bearing URLs and unsafe refs.
- **FR-003 Indexing:** shallow clone a repository in an isolated worker; skip `.git`, vendored/build directories, binaries and files above configured size.
- **FR-004 Python parsing:** extract modules, classes, functions, imports, call expressions, source spans and docstrings using Python AST.
- **FR-005 Graph model:** persist or return nodes and typed edges with stable IDs.
- **FR-006 Search:** search symbols by name, qualified name and path.
- **FR-007 Graph explorer:** display nodes and typed directed edges; support zoom, pan, selection and neighborhood expansion.
- **FR-008 Details panel:** show symbol metadata, source location and inbound/outbound relationships.
- **FR-009 Impact analysis:** traverse reverse dependency edges up to a configured depth and return impacted nodes.
- **FR-010 Job status:** expose job lifecycle, progress, counts and failure reason.
- **FR-011 Sample mode:** provide a clearly marked sample graph without requiring API credentials.
- **FR-012 Responsive UX:** usable on desktop and tablet; graph controls remain accessible on narrow screens.

### P1 — Next milestone
- JavaScript/TypeScript, Java, Go and Rust parsers via Tree-sitter.
- GitHub App OAuth for private repositories with least-privilege permissions.
- PostgreSQL persistence for projects, jobs, symbols, edges and source chunks.
- Background indexing via Cloudflare Queues or a container job runner.
- LLM Q&A with graph-guided retrieval, token budgeting and citations.
- Embedding-based semantic retrieval and reranking.
- Test discovery and test-to-symbol edges.
- Branch comparison and incremental re-indexing.

### P2 — Later
- Monorepo workspace detection and package boundary inference.
- PR impact reports and GitHub Checks integration.
- Team workspaces, access controls, audit logs and usage quotas.
- Architecture snapshots and graph diff over commits.
- Ownership inference from CODEOWNERS and git history.

## 6. Information architecture and screens

1. **Marketing / landing:** product statement, animated graph motif, workflow, feature proof, CTA.
2. **Workspace dashboard:** repository cards, recent analyses, indexing status, usage summary.
3. **New analysis:** GitHub URL input, branch/ref, supported-language note, privacy note.
4. **Repository overview:** repository identity, branch/commit, indexed counts, language mix, hotspots and recent job status.
5. **Graph explorer:** central graph canvas; left navigation/search; right symbol inspector; bottom path/impact tray.
6. **Impact analysis:** selected symbol, depth control, impacted modules/functions/tests and limitations.
7. **AI assistant:** conversational panel with citations, retrieved graph path and source preview.
8. **Settings:** LLM provider configuration, data retention, repository access and API status.

## 7. UI and UX direction

### Reference interpretation
The supplied reference is an interactive system-design learning experience where concepts are communicated through animated diagrams. CodeGraph AI should borrow the **diagram-first storytelling, progressive reveal and interaction-led learning** approach—not copy its branding or exact layout.

### Visual language
- Dark-first developer workspace with optional light theme.
- Deep navy/near-black canvas, subtle grid, restrained cyan/teal/indigo accents.
- Large editorial headings on landing page; compact high-density typography in the workspace.
- Graph nodes use shape + label + color to distinguish file/module/class/function/test; never rely on color alone.
- Thin borders, translucent panels, restrained glow, soft shadows and generous spacing.
- Use motion to explain state changes: node focus, path tracing, panel transitions, indexing progress.

### Motion principles
- Initial graph nodes fade/scale into place with short stagger; edges draw in after nodes.
- Hover highlights immediate neighbors; selection dims unrelated nodes.
- Impact traversal animates outward by depth, with a legend for direct vs transitive impact.
- Indexing progress uses discrete stages and honest progress indicators; do not fake percentage completion.
- Respect `prefers-reduced-motion`; disable ambient movement and use instant state transitions.

### Accessibility
- WCAG AA contrast for text and controls.
- Keyboard-accessible search, graph selection list and details panel.
- Graph has a synchronized accessible outline/list because canvas navigation alone is insufficient.
- Visible focus rings, semantic headings, labels and status announcements.
- Reduced-motion mode and no essential information conveyed only through animation/color.

### UX quality bar
- A first-time user can analyze a public repo without reading documentation.
- Every graph node has a stable label and inspectable metadata.
- Every AI factual claim links to evidence or is explicitly marked as inference.
- Empty, loading, error, unsupported-language and partial-index states are designed—not blank screens.

## 8. Data model

### Repository
`id`, `owner`, `name`, `canonical_url`, `default_branch`, `latest_commit_sha`, `created_at`, `updated_at`, `visibility`, `status`.

### AnalysisJob
`id`, `repository_id`, `requested_ref`, `resolved_commit_sha`, `status`, `stage`, `files_seen`, `files_indexed`, `symbols_found`, `edges_found`, `started_at`, `finished_at`, `error_code`, `error_message`.

### GraphNode
`id`, `repository_id`, `kind` (`repository|directory|file|module|class|function|method|test`), `name`, `qualified_name`, `file_path`, `start_line`, `end_line`, `language`, `signature`, `docstring`, `metadata_json`.

### GraphEdge
`id`, `repository_id`, `source_node_id`, `target_node_id`, `kind` (`contains|imports|calls|inherits|implements|tests|references`), `confidence`, `evidence_file`, `evidence_line`, `metadata_json`.

### SourceChunk
`id`, `repository_id`, `node_id`, `file_path`, `start_line`, `end_line`, `content`, `content_hash`, `embedding`, `indexed_at`.

### ChatSession / ChatMessage
Store workspace/user ownership, question, answer, retrieved node IDs, citations, model/provider, token usage and timestamp. Never store provider secrets in these tables.

## 9. Graph semantics and analysis rules

- `contains`: directory/file/module contains another entity.
- `imports`: importing module depends on imported module/symbol.
- `calls`: caller invokes callee; resolve statically when possible.
- `inherits`: class extends another class.
- `tests`: test function/module is associated with a production symbol (heuristic until explicit mapping exists).
- `references`: unresolved or non-call symbol reference.

Every edge must carry provenance (source file + line) and a confidence value or resolution status. Static analysis is approximate: dynamic dispatch, reflection, monkey-patching and runtime imports can create false negatives/positives. UI must disclose this.

### Impact algorithm (MVP)
1. Start from selected node.
2. Traverse incoming `calls`, `imports`, `inherits`, `references` edges (reverse dependency direction) breadth-first.
3. Track minimum depth and visited nodes; cap depth and node count.
4. Return direct dependents (depth 1), transitive dependents (depth >1), and connected tests.
5. Explain that results are static candidates, not a guarantee of runtime breakage.

## 10. API requirements

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/api/v1/analyses` | Create repository analysis |
| GET | `/api/v1/analyses/{job_id}` | Job status and summary |
| GET | `/api/v1/repositories/{repo_id}/graph` | Graph nodes and edges |
| GET | `/api/v1/repositories/{repo_id}/symbols?q=` | Symbol search |
| GET | `/api/v1/repositories/{repo_id}/nodes/{node_id}` | Node details |
| GET | `/api/v1/repositories/{repo_id}/nodes/{node_id}/impact?depth=2` | Impact analysis |
| POST | `/api/v1/repositories/{repo_id}/ask` | Grounded Q&A (P1) |

## 11. Non-functional requirements

- **Security:** URL allowlist, SSRF protection, no shell interpolation, isolated clone environment, timeouts, size limits, secret redaction, dependency scanning.
- **Reliability:** idempotent analysis jobs; retries for transient clone/network failures; explicit partial/failure states.
- **Performance:** graph neighborhood query target <500 ms for 10k nodes when persisted/indexed; initial repository indexing is asynchronous.
- **Scalability:** separate API from CPU-heavy parsing; queue jobs; object storage for source archives/artifacts.
- **Privacy:** repository content is private by default; configurable retention; deletion endpoint; no model training on repository content.
- **Observability:** structured logs, job-stage timings, error codes, indexing counters and request IDs.
- **Maintainability:** typed API schemas, parser adapters, tests and clear provider interfaces.

## 12. MVP acceptance criteria

- A public GitHub repository with Python files can be submitted and indexed.
- The API returns modules, classes, functions, import edges and statically resolved call edges.
- Graph endpoint returns valid node/edge IDs and provenance.
- UI renders sample graph without backend and real graph when API is configured.
- Selecting a node updates the inspector; search focuses matching nodes.
- Impact endpoint returns bounded reverse dependency traversal.
- Unsupported languages and parse errors are reported as partial coverage, not silent success.
- Frontend builds for Vercel; backend runs locally and has documented Cloudflare deployment configuration.
- No credentials or private repository contents are hardcoded in the repository.

## 13. Success metrics

- Time from landing to first successful repository analysis.
- Index completion rate and median time by repository size.
- Symbol search success rate.
- Percentage of Q&A factual claims with valid citations.
- User-rated usefulness of impact reports.
- False-positive/false-negative rates on a curated call/dependency benchmark.

## 14. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Static call resolution is incomplete | Show confidence/provenance and label unresolved calls |
| Huge or hostile repositories | File/size/time limits, isolated workers, skip generated paths |
| LLM hallucination | Graph-guided retrieval, citation validation, abstention behavior |
| Cloudflare runtime constraints | Separate lightweight API Worker from containerized parsing workload; test dependencies |
| Graph becomes visually noisy | Progressive neighborhood expansion, filters, clustering and path focus |
| Secret leakage in repository | Secret scanning and redaction before sending context to an LLM |
