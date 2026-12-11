'use client';

import { useCallback, useEffect, useMemo, useState } from 'react';
import Link from 'next/link';
import {
  Activity,
  AlertTriangle,
  Bot,
  Braces,
  CheckCircle2,
  Database,
  FileCode2,
  GitBranch,
  Github,
  Layers3,
  ListTree,
  LogOut,
  Menu,
  Network,
  Plus,
  RefreshCw,
  Search,
  Settings,
  ShieldCheck,
  Trash2,
  Workflow,
  X,
} from 'lucide-react';
import AccessibleOutline from '@/components/accessible-outline';
import AiAssistantPanel from '@/components/ai-assistant-panel';
import AnalyzeModal from '@/components/analyze-modal';
import GraphView from '@/components/graph-view';
import ImpactPanel from '@/components/impact-panel';
import SymbolInspector from '@/components/symbol-inspector';
import {
  askRepository,
  checkHealth,
  deleteRepository,
  exchangeAuthCode,
  getApiBaseUrl,
  getAuthStatus,
  getGithubLoginUrl,
  getGraph,
  getNodeDetails,
  getNodeImpact,
  listRepositories,
  logout,
  setApiBaseUrlOverride,
} from '@/lib/api';
import { getDefaultGraphMode, getFolderKey, type ImpactRole } from '@/lib/graph-layout';
import {
  SAMPLE_GRAPH,
  SAMPLE_REPO_ID,
  answerSampleQuestion,
  computeSampleImpact,
  getSampleNodeDetails,
} from '@/lib/sample-data';
import type {
  AskResponse,
  AuthStatus,
  GraphNodeData,
  GraphViewMode,
  HealthInfo,
  ImpactReport,
  NodeDetailsResponse,
  RepoGraph,
  RepositorySummary,
  UserProfile,
  WorkspaceTab,
} from '@/lib/types';

const NAV_ITEMS: Array<{ id: WorkspaceTab; label: string; shortLabel: string; icon: typeof Layers3 }> = [
  { id: 'overview', label: 'Overview', shortLabel: 'Overview', icon: Layers3 },
  { id: 'graph', label: 'Graph explorer', shortLabel: 'Graph', icon: Network },
  { id: 'impact', label: 'Impact analysis', shortLabel: 'Impact', icon: GitBranch },
  { id: 'assistant', label: 'AI assistant', shortLabel: 'Ask AI', icon: Bot },
  { id: 'settings', label: 'Settings', shortLabel: 'Settings', icon: Settings },
];

