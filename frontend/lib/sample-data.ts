import type { AskResponse, GraphEdgeData, GraphNodeData, ImpactReport, NodeDetailsResponse, RepoGraph } from './types';

export const SAMPLE_REPO_ID = 'sample_demo_repo';

export const SAMPLE_GRAPH: RepoGraph = {
  repository_id: SAMPLE_REPO_ID,
  owner: 'demo',
  name: 'auth-sample',
  repository_url: 'Built-in sample preview',
  ref: 'main',
  resolved_commit_sha: 'sample-demo',
  files_seen: 4,
  files_indexed: 4,
  languages: { python: 4 },
  hotspots: [
    {
      node_id: 'login',
      name: 'login',
      qualified_name: 'app.services.auth.AuthService.login',
      kind: 'method',
      file_path: 'app/services/auth.py',
      degree: 4,
    },
    {
      node_id: 'auth',
      name: 'AuthService',
      qualified_name: 'app.services.auth.AuthService',
      kind: 'class',
      file_path: 'app/services/auth.py',
      degree: 3,
    },
    {
      node_id: 'lookup',
      name: 'get_user',
      qualified_name: 'app.services.users.UserService.get_user',
      kind: 'method',
      file_path: 'app/services/users.py',
      degree: 2,
    },
  ],
  diagnostics: [
    'Sample mode active: displaying built-in illustrative architecture graph. Connect a backend and analyze a public GitHub repository for live AST indexing.',
  ],
  is_sample: true,
  nodes: [
    {
      id: 'api',
      kind: 'module',
      name: 'routes',
      qualified_name: 'app.api.routes',
      file_path: 'app/api/routes.py',
      start_line: 1,
      end_line: 42,
      language: 'python',
      signature: 'module app.api.routes',
      docstring: 'HTTP endpoint router for authentication and session lifecycle.',
    },
    {
      id: 'auth',
      kind: 'class',
      name: 'AuthService',
      qualified_name: 'app.services.auth.AuthService',
      file_path: 'app/services/auth.py',
      start_line: 6,
      end_line: 38,
      language: 'python',
      signature: 'class AuthService',
      docstring: 'Coordinates credential verification and token issuance.',
    },
    {
      id: 'users',
      kind: 'class',
      name: 'UserService',
      qualified_name: 'app.services.users.UserService',
      file_path: 'app/services/users.py',
      start_line: 4,
      end_line: 29,
      language: 'python',
      signature: 'class UserService',
      docstring: 'Loads and normalizes user records from the account store.',
    },
    {
      id: 'tokens',
      kind: 'module',
      name: 'tokens',
      qualified_name: 'app.core.tokens',
      file_path: 'app/core/tokens.py',
      start_line: 1,
      end_line: 24,
      language: 'python',
      signature: 'module app.core.tokens',
      docstring: 'JWT signing and verification helpers.',
    },
    {
      id: 'login',
      kind: 'method',
      name: 'login',
      qualified_name: 'app.services.auth.AuthService.login',
      file_path: 'app/services/auth.py',
      start_line: 14,
      end_line: 28,
      language: 'python',
      signature: 'def login(self, email: str, password: str) -> str',
      docstring: 'Authenticate user credentials and issue a signed session token.',
    },
    {
      id: 'lookup',
      kind: 'method',
      name: 'get_user',
      qualified_name: 'app.services.users.UserService.get_user',
      file_path: 'app/services/users.py',
      start_line: 10,
      end_line: 21,
      language: 'python',
      signature: 'def get_user(self, email: str) -> dict | None',
      docstring: 'Lookup user profile and password hash by normalized email.',
    },
    {
      id: 'tests',
      kind: 'test',
      name: 'test_login_flow',
      qualified_name: 'tests.test_auth.test_login_flow',
      file_path: 'tests/test_auth.py',
      start_line: 8,
      end_line: 20,
      language: 'python',
      signature: 'def test_login_flow()',
      docstring: 'Verifies login returns a valid token for an active user.',
    },
  ],
  edges: [
    { id: 'e1', source: 'api', target: 'auth', kind: 'imports', evidence_file: 'app/api/routes.py', evidence_line: 3, confidence: 0.9 },
    { id: 'e2', source: 'api', target: 'users', kind: 'calls', evidence_file: 'app/api/routes.py', evidence_line: 18, confidence: 0.85 },
    { id: 'e3', source: 'auth', target: 'tokens', kind: 'imports', evidence_file: 'app/services/auth.py', evidence_line: 2, confidence: 0.9 },
    { id: 'e4', source: 'auth', target: 'login', kind: 'contains', evidence_file: 'app/services/auth.py', evidence_line: 14, confidence: 1.0 },
    { id: 'e5', source: 'users', target: 'lookup', kind: 'contains', evidence_file: 'app/services/users.py', evidence_line: 10, confidence: 1.0 },
    { id: 'e6', source: 'login', target: 'lookup', kind: 'calls', evidence_file: 'app/services/auth.py', evidence_line: 19, confidence: 0.85 },
    { id: 'e7', source: 'tests', target: 'login', kind: 'tests', evidence_file: 'tests/test_auth.py', evidence_line: 12, confidence: 0.8 },
  ],
};

