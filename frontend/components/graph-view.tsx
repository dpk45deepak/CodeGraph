'use client';

import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Background,
  Controls,
  Handle,
  MiniMap,
  Position,
  ReactFlow,
  ReactFlowProvider,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Edge,
  type Node,
  type NodeProps,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import {
  Box,
  Braces,
  ChevronRight,
  FileCode2,
  FlaskConical,
  FolderOpen,
  Layers,
  Maximize2,
} from 'lucide-react';
import { buildScalableGraph, type ImpactRole } from '@/lib/graph-layout';
import type { EdgeKind, GraphEdgeData, GraphNodeData, GraphViewMode, NodeKind } from '@/lib/types';

const KIND_ICON: Record<string, typeof Box> = {
  module: Box,
  file: Box,
  class: Braces,
  function: FileCode2,
  method: FileCode2,
  test: FlaskConical,
};

const KIND_BADGE_CLASS: Record<string, string> = {
  module: 'bg-teal-300/15 text-teal-200 border-teal-300/30',
  class: 'bg-amber-300/15 text-amber-200 border-amber-300/30',
  function: 'bg-blue-400/15 text-blue-200 border-blue-400/30',
  method: 'bg-sky-400/15 text-sky-200 border-sky-400/30',
  test: 'bg-purple-400/15 text-purple-200 border-purple-400/30',
};

const IMPACT_RING: Record<ImpactRole, { ring: string; badge: string; label: string }> = {
  root: { ring: '!border-teal-300 ring-2 ring-teal-300/40', badge: 'bg-teal-300 text-slate-950', label: 'ROOT' },
  direct: { ring: '!border-amber-400 ring-2 ring-amber-400/35', badge: 'bg-amber-400 text-slate-950', label: 'DIRECT' },
  transitive: { ring: '!border-rose-400 ring-2 ring-rose-400/35', badge: 'bg-rose-400 text-slate-950', label: 'TRANSITIVE' },
  test: { ring: '!border-purple-400 ring-2 ring-purple-400/35', badge: 'bg-purple-400 text-purple-950', label: 'TEST' },
};

interface CodeNodeData extends Record<string, unknown> {
  label: string;
  kind: NodeKind;
  file: string;
  start_line: number;
  end_line: number;
  symbolCount?: number;
  impactRole?: ImpactRole | null;
  layoutDir?: 'TB' | 'LR';
  dimmed?: boolean;
  rawNode: GraphNodeData;
}

interface FolderNodeData extends Record<string, unknown> {
  folder: string;
  fileCount: number;
  symbolCount: number;
  testCount: number;
  dimmed?: boolean;
}

function FolderNode({ data, selected }: NodeProps<Node<FolderNodeData>>) {
  return (
    <div
      className={`node-card !min-w-[205px] !max-w-[235px] cursor-pointer transition-all duration-150 hover:!border-teal-300/60 ${
        selected ? '!border-teal-300 shadow-glow' : ''
      }`}
    >
      <Handle type="target" position={Position.Top} className="!h-2 !w-2 !border-0 !bg-teal-300/70" />
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <span className="shrink-0 rounded-md border border-teal-300/30 bg-teal-300/15 p-1.5 text-teal-200">
            <FolderOpen size={14} aria-hidden="true" />
          </span>
          <span className="truncate text-[12px] font-bold text-slate-100">{data.folder}</span>
        </div>
        <ChevronRight size={13} className="shrink-0 text-slate-400" aria-hidden="true" />
      </div>
      <div className="mono mt-2.5 flex items-center justify-between gap-2 text-[9.5px] text-slate-300">
        <span>
          {data.fileCount} {data.fileCount === 1 ? 'file' : 'files'}
        </span>
        <span>
          {data.symbolCount} {data.symbolCount === 1 ? 'symbol' : 'symbols'}
        </span>
        {data.testCount > 0 && (
          <span className="text-purple-300">
            {data.testCount} {data.testCount === 1 ? 'test' : 'tests'}
          </span>
        )}
      </div>
      <Handle type="source" position={Position.Bottom} className="!h-2 !w-2 !border-0 !bg-teal-300/70" />
    </div>
  );
}