export default function WorkspacePage() {
  const [activeTab, setActiveTab] = useState<WorkspaceTab>('graph');
  const [graph, setGraph] = useState<RepoGraph>(SAMPLE_GRAPH);
  const [graphMode, setGraphMode] = useState<GraphViewMode>('flow');
  const [selectedFolder, setSelectedFolder] = useState<string | null>(null);
  const [selectedModuleFile, setSelectedModuleFile] = useState<string | null>(null);

  const [repos, setRepos] = useState<RepositorySummary[]>([]);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [authInfo, setAuthInfo] = useState<AuthStatus | null>(null);
  const [authNotice, setAuthNotice] = useState<string | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);

  const [selectedNode, setSelectedNode] = useState<GraphNodeData | null>(SAMPLE_GRAPH.nodes[4]);
  const [nodeDetails, setNodeDetails] = useState<NodeDetailsResponse | null>(() =>
    getSampleNodeDetails(SAMPLE_GRAPH.nodes[4].id)
  );
  const [detailsLoading, setDetailsLoading] = useState(false);

  const [impactDepth, setImpactDepth] = useState(2);
  const [impactReport, setImpactReport] = useState<ImpactReport | null>(null);
  const [impactLoading, setImpactLoading] = useState(false);
  const [impactError, setImpactError] = useState<string | null>(null);

  const [chatMessages, setChatMessages] = useState<AskResponse[]>([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState('');
  const [mobileSearchOpen, setMobileSearchOpen] = useState(false);
  const [showOutline, setShowOutline] = useState(false);
  const [mobileDrawerOpen, setMobileDrawerOpen] = useState(false);
  const [analyzeOpen, setAnalyzeOpen] = useState(false);
  const [loadingGraph, setLoadingGraph] = useState(false);
  const [apiUrlInput, setApiUrlInput] = useState('');

  const refreshBackendState = useCallback(async () => {
    const base = getApiBaseUrl();
    setApiUrlInput(base);
    if (!base) {
      setHealth(null);
      setAuthInfo(null);
      setUser(null);
      setRepos([]);
      setApiError(null);
      return;
    }
    try {
      const [h, auth] = await Promise.all([checkHealth(), getAuthStatus()]);
      setHealth(h);
      setAuthInfo(auth);
      setUser(auth.user);
      setApiError(null);
      if (auth.authenticated) {
        const repoList = await listRepositories();
        setRepos(repoList.repositories.filter((r) => r.status === 'ready'));
      } else {
        setRepos([]);
      }
    } catch (err) {
      setHealth(null);
      setAuthInfo(null);
      setUser(null);
      setRepos([]);
      setApiError(err instanceof Error ? err.message : 'Unable to reach backend API.');
    }
  }, []);

  // Handle GitHub OAuth callback query parameters (?auth_code=... or ?auth_error=...)
  useEffect(() => {
    let cancelled = false;
    const init = async () => {
      if (typeof window !== 'undefined') {
        const params = new URLSearchParams(window.location.search);
        const code = params.get('auth_code');
        const err = params.get('auth_error');
        if (code || err) {
          window.history.replaceState({}, '', '/workspace');
        }
        if (err && !cancelled) {
          setAuthNotice(`GitHub sign-in failed: ${err}`);
        } else if (code) {
          try {
            const res = await exchangeAuthCode(code);
            if (!cancelled) {
              setUser(res.user);
              setAuthNotice(`Signed in as @${res.user.username}`);
            }
          } catch (ex) {
            if (!cancelled) {
              setAuthNotice(ex instanceof Error ? ex.message : 'Failed to complete GitHub sign-in.');
            }
          }
        }
      }
      if (!cancelled) {
        await refreshBackendState();
      }
    };
    init();
    return () => {
      cancelled = true;
    };
  }, [refreshBackendState]);

  const loadRepositoryGraph = useCallback(async (repoId: string) => {
    setMobileDrawerOpen(false);
    if (repoId === SAMPLE_REPO_ID) {
      setGraph(SAMPLE_GRAPH);
      setGraphMode(getDefaultGraphMode(SAMPLE_GRAPH.nodes));
      setSelectedFolder(null);
      setSelectedModuleFile(null);
      const first = SAMPLE_GRAPH.nodes[4] || SAMPLE_GRAPH.nodes[0] || null;
      setSelectedNode(first);
      setNodeDetails(first ? getSampleNodeDetails(first.id) : null);
      setImpactReport(null);
      setChatMessages([]);
      return;
    }
    setLoadingGraph(true);
    try {
      const nextGraph = await getGraph(repoId);
      setGraph(nextGraph);
      setGraphMode(getDefaultGraphMode(nextGraph.nodes));
      setSelectedFolder(null);
      setSelectedModuleFile(null);

      const preferred =
        nextGraph.nodes.find((n) => n.kind === 'function' || n.kind === 'method') ||
        nextGraph.nodes[0] ||
        null;
      setSelectedNode(preferred);
      setImpactReport(null);
      setChatMessages([]);
      if (preferred) {
        setDetailsLoading(true);
        try {
          const det = await getNodeDetails(repoId, preferred.id);
          setNodeDetails(det);
        } finally {
          setDetailsLoading(false);
        }
      } else {
        setNodeDetails(null);
      }
      setActiveTab('graph');
    } catch (err) {
      setApiError(err instanceof Error ? err.message : 'Failed to load repository graph.');
    } finally {
      setLoadingGraph(false);
    }
  }, []);

  const handleSelectNode = useCallback(
    async (node: GraphNodeData, switchToFocus = false) => {
      setSelectedNode(node);
      if (switchToFocus) {
        if (node.kind === 'module') {
          setSelectedFolder(getFolderKey(node.file_path));
          setSelectedModuleFile(node.file_path);
          setGraphMode('internals');
        } else {
          setGraphMode('flow');
        }
      }

      if (graph.is_sample) {
        setNodeDetails(getSampleNodeDetails(node.id));
        return;
      }
      setDetailsLoading(true);
      try {
        const det = await getNodeDetails(graph.repository_id, node.id);
        setNodeDetails(det);
      } catch {
        setNodeDetails({
          node,
          incoming: [],
          outgoing: [],
          source_snippet: null,
        });
      } finally {
        setDetailsLoading(false);
      }
    },
    [graph.is_sample, graph.repository_id]
  );

  const handleSelectNodeById = useCallback(
    (nodeId: string, switchToFocus = true) => {
      const target = graph.nodes.find((n) => n.id === nodeId);
      if (target) {
        handleSelectNode(target, switchToFocus);
      }
    },
    [graph.nodes, handleSelectNode]
  );

  useEffect(() => {
    if (activeTab !== 'impact' || !selectedNode) return;
    let cancelled = false;

    const run = async () => {
      setImpactError(null);
      if (graph.is_sample) {
        setImpactReport(computeSampleImpact(selectedNode.id, impactDepth));
        return;
      }
      setImpactLoading(true);
      try {
        const res = await getNodeImpact(graph.repository_id, selectedNode.id, impactDepth);
        if (!cancelled) setImpactReport(res);
      } catch (err) {
        if (!cancelled) {
          setImpactError(err instanceof Error ? err.message : 'Failed to compute impact analysis.');
        }
      } finally {
        if (!cancelled) setImpactLoading(false);
      }
    };
    run();

    return () => {
      cancelled = true;
    };
  }, [activeTab, selectedNode, impactDepth, graph.is_sample, graph.repository_id]);

  const impactRoles = useMemo<Record<string, ImpactRole>>(() => {
    if (activeTab !== 'impact' || !impactReport) return {};
    const map: Record<string, ImpactRole> = {};
    map[impactReport.root.id] = 'root';
    for (const d of impactReport.direct) map[d.node.id] = 'direct';
    for (const t of impactReport.transitive) map[t.node.id] = 'transitive';
    for (const tst of impactReport.tests) {
      if (!map[tst.node.id]) map[tst.node.id] = 'test';
    }
    return map;
  }, [activeTab, impactReport]);

  const handleAsk = useCallback(
    async (question: string) => {
      setChatError(null);
      if (graph.is_sample) {
        setChatMessages((prev) => [...prev, answerSampleQuestion(question)]);
        return;
      }
      setChatLoading(true);
      try {
        const res = await askRepository(graph.repository_id, question, selectedNode?.id);
        setChatMessages((prev) => [...prev, res]);
      } catch (err) {
        setChatError(err instanceof Error ? err.message : 'Failed to query repository assistant.');
      } finally {
        setChatLoading(false);
      }
    },
    [graph.is_sample, graph.repository_id, selectedNode?.id]
  );

  const handleDeleteRepo = async (repoId: string) => {
    try {
      await deleteRepository(repoId);
      setRepos((prev) => prev.filter((r) => r.repository_id !== repoId));
      if (graph.repository_id === repoId) {
        await loadRepositoryGraph(SAMPLE_REPO_ID);
      }
    } catch (err) {
      setApiError(err instanceof Error ? err.message : 'Failed to delete repository.');
    }
  };

  const handleSaveApiUrl = async () => {
    setApiBaseUrlOverride(apiUrlInput);
    await refreshBackendState();
  };

  const handleLogout = async () => {
    await logout();
    setUser(null);
    setRepos([]);
    await loadRepositoryGraph(SAMPLE_REPO_ID);
    await refreshBackendState();
  };

  const searchMatches = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return [];
    return graph.nodes
      .filter(
        (n) =>
          n.name.toLowerCase().includes(q) ||
          n.qualified_name.toLowerCase().includes(q) ||
          n.file_path.toLowerCase().includes(q)
      )
      .slice(0, 8);
  }, [graph.nodes, searchQuery]);

  const repoDisplayName = graph.owner && graph.name ? `${graph.owner} / ${graph.name}` : 'CodeGraph Repository';
  const isCanvasView = activeTab === 'graph' || activeTab === 'impact' || activeTab === 'assistant';
  const loginUrl = getGithubLoginUrl();

  const renderSidebarContent = () => (
    <>
      <div className="flex-1 overflow-y-auto p-4">
        <div className="mb-2 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
          Repositories
        </div>
        <div className="space-y-1">
          <button
            type="button"
            onClick={() => loadRepositoryGraph(SAMPLE_REPO_ID)}
            className={`flex w-full items-center justify-between rounded-xl px-3 py-2.5 text-left text-xs transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300 ${
              graph.repository_id === SAMPLE_REPO_ID
                ? 'bg-teal-300/15 font-semibold text-teal-100'
                : 'text-slate-300 hover:bg-white/[.05]'
            }`}
          >
            <span className="flex min-w-0 items-center gap-2">
              <Github size={14} className="shrink-0" aria-hidden="true" />
              <span className="truncate">demo / auth-sample</span>
            </span>
            <span className="mono shrink-0 rounded bg-white/10 px-1.5 py-0.5 text-[9px] text-slate-300">
              SAMPLE
            </span>
          </button>

          {repos.map((r) => (
            <div
              key={r.repository_id}
              className={`group flex items-center justify-between rounded-xl px-3 py-2 text-xs transition ${
                graph.repository_id === r.repository_id
                  ? 'bg-teal-300/15 font-semibold text-teal-100'
                  : 'text-slate-300 hover:bg-white/[.05]'
              }`}
            >
              <button
                type="button"
                onClick={() => loadRepositoryGraph(r.repository_id)}
                className="flex min-w-0 flex-1 items-center gap-2 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
              >
                <Github size={14} className="shrink-0" aria-hidden="true" />
                <span className="truncate">
                  {r.owner} / {r.name}
                </span>
              </button>
              <button
                type="button"
                onClick={() => handleDeleteRepo(r.repository_id)}
                aria-label={`Delete ${r.owner}/${r.name}`}
                className="ml-1 rounded p-1 text-slate-400 transition hover:bg-rose-500/20 hover:text-rose-300 lg:opacity-0 lg:group-hover:opacity-100 focus-visible:opacity-100"
              >
                <Trash2 size={12} />
              </button>
            </div>
          ))}

          <button
            type="button"
            onClick={() => {
              setMobileDrawerOpen(false);
              setAnalyzeOpen(true);
            }}
            className="mt-1 flex w-full items-center gap-2 rounded-xl border border-dashed border-white/15 px-3 py-2.5 text-xs text-slate-300 transition hover:border-teal-300/40 hover:text-teal-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
          >
            <Plus size={14} aria-hidden="true" />
            Add repository
          </button>
        </div>

        <div className="mb-2 mt-7 text-[10px] font-semibold uppercase tracking-widest text-slate-500">
          Explore
        </div>
        <nav aria-label="Workspace views" className="space-y-1">
          {NAV_ITEMS.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => {
                setActiveTab(id);
                setMobileDrawerOpen(false);
              }}
              className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-xs transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300 ${
                activeTab === id
                  ? 'bg-white/[.08] font-semibold text-white'
                  : 'text-slate-400 hover:bg-white/[.04] hover:text-slate-200'
              }`}
            >
              <Icon size={15} className={activeTab === id ? 'text-teal-300' : ''} aria-hidden="true" />
              {label}
            </button>
          ))}
        </nav>
      </div>

      {/* User Account Footer */}
      <div className="border-t border-white/[.06] p-4">
        {user ? (
          <div className="flex items-center justify-between gap-2">
            <div className="flex min-w-0 items-center gap-2.5">
              {user.avatar_url ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={user.avatar_url}
                  alt={user.username}
                  className="h-7 w-7 shrink-0 rounded-full border border-teal-300/30"
                />
              ) : (
                <div className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-teal-300/20 text-xs font-bold text-teal-200">
                  {user.username.slice(0, 1).toUpperCase()}
                </div>
              )}
              <div className="min-w-0">
                <div className="truncate text-xs font-semibold text-slate-100">@{user.username}</div>
                <div className="mono truncate text-[9.5px] text-slate-400">
                  {health?.database_backend === 'neon_postgres' ? 'Neon DB' : 'SQLite'}
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              title="Sign out"
              aria-label="Sign out"
              className="rounded-lg p-1.5 text-slate-400 hover:bg-white/[.08] hover:text-rose-300"
            >
              <LogOut size={14} />
            </button>
          </div>
        ) : (
          <div className="space-y-2">
            {authInfo?.github_oauth_configured && loginUrl ? (
              <a
                href={loginUrl}
                className="flex w-full items-center justify-center gap-2 rounded-xl border border-teal-300/30 bg-teal-300/10 px-3 py-2 text-xs font-semibold text-teal-100 transition hover:bg-teal-300/20"
              >
                <Github size={14} aria-hidden="true" />
                Sign in with GitHub
              </a>
            ) : (
              <button
                type="button"
                onClick={() => setActiveTab('settings')}
                className="flex w-full items-center justify-center gap-2 rounded-xl border border-white/10 bg-white/[.04] px-3 py-2 text-xs text-slate-300 hover:bg-white/[.08]"
              >
                <Github size={14} aria-hidden="true" />
                Configure GitHub OAuth
              </button>
            )}
            <div className="flex items-center gap-2 text-[10.5px] text-slate-400">
              <span
                className={`h-2 w-2 rounded-full ${health ? 'bg-teal-300' : 'bg-amber-400'}`}
                aria-hidden="true"
              />
              <span>{health ? 'API connected' : 'Sample / offline mode'}</span>
            </div>
          </div>
        )}
      </div>
    </>
  );

  return (
    <div className="flex min-h-screen flex-col bg-[#080d18] text-slate-100 lg:h-screen lg:flex-row lg:overflow-hidden">
      {/* Desktop Sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-white/[.07] bg-[#0b1220] lg:flex">
        <div className="flex h-[64px] items-center justify-between border-b border-white/[.06] px-5">
          <Link
            href="/"
            className="flex items-center gap-2.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
          >
            <span className="rounded-lg bg-teal-300/10 p-2 text-teal-200">
              <Workflow size={18} aria-hidden="true" />
            </span>
            <span className="font-bold tracking-tight">
              codegraph<span className="text-teal-300">.ai</span>
            </span>
          </Link>
        </div>
        {renderSidebarContent()}
      </aside>

      {/* Mobile / Tablet Navigation Drawer */}
      {mobileDrawerOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/60 backdrop-blur-xs"
            onClick={() => setMobileDrawerOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 flex h-full w-72 max-w-[85vw] flex-col border-r border-white/10 bg-[#0b1220] shadow-2xl">
            <div className="flex h-[64px] items-center justify-between border-b border-white/[.06] px-5">
              <Link href="/" className="flex items-center gap-2.5">
                <span className="rounded-lg bg-teal-300/10 p-2 text-teal-200">
                  <Workflow size={18} aria-hidden="true" />
                </span>
                <span className="font-bold tracking-tight">
                  codegraph<span className="text-teal-300">.ai</span>
                </span>
              </Link>
              <button
                type="button"
                onClick={() => setMobileDrawerOpen(false)}
                aria-label="Close navigation menu"
                className="rounded-lg p-1.5 text-slate-400 hover:bg-white/[.08] hover:text-white"
              >
                <X size={18} />
              </button>
            </div>
            {renderSidebarContent()}
          </aside>
        </div>
      )}

      {/* Main Column */}
      <main className="flex min-w-0 flex-1 flex-col lg:overflow-hidden">
        {/* Top Header */}
        <header className="flex h-[64px] shrink-0 items-center justify-between gap-2 border-b border-white/[.07] px-3 sm:px-5 md:px-6">
          <div className="flex min-w-0 items-center gap-2.5">
            <button
              type="button"
              onClick={() => setMobileDrawerOpen(true)}
              aria-label="Open workspace menu"
              className="shrink-0 rounded-lg border border-white/10 p-2 text-slate-300 hover:bg-white/[.05] lg:hidden"
            >
              <Menu size={16} />
            </button>

            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="truncate text-sm font-semibold">{repoDisplayName}</span>
                {graph.ref && (
                  <span className="mono hidden shrink-0 rounded border border-white/15 px-1.5 py-0.5 text-[10px] text-slate-300 sm:inline">
                    {graph.ref}
                  </span>
                )}
                {graph.is_sample && (
                  <span className="shrink-0 whitespace-nowrap rounded-full border border-amber-300/30 bg-amber-300/10 px-2 py-0.5 text-[10px] font-semibold text-amber-200">
                    Demo data
                  </span>
                )}
              </div>
              <div className="mono mt-0.5 truncate text-[10px] text-slate-400">
                {graph.nodes.length} symbols · {graph.edges.length} edges · {graph.files_indexed} files
              </div>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
            {/* Desktop / Tablet Search Input */}
            <div className="relative hidden md:block">
              <Search
                size={14}
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
                aria-hidden="true"
              />
              <input
                id="global-symbol-search"
                name="symbolSearch"
                type="search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Search symbols or files…"
                aria-label="Search symbols or files"
                className="w-48 rounded-lg border border-white/10 bg-black/25 py-2 pl-8 pr-3 text-xs text-slate-100 placeholder:text-slate-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300 xl:w-60"
              />
              {searchMatches.length > 0 && (
                <ul
                  role="listbox"
                  aria-label="Search results"
                  className="absolute right-0 top-10 z-40 w-80 rounded-xl border border-white/15 bg-[#101827] p-1.5 shadow-2xl"
                >
                  {searchMatches.map((m) => (
                    <li key={m.id}>
                      <button
                        type="button"
                        onClick={() => {
                          handleSelectNode(m, true);
                          setSearchQuery('');
                          if (activeTab === 'overview' || activeTab === 'settings') {
                            setActiveTab('graph');
                          }
                        }}
                        className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-xs hover:bg-white/[.07]"
                      >
                        <span className="truncate font-medium text-slate-100">{m.qualified_name}</span>
                        <span className="mono ml-2 shrink-0 text-[10px] text-teal-300">{m.kind}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <button
              type="button"
              onClick={() => setMobileSearchOpen((v) => !v)}
              aria-label="Toggle symbol search"
              aria-expanded={mobileSearchOpen}
              className="rounded-lg border border-white/10 p-2 text-slate-300 hover:bg-white/[.05] md:hidden"
            >
              <Search size={15} />
            </button>

            {isCanvasView && (
              <button
                type="button"
                onClick={() => setShowOutline((v) => !v)}
                aria-pressed={showOutline}
                aria-label="Toggle symbol outline"
                className={`flex items-center gap-1.5 whitespace-nowrap rounded-lg border px-2.5 py-2 text-xs transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300 ${
                  showOutline
                    ? 'border-teal-300/40 bg-teal-300/15 text-teal-200'
                    : 'border-white/10 text-slate-300 hover:bg-white/[.05]'
                }`}
              >
                <ListTree size={14} aria-hidden="true" />
                <span className="hidden sm:inline">Outline</span>
              </button>
            )}

            {!user && authInfo?.github_oauth_configured && loginUrl && (
              <a
                href={loginUrl}
                className="hidden items-center gap-1.5 whitespace-nowrap rounded-lg border border-white/15 bg-white/[.05] px-3 py-2 text-xs font-semibold text-slate-200 transition hover:bg-white/[.1] sm:flex"
              >
                <Github size={14} aria-hidden="true" />
                Sign in
              </a>
            )}

            <button
              type="button"
              onClick={() => setAnalyzeOpen(true)}
              className="flex items-center gap-1.5 whitespace-nowrap rounded-lg bg-teal-300 px-3 py-2 text-xs font-bold text-slate-950 transition hover:bg-teal-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
            >
              <Plus size={14} aria-hidden="true" />
              <span className="hidden sm:inline">Analyze repo</span>
              <span className="sm:hidden">Analyze</span>
            </button>
          </div>
        </header>

        {/* Auth Notice Banner */}
        {authNotice && (
          <div className="flex items-center justify-between border-b border-teal-300/20 bg-teal-300/10 px-4 py-2 text-xs text-teal-100">
            <span>{authNotice}</span>
            <button
              type="button"
              onClick={() => setAuthNotice(null)}
              aria-label="Dismiss notification"
              className="rounded p-0.5 hover:bg-white/10"
            >
              <X size={14} />
            </button>
          </div>
        )}

        {/* Mobile/Tablet Quick View Strip */}
        <div className="flex items-center gap-1 overflow-x-auto border-b border-white/[.06] bg-[#0a101d] px-3 py-2 lg:hidden">
          {NAV_ITEMS.map(({ id, shortLabel, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg px-2.5 py-1.5 text-xs transition ${
                activeTab === id
                  ? 'bg-teal-300/20 font-semibold text-teal-200'
                  : 'text-slate-400 hover:bg-white/[.05] hover:text-slate-200'
              }`}
            >
              <Icon size={13} aria-hidden="true" />
              {shortLabel}
            </button>
          ))}
        </div>

        {/* Mobile Expandable Search Bar */}
        {mobileSearchOpen && (
          <div className="relative border-b border-white/[.06] bg-[#0b1220] px-3 py-2.5 md:hidden">
            <input
              id="mobile-symbol-search"
              name="mobileSymbolSearch"
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search symbols or files…"
              aria-label="Search symbols or files"
              autoFocus
              className="w-full rounded-lg border border-white/15 bg-black/30 px-3 py-2 text-xs text-slate-100 placeholder:text-slate-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
            />
            {searchMatches.length > 0 && (
              <ul className="mt-2 max-h-52 space-y-1 overflow-y-auto rounded-lg border border-white/10 bg-[#101827] p-1">
                {searchMatches.map((m) => (
                  <li key={m.id}>
                    <button
                      type="button"
                      onClick={() => {
                        handleSelectNode(m, true);
                        setSearchQuery('');
                        setMobileSearchOpen(false);
                        if (activeTab === 'overview' || activeTab === 'settings') {
                          setActiveTab('graph');
                        }
                      }}
                      className="flex w-full items-center justify-between rounded-md px-2.5 py-2 text-left text-xs hover:bg-white/[.06]"
                    >
                      <span className="truncate font-medium text-slate-100">{m.qualified_name}</span>
                      <span className="mono ml-2 shrink-0 text-[10px] text-teal-300">{m.kind}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}

        {/* Main Workspace Body */}
        {loadingGraph ? (
          <div className="grid flex-1 place-items-center p-8" aria-busy="true">
            <div className="text-center text-sm text-slate-300">Loading repository graph…</div>
          </div>
        ) : activeTab === 'overview' ? (
          /* OVERVIEW TAB */
          <div className="flex-1 overflow-y-auto p-5 md:p-8">
            <div className="mx-auto max-w-6xl space-y-8">
              <div>
                <div className="mono text-[10px] uppercase tracking-[.2em] text-teal-300">
                  Repository overview
                </div>
                <h1 className="mt-2 text-2xl font-bold">{repoDisplayName}</h1>
                <p className="mt-1 text-xs text-slate-400">
                  {graph.repository_url} · Ref: {graph.ref || 'default'}
                  {graph.resolved_commit_sha ? (
                    <>
                      {' '}
                      · Commit:{' '}
                      <span className="mono">
                        {graph.is_sample ? graph.resolved_commit_sha : graph.resolved_commit_sha.slice(0, 10)}
                      </span>
                    </>
                  ) : null}
                </p>
              </div>

              <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                {[
                  { icon: Braces, value: graph.nodes.length, label: 'Symbols indexed' },
                  { icon: Network, value: graph.edges.length, label: 'Relationships' },
                  { icon: FileCode2, value: graph.files_indexed, label: 'Source files parsed' },
                  { icon: Activity, value: graph.hotspots?.length || 0, label: 'Dependency hotspots' },
                ].map(({ icon: Icon, value, label }) => (
                  <div key={label} className="rounded-xl border border-white/[.08] bg-white/[.025] p-4">
                    <div className="flex items-center justify-between text-xs text-slate-400">
                      <span>{label}</span>
                      <Icon size={14} aria-hidden="true" />
                    </div>
                    <div className="mt-2 text-2xl font-bold text-slate-100">{value}</div>
                  </div>
                ))}
              </div>

              <div className="grid gap-6 lg:grid-cols-2">
                <div className="rounded-2xl border border-white/[.08] bg-white/[.02] p-5">
                  <h2 className="text-sm font-bold text-slate-100">Connectivity hotspots</h2>
                  <p className="mt-1 text-xs text-slate-400">
                    Highly connected symbols. Click any hotspot to focus its call flow.
                  </p>
                  <div className="mt-4 space-y-2">
                    {(graph.hotspots || []).length === 0 ? (
                      <p className="text-xs text-slate-500">No hotspots computed.</p>
                    ) : (
                      graph.hotspots.map((hs) => (
                        <button
                          key={hs.node_id}
                          type="button"
                          onClick={() => {
                            handleSelectNodeById(hs.node_id, true);
                            setActiveTab('graph');
                          }}
                          className="flex w-full items-center justify-between rounded-xl border border-white/[.06] bg-black/20 px-3.5 py-2.5 text-left transition hover:border-teal-300/30"
                        >
                          <div className="min-w-0">
                            <div className="truncate text-xs font-semibold text-slate-100">{hs.qualified_name}</div>
                            <div className="mono text-[10px] text-slate-400">{hs.file_path}</div>
                          </div>
                          <span className="mono ml-3 shrink-0 rounded bg-teal-300/15 px-2 py-0.5 text-[10px] text-teal-200">
                            {hs.degree} edges
                          </span>
                        </button>
                      ))
                    )}
                  </div>
                </div>

                <div className="space-y-6">
                  <div className="rounded-2xl border border-white/[.08] bg-white/[.02] p-5">
                    <h2 className="text-sm font-bold text-slate-100">Language breakdown</h2>
                    <div className="mt-3 flex flex-wrap gap-2">
                      {Object.entries(graph.languages || {}).map(([lang, count]) => (
                        <span
                          key={lang}
                          className="mono rounded-lg border border-teal-300/25 bg-teal-300/10 px-3 py-1.5 text-xs text-teal-100"
                        >
                          {lang}: {count} file(s)
                        </span>
                      ))}
                    </div>
                  </div>

                  <div className="rounded-2xl border border-white/[.08] bg-white/[.02] p-5">
                    <h2 className="flex items-center gap-2 text-sm font-bold text-slate-100">
                      <AlertTriangle size={14} className="text-amber-300" aria-hidden="true" />
                      Coverage & parser diagnostics
                    </h2>
                    {graph.diagnostics.length === 0 ? (
                      <p className="mt-3 flex items-center gap-2 text-xs text-teal-200">
                        <CheckCircle2 size={14} /> All discovered supported files parsed cleanly.
                      </p>
                    ) : (
                      <ul className="mt-3 max-h-48 space-y-1.5 overflow-y-auto text-xs text-slate-300">
                        {graph.diagnostics.map((d, i) => (
                          <li key={i} className="rounded-lg bg-black/25 px-3 py-2 text-[11px]">
                            {d}
                          </li>
                        ))}
                      </ul>
                    )}
                  </div>
                </div>
              </div>
            </div>
          </div>
        ) : activeTab === 'settings' ? (
          /* SETTINGS TAB */
          <div className="flex-1 overflow-y-auto p-5 md:p-8">
            <div className="mx-auto max-w-2xl space-y-6">
              <div>
                <h1 className="text-xl font-bold">Workspace settings & authentication</h1>
                <p className="mt-1 text-xs text-slate-400">
                  Manage your GitHub account session, Neon PostgreSQL persistence, and backend connectivity.
                </p>
              </div>

              {/* GitHub Account Card */}
              <div className="rounded-2xl border border-white/[.08] bg-white/[.025] p-5">
                <h2 className="flex items-center gap-2 text-sm font-bold">
                  <Github size={15} className="text-teal-300" aria-hidden="true" />
                  GitHub account & data isolation
                </h2>
                {user ? (
                  <div className="mt-4 flex flex-wrap items-center justify-between gap-4 rounded-xl border border-teal-300/25 bg-teal-300/10 p-4">
                    <div className="flex items-center gap-3">
                      {user.avatar_url && (
                        // eslint-disable-next-line @next/next/no-img-element
                        <img
                          src={user.avatar_url}
                          alt={user.username}
                          className="h-10 w-10 rounded-full border border-teal-300/40"
                        />
                      )}
                      <div>
                        <div className="text-sm font-bold text-slate-100">
                          {user.name || user.username}{' '}
                          <span className="mono text-xs font-normal text-teal-200">@{user.username}</span>
                        </div>
                        <div className="text-xs text-slate-300">
                          {user.email || 'GitHub verified'} · {repos.length} saved repos
                        </div>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={handleLogout}
                      className="flex items-center gap-1.5 rounded-lg border border-white/15 bg-black/30 px-3 py-2 text-xs font-semibold text-slate-200 hover:bg-rose-500/20 hover:text-rose-200"
                    >
                      <LogOut size={13} aria-hidden="true" />
                      Sign out
                    </button>
                  </div>
                ) : (
                  <div className="mt-4 space-y-3">
                    <p className="text-xs text-slate-300">
                      Sign in with GitHub to analyze repositories and store graphs under your account.
                    </p>
                    {authInfo?.github_oauth_configured && loginUrl ? (
                      <a
                        href={loginUrl}
                        className="inline-flex items-center gap-2 rounded-xl bg-teal-300 px-4 py-2.5 text-xs font-bold text-slate-950 hover:bg-teal-200"
                      >
                        <Github size={15} aria-hidden="true" />
                        Continue with GitHub
                      </a>
                    ) : (
                      <div className="rounded-xl border border-amber-300/25 bg-amber-300/10 p-3 text-xs text-amber-200">
                        GitHub OAuth credentials (<code className="mono">GITHUB_CLIENT_ID</code> /{' '}
                        <code className="mono">GITHUB_CLIENT_SECRET</code>) are not configured on the backend yet.
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Backend API & Neon DB Card */}
              <div className="rounded-2xl border border-white/[.08] bg-white/[.025] p-5">
                <h2 className="flex items-center gap-2 text-sm font-bold">
                  <Database size={15} className="text-teal-300" aria-hidden="true" />
                  Backend API & Neon PostgreSQL
                </h2>
                <label htmlFor="api-url-input" className="mt-4 block text-xs text-slate-300">
                  API base URL
                </label>
                <div className="mt-2 flex flex-wrap gap-2 sm:flex-nowrap">
                  <input
                    id="api-url-input"
                    name="apiUrl"
                    type="url"
                    value={apiUrlInput}
                    onChange={(e) => setApiUrlInput(e.target.value)}
                    placeholder="http://localhost:8000"
                    className="min-w-0 flex-1 rounded-xl border border-white/15 bg-black/30 px-3 py-2 text-xs text-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
                  />
                  <button
                    type="button"
                    onClick={handleSaveApiUrl}
                    className="rounded-xl bg-teal-300 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-teal-200"
                  >
                    Connect
                  </button>
                  <button
                    type="button"
                    onClick={refreshBackendState}
                    aria-label="Refresh API status"
                    className="rounded-xl border border-white/15 px-3 py-2 text-xs text-slate-300 hover:bg-white/[.06]"
                  >
                    <RefreshCw size={14} />
                  </button>
                </div>

                {health ? (
                  <div className="mt-4 space-y-1 rounded-xl border border-teal-300/25 bg-teal-300/10 p-3 text-xs text-teal-100">
                    <div>Connected to {health.service}</div>
                    <div className="text-[11px] text-teal-200/80">
                      Database:{' '}
                      {health.database_backend === 'neon_postgres'
                        ? 'Neon PostgreSQL (connected)'
                        : 'Local SQLite fallback (set DATABASE_URL for Neon)'}
                    </div>
                    <div className="text-[11px] text-teal-200/80">
                      Parsers: {health.supported_languages.join(', ')} · LLM:{' '}
                      {health.llm_configured
                        ? `${health.llm_provider === 'groq' ? 'Groq' : 'LLM'} (${health.llm_model || 'configured'})`
                        : 'Evidence Synthesizer fallback active'}
                    </div>
                  </div>
                ) : (
                  <div className="mt-4 rounded-xl border border-amber-300/25 bg-amber-300/10 p-3 text-xs text-amber-200">
                    {apiError || 'No backend API URL active. Running in local sample mode.'}
                  </div>
                )}
              </div>

              <div className="rounded-2xl border border-white/[.08] bg-white/[.025] p-5">
                <h2 className="flex items-center gap-2 text-sm font-bold">
                  <ShieldCheck size={15} className="text-teal-300" aria-hidden="true" />
                  Security & data isolation
                </h2>
                <ul className="mt-3 list-disc space-y-1.5 pl-5 text-xs text-slate-300">
                  <li>Only authenticated GitHub users can analyze, query, or delete repositories.</li>
                  <li>All repositories, graphs, jobs, and chat logs are scoped to your authenticated user ID.</li>
                  <li>Clones run shallowly with symlinks disabled, private DNS blocking, and secret redaction.</li>
                </ul>
              </div>
            </div>
          </div>
        ) : (
          /* GRAPH / IMPACT / ASSISTANT WORKSPACE */
          <div className="relative flex min-h-0 flex-1 flex-col lg:flex-row">
            {/* Desktop Inline Outline */}
            {showOutline && (
              <div className="hidden h-full w-64 shrink-0 border-r border-white/[.06] bg-[#0a101d] lg:block">
                <AccessibleOutline
                  nodes={graph.nodes}
                  selectedNodeId={selectedNode?.id || null}
                  searchQuery={searchQuery}
                  onSelectNode={(n) => handleSelectNode(n, true)}
                />
              </div>
            )}

            {/* Mobile / Tablet Outline Slide-over Drawer */}
            {showOutline && (
              <div className="fixed inset-0 z-40 flex lg:hidden">
                <div
                  className="fixed inset-0 bg-black/60 backdrop-blur-xs"
                  onClick={() => setShowOutline(false)}
                  aria-hidden="true"
                />
                <div className="relative z-10 flex h-full w-72 max-w-[85vw] flex-col border-r border-white/10 bg-[#0a101d] shadow-2xl">
                  <div className="flex items-center justify-between border-b border-white/[.06] px-4 py-3">
                    <span className="text-xs font-bold text-slate-100">Symbol outline</span>
                    <button
                      type="button"
                      onClick={() => setShowOutline(false)}
                      aria-label="Close outline"
                      className="rounded p-1 text-slate-400 hover:text-white"
                    >
                      <X size={16} />
                    </button>
                  </div>
                  <div className="min-h-0 flex-1">
                    <AccessibleOutline
                      nodes={graph.nodes}
                      selectedNodeId={selectedNode?.id || null}
                      searchQuery={searchQuery}
                      onSelectNode={(n) => {
                        handleSelectNode(n, true);
                        setShowOutline(false);
                      }}
                    />
                  </div>
                </div>
              </div>
            )}

            {/* Interactive Scalable Dagre Graph Canvas */}
            <section className="relative flex h-[430px] shrink-0 flex-col overflow-hidden border-b border-white/[.06] sm:h-[490px] lg:h-auto lg:min-h-0 lg:min-w-0 lg:flex-1 lg:border-b-0 lg:border-r">
              <GraphView
                graphNodes={graph.nodes}
                graphEdges={graph.edges}
                selectedNodeId={selectedNode?.id || null}
                mode={graphMode}
                selectedFolder={selectedFolder}
                selectedModuleFile={selectedModuleFile}
                impactRoles={impactRoles}
                onChangeMode={setGraphMode}
                onSelectFolder={setSelectedFolder}
                onSelectModuleFile={setSelectedModuleFile}
                onSelectNode={(n) => handleSelectNode(n, false)}
              />
            </section>

            {/* Right Contextual Panel */}
            <aside className="flex min-h-[380px] w-full shrink-0 flex-col bg-[#0a101d] lg:h-full lg:min-h-0 lg:w-[360px] lg:overflow-hidden xl:w-[390px]">
              {activeTab === 'impact' ? (
                <ImpactPanel
                  report={impactReport}
                  loading={impactLoading}
                  error={impactError}
                  depth={impactDepth}
                  onChangeDepth={setImpactDepth}
                  onSelectNode={(n) => handleSelectNode(n, false)}
                />
              ) : activeTab === 'assistant' ? (
                <AiAssistantPanel
                  messages={chatMessages}
                  loading={chatLoading}
                  error={chatError}
                  isSample={Boolean(graph.is_sample)}
                  focusedNode={selectedNode}
                  onAsk={handleAsk}
                  onClear={() => setChatMessages([])}
                  onSelectNodeById={(id) => handleSelectNodeById(id, true)}
                />
              ) : (
                <SymbolInspector
                  details={nodeDetails}
                  loading={detailsLoading}
                  onSelectNode={(n) => handleSelectNode(n, true)}
                  onOpenImpact={() => setActiveTab('impact')}
                  onAskAboutNode={() => setActiveTab('assistant')}
                  onTraceFlow={(n) => {
                    setSelectedNode(n);
                    setGraphMode('flow');
                  }}
                  onOpenFileInternals={(filePath) => {
                    setSelectedFolder(getFolderKey(filePath));
                    setSelectedModuleFile(filePath);
                    setGraphMode('internals');
                  }}
                />
              )}
            </aside>
          </div>
        )}
      </main>

      <AnalyzeModal
        open={analyzeOpen}
        user={user}
        githubOauthConfigured={Boolean(authInfo?.github_oauth_configured)}
        onClose={() => setAnalyzeOpen(false)}
        onCompleted={async (repoId) => {
          await refreshBackendState();
          await loadRepositoryGraph(repoId);
        }}
      />
    </div>
  );
}
