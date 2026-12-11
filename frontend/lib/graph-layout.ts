import dagre from '@dagrejs/dagre';
import { MarkerType, type Edge, type Node } from '@xyflow/react';
import type { EdgeKind, GraphEdgeData, GraphNodeData, GraphViewMode, NodeKind } from './types';

export type ImpactRole = 'root' | 'direct' | 'transitive' | 'test';

const EDGE_STYLE: Record<EdgeKind, { stroke: string; strokeDasharray?: string; animated?: boolean }> = {
  imports: { stroke: '#5eead4' },
  calls: { stroke: '#60a5fa', animated: true },
  contains: { stroke: '#475569' },
  inherits: { stroke: '#f59e0b', strokeDasharray: '6 3' },
  implements: { stroke: '#f59e0b', strokeDasharray: '4 4' },
  tests: { stroke: '#c084fc', strokeDasharray: '5 4' },
  references: { stroke: '#94a3b8', strokeDasharray: '2 3' },
};

export interface ScalableLayoutOptions {
  mode: GraphViewMode;
  selectedFolder: string | null;
  selectedModuleFile: string | null;
  selectedNodeId: string | null;
  hoveredNodeId: string | null;
  kindFilter: NodeKind | 'all';
  enabledEdgeKinds: Set<EdgeKind>;
  impactRoles: Record<string, ImpactRole>;
}

export function getFolderKey(filePath: string): string {
  const parts = filePath.split('/').filter(Boolean);
  if (parts.length <= 1) return '(root)';
  if (parts.length === 2) return parts[0];
  return `${parts[0]}/${parts[1]}`;
}

export function getDefaultGraphMode(nodes: GraphNodeData[]): GraphViewMode {
  const moduleCount = nodes.filter((n) => n.kind === 'module').length;
  if (nodes.length <= 12) return 'flow';
  if (moduleCount > 14 || nodes.length > 45) return 'folders';
  return 'modules';
}

function applyDagreLayout(
  nodes: Node[],
  edges: Edge[],
  rankdir: 'TB' | 'LR',
  nodeWidth = 215,
  nodeHeight = 76
): Node[] {
  if (nodes.length === 0) return [];
  const g = new dagre.graphlib.Graph();
  g.setDefaultEdgeLabel(() => ({}));
  g.setGraph({
    rankdir,
    nodesep: rankdir === 'LR' ? 42 : 48,
    ranksep: rankdir === 'LR' ? 115 : 85,
    marginx: 24,
    marginy: 24,
  });

  for (const n of nodes) {
    const isFolder = n.type === 'folder';
    g.setNode(n.id, { width: isFolder ? 220 : nodeWidth, height: isFolder ? 84 : nodeHeight });
  }
  for (const e of edges) {
    if (e.source !== e.target && g.hasNode(e.source) && g.hasNode(e.target)) {
      g.setEdge(e.source, e.target);
    }
  }

  dagre.layout(g);

  return nodes.map((n) => {
    const pos = g.node(n.id);
    const w = n.type === 'folder' ? 220 : nodeWidth;
    const h = n.type === 'folder' ? 84 : nodeHeight;
    return {
      ...n,
      position: {
        x: (pos?.x ?? 0) - w / 2,
        y: (pos?.y ?? 0) - h / 2,
      },
    };
  });
}

function makeEdge(
  id: string,
  source: string,
  target: string,
  kind: EdgeKind,
  label: string | undefined,
  highlighted: boolean,
  dimmed: boolean,
  isImpact = false
): Edge {
  const styleCfg = EDGE_STYLE[kind] || { stroke: '#64748b' };
  const stroke = isImpact ? '#fb923c' : styleCfg.stroke;
  return {
    id,
    source,
    target,
    type: 'smoothstep',
    label,
    animated: Boolean(styleCfg.animated && (highlighted || isImpact)),
    markerEnd: {
      type: MarkerType.ArrowClosed,
      width: 14,
      height: 14,
      color: stroke,
    },
    labelStyle: {
      fill: dimmed ? '#475569' : '#cbd5e1',
      fontSize: 10,
      fontFamily: 'DM Mono, monospace',
    },
    labelBgStyle: { fill: '#0b1220', fillOpacity: 0.9 },
    labelBgPadding: [4, 2],
    style: {
      stroke,
      strokeWidth: highlighted || isImpact ? 2.2 : 1.4,
      strokeDasharray: styleCfg.strokeDasharray,
      opacity: dimmed ? 0.25 : 0.9,
    },
  };
}

