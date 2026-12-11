'use client';

import { useMemo } from 'react';
import { Box, Braces, FileCode2, FlaskConical } from 'lucide-react';
import type { GraphNodeData } from '@/lib/types';

const KIND_ICON: Record<string, typeof Box> = {
  module: Box,
  file: Box,
  class: Braces,
  function: FileCode2,
  method: FileCode2,
  test: FlaskConical,
};

interface AccessibleOutlineProps {
  nodes: GraphNodeData[];
  selectedNodeId: string | null;
  searchQuery: string;
  onSelectNode: (node: GraphNodeData) => void;
}

export default function AccessibleOutline({
  nodes,
  selectedNodeId,
  searchQuery,
  onSelectNode,
}: AccessibleOutlineProps) {
  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return nodes;
    return nodes.filter(
      (n) =>
        n.name.toLowerCase().includes(q) ||
        n.qualified_name.toLowerCase().includes(q) ||
        n.file_path.toLowerCase().includes(q)
    );
  }, [nodes, searchQuery]);

  const groupedByFile = useMemo(() => {
    const map = new Map<string, GraphNodeData[]>();
    for (const node of filtered) {
      const list = map.get(node.file_path) || [];
      list.push(node);
      map.set(node.file_path, list);
    }
    return Array.from(map.entries()).sort(([a], [b]) => a.localeCompare(b));
  }, [filtered]);

  return (
    <nav aria-label="Accessible symbol outline" className="flex h-full flex-col overflow-y-auto">
      <div className="border-b border-white/[.06] px-4 py-3">
        <div className="flex items-center justify-between text-xs font-semibold text-slate-200">
          <span>Symbol outline</span>
          <span className="mono text-[10px] text-slate-400">{filtered.length}</span>
        </div>
        <p className="mt-0.5 text-[10px] text-slate-400">
          Keyboard-accessible index synchronized with the graph canvas.
        </p>
      </div>

      {groupedByFile.length === 0 ? (
        <div className="p-4 text-xs text-slate-400">No symbols match &ldquo;{searchQuery}&rdquo;.</div>
      ) : (
        <ul className="divide-y divide-white/[.04] p-2" role="listbox" aria-label="Indexed symbols">
          {groupedByFile.map(([filePath, fileNodes]) => (
            <li key={filePath} className="py-2">
              <div className="mono truncate px-2 pb-1 text-[10px] font-medium text-slate-400" title={filePath}>
                {filePath}
              </div>
              <div className="space-y-0.5">
                {fileNodes.map((node) => {
                  const Icon = KIND_ICON[node.kind] || Box;
                  const isSelected = node.id === selectedNodeId;
                  return (
                    <button
                      key={node.id}
                      type="button"
                      role="option"
                      aria-selected={isSelected}
                      onClick={() => onSelectNode(node)}
                      className={`flex w-full items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300 ${
                        isSelected
                          ? 'bg-teal-300/15 font-semibold text-teal-100'
                          : 'text-slate-300 hover:bg-white/[.05]'
                      }`}
                    >
                      <span className="flex min-w-0 items-center gap-2">
                        <Icon size={13} className="shrink-0 text-teal-300/80" aria-hidden="true" />
                        <span className="truncate">{node.name}</span>
                      </span>
                      <span className="mono shrink-0 text-[9px] uppercase text-slate-400">
                        {node.kind} · L{node.start_line}
                      </span>
                    </button>
                  );
                })}
              </div>
            </li>
          ))}
        </ul>
      )}
    </nav>
  );
}