export const SAMPLE_SNIPPETS: Record<string, string> = {
  api: `from fastapi import APIRouter, HTTPException\nfrom app.services.auth import AuthService\nfrom app.services.users import UserService\n\nrouter = APIRouter()\n\n@router.post("/login")\ndef login_endpoint(email: str, password: str):\n    token = AuthService().login(email, password)\n    return {"access_token": token}`,
  auth: `from app.core import tokens\nfrom app.services.users import UserService\n\nclass AuthService:\n    """Coordinates credential verification and token issuance."""\n    def __init__(self):\n        self.users = UserService()`,
  users: `class UserService:\n    """Loads and normalizes user records from the account store."""\n    def get_user(self, email: str) -> dict | None:\n        normalized = email.strip().lower()\n        return self._store.get(normalized)`,
  tokens: `def sign_token(subject: str) -> str:\n    return f"tok_{subject}"\n\ndef verify_token(token: str) -> bool:\n    return token.startswith("tok_")`,
  login: `    def login(self, email: str, password: str) -> str:\n        """Authenticate user credentials and issue a signed session token."""\n        user = self.users.get_user(email)\n        if not user or not verify_password(password, user["hash"]):\n            raise ValueError("Invalid credentials")\n        return tokens.sign_token(user["id"])`,
  lookup: `    def get_user(self, email: str) -> dict | None:\n        """Lookup user profile and password hash by normalized email."""\n        normalized = email.strip().lower()\n        return self._store.get(normalized)`,
  tests: `def test_login_flow():\n    """Verifies login returns a valid token for an active user."""\n    service = AuthService()\n    token = service.login("alice@example.com", "secret-pass")\n    assert token.startswith("tok_")`,
};

export function getSampleNodeDetails(nodeId: string): NodeDetailsResponse | null {
  const byId = Object.fromEntries(SAMPLE_GRAPH.nodes.map((n) => [n.id, n]));
  const node = byId[nodeId];
  if (!node) return null;
  return {
    node,
    incoming: SAMPLE_GRAPH.edges
      .filter((e) => e.target === nodeId)
      .map((e) => ({ ...e, source_node: byId[e.source] })),
    outgoing: SAMPLE_GRAPH.edges
      .filter((e) => e.source === nodeId)
      .map((e) => ({ ...e, target_node: byId[e.target] })),
    source_snippet: SAMPLE_SNIPPETS[nodeId] || null,
  };
}