export function buildScalableGraph(
  rawNodes: GraphNodeData[],
  rawEdges: GraphEdgeData[],
  options: ScalableLayoutOptions
): {
  nodes: Node[];
  edges: Edge[];
  totalNodes: number;
  visibleCount: number;
  folders: string[];
  subtitle: string;
} {
  const byId = new Map(rawNodes.map((n) => [n.id, n]));
  const focusId = options.hoveredNodeId || options.selectedNodeId;

  const folderSet = new Set<string>();
  for (const n of rawNodes) folderSet.add(getFolderKey(n.file_path));
  const folders = Array.from(folderSet).sort();

  // ---------------- IMPACT MODE (Focused blast radius only) ----------------
  const impactIds = Object.keys(options.impactRoles);
  if (impactIds.length > 0) {
    const impactSet = new Set(impactIds);
    const nodesInImpact = rawNodes.filter((n) => impactSet.has(n.id));
    const edgesInImpact = rawEdges.filter(
      (e) => impactSet.has(e.source) && impactSet.has(e.target) && e.kind !== 'contains'
    );

    const rfNodes: Node[] = nodesInImpact.map((n) => ({
      id: n.id,
      type: 'code',
      position: { x: 0, y: 0 },
      data: {
        label: n.kind === 'function' || n.kind === 'method' || n.kind === 'test' ? `${n.name}()` : n.name,
        kind: n.kind,
        file: n.file_path,
        start_line: n.start_line,
        end_line: n.end_line,
        qualified_name: n.qualified_name,
        impactRole: options.impactRoles[n.id],
        layoutDir: 'LR',
        dimmed: false,
        rawNode: n,
      },
    }));

    const rfEdges = edgesInImpact.map((e) =>
      makeEdge(e.id, e.source, e.target, e.kind, e.kind, true, false, true)
    );

    const layouted = applyDagreLayout(rfNodes, rfEdges, 'LR');
    return {
      nodes: layouted,
      edges: rfEdges,
      totalNodes: rawNodes.length,
      visibleCount: layouted.length,
      folders,
      subtitle: `Impact blast radius (${layouted.length} connected symbols)`,
    };
  }

  // ---------------- LEVEL 1: FOLDERS ARCHITECTURE MAP ----------------
  if (options.mode === 'folders') {
    const stats = new Map<
      string,
      { files: Set<string>; symbols: number; tests: number; classes: number; functions: number }
    >();
    for (const n of rawNodes) {
      const fk = getFolderKey(n.file_path);
      const entry = stats.get(fk) || {
        files: new Set<string>(),
        symbols: 0,
        tests: 0,
        classes: 0,
        functions: 0,
      };
      entry.files.add(n.file_path);
      if (n.kind !== 'module') entry.symbols += 1;
      if (n.kind === 'test') entry.tests += 1;
      if (n.kind === 'class') entry.classes += 1;
      if (n.kind === 'function' || n.kind === 'method') entry.functions += 1;
      stats.set(fk, entry);
    }

    const folderEdgeCounts = new Map<string, { source: string; target: string; count: number; kinds: Set<EdgeKind> }>();
    for (const e of rawEdges) {
      if (e.kind === 'contains' || !options.enabledEdgeKinds.has(e.kind)) continue;
      const src = byId.get(e.source);
      const tgt = byId.get(e.target);
      if (!src || !tgt) continue;
      const sf = getFolderKey(src.file_path);
      const tf = getFolderKey(tgt.file_path);
      if (sf === tf) continue;
      const key = `${sf}-->${tf}`;
      const agg = folderEdgeCounts.get(key) || { source: sf, target: tf, count: 0, kinds: new Set<EdgeKind>() };
      agg.count += 1;
      agg.kinds.add(e.kind);
      folderEdgeCounts.set(key, agg);
    }

    const rfNodes: Node[] = Array.from(stats.entries()).map(([folder, st]) => ({
      id: `folder:${folder}`,
      type: 'folder',
      position: { x: 0, y: 0 },
      data: {
        folder,
        fileCount: st.files.size,
        symbolCount: st.symbols,
        testCount: st.tests,
        dimmed: false,
      },
    }));

    const rfEdges: Edge[] = Array.from(folderEdgeCounts.values()).map((agg) => {
      const primaryKind: EdgeKind = agg.kinds.has('calls')
        ? 'calls'
        : agg.kinds.has('imports')
          ? 'imports'
          : agg.kinds.has('tests')
            ? 'tests'
            : 'references';
      return makeEdge(
        `fedge:${agg.source}:${agg.target}`,
        `folder:${agg.source}`,
        `folder:${agg.target}`,
        primaryKind,
        `${agg.count} ${agg.count === 1 ? 'link' : 'links'}`,
        false,
        false
      );
    });

    const layouted = applyDagreLayout(rfNodes, rfEdges, 'TB');
    return {
      nodes: layouted,
      edges: rfEdges,
      totalNodes: rawNodes.length,
      visibleCount: layouted.length,
      folders,
      subtitle: `Folder architecture (${layouted.length} folders · click any folder to open its files)`,
    };
  }

  // ---------------- LEVEL 2: MODULES (FILE DEPENDENCY MAP) ----------------
  if (options.mode === 'modules') {
    const moduleByFile = new Map<string, GraphNodeData>();
    const symbolsPerFile = new Map<string, number>();
    const firstNodePerFile = new Map<string, GraphNodeData>();
    for (const n of rawNodes) {
      if (!firstNodePerFile.has(n.file_path)) {
        firstNodePerFile.set(n.file_path, n);
      }
      if (n.kind === 'module') {
        moduleByFile.set(n.file_path, n);
      } else {
        symbolsPerFile.set(n.file_path, (symbolsPerFile.get(n.file_path) || 0) + 1);
      }
    }

    // Ensure every file is represented even if it only contains class/function/test nodes (e.g. sample graph)
    for (const [fp, fallback] of firstNodePerFile.entries()) {
      if (!moduleByFile.has(fp)) {
        const baseName = fp.split('/').pop() || fp;
        moduleByFile.set(fp, {
          ...fallback,
          kind: 'module',
          name: baseName,
          qualified_name: fp,
          signature: `file ${fp}`,
        });
      }
    }

    let modules = Array.from(moduleByFile.values());
    if (options.selectedFolder) {
      modules = modules.filter((m) => getFolderKey(m.file_path) === options.selectedFolder);
    }
    const visibleFileSet = new Set(modules.map((m) => m.file_path));

    // Aggregate cross-file edges up to module level
    const modEdgesMap = new Map<string, { source: string; target: string; count: number; kind: EdgeKind }>();
    for (const e of rawEdges) {
      if (e.kind === 'contains' || !options.enabledEdgeKinds.has(e.kind)) continue;
      const srcNode = byId.get(e.source);
      const tgtNode = byId.get(e.target);
      if (!srcNode || !tgtNode) continue;
      if (!visibleFileSet.has(srcNode.file_path) || !visibleFileSet.has(tgtNode.file_path)) continue;
      if (srcNode.file_path === tgtNode.file_path) continue;
      const srcMod = moduleByFile.get(srcNode.file_path);
      const tgtMod = moduleByFile.get(tgtNode.file_path);
      if (!srcMod || !tgtMod) continue;
      const key = `${srcMod.id}-->${tgtMod.id}`;
      const existing = modEdgesMap.get(key);
      if (existing) {
        existing.count += 1;
      } else {
        modEdgesMap.set(key, { source: srcMod.id, target: tgtMod.id, count: 1, kind: e.kind });
      }
    }

    // Cap unfiltered module view to top 24 connected modules so huge repos never spaghetti
    if (!options.selectedFolder && modules.length > 24) {
      const deg = new Map<string, number>();
      for (const me of modEdgesMap.values()) {
        deg.set(me.source, (deg.get(me.source) || 0) + me.count);
        deg.set(me.target, (deg.get(me.target) || 0) + me.count);
      }
      modules = [...modules]
        .sort((a, b) => (deg.get(b.id) || 0) - (deg.get(a.id) || 0))
        .slice(0, 24);
    }

    const modIdSet = new Set(modules.map((m) => m.id));
    const activeModEdges = Array.from(modEdgesMap.values()).filter(
      (me) => modIdSet.has(me.source) && modIdSet.has(me.target)
    );

    const neighbors = new Set<string>();
    if (focusId) {
      neighbors.add(focusId);
      for (const me of activeModEdges) {
        if (me.source === focusId) neighbors.add(me.target);
        if (me.target === focusId) neighbors.add(me.source);
      }
    }

    const rfNodes: Node[] = modules.map((m) => ({
      id: m.id,
      type: 'code',
      position: { x: 0, y: 0 },
      data: {
        label: m.name,
        kind: m.kind,
        file: m.file_path,
        start_line: m.start_line,
        end_line: m.end_line,
        qualified_name: m.qualified_name,
        symbolCount: symbolsPerFile.get(m.file_path) || 0,
        dimmed: Boolean(focusId && !neighbors.has(m.id)),
        rawNode: m,
      },
    }));

    const showLabels = activeModEdges.length <= 16;
    const rfEdges: Edge[] = activeModEdges.map((me) => {
      const touched = Boolean(focusId && (me.source === focusId || me.target === focusId));
      return makeEdge(
        `medge:${me.source}:${me.target}`,
        me.source,
        me.target,
        me.kind,
        showLabels || touched ? (me.count > 1 ? `${me.kind} (${me.count})` : me.kind) : undefined,
        touched,
        Boolean(focusId && !touched)
      );
    });

    const layouted = applyDagreLayout(rfNodes, rfEdges, 'TB');
    const fileLabel = layouted.length === 1 ? 'file' : 'files';
    return {
      nodes: layouted,
      edges: rfEdges,
      totalNodes: rawNodes.length,
      visibleCount: layouted.length,
      folders,
      subtitle: options.selectedFolder
        ? `Modules in ${options.selectedFolder} (${layouted.length} ${fileLabel})`
        : `Top module dependencies (${layouted.length} ${fileLabel})`,
    };
  }

  // ---------------- LEVEL 3: MODULE INTERNALS ----------------
  if (options.mode === 'internals') {
    const targetFile =
      options.selectedModuleFile ||
      (options.selectedNodeId ? byId.get(options.selectedNodeId)?.file_path : null) ||
      rawNodes[0]?.file_path;

    const internalNodes = rawNodes.filter((n) => n.file_path === targetFile);
    const internalIds = new Set(internalNodes.map((n) => n.id));

    // Include up to 10 immediate external 1-hop neighbors (excluding noisy contains)
    const externalNeighbors: GraphNodeData[] = [];
    const extSeen = new Set<string>();
    for (const e of rawEdges) {
      if (e.kind === 'contains' || !options.enabledEdgeKinds.has(e.kind)) continue;
      if (internalIds.has(e.source) && !internalIds.has(e.target) && byId.has(e.target)) {
        if (!extSeen.has(e.target) && externalNeighbors.length < 10) {
          extSeen.add(e.target);
          externalNeighbors.push(byId.get(e.target)!);
        }
      } else if (internalIds.has(e.target) && !internalIds.has(e.source) && byId.has(e.source)) {
        if (!extSeen.has(e.source) && externalNeighbors.length < 10) {
          extSeen.add(e.source);
          externalNeighbors.push(byId.get(e.source)!);
        }
      }
    }

    const visibleNodes = [...internalNodes, ...externalNeighbors].filter(
      (n) => options.kindFilter === 'all' || n.kind === options.kindFilter
    );
    const visibleIds = new Set(visibleNodes.map((n) => n.id));
    const visibleEdges = rawEdges.filter(
      (e) =>
        visibleIds.has(e.source) &&
        visibleIds.has(e.target) &&
        options.enabledEdgeKinds.has(e.kind)
    );

    const neighbors = new Set<string>();
    if (focusId) {
      neighbors.add(focusId);
      for (const e of visibleEdges) {
        if (e.source === focusId) neighbors.add(e.target);
        if (e.target === focusId) neighbors.add(e.source);
      }
    }

    const rfNodes: Node[] = visibleNodes.map((n) => ({
      id: n.id,
      type: 'code',
      position: { x: 0, y: 0 },
      data: {
        label: n.kind === 'function' || n.kind === 'method' || n.kind === 'test' ? `${n.name}()` : n.name,
        kind: n.kind,
        file: n.file_path,
        start_line: n.start_line,
        end_line: n.end_line,
        qualified_name: n.qualified_name,
        dimmed: Boolean(focusId && !neighbors.has(n.id)),
        rawNode: n,
      },
    }));

    const showLabels = visibleEdges.length <= 20;
    const rfEdges = visibleEdges.map((e) => {
      const touched = Boolean(focusId && (e.source === focusId || e.target === focusId));
      return makeEdge(
        e.id,
        e.source,
        e.target,
        e.kind,
        showLabels || touched ? e.kind : undefined,
        touched,
        Boolean(focusId && !touched)
      );
    });

    const layouted = applyDagreLayout(rfNodes, rfEdges, 'TB');
    return {
      nodes: layouted,
      edges: rfEdges,
      totalNodes: rawNodes.length,
      visibleCount: layouted.length,
      folders,
      subtitle: `File internals: ${targetFile || 'module'} (${layouted.length} symbols)`,
    };
  }

  // ---------------- LEVEL 4: FOCUSED SYMBOL FLOW (EGO-GRAPH LR) ----------------
  // Pick center node (selected node, or highest-degree non-module symbol, or all if tiny repo <= 12 nodes)
  if (rawNodes.length <= 12 && options.kindFilter === 'all') {
    const visibleEdges = rawEdges.filter((e) => options.enabledEdgeKinds.has(e.kind));
    const neighbors = new Set<string>();
    if (focusId) {
      neighbors.add(focusId);
      for (const e of visibleEdges) {
        if (e.source === focusId) neighbors.add(e.target);
        if (e.target === focusId) neighbors.add(e.source);
      }
    }
    const rfNodes: Node[] = rawNodes.map((n) => ({
      id: n.id,
      type: 'code',
      position: { x: 0, y: 0 },
      data: {
        label: n.kind === 'function' || n.kind === 'method' || n.kind === 'test' ? `${n.name}()` : n.name,
        kind: n.kind,
        file: n.file_path,
        start_line: n.start_line,
        end_line: n.end_line,
        qualified_name: n.qualified_name,
        dimmed: Boolean(focusId && !neighbors.has(n.id)),
        rawNode: n,
      },
    }));
    const rfEdges = visibleEdges.map((e) => {
      const touched = Boolean(focusId && (e.source === focusId || e.target === focusId));
      return makeEdge(e.id, e.source, e.target, e.kind, e.kind, touched, Boolean(focusId && !touched));
    });
    const layouted = applyDagreLayout(rfNodes, rfEdges, 'TB');
    return {
      nodes: layouted,
      edges: rfEdges,
      totalNodes: rawNodes.length,
      visibleCount: layouted.length,
      folders,
      subtitle: `Full graph (${layouted.length} symbols)`,
    };
  }

  const centerId =
    (options.selectedNodeId && byId.has(options.selectedNodeId) ? options.selectedNodeId : null) ||
    rawNodes.find((n) => n.kind === 'function' || n.kind === 'method')?.id ||
    rawNodes[0]?.id;

  const egoIds = new Set<string>();
  if (centerId) egoIds.add(centerId);

  const egoEdges: GraphEdgeData[] = [];
  let inCount = 0;
  let outCount = 0;
  for (const e of rawEdges) {
    if (e.kind === 'contains' && rawNodes.length > 20) continue;
    if (!options.enabledEdgeKinds.has(e.kind)) continue;
    if (e.target === centerId && inCount < 10 && byId.has(e.source)) {
      egoIds.add(e.source);
      egoEdges.push(e);
      inCount += 1;
    } else if (e.source === centerId && outCount < 10 && byId.has(e.target)) {
      egoIds.add(e.target);
      egoEdges.push(e);
      outCount += 1;
    }
  }

  const egoNodes = rawNodes.filter(
    (n) => egoIds.has(n.id) && (options.kindFilter === 'all' || n.kind === options.kindFilter || n.id === centerId)
  );
  const egoNodeSet = new Set(egoNodes.map((n) => n.id));
  const filteredEgoEdges = egoEdges.filter((e) => egoNodeSet.has(e.source) && egoNodeSet.has(e.target));

  const rfNodes: Node[] = egoNodes.map((n) => ({
    id: n.id,
    type: 'code',
    position: { x: 0, y: 0 },
    data: {
      label: n.kind === 'function' || n.kind === 'method' || n.kind === 'test' ? `${n.name}()` : n.name,
      kind: n.kind,
      file: n.file_path,
      start_line: n.start_line,
      end_line: n.end_line,
      qualified_name: n.qualified_name,
      layoutDir: 'LR',
      dimmed: false,
      rawNode: n,
    },
  }));

  const rfEdges = filteredEgoEdges.map((e) => makeEdge(e.id, e.source, e.target, e.kind, e.kind, true, false));
  const layouted = applyDagreLayout(rfNodes, rfEdges, 'LR');
  const centerNode = centerId ? byId.get(centerId) : null;
  return {
    nodes: layouted,
    edges: rfEdges,
    totalNodes: rawNodes.length,
    visibleCount: layouted.length,
    folders,
    subtitle: centerNode
      ? `Symbol flow around ${centerNode.name} (${layouted.length} connected nodes)`
      : `Symbol flow (${layouted.length} nodes)`,
  };
}
