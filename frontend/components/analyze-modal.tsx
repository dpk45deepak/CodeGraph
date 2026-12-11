'use client';

import { useEffect, useState, type FormEvent } from 'react';
import { motion } from 'framer-motion';
import {
  AlertCircle,
  ArrowUpRight,
  CheckCircle2,
  Github,
  Loader2,
  Lock,
  ShieldCheck,
  X,
} from 'lucide-react';
import { createAnalysis, getGithubLoginUrl, getJob } from '@/lib/api';
import type { AnalysisJob, UserProfile } from '@/lib/types';

interface AnalyzeModalProps {
  open: boolean;
  user: UserProfile | null;
  githubOauthConfigured: boolean;
  onClose: () => void;
  onCompleted: (repositoryId: string) => void;
}

const STAGES: Array<{ key: AnalysisJob['stage']; label: string }> = [
  { key: 'queued', label: 'Queued' },
  { key: 'cloning', label: 'Shallow cloning' },
  { key: 'parsing', label: 'Parsing AST & symbols' },
  { key: 'building_graph', label: 'Resolving cross-file edges' },
  { key: 'completed', label: 'Ready' },
];

export default function AnalyzeModal({
  open,
  user,
  githubOauthConfigured,
  onClose,
  onCompleted,
}: AnalyzeModalProps) {
  const [repoUrl, setRepoUrl] = useState('');
  const [ref, setRef] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [job, setJob] = useState<AnalysisJob | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  useEffect(() => {
    if (!job || job.status === 'completed' || job.status === 'failed') return;

    let cancelled = false;
    const timer = setTimeout(async () => {
      try {
        const updated = await getJob(job.job_id);
        if (cancelled) return;
        setJob(updated);
        if (updated.status === 'completed') {
          onCompleted(updated.repository_id);
        } else if (updated.status === 'failed') {
          setError(updated.error || 'Repository analysis failed.');
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : 'Failed to poll analysis job status.');
        }
      }
    }, 900);

    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [job, onCompleted]);

  if (!open) return null;

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    setJob(null);

    try {
      const created = await createAnalysis(repoUrl.trim(), ref.trim() || undefined);
      setJob({
        job_id: created.job_id,
        repository_id: created.repository_id,
        status: 'queued',
        stage: 'queued',
        progress: 5,
        summary: {},
        error: null,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to submit repository.');
    } finally {
      setSubmitting(false);
    }
  };

  const activeStageIdx = job ? STAGES.findIndex((s) => s.key === job.stage) : -1;
  const loginUrl = getGithubLoginUrl();

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="analyze-modal-title"
      className="fixed inset-0 z-50 grid place-items-center bg-black/75 p-4 backdrop-blur-sm"
    >
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        className="w-full max-w-lg rounded-2xl border border-white/15 bg-[#101827] p-6 shadow-2xl"
      >
        <div className="flex items-center justify-between">
          <h2 id="analyze-modal-title" className="text-lg font-bold text-slate-100">
            Analyze a GitHub repository
          </h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="rounded-lg p-1 text-slate-400 hover:bg-white/[.08] hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
          >
            <X size={18} />
          </button>
        </div>

        {!user ? (
          <div className="mt-5 space-y-4">
            <div className="rounded-xl border border-amber-300/25 bg-amber-300/[.07] p-4">
              <div className="flex items-center gap-2 text-sm font-semibold text-amber-100">
                <Lock size={15} className="text-amber-300" aria-hidden="true" />
                GitHub authentication required
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-300">
                Sign in with your GitHub account to index repositories and persist your graphs, impact reports, and
                Q&amp;A history privately in your workspace.
              </p>
            </div>

            {githubOauthConfigured && loginUrl ? (
              <a
                href={loginUrl}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-teal-300 px-4 py-3 text-sm font-bold text-slate-950 transition hover:bg-teal-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
              >
                <Github size={17} aria-hidden="true" />
                Continue with GitHub
              </a>
            ) : (
              <div className="rounded-xl border border-white/10 bg-black/30 p-3.5 text-xs leading-relaxed text-slate-300">
                <div className="font-semibold text-slate-100">Backend OAuth setup needed</div>
                <p className="mt-1 text-slate-400">
                  Set <code className="mono text-teal-200">GITHUB_CLIENT_ID</code>,{' '}
                  <code className="mono text-teal-200">GITHUB_CLIENT_SECRET</code>, and your Neon{' '}
                  <code className="mono text-teal-200">DATABASE_URL</code> in{' '}
                  <code className="mono text-teal-200">backend/.env</code>, then restart the API server.
                </p>
              </div>
            )}
          </div>
        ) : (
          <>
            <div className="mt-2 flex items-center justify-between text-xs text-slate-400">
              <span>Index Python, TypeScript, and JavaScript symbols.</span>
              <span className="mono rounded-full border border-teal-300/25 bg-teal-300/10 px-2 py-0.5 text-[10px] text-teal-200">
                Signed in as @{user.username}
              </span>
            </div>

            <form onSubmit={handleSubmit} className="mt-5 space-y-4">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <label htmlFor="repo-url-input" className="block text-xs font-semibold text-slate-200">
                    GitHub repository URL
                  </label>
                  <button
                    type="button"
                    onClick={() => setRepoUrl('https://github.com/psf/requests')}
                    className="text-[11px] font-medium text-teal-300 hover:text-teal-200"
                  >
                    Use example: psf/requests
                  </button>
                </div>
                <input
                  id="repo-url-input"
                  name="repositoryUrl"
                  type="url"
                  required
                  value={repoUrl}
                  onChange={(e) => setRepoUrl(e.target.value)}
                  placeholder="https://github.com/owner/repository"
                  className="mt-1.5 w-full rounded-xl border border-white/15 bg-black/30 px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
                />
              </div>

              <div>
                <label htmlFor="repo-ref-input" className="block text-xs font-semibold text-slate-200">
                  Branch or tag{' '}
                  <span className="font-normal text-slate-400">(optional, defaults to repo default)</span>
                </label>
                <input
                  id="repo-ref-input"
                  name="repositoryRef"
                  type="text"
                  value={ref}
                  onChange={(e) => setRef(e.target.value)}
                  placeholder="main"
                  className="mt-1.5 w-full rounded-xl border border-white/15 bg-black/30 px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-500 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
                />
              </div>

              <div className="flex items-start gap-2 rounded-xl border border-white/[.07] bg-white/[.02] p-3 text-[11px] leading-5 text-slate-400">
                <ShieldCheck size={15} className="mt-0.5 shrink-0 text-teal-300" aria-hidden="true" />
                <span>
                  Read-only static analysis. CodeGraph clones shallowly with symlinks disabled and never executes
                  repository code.
                </span>
              </div>

              <button
                type="submit"
                disabled={submitting || Boolean(job && (job.status === 'queued' || job.status === 'running'))}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-teal-300 px-4 py-3 text-sm font-bold text-slate-950 transition hover:bg-teal-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300 disabled:opacity-50"
              >
                {submitting || (job && (job.status === 'queued' || job.status === 'running')) ? (
                  <>
                    <Loader2 size={16} className="animate-spin" aria-hidden="true" />
                    Indexing repository…
                  </>
                ) : (
                  <>
                    Start analysis
                    <ArrowUpRight size={16} aria-hidden="true" />
                  </>
                )}
              </button>
            </form>

            {job && (
              <div className="mt-5 rounded-xl border border-white/10 bg-black/25 p-4" aria-live="polite">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-semibold text-slate-200">Job {job.job_id}</span>
                  <span className="mono text-[11px] uppercase text-teal-300">{job.stage.replace('_', ' ')}</span>
                </div>

                <div className="mt-3 space-y-2">
                  {STAGES.map((st, idx) => {
                    const done = job.status === 'completed' || (activeStageIdx > idx && job.status !== 'failed');
                    const current = job.stage === st.key && job.status !== 'completed' && job.status !== 'failed';
                    return (
                      <div key={st.key} className="flex items-center gap-2 text-xs">
                        {done ? (
                          <CheckCircle2 size={14} className="text-teal-300" aria-hidden="true" />
                        ) : current ? (
                          <Loader2 size={14} className="animate-spin text-sky-300" aria-hidden="true" />
                        ) : (
                          <span className="inline-block h-3.5 w-3.5 rounded-full border border-slate-600" />
                        )}
                        <span className={done || current ? 'text-slate-100' : 'text-slate-500'}>{st.label}</span>
                      </div>
                    );
                  })}
                </div>

                {job.status === 'completed' && (
                  <div className="mt-4 flex items-center justify-between rounded-lg bg-teal-300/10 px-3 py-2 text-xs text-teal-100">
                    <span>
                      Indexed {job.summary.files_indexed ?? 0} files · {job.summary.symbols_found ?? 0} symbols ·{' '}
                      {job.summary.edges_found ?? 0} edges
                    </span>
                    <button
                      type="button"
                      onClick={onClose}
                      className="font-bold text-teal-300 underline hover:text-teal-200"
                    >
                      Explore
                    </button>
                  </div>
                )}
              </div>
            )}

            {error && (
              <div
                role="alert"
                className="mt-4 flex items-start gap-2 rounded-xl border border-rose-400/30 bg-rose-500/10 p-3 text-xs text-rose-200"
              >
                <AlertCircle size={15} className="mt-0.5 shrink-0" aria-hidden="true" />
                <span className="break-words">{error}</span>
              </div>
            )}
          </>
        )}
      </motion.div>
    </div>
  );
}