export function computeSampleImpact(nodeId: string, depth = 2): ImpactReport | null {
  const byId = Object.fromEntries(SAMPLE_GRAPH.nodes.map((n) => [n.id, n]));
  const root = byId[nodeId];
  if (!root) return null;

  const incomingDeps: Record<string, GraphEdgeData[]> = {};
  const incomingTests: Record<string, GraphEdgeData[]> = {};
  for (const edge of SAMPLE_GRAPH.edges) {
    if (['calls', 'imports', 'inherits', 'references'].includes(edge.kind)) {
      (incomingDeps[edge.target] ||= []).push(edge);
    } else if (edge.kind === 'tests') {
      (incomingTests[edge.target] ||= []).push(edge);
    }
  }

  const queue: Array<[string, number]> = [[nodeId, 0]];
  const visited = new Set([nodeId]);
  const impacted: Array<{ node: GraphNodeData; depth: number; via: GraphEdgeData }> = [];

  while (queue.length > 0) {
    const [current, level] = queue.shift()!;
    if (level >= depth) continue;
    for (const edge of incomingDeps[current] || []) {
      if (!visited.has(edge.source) && byId[edge.source]) {
        visited.add(edge.source);
        queue.push([edge.source, level + 1]);
        impacted.push({ node: byId[edge.source], depth: level + 1, via: edge });
      }
    }
  }

  const tests: ImpactReport['tests'] = [];
  const seenTests = new Set<string>();
  for (const targetId of [nodeId, ...impacted.map((i) => i.node.id)]) {
    for (const edge of incomingTests[targetId] || []) {
      if (!seenTests.has(edge.source) && byId[edge.source]) {
        seenTests.add(edge.source);
        tests.push({ node: byId[edge.source], via: edge, covers_node_id: targetId });
      }
    }
  }

  return {
    root,
    depth,
    direct: impacted.filter((x) => x.depth === 1),
    transitive: impacted.filter((x) => x.depth > 1),
    tests,
    total_impacted: impacted.length,
    truncated: false,
    limitations: [
      'Sample mode: impact computed over the 7-node illustrative demo graph.',
      'Static analysis cannot fully resolve dynamic dispatch or runtime-generated imports.',
    ],
  };
}

export function answerSampleQuestion(question: string): AskResponse {
  const q = question.toLowerCase();
  const matched = SAMPLE_GRAPH.nodes.filter(
    (n) =>
      q.includes(n.name.toLowerCase()) ||
      q.includes(n.kind.toLowerCase()) ||
      q.includes(n.file_path.toLowerCase()) ||
      (q.includes('auth') && n.file_path.includes('auth')) ||
      (q.includes('user') && n.file_path.includes('users'))
  );
  const picks = matched.length > 0 ? matched.slice(0, 3) : SAMPLE_GRAPH.nodes.slice(0, 3);

  const citations = picks.map((n) => ({
    node_id: n.id,
    symbol_name: n.qualified_name,
    file_path: n.file_path,
    start_line: n.start_line,
    end_line: n.end_line,
    excerpt: (SAMPLE_SNIPPETS[n.id] || '').slice(0, 180),
  }));

  const answer =
    matched.length === 0 && !q.includes('flow') && !q.includes('overview') && !q.includes('how')
      ? 'Not found in the sample demo graph. Try asking about `AuthService`, `login`, `get_user`, `routes`, or analyze a live GitHub repository.'
      : `In the sample architecture graph, \`AuthService.login\` (${picks[0]?.file_path}:${picks[0]?.start_line}-${picks[0]?.end_line}) coordinates authentication by calling \`UserService.get_user\` and \`tokens.sign_token\`, while \`test_login_flow\` covers the login path.`;

  return {
    id: `sample_msg_${Date.now()}`,
    repository_id: SAMPLE_REPO_ID,
    question,
    answer,
    citations: answer.startsWith('Not found') ? [] : citations,
    graph_paths: [
      'app.api.routes --[imports]--> app.services.auth.AuthService (app/api/routes.py:3)',
      'app.services.auth.AuthService.login --[calls]--> app.services.users.UserService.get_user (app/services/auth.py:19)',
      'tests.test_auth.test_login_flow --[tests]--> app.services.auth.AuthService.login (tests/test_auth.py:12)',
    ],
    limitations: [
      'Sample mode response over built-in demo data. Analyze a live GitHub repo for real repository Q&A.',
    ],
    mode: 'sample_demo',
    created_at: new Date().toISOString(),
  };
}
