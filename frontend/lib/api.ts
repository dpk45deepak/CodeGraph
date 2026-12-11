import type {
  AnalysisJob,
  AskResponse,
  AuthStatus,
  GraphNodeData,
  HealthInfo,
  ImpactReport,
  NodeDetailsResponse,
  RepoGraph,
  RepositorySummary,
  UserProfile,
} from './types';

const ENV_API_URL = (process.env.NEXT_PUBLIC_API_URL || '').replace(/\/+$/, '');
const API_URL_STORAGE_KEY = 'codegraph_api_url_override';
const SESSION_TOKEN_STORAGE_KEY = 'codegraph_session_token';

export function getApiBaseUrl(): string {
  if (typeof window !== 'undefined') {
    const override = window.localStorage.getItem(API_URL_STORAGE_KEY);
    if (override && override.trim()) {
      return override.trim().replace(/\/+$/, '');
    }
  }
  return ENV_API_URL;
}

export function setApiBaseUrlOverride(url: string): void {
  if (typeof window === 'undefined') return;
  const cleaned = url.trim().replace(/\/+$/, '');
  if (!cleaned) {
    window.localStorage.removeItem(API_URL_STORAGE_KEY);
  } else {
    window.localStorage.setItem(API_URL_STORAGE_KEY, cleaned);
  }
}

export function getSessionToken(): string | null {
  if (typeof window === 'undefined') return null;
  return window.localStorage.getItem(SESSION_TOKEN_STORAGE_KEY);
}

export function setSessionToken(token: string | null): void {
  if (typeof window === 'undefined') return;
  if (!token) {
    window.localStorage.removeItem(SESSION_TOKEN_STORAGE_KEY);
  } else {
    window.localStorage.setItem(SESSION_TOKEN_STORAGE_KEY, token);
  }
}

export function getGithubLoginUrl(): string | null {
  const base = getApiBaseUrl();
  if (!base) return null;
  return `${base}/api/v1/auth/github/login`;
}

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const base = getApiBaseUrl();
  if (!base) {
    throw new Error('Backend API URL is not configured. Set NEXT_PUBLIC_API_URL or configure it in Settings.');
  }
  const token = getSessionToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((init?.headers as Record<string, string>) || {}),
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const resp = await fetch(`${base}${path}`, {
    ...init,
    credentials: 'include',
    headers,
  });
  let payload: any = null;
  try {
    payload = await resp.json();
  } catch {
    payload = null;
  }
  if (!resp.ok) {
    if (resp.status === 401) {
      setSessionToken(null);
    }
    const detail = payload?.detail || payload?.error || `Request failed (${resp.status})`;
    throw new Error(typeof detail === 'string' ? detail : JSON.stringify(detail));
  }
  return payload as T;
}

export async function checkHealth(): Promise<HealthInfo> {
  return apiFetch<HealthInfo>('/health');
}

export async function getAuthStatus(): Promise<AuthStatus> {
  return apiFetch<AuthStatus>('/api/v1/auth/status');
}

export async function exchangeAuthCode(authCode: string): Promise<{
  access_token: string;
  expires_at: string;
  user: UserProfile;
}> {
  const data = await apiFetch<{ access_token: string; expires_at: string; user: UserProfile }>(
    '/api/v1/auth/exchange',
    {
      method: 'POST',
      body: JSON.stringify({ auth_code: authCode }),
    }
  );
  setSessionToken(data.access_token);
  return data;
}

export async function logout(): Promise<void> {
  try {
    await apiFetch('/api/v1/auth/logout', { method: 'POST' });
  } finally {
    setSessionToken(null);
  }
}

export async function listRepositories(): Promise<{ repositories: RepositorySummary[] }> {
  return apiFetch<{ repositories: RepositorySummary[] }>('/api/v1/repositories');
}

export async function createAnalysis(repository_url: string, ref?: string): Promise<{
  job_id: string;
  repository_id: string;
  status: string;
  message: string;
}> {
  return apiFetch('/api/v1/analyses', {
    method: 'POST',
    body: JSON.stringify({ repository_url, ref: ref?.trim() || null }),
  });
}

export async function getJob(jobId: string): Promise<AnalysisJob> {
  return apiFetch<AnalysisJob>(`/api/v1/analyses/${encodeURIComponent(jobId)}`);
}

export async function getGraph(repoId: string): Promise<RepoGraph> {
  return apiFetch<RepoGraph>(`/api/v1/repositories/${encodeURIComponent(repoId)}/graph`);
}

export async function searchSymbols(repoId: string, query: string): Promise<GraphNodeData[]> {
  return apiFetch<GraphNodeData[]>(
    `/api/v1/repositories/${encodeURIComponent(repoId)}/symbols?q=${encodeURIComponent(query)}`
  );
}

export async function getNodeDetails(repoId: string, nodeId: string): Promise<NodeDetailsResponse> {
  return apiFetch<NodeDetailsResponse>(
    `/api/v1/repositories/${encodeURIComponent(repoId)}/nodes/${encodeURIComponent(nodeId)}`
  );
}

export async function getNodeImpact(repoId: string, nodeId: string, depth = 2): Promise<ImpactReport> {
  return apiFetch<ImpactReport>(
    `/api/v1/repositories/${encodeURIComponent(repoId)}/nodes/${encodeURIComponent(nodeId)}/impact?depth=${depth}`
  );
}

export async function askRepository(
  repoId: string,
  question: string,
  focusNodeId?: string
): Promise<AskResponse> {
  return apiFetch<AskResponse>(`/api/v1/repositories/${encodeURIComponent(repoId)}/ask`, {
    method: 'POST',
    body: JSON.stringify({ question, focus_node_id: focusNodeId || null }),
  });
}

export async function deleteRepository(repoId: string): Promise<{ deleted: boolean }> {
  return apiFetch<{ deleted: boolean }>(`/api/v1/repositories/${encodeURIComponent(repoId)}`, {
    method: 'DELETE',
  });
}
