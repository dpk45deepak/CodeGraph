'use client';

import { ArrowDownLeft, ArrowUpRight, Bot, Braces, Code2, GitBranch } from 'lucide-react';
import type { GraphNodeData, NodeDetailsResponse } from '@/lib/types';

interface SymbolInspectorProps {
  details: NodeDetailsResponse | null;
  loading: boolean;
  onSelectNode: (node: GraphNodeData) => void;
  onOpenImpact: () => void;
  onAskAboutNode: () => void;
  onTraceFlow?: (node: GraphNodeData) => void;
  onOpenFileInternals?: (filePath: string) => void;
}

export default function SymbolInspector({
  details,
  loading,
  onSelectNode,
  onOpenImpact,
  onAskAboutNode,
  onTraceFlow,
  onOpenFileInternals,
}: SymbolInspectorProps) {
  if (loading) {
    return (
      <div className="space-y-3 p-5" aria-busy="true" aria-label="Loading symbol details">
        <div className="h-6 w-36 animate-pulse rounded bg-white/10" />
        <div className="h-4 w-48 animate-pulse rounded bg-white/[.06]" />
        <div className="h-28 animate-pulse rounded-xl bg-white/[.05]" />
        <div className="h-24 animate-pulse rounded-xl bg-white/[.05]" />
      </div>
    );
  }

  if (!details) {
    return (
      <div className="p-5 text-xs text-slate-400">
        Select any node in the graph or symbol outline to inspect its signature, source code, and dependencies.
      </div>
    );
  }

  const { node, incoming, outgoing, source_snippet } = details;
  const callers = incoming.filter((e) => e.kind !== 'tests');
  const tests = incoming.filter((e) => e.kind === 'tests');

  return (
    <div className="flex flex-col gap-4 overflow-y-auto p-4 sm:p-5">
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-lg bg-blue-400/15 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-blue-200">
            <Braces size={12} aria-hidden="true" />
            {node.kind}
          </span>
          <span className="mono text-[10px] text-slate-400">{node.language}</span>
        </div>

        <h2 className="mt-2.5 break-words text-lg font-bold text-slate-100">{node.name}</h2>
        <div className="mono mt-0.5 break-words text-[11px] text-slate-400">{node.qualified_name}</div>

        {node.signature && (
          <div className="mono mt-3 overflow-x-auto whitespace-pre rounded-lg border border-white/[.07] bg-black/35 px-3 py-2 text-[11px] text-teal-100">
            {node.signature}
          </div>
        )}

        {node.docstring && (
          <p className="mt-3 text-xs leading-relaxed text-slate-300">{node.docstring}</p>
        )}
      </div>

      {/* Quick Actions */}
      <div className="grid grid-cols-2 gap-2">
        <button
          type="button"
          onClick={onOpenImpact}
          className="flex items-center justify-center gap-1.5 rounded-lg border border-teal-300/30 bg-teal-300/10 px-3 py-2 text-xs font-semibold text-teal-100 transition hover:bg-teal-300/20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
        >
          <GitBranch size={13} aria-hidden="true" />
          Blast radius
        </button>
        <button
          type="button"
          onClick={onAskAboutNode}
          className="flex items-center justify-center gap-1.5 rounded-lg border border-white/15 bg-white/[.05] px-3 py-2 text-xs font-semibold text-slate-200 transition hover:bg-white/[.1] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
        >
          <Bot size={13} aria-hidden="true" />
          Ask AI
        </button>
        {onTraceFlow && (
          <button
            type="button"
            onClick={() => onTraceFlow(node)}
            className="rounded-lg border border-sky-400/25 bg-sky-400/10 px-3 py-1.5 text-[11px] font-medium text-sky-200 transition hover:bg-sky-400/20"
          >
            Focus call flow
          </button>
        )}
        {onOpenFileInternals && (
          <button
            type="button"
            onClick={() => onOpenFileInternals(node.file_path)}
            className="rounded-lg border border-white/10 bg-white/[.03] px-3 py-1.5 text-[11px] font-medium text-slate-300 transition hover:bg-white/[.08]"
          >
            Inspect file
          </button>
        )}
      </div>

      {/* Source location + excerpt */}
      <div className="rounded-xl border border-white/[.08] bg-white/[.025] p-3">
        <div className="flex items-center justify-between text-[10px] uppercase tracking-widest text-slate-400">
          <span className="flex items-center gap-1.5">
            <Code2 size={12} aria-hidden="true" /> Source
          </span>
          <span className="mono text-teal-200">
            L{node.start_line}–{node.end_line}
          </span>
        </div>
        <div className="mono mt-1.5 break-all text-[11px] text-slate-200">{node.file_path}</div>

        {source_snippet ? (
          <pre className="mono mt-2.5 max-h-48 overflow-auto whitespace-pre rounded-lg border border-white/[.06] bg-[#060a12] p-2.5 text-[10.5px] leading-relaxed text-slate-300">
            <code>{source_snippet}</code>
          </pre>
        ) : (
          <p className="mt-2 text-[10px] text-slate-500">No source excerpt captured for this node.</p>
        )}
      </div>

      {/* Relationships */}
      <div className="space-y-4">
        <div>
          <div className="mb-1.5 flex items-center justify-between text-[10px] uppercase tracking-widest text-slate-400">
            <span className="flex items-center gap-1">
              <ArrowDownLeft size={12} aria-hidden="true" /> Inbound
            </span>
            <span className="mono text-slate-300">{callers.length}</span>
          </div>
          {callers.length === 0 ? (
            <p className="text-[11px] text-slate-500">No inbound dependencies recorded.</p>
          ) : (
            <ul className="space-y-1">
              {callers.map((edge) => (
                <li key={edge.id}>
                  <button
                    type="button"
                    disabled={!edge.source_node}
                    onClick={() => edge.source_node && onSelectNode(edge.source_node)}
                    className="flex w-full items-center justify-between rounded-lg border border-white/[.05] bg-white/[.02] px-2.5 py-2 text-left text-xs transition hover:border-teal-300/30 hover:bg-white/[.05] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300 disabled:opacity-50"
                  >
                    <span className="truncate font-medium text-slate-200">
                      {edge.source_node?.name || edge.source}
                    </span>
                    <span className="mono ml-2 shrink-0 text-[10px] text-teal-300">
                      {edge.kind} · L{edge.evidence_line}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div>
          <div className="mb-1.5 flex items-center justify-between text-[10px] uppercase tracking-widest text-slate-400">
            <span className="flex items-center gap-1">
              <ArrowUpRight size={12} aria-hidden="true" /> Outbound
            </span>
            <span className="mono text-slate-300">{outgoing.length}</span>
          </div>
          {outgoing.length === 0 ? (
            <p className="text-[11px] text-slate-500">No outbound calls or imports recorded.</p>
          ) : (
            <ul className="space-y-1">
              {outgoing.map((edge) => (
                <li key={edge.id}>
                  <button
                    type="button"
                    disabled={!edge.target_node}
                    onClick={() => edge.target_node && onSelectNode(edge.target_node)}
                    className="flex w-full items-center justify-between rounded-lg border border-white/[.05] bg-white/[.02] px-2.5 py-2 text-left text-xs transition hover:border-teal-300/30 hover:bg-white/[.05] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300 disabled:opacity-50"
                  >
                    <span className="truncate font-medium text-slate-200">
                      {edge.target_node?.name || edge.target_name || edge.target}
                    </span>
                    <span className="mono ml-2 shrink-0 text-[10px] text-sky-300">
                      {edge.kind} · L{edge.evidence_line}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div>
          <div className="mb-1.5 flex items-center justify-between text-[10px] uppercase tracking-widest text-slate-400">
            <span>Connected tests</span>
            <span className="mono text-slate-300">{tests.length}</span>
          </div>
          {tests.length === 0 ? (
            <p className="text-[11px] text-slate-500">No static test edges linked.</p>
          ) : (
            <ul className="space-y-1">
              {tests.map((edge) => (
                <li key={edge.id}>
                  <button
                    type="button"
                    disabled={!edge.source_node}
                    onClick={() => edge.source_node && onSelectNode(edge.source_node)}
                    className="flex w-full items-center justify-between rounded-lg border border-purple-400/20 bg-purple-400/[.06] px-2.5 py-2 text-left text-xs transition hover:bg-purple-400/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
                  >
                    <span className="truncate font-medium text-purple-100">
                      {edge.source_node?.name || edge.source}
                    </span>
                    <span className="mono ml-2 shrink-0 text-[10px] text-purple-300">
                      L{edge.evidence_line}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </div>
  );
}
