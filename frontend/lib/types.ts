export type NodeKind = 'module' | 'class' | 'function' | 'method' | 'test' | 'file' | 'directory' | 'repository';
export type EdgeKind = 'contains' | 'imports' | 'calls' | 'inherits' | 'implements' | 'tests' | 'references';
export type WorkspaceTab = 'overview' | 'graph' | 'impact' | 'assistant' | 'settings';
export type GraphViewMode = 'folders' | 'modules' | 'internals' | 'flow';

export interface UserProfile {
  id: string;
  github_id: string;
  username: string;
  name: string | null;
  email: string | null;
  avatar_url: string | null;
  github_profile_url: string | null;
  last_login_at?: string;
}

export interface AuthStatus {
  authenticated: boolean;
  user: UserProfile | null;
  github_oauth_configured: boolean;
  database_backend: 'neon_postgres' | 'sqlite';
}

export interface GraphNodeData {
  id: string;
  kind: NodeKind;
  name: string;
  qualified_name: string;
  file_path: string;
  start_line: number;
  end_line: number;
  language: string;
  signature?: string | null;
  docstring?: string | null;
}

export interface GraphEdgeData {
  id: string;
  source: string;
  target: string;
  kind: EdgeKind;
  evidence_file: string;
  evidence_line: number;
  confidence: number;
  resolved?: boolean;
  target_name?: string;
}

export interface HotspotItem {
  node_id: string;
  name: string;
  qualified_name: string;
  kind: NodeKind;
  file_path: string;
  degree: number;
}

export interface RepoGraph {
  repository_id: string;
  owner?: string;
  name?: string;
  repository_url?: string;
  ref?: string;
  resolved_commit_sha?: string | null;
  files_seen: number;
  files_indexed: number;
  languages: Record<string, number>;
  hotspots: HotspotItem[];
  external_references?: number;
  diagnostics: string[];
  nodes: GraphNodeData[];
  edges: GraphEdgeData[];
  is_sample?: boolean;
}

export interface RepositorySummary {
  repository_id: string;
  owner: string;
  name: string;
  canonical_url: string;
  default_branch?: string;
  resolved_commit_sha?: string | null;
  status: string;
  summary: {
    files_seen?: number;
    files_indexed?: number;
    symbols_found?: number;
    edges_found?: number;
    languages?: Record<string, number>;
    diagnostics?: string[];
  };
  created_at: string;
  updated_at: string;
}

export interface AnalysisJob {
  job_id: string;
  repository_id: string;
  repository_url?: string;
  requested_ref?: string | null;
  resolved_commit_sha?: string | null;
  status: 'queued' | 'running' | 'completed' | 'failed';
  stage: 'queued' | 'cloning' | 'parsing' | 'building_graph' | 'completed' | 'failed';
  progress: number;
  summary: {
    files_seen?: number;
    files_indexed?: number;
    symbols_found?: number;
    edges_found?: number;
    languages?: Record<string, number>;
    diagnostics?: string[];
  };
  error: string | null;
}

export interface EnrichedEdge extends GraphEdgeData {
  source_node?: GraphNodeData | null;
  target_node?: GraphNodeData | null;
}

export interface NodeDetailsResponse {
  node: GraphNodeData;
  incoming: EnrichedEdge[];
  outgoing: EnrichedEdge[];
  source_snippet: string | null;
}

export interface ImpactEntry {
  node: GraphNodeData;
  depth?: number;
  via: GraphEdgeData;
  covers_node_id?: string;
}

export interface ImpactReport {
  root: GraphNodeData;
  depth: number;
  direct: ImpactEntry[];
  transitive: ImpactEntry[];
  tests: ImpactEntry[];
  total_impacted: number;
  truncated: boolean;
  limitations: string[];
}

export interface CitationItem {
  node_id: string;
  symbol_name: string;
  file_path: string;
  start_line: number;
  end_line: number;
  excerpt: string;
}

export interface AskResponse {
  id: string;
  repository_id: string;
  question: string;
  answer: string;
  citations: CitationItem[];
  retrieved_nodes?: GraphNodeData[];
  graph_paths: string[];
  limitations: string[];
  mode: string;
  created_at: string;
}

export interface HealthInfo {
  status: string;
  service: string;
  llm_configured: boolean;
  llm_provider?: string;
  llm_model?: string;
  github_oauth_configured?: boolean;
  database_backend?: 'neon_postgres' | 'sqlite';
  supported_languages: string[];
}