function CodeNode({ data, selected }: NodeProps<Node<CodeNodeData>>) {
  const Icon = KIND_ICON[data.kind] || Box;
  const badgeCls = KIND_BADGE_CLASS[data.kind] || KIND_BADGE_CLASS.module;
  const impact = data.impactRole ? IMPACT_RING[data.impactRole] : null;
  const isLR = data.layoutDir === 'LR';

  return (
    <div
      className={`node-card transition-opacity duration-150 ${
        selected ? '!border-teal-300 shadow-glow' : ''
      } ${impact ? impact.ring : ''} ${data.dimmed ? 'opacity-55' : 'opacity-100'}`}
    >
      <Handle
        type="target"
        position={isLR ? Position.Left : Position.Top}
        className="!h-2 !w-2 !border-0 !bg-slate-400"
      />
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <span className={`shrink-0 rounded-md border p-1.5 ${badgeCls}`}>
            <Icon size={13} aria-hidden="true" />
          </span>
          <span className="truncate text-[12px] font-semibold text-slate-100">{data.label}</span>
        </div>
        {impact ? (
          <span className={`shrink-0 rounded px-1.5 py-0.5 text-[9px] font-bold ${impact.badge}`}>
            {impact.label}
          </span>
        ) : (
          <span className="mono shrink-0 rounded bg-white/[.06] px-1.5 py-0.5 text-[9px] uppercase text-slate-300">
            {data.kind}
          </span>
        )}
      </div>
      <div className="mono mt-2 flex items-center justify-between gap-2 text-[9px] text-slate-300">
        <span className="truncate">{data.file}</span>
        {typeof data.symbolCount === 'number' && data.symbolCount > 0 ? (
          <span className="shrink-0 rounded bg-white/[.06] px-1.5 py-0.5 text-teal-200">
            {data.symbolCount} sym
          </span>
        ) : (
          <span className="shrink-0 text-slate-400">
            L{data.start_line}–{data.end_line}
          </span>
        )}
      </div>
      <Handle
        type="source"
        position={isLR ? Position.Right : Position.Bottom}
        className="!h-2 !w-2 !border-0 !bg-slate-400"
      />
    </div>
  );
}

const nodeTypes = { code: CodeNode, folder: FolderNode };
const ALL_EDGE_KINDS: EdgeKind[] = ['imports', 'calls', 'contains', 'inherits', 'tests'];

const MODE_LABELS: Array<{ id: GraphViewMode; label: string; hint: string }> = [
  { id: 'folders', label: 'Folders', hint: 'Grouped architecture' },
  { id: 'modules', label: 'Modules', hint: 'File dependencies' },
  { id: 'internals', label: 'File', hint: 'Symbols in file' },
  { id: 'flow', label: 'Flow', hint: 'Callers → Symbol → Callees' },
];

interface GraphViewProps {
  graphNodes: GraphNodeData[];
  graphEdges: GraphEdgeData[];
  selectedNodeId: string | null;
  mode: GraphViewMode;
  selectedFolder: string | null;
  selectedModuleFile: string | null;
  impactRoles?: Record<string, ImpactRole>;
  onChangeMode: (mode: GraphViewMode) => void;
  onSelectFolder: (folder: string | null) => void;
  onSelectModuleFile: (filePath: string | null) => void;
  onSelectNode: (node: GraphNodeData) => void;
}

