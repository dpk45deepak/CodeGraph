'use client';

import { AlertTriangle, FlaskConical, GitBranch, Layers } from 'lucide-react';
import type { GraphNodeData, ImpactReport } from '@/lib/types';

interface ImpactPanelProps {
  report: ImpactReport | null;
  loading: boolean;
  error: string | null;
  depth: number;
  onChangeDepth: (depth: number) => void;
  onSelectNode: (node: GraphNodeData) => void;
}

export default function ImpactPanel({
  report,
  loading,
  error,
  depth,
  onChangeDepth,
  onSelectNode,
}: ImpactPanelProps) {
  return (
    <div className="flex h-full flex-col overflow-y-auto p-5">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[.06] pb-4">
        <div>
          <h2 className="flex items-center gap-2 text-sm font-bold text-slate-100">
            <GitBranch size={15} className="text-teal-300" aria-hidden="true" />
            Change-impact analysis
          </h2>
          <p className="mt-1 text-[11px] text-slate-400">
            Reverse dependency traversal across calls, imports, and inheritance.
          </p>
        </div>

        <label htmlFor="impact-depth-select" className="flex items-center gap-2 text-xs text-slate-300">
          <span>Depth</span>
          <select
            id="impact-depth-select"
            name="impactDepth"
            value={depth}
            onChange={(e) => onChangeDepth(Number(e.target.value))}
            aria-label="Impact traversal depth"
            className="rounded-lg border border-white/15 bg-[#0b1220] px-2.5 py-1 text-xs text-slate-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
          >
            {[1, 2, 3, 4, 5].map((d) => (
              <option key={d} value={d}>
                {d} {d === 1 ? 'hop' : 'hops'}
              </option>
            ))}
          </select>
        </label>
      </div>

      {loading && (
        <div className="mt-4 space-y-3" aria-busy="true" aria-label="Computing impact radius">
          <div className="h-14 animate-pulse rounded-xl bg-white/[.05]" />
          <div className="h-24 animate-pulse rounded-xl bg-white/[.05]" />
        </div>
      )}

      {error && (
        <div role="alert" className="mt-4 rounded-xl border border-rose-400/30 bg-rose-500/10 p-3 text-xs text-rose-200">
          {error}
        </div>
      )}

      {!loading && !error && !report && (
        <div className="mt-8 text-center text-xs text-slate-400">
          <Layers className="mx-auto mb-2 text-slate-500" size={22} aria-hidden="true" />
          Select any symbol in the graph or outline to compute its blast radius.
        </div>
      )}

      {!loading && !error && report && (
        <div className="mt-4 space-y-5">
          {/* Root */}
          <div className="rounded-xl border border-teal-300/30 bg-teal-300/[.08] p-3">
            <div className="mono text-[9px] uppercase tracking-widest text-teal-300">Selected root</div>
            <div className="mt-1 text-sm font-bold text-slate-100">{report.root.qualified_name}</div>
            <div className="mono mt-0.5 text-[10px] text-slate-300">
              {report.root.file_path}:{report.root.start_line}–{report.root.end_line}
            </div>
          </div>

          {report.truncated && (
            <div className="rounded-lg border border-amber-400/30 bg-amber-400/10 px-3 py-2 text-[11px] text-amber-200">
              Result capped for safety/readability. Total shown: {report.total_impacted}.
            </div>
          )}

          {/* Direct */}
          <div>
            <div className="mb-2 flex items-center justify-between text-[10px] uppercase tracking-widest text-amber-300">
              <span>Direct dependents (depth 1)</span>
              <span className="mono">{report.direct.length}</span>
            </div>
            {report.direct.length === 0 ? (
              <p className="text-xs text-slate-500">No direct callers or importers found.</p>
            ) : (
              <ul className="space-y-1.5">
                {report.direct.map((item) => (
                  <li key={item.node.id}>
                    <button
                      type="button"
                      onClick={() => onSelectNode(item.node)}
                      className="w-full rounded-lg border border-amber-400/20 bg-amber-400/[.05] px-3 py-2 text-left transition hover:bg-amber-400/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
                    >
                      <div className="flex items-center justify-between gap-2 text-xs font-semibold text-slate-100">
                        <span className="truncate">{item.node.qualified_name}</span>
                        <span className="mono shrink-0 text-[10px] text-amber-300">{item.via.kind}</span>
                      </div>
                      <div className="mono mt-0.5 text-[10px] text-slate-400">
                        {item.via.evidence_file}:L{item.via.evidence_line}
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Transitive */}
          <div>
            <div className="mb-2 flex items-center justify-between text-[10px] uppercase tracking-widest text-rose-300">
              <span>Transitive dependents (depth 2+)</span>
              <span className="mono">{report.transitive.length}</span>
            </div>
            {report.transitive.length === 0 ? (
              <p className="text-xs text-slate-500">No transitive dependents within depth {report.depth}.</p>
            ) : (
              <ul className="space-y-1.5">
                {report.transitive.map((item) => (
                  <li key={item.node.id}>
                    <button
                      type="button"
                      onClick={() => onSelectNode(item.node)}
                      className="w-full rounded-lg border border-rose-400/20 bg-rose-400/[.05] px-3 py-2 text-left transition hover:bg-rose-400/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
                    >
                      <div className="flex items-center justify-between gap-2 text-xs font-semibold text-slate-100">
                        <span className="truncate">{item.node.qualified_name}</span>
                        <span className="mono shrink-0 text-[10px] text-rose-300">
                          depth {item.depth} · {item.via.kind}
                        </span>
                      </div>
                      <div className="mono mt-0.5 text-[10px] text-slate-400">
                        {item.via.evidence_file}:L{item.via.evidence_line}
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Related Tests */}
          <div>
            <div className="mb-2 flex items-center justify-between text-[10px] uppercase tracking-widest text-purple-300">
              <span className="flex items-center gap-1">
                <FlaskConical size={12} aria-hidden="true" /> Connected tests
              </span>
              <span className="mono">{report.tests.length}</span>
            </div>
            {report.tests.length === 0 ? (
              <p className="text-xs text-slate-500">No static test connections found for this blast radius.</p>
            ) : (
              <ul className="space-y-1.5">
                {report.tests.map((item) => (
                  <li key={item.node.id}>
                    <button
                      type="button"
                      onClick={() => onSelectNode(item.node)}
                      className="w-full rounded-lg border border-purple-400/25 bg-purple-400/[.07] px-3 py-2 text-left transition hover:bg-purple-400/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
                    >
                      <div className="truncate text-xs font-semibold text-purple-100">{item.node.name}</div>
                      <div className="mono mt-0.5 text-[10px] text-purple-300/80">
                        {item.node.file_path}:L{item.node.start_line}
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Limitations */}
          <div className="rounded-xl border border-white/[.08] bg-white/[.02] p-3 text-[11px] text-slate-400">
            <div className="mb-1 flex items-center gap-1.5 font-semibold text-slate-300">
              <AlertTriangle size={12} className="text-amber-300" aria-hidden="true" />
              Analysis limitations
            </div>
            <ul className="list-disc space-y-1 pl-4">
              {report.limitations.map((lim, i) => (
                <li key={i}>{lim}</li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}