function GraphCanvasInner({
  graphNodes,
  graphEdges,
  selectedNodeId,
  mode,
  selectedFolder,
  selectedModuleFile,
  impactRoles = {},
  onChangeMode,
  onSelectFolder,
  onSelectModuleFile,
  onSelectNode,
}: GraphViewProps) {
  const [kindFilter, setKindFilter] = useState<NodeKind | 'all'>('all');
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [enabledEdges, setEnabledEdges] = useState<Set<EdgeKind>>(() => new Set(ALL_EDGE_KINDS));
  const canvasWrapRef = useRef<HTMLDivElement | null>(null);
  const { fitView } = useReactFlow();

  const isImpactMode = Object.keys(impactRoles).length > 0;

  const layout = useMemo(
    () =>
      buildScalableGraph(graphNodes, graphEdges, {
        mode,
        selectedFolder,
        selectedModuleFile,
        selectedNodeId,
        hoveredNodeId: hoveredId,
        kindFilter,
        enabledEdgeKinds: enabledEdges,
        impactRoles,
      }),
    [graphNodes, graphEdges, mode, selectedFolder, selectedModuleFile, selectedNodeId, hoveredId, kindFilter, enabledEdges, impactRoles]
  );

  const [nodes, setNodes, onNodesChange] = useNodesState<Node>(layout.nodes);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>(layout.edges);

  useEffect(() => {
    setNodes(
      layout.nodes.map((n) => ({
        ...n,
        selected: n.id === selectedNodeId,
      }))
    );
    setEdges(layout.edges);
  }, [layout, selectedNodeId, setNodes, setEdges]);

  useEffect(() => {
    const timer = setTimeout(() => {
      fitView({ padding: 0.22, duration: 240 });
    }, 80);
    return () => clearTimeout(timer);
  }, [graphNodes, mode, selectedFolder, selectedModuleFile, isImpactMode, impactRoles, selectedNodeId, kindFilter, fitView]);

  useEffect(() => {
    const el = canvasWrapRef.current;
    if (!el || typeof ResizeObserver === 'undefined') return;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const observer = new ResizeObserver(() => {
      if (timer) clearTimeout(timer);
      timer = setTimeout(() => fitView({ padding: 0.22, duration: 200 }), 120);
    });
    observer.observe(el);
    return () => {
      if (timer) clearTimeout(timer);
      observer.disconnect();
    };
  }, [fitView]);

  const handleNodeClick = useCallback(
    (_: unknown, node: Node) => {
      if (node.type === 'folder') {
        const folder = (node.data as FolderNodeData)?.folder;
        if (folder) {
          onSelectFolder(folder);
          onChangeMode('modules');
        }
        return;
      }
      const raw = (node.data as CodeNodeData)?.rawNode;
      if (raw) onSelectNode(raw);
    },
    [onSelectFolder, onChangeMode, onSelectNode]
  );

  const handleNodeDoubleClick = useCallback(
    (_: unknown, node: Node) => {
      const raw = (node.data as CodeNodeData)?.rawNode;
      if (!raw) return;
      if (raw.kind === 'module') {
        onSelectModuleFile(raw.file_path);
        onChangeMode('internals');
      } else {
        onSelectNode(raw);
        onChangeMode('flow');
      }
    },
    [onSelectModuleFile, onChangeMode, onSelectNode]
  );

  const toggleEdgeKind = (kind: EdgeKind) => {
    setEnabledEdges((prev) => {
      const next = new Set(prev);
      if (next.has(kind)) {
        if (next.size > 1) next.delete(kind);
      } else {
        next.add(kind);
      }
      return next;
    });
  };

  if (graphNodes.length === 0) {
    return (
      <div className="grid h-full min-h-[320px] place-items-center p-8 text-center">
        <div className="max-w-sm">
          <Layers className="mx-auto text-slate-500" size={28} aria-hidden="true" />
          <p className="mt-3 text-sm font-semibold text-slate-200">No symbols indexed in this view</p>
          <p className="mt-1 text-xs text-slate-400">
            Analyze a Python, TypeScript, or JavaScript repository to populate the dependency graph.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden">
      {/* Top Toolbar: Abstraction Levels + Breadcrumb + Controls */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/[.06] bg-[#0b1220]/95 px-3 py-2 text-[11px] sm:px-4">
        <div className="flex flex-wrap items-center gap-2">
          {!isImpactMode && (
            <div
              className="flex items-center rounded-lg border border-white/10 bg-black/30 p-0.5"
              role="group"
              aria-label="Graph abstraction level"
            >
              {MODE_LABELS.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  title={m.hint}
                  onClick={() => {
                    if (m.id === 'folders') {
                      onSelectFolder(null);
                      onSelectModuleFile(null);
                    }
                    onChangeMode(m.id);
                  }}
                  className={`rounded-md px-2 py-1 text-[10.5px] font-medium transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300 ${
                    mode === m.id
                      ? 'bg-teal-300/20 font-semibold text-teal-100'
                      : 'text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          )}

          {/* Breadcrumb / Folder Drill-down Pill */}
          {!isImpactMode && selectedFolder && (
            <div className="hidden items-center gap-1 text-[10.5px] text-slate-300 sm:flex">
              <button
                type="button"
                onClick={() => {
                  onSelectFolder(null);
                  onChangeMode('folders');
                }}
                className="text-teal-300 hover:underline"
              >
                Folders
              </button>
              <ChevronRight size={11} className="text-slate-500" aria-hidden="true" />
              <span className="mono rounded bg-white/[.06] px-1.5 py-0.5 text-slate-200">{selectedFolder}</span>
            </div>
          )}

          {(mode === 'internals' || mode === 'flow') && !isImpactMode && (
            <select
              id="graph-node-filter"
              name="nodeKindFilter"
              aria-label="Filter symbol kind"
              value={kindFilter}
              onChange={(e) => setKindFilter(e.target.value as NodeKind | 'all')}
              className="rounded-md border border-white/10 bg-[#101827] px-2 py-1 text-[10.5px] text-slate-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
            >
              <option value="all">All kinds</option>
              <option value="module">Modules</option>
              <option value="class">Classes</option>
              <option value="function">Functions</option>
              <option value="method">Methods</option>
              <option value="test">Tests</option>
            </select>
          )}
        </div>

        <div className="flex items-center gap-1.5">
          <div className="hidden items-center gap-1 xl:flex" role="group" aria-label="Edge filters">
            {ALL_EDGE_KINDS.map((ek) => (
              <button
                key={ek}
                type="button"
                onClick={() => toggleEdgeKind(ek)}
                aria-pressed={enabledEdges.has(ek)}
                className={`rounded border px-1.5 py-0.5 text-[10px] transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300 ${
                  enabledEdges.has(ek)
                    ? 'border-white/15 bg-white/[.07] text-slate-200'
                    : 'border-white/[.05] text-slate-500 opacity-60'
                }`}
              >
                {ek}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={() => fitView({ padding: 0.2, duration: 240 })}
            aria-label="Fit graph to view"
            className="flex items-center gap-1 whitespace-nowrap rounded-md border border-white/10 px-2.5 py-1 text-[10.5px] text-slate-300 hover:bg-white/[.05] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-300"
          >
            <Maximize2 size={12} aria-hidden="true" />
            Fit
          </button>
        </div>
      </div>

      {/* Bounded Dagre Canvas */}
      <div ref={canvasWrapRef} className="relative min-h-0 flex-1 overflow-hidden">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={nodeTypes}
          onNodesChange={onNodesChange}
          onEdgesChange={onEdgesChange}
          onNodeClick={handleNodeClick}
          onNodeDoubleClick={handleNodeDoubleClick}
          onNodeMouseEnter={(_, node) => setHoveredId(node.id)}
          onNodeMouseLeave={() => setHoveredId(null)}
          fitView
          fitViewOptions={{ padding: 0.2 }}
        >
          <Background color="#23334a" gap={22} size={1} />
          <Controls />
          <MiniMap
            className="hidden md:block"
            nodeColor={(n) => {
              if (n.type === 'folder') return '#5eead4';
              const kind = (n.data as CodeNodeData)?.kind;
              if (kind === 'test') return '#c084fc';
              if (kind === 'function' || kind === 'method') return '#60a5fa';
              if (kind === 'class') return '#fbbf24';
              return '#5eead4';
            }}
            maskColor="rgba(5,10,20,.72)"
          />
        </ReactFlow>
      </div>

      {/* Non-overlapping Legend + View Summary Strip */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[.06] bg-[#0b1220]/95 px-3 py-1.5 text-[10px] text-slate-400 sm:px-4">
        <div className="flex flex-wrap items-center gap-3">
          <span>
            <span className="text-teal-300">●</span> Folder / Module
          </span>
          <span>
            <span className="text-amber-300">●</span> Class
          </span>
          <span>
            <span className="text-blue-400">●</span> Function / Method
          </span>
          <span>
            <span className="text-purple-400">●</span> Test
          </span>
        </div>
        <span className="mono truncate text-[9.5px] text-slate-400">{layout.subtitle}</span>
      </div>
    </div>
  );
}

export default function GraphView(props: GraphViewProps) {
  return (
    <ReactFlowProvider>
      <GraphCanvasInner {...props} />
    </ReactFlowProvider>
  );
}
