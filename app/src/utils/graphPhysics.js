import {
  forceSimulation,
  forceLink,
  forceManyBody,
  forceX,
  forceY
} from 'd3-force';

/**
 * 1:1 Obsidian Graph Physics Engine (built on d3-force).
 *
 * Pure ES module with zero DOM dependencies so every equation and invariant
 * can be verified directly in Node unit tests as well as driven by Canvas2D.
 */

export const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5));
export const OBSIDIAN_ALPHA_MIN = 0.001;
export const OBSIDIAN_ALPHA_DECAY = 1 - Math.pow(0.001, 1 / 300); // ~0.0228028
export const OBSIDIAN_VELOCITY_DECAY = 0.4; // 0.6 retention per tick
export const OBSIDIAN_DRAG_ALPHA_TARGET = 0.3;
export const OBSIDIAN_THETA = 0.9; // Barnes-Hut theta (theta^2 = 0.81)
export const OBSIDIAN_DISTANCE_MIN = 1;
export const PHYSICS_HZ = 60;
export const PHYSICS_DT = 1 / PHYSICS_HZ; // Fixed 60Hz physics step (~16.67ms)
export const MAX_PHYSICS_TICKS_PER_FRAME = 2;
export const CAMERA_SMOOTHING_LAMBDA = 18; // f = 1 - exp(-lambda * dt), in [16, 20]

// Calibration factors mapping Obsidian UI slider values to d3-force equilibrium
// at ~1:1 screen-pixel world scale (spacious organic clusters + crisp outer orphan ring):
//   d0           = linkDistance * LINK_DISTANCE_SCALE
//   d * (d - d0) ~= |q| / s_link
//   R_halo       ~= sqrt(N * |q| / c_eff)
export const CENTER_FORCE_SCALE = 0.28;
export const LINK_DISTANCE_SCALE = 0.46;
export const REPEL_FORCE_SCALE = 46;

export const DEFAULT_PHYSICS_CONFIG = Object.freeze({
  centerStrength: 0.52,
  repelStrength: 10.0,
  linkStrength: 1.0,
  linkDistance: 250,
  textFadeThreshold: 0.75,
  nodeSizeScale: 1.0
});

/**
 * Exact Obsidian / d3-force phyllotaxis golden-angle spiral placement.
 * r_i = 10 * sqrt(0.5 + i), theta_i = i * pi * (3 - sqrt(5))
 */
export function computePhyllotaxisPosition(index) {
  const safeIndex = Math.max(0, Number(index) || 0);
  const r = 10 * Math.sqrt(0.5 + safeIndex);
  const theta = safeIndex * GOLDEN_ANGLE;
  return {
    x: r * Math.cos(theta),
    y: r * Math.sin(theta)
  };
}

/**
 * Degree-scaled node radius: r = (r0 + c * sqrt(deg)) * sizeScale.
 */
export function computeNodeRadius(node, sizeScale = 1.0) {
  const scale = Number.isFinite(sizeScale) ? Math.max(0.3, sizeScale) : 1.0;
  const deg = Math.max(0, Number(node?.degree) || 0);
  if (node?.nodeType === 'symbol') {
    const base = 4.0 + 1.5 * Math.sqrt(deg);
    return Math.min(13, base) * scale;
  }
  const r0 = deg === 0 ? 4.8 : 5.6;
  const c = 3.1;
  return Math.min(22, r0 + c * Math.sqrt(deg)) * scale;
}

/**
 * Zoom-based label opacity LOD matching Obsidian's textFadeMultiplier behavior.
 * Hovered, selected, or search-matched nodes always render at alpha = 1.
 */
export function computeLabelOpacity({
  k,
  degree = 0,
  textFadeThreshold = DEFAULT_PHYSICS_CONFIG.textFadeThreshold,
  isHovered = false,
  isSelected = false,
  isSearchMatch = false,
  isNeighbor = false,
  hasActiveFocus = false
}) {
  if (isHovered || isSelected || isSearchMatch) {
    return 1;
  }
  const threshold = Math.max(0.15, Number(textFadeThreshold) || DEFAULT_PHYSICS_CONFIG.textFadeThreshold);
  // Higher-degree hub nodes fade in slightly earlier than isolated leaf nodes
  const hubBoost = Math.min(0.45, Math.sqrt(Math.max(0, degree)) * 0.09);
  const effectiveK = k * (1 + hubBoost);
  const fadeStart = threshold * 0.55;
  const fadeEnd = threshold * 1.15;
  let baseAlpha = 0;
  if (effectiveK >= fadeEnd) {
    baseAlpha = 1;
  } else if (effectiveK > fadeStart) {
    baseAlpha = (effectiveK - fadeStart) / (fadeEnd - fadeStart);
  }
  if (hasActiveFocus) {
    return isNeighbor ? Math.max(baseAlpha, 0.88) : baseAlpha * 0.14;
  }
  return baseAlpha;
}

/**
 * Frame-rate-independent exponential smoothing: f = 1 - exp(-lambda * dt).
 */
export function stepExponentialSmoothing(current, target, dtSeconds, lambda = CAMERA_SMOOTHING_LAMBDA) {
  if (!Number.isFinite(dtSeconds) || dtSeconds <= 0) return current;
  const clampedDt = Math.min(dtSeconds, 0.1);
  const factor = 1 - Math.exp(-lambda * clampedDt);
  return current + (target - current) * factor;
}

/**
 * Fixed-60Hz physics timestep accumulator (capped at maxTicks per frame) so the
 * 300-tick Obsidian bloom (~5s) and drag viscosity stay identical on 60/120/144/240Hz displays.
 */
export function consumePhysicsTimestep(
  accumulatorSeconds,
  dtSeconds,
  fixedDt = PHYSICS_DT,
  maxTicks = MAX_PHYSICS_TICKS_PER_FRAME
) {
  const step = Number.isFinite(fixedDt) && fixedDt > 0 ? fixedDt : PHYSICS_DT;
  const cap = Math.max(1, Math.floor(Number(maxTicks) || MAX_PHYSICS_TICKS_PER_FRAME));
  const safeAcc = Number.isFinite(accumulatorSeconds) && accumulatorSeconds > 0 ? accumulatorSeconds : 0;
  let safeDt = Number.isFinite(dtSeconds) && dtSeconds > 0 ? Math.min(dtSeconds, step * cap) : 0;
  // Snap tiny 60Hz rAF vsync jitter (+/-4%) to exact fixedDt to eliminate 0-tick/2-tick beat stutter
  if (Math.abs(safeDt - step) <= step * 0.04) {
    safeDt = step;
  }

  let nextAcc = safeAcc + safeDt;
  let ticks = 0;
  while (nextAcc >= step - 1e-9 && ticks < cap) {
    nextAcc -= step;
    ticks += 1;
  }
  if (nextAcc < 0) nextAcc = 0;
  if (ticks >= cap && nextAcc >= step) nextAcc = 0;
  return { ticks, accumulator: nextAcc };
}

/**
 * Greedy screen-space AABB collision filter for crisp, overlap-free node labels.
 * Candidates with `alwaysShow: true` (hovered, selected, search match) are never dropped.
 */
export function filterNonOverlappingLabels(candidates) {
  if (!Array.isArray(candidates) || candidates.length === 0) return [];
  const placed = [];
  const accepted = [];

  for (let i = 0; i < candidates.length; i += 1) {
    const c = candidates[i];
    const halfW = c.width * 0.5 + 4;
    const x0 = c.sx - halfW;
    const x1 = c.sx + halfW;
    const y0 = c.sy - 2;
    const y1 = c.sy + c.height + 2;

    if (!c.alwaysShow) {
      let collides = false;
      for (let j = 0; j < placed.length; j += 1) {
        const b = placed[j];
        if (x0 < b.x1 && x1 > b.x0 && y0 < b.y1 && y1 > b.y0) {
          collides = true;
          break;
        }
      }
      if (collides) continue;
    }

    placed.push({ x0, x1, y0, y1 });
    accepted.push(c);
  }
  return accepted;
}

/**
 * World-space <-> Screen-space transforms for camera { x, y, k }.
 * Screen coordinate S = W * k + (x, y).
 */
export function worldToScreen(wx, wy, camera) {
  return {
    x: wx * camera.k + camera.x,
    y: wy * camera.k + camera.y
  };
}

export function screenToWorld(sx, sy, camera) {
  const safeK = camera.k || 1;
  return {
    x: (sx - camera.x) / safeK,
    y: (sy - camera.y) / safeK
  };
}

/**
 * Computes new target camera for cursor-anchored zooming.
 */
export function computeZoomToCursorTarget(targetCamera, cursorX, cursorY, zoomFactor, minK = 0.08, maxK = 6.0) {
  const oldK = targetCamera.k || 1;
  const nextK = Math.max(minK, Math.min(maxK, oldK * zoomFactor));
  const worldX = (cursorX - targetCamera.x) / oldK;
  const worldY = (cursorY - targetCamera.y) / oldK;
  return {
    x: cursorX - worldX * nextK,
    y: cursorY - worldY * nextK,
    k: nextK
  };
}

/**
 * World-space hit test with screen-space minimum grab radius so small nodes stay easy to drag.
 */
export function findNodeAtWorldPoint(nodes, wx, wy, k = 1, sizeScale = 1.0) {
  if (!Array.isArray(nodes) || nodes.length === 0) return null;
  const minWorldHit = 10 / Math.max(0.08, k);
  let best = null;
  let bestDistSq = Infinity;

  for (let i = nodes.length - 1; i >= 0; i -= 1) {
    const node = nodes[i];
    if (!Number.isFinite(node.x) || !Number.isFinite(node.y)) continue;
    const r = Math.max(computeNodeRadius(node, sizeScale) + 2 / Math.max(0.2, k), minWorldHit);
    const dx = wx - node.x;
    const dy = wy - node.y;
    const distSq = dx * dx + dy * dy;
    if (distSq <= r * r && distSq < bestDistSq) {
      best = node;
      bestDistSq = distSq;
    }
  }
  return best;
}

/**
 * Computes world-space bounding box and ideal fit-to-view camera { x, y, k }.
 */
export function computeFitCamera(nodes, viewWidth, viewHeight, padding = 72, sizeScale = 1.0) {
  const w = Math.max(100, Number(viewWidth) || 800);
  const h = Math.max(100, Number(viewHeight) || 560);

  if (!Array.isArray(nodes) || nodes.length === 0) {
    return { x: w / 2, y: h / 2, k: 1 };
  }

  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;

  for (const n of nodes) {
    if (!Number.isFinite(n.x) || !Number.isFinite(n.y)) continue;
    const r = computeNodeRadius(n, sizeScale);
    if (n.x - r < minX) minX = n.x - r;
    if (n.x + r > maxX) maxX = n.x + r;
    if (n.y - r < minY) minY = n.y - r;
    if (n.y + r > maxY) maxY = n.y + r;
  }

  if (!Number.isFinite(minX)) {
    return { x: w / 2, y: h / 2, k: 1 };
  }

  const spanX = Math.max(80, maxX - minX);
  const spanY = Math.max(80, maxY - minY);
  const availW = Math.max(60, w - padding * 2);
  const availH = Math.max(60, h - padding * 2);
  const k = Math.max(0.12, Math.min(1.6, Math.min(availW / spanX, availH / spanY)));
  const cx = (minX + maxX) / 2;
  const cy = (minY + maxY) / 2;

  return {
    x: w / 2 - cx * k,
    y: h / 2 - cy * k,
    k
  };
}

/**
 * Build O(1) undirected neighbor lookup map for instant Obsidian hover focus.
 */
export function buildAdjacencyMap(edges) {
  const adj = new Map();
  for (const edge of edges || []) {
    const srcId = typeof edge.source === 'object' ? edge.source?.id : edge.source;
    const tgtId = typeof edge.target === 'object' ? edge.target?.id : edge.target;
    if (!srcId || !tgtId || srcId === tgtId) continue;
    if (!adj.has(srcId)) adj.set(srcId, new Set());
    if (!adj.has(tgtId)) adj.set(tgtId, new Set());
    adj.get(srcId).add(tgtId);
    adj.get(tgtId).add(srcId);
  }
  return adj;
}

/**
 * Returns the deduplicated, non-import AST symbols that expand around a file node.
 */
export function getExpandableSymbols(fileNode) {
  const children = Array.isArray(fileNode?.symbols) ? fileNode.symbols : [];
  const declaredNames = new Set(
    children
      .filter((c) => c.kind !== 'import' && c.kind !== 'export')
      .map((c) => c.name)
  );
  return children.filter(
    (sym) => sym.kind !== 'import' && !(sym.kind === 'export' && declaredNames.has(sym.name))
  );
}

/**
 * Constructs visible graph nodes & edges from backend GET /workspace/graph payload,
 * applying filters (orphans, non-code) and click-to-expand child symbols on file nodes.
 */
export function buildVisibleGraphData(
  graphData,
  expandedFileIds = new Set(),
  { showOrphans = true, showNonCode = true } = {}
) {
  const rawNodes = Array.isArray(graphData?.nodes) ? graphData.nodes : [];
  const rawEdges = Array.isArray(graphData?.edges) ? graphData.edges : [];
  const rawSymbolEdges = Array.isArray(graphData?.symbolEdges) ? graphData.symbolEdges : [];

  // 1. Filter base nodes
  const keptBaseNodes = [];
  const keptBaseIds = new Set();
  for (const n of rawNodes) {
    if (!showNonCode && n.fileType && n.fileType !== 'code') {
      continue;
    }
    if (!showOrphans && (Number(n.degree) || 0) === 0 && !expandedFileIds.has(n.id)) {
      continue;
    }
    const expandableCount = n.nodeType === 'file' ? getExpandableSymbols(n).length : 0;
    keptBaseNodes.push({ ...n, expandableSymbolCount: expandableCount });
    keptBaseIds.add(n.id);
  }

  // 2. Keep only referentially intact base edges
  const visibleEdges = [];
  const seenEdgeIds = new Set();
  for (const e of rawEdges) {
    const srcId = typeof e.source === 'object' ? e.source?.id : e.source;
    const tgtId = typeof e.target === 'object' ? e.target?.id : e.target;
    if (!srcId || !tgtId || srcId === tgtId) continue;
    if (!keptBaseIds.has(srcId) || !keptBaseIds.has(tgtId)) continue;
    const eid = e.id || `${srcId}->${tgtId}`;
    if (seenEdgeIds.has(eid)) continue;
    seenEdgeIds.add(eid);
    visibleEdges.push({
      id: eid,
      source: srcId,
      target: tgtId,
      kind: e.kind || 'imports',
      weight: Number(e.weight) || 1
    });
  }

  const visibleNodes = [...keptBaseNodes];
  const visibleNodeIds = new Set(keptBaseIds);

  // 3. Expand child AST symbols for clicked file nodes (only in file granularity)
  if (graphData?.granularity !== 'symbol' && expandedFileIds.size > 0) {
    const expandedSymbolIds = new Set();

    for (const fileNode of keptBaseNodes) {
      if (fileNode.nodeType !== 'file' || !expandedFileIds.has(fileNode.id)) continue;
      const expandable = getExpandableSymbols(fileNode);

      for (const sym of expandable) {
        if (visibleNodeIds.has(sym.id)) continue;

        visibleNodeIds.add(sym.id);
        expandedSymbolIds.add(sym.id);
        visibleNodes.push({
          id: sym.id,
          nodeType: 'symbol',
          kind: sym.kind || 'symbol',
          fileType: fileNode.fileType || 'code',
          extension: fileNode.extension || '',
          label: sym.label || sym.name,
          name: sym.name,
          filePath: sym.filePath || fileNode.filePath,
          directory: fileNode.directory || '.',
          parentId: fileNode.id,
          degree: 1,
          inDegree: 0,
          outDegree: 0,
          x: sym.x ?? null,
          y: sym.y ?? null
        });

        const containsId = `${fileNode.id}--contains-->${sym.id}`;
        if (!seenEdgeIds.has(containsId)) {
          seenEdgeIds.add(containsId);
          visibleEdges.push({
            id: containsId,
            source: fileNode.id,
            target: sym.id,
            kind: 'contains',
            weight: 1
          });
        }
      }
    }

    // Connect expanded symbols to other visible symbols or target file nodes
    for (const se of rawSymbolEdges) {
      const srcVisible = expandedSymbolIds.has(se.source);
      const tgtVisible = expandedSymbolIds.has(se.target);
      if (!srcVisible && !tgtVisible) continue;

      let src = se.source;
      let tgt = se.target;
      if (!srcVisible) {
        const srcFileId = `file::${se.sourceFile}`;
        if (!visibleNodeIds.has(srcFileId) || se.sourceFile === se.targetFile) continue;
        src = srcFileId;
      }
      if (!tgtVisible) {
        const tgtFileId = `file::${se.targetFile}`;
        if (!visibleNodeIds.has(tgtFileId) || se.sourceFile === se.targetFile) continue;
        tgt = tgtFileId;
      }
      if (src === tgt) continue;

      const eid = `${src}=>${tgt}`;
      if (!seenEdgeIds.has(eid)) {
        seenEdgeIds.add(eid);
        visibleEdges.push({
          id: eid,
          source: src,
          target: tgt,
          kind: 'depends_on',
          weight: 1
        });
      }
    }
  }

  // 4. Recompute effective degree on visible subgraph
  const inDeg = new Map();
  const outDeg = new Map();
  for (const e of visibleEdges) {
    outDeg.set(e.source, (outDeg.get(e.source) || 0) + 1);
    inDeg.set(e.target, (inDeg.get(e.target) || 0) + 1);
  }
  for (const n of visibleNodes) {
    const ind = inDeg.get(n.id) || 0;
    const outd = outDeg.get(n.id) || 0;
    n.inDegree = ind;
    n.outDegree = outd;
    n.degree = ind + outd;
  }

  return { nodes: visibleNodes, edges: visibleEdges };
}

/**
 * Creates a manually-stepped d3-force simulation calibrated 1:1 to Obsidian's Graph View physics:
 * - Phyllotaxis golden-angle spiral placement (with warm-start coordinate preservation)
 * - Per-node radial center gravity (forceX(0) + forceY(0)), producing Obsidian's outer orphan halo
 * - Barnes-Hut 1/r repulsion (theta = 0.9, distanceMin = 1)
 * - Predictive spring link force with degree bias & strength = linkStrength / min(deg(u), deg(v))
 * - Exact Obsidian cooling: alphaMin = 0.001, alphaDecay = 1 - 0.001^(1/300), velocityDecay = 0.4
 */
export function createObsidianSimulation(
  rawNodes,
  rawEdges,
  userConfig = {},
  previousPositions = null
) {
  const config = { ...DEFAULT_PHYSICS_CONFIG, ...userConfig };

  // Build mutable simulation node copies and place them cleanly
  const nodes = [];
  const nodeById = new Map();
  let warmCount = 0;
  let newCount = 0;
  let phyllotaxisIndex = 0;

  // First pass: place file/base nodes so expanded child symbols can spawn around their parent
  for (const raw of rawNodes || []) {
    const node = { ...raw, vx: 0, vy: 0 };
    const prev = previousPositions instanceof Map ? previousPositions.get(node.id) : null;
    if (prev && Number.isFinite(prev.x) && Number.isFinite(prev.y)) {
      node.x = prev.x;
      node.y = prev.y;
      warmCount += 1;
    } else if (Number.isFinite(raw.x) && Number.isFinite(raw.y)) {
      node.x = raw.x;
      node.y = raw.y;
      warmCount += 1;
    } else if (node.nodeType !== 'symbol' || !node.parentId) {
      const pos = computePhyllotaxisPosition(phyllotaxisIndex);
      phyllotaxisIndex += 1;
      node.x = pos.x;
      node.y = pos.y;
      newCount += 1;
    }
    nodes.push(node);
    nodeById.set(node.id, node);
  }

  // Second pass: spawn unplaced child symbols on a compact golden-angle spiral around parent file
  const childCounters = new Map();
  for (const node of nodes) {
    if (Number.isFinite(node.x) && Number.isFinite(node.y)) continue;
    const parent = node.parentId ? nodeById.get(node.parentId) : null;
    if (parent && Number.isFinite(parent.x) && Number.isFinite(parent.y)) {
      const idx = childCounters.get(node.parentId) || 0;
      childCounters.set(node.parentId, idx + 1);
      const r = 28 + 10 * Math.sqrt(0.5 + idx);
      const theta = idx * GOLDEN_ANGLE;
      node.x = parent.x + r * Math.cos(theta);
      node.y = parent.y + r * Math.sin(theta);
    } else {
      const pos = computePhyllotaxisPosition(phyllotaxisIndex);
      phyllotaxisIndex += 1;
      node.x = pos.x;
      node.y = pos.y;
    }
    newCount += 1;
  }

  // Clone edges with intact endpoints and compute degree lookup for linkStrength / min(deg(u), deg(v))
  const edges = [];
  const degreeMap = new Map();
  for (const rawEdge of rawEdges || []) {
    const srcId = typeof rawEdge.source === 'object' ? rawEdge.source?.id : rawEdge.source;
    const tgtId = typeof rawEdge.target === 'object' ? rawEdge.target?.id : rawEdge.target;
    if (!nodeById.has(srcId) || !nodeById.has(tgtId) || srcId === tgtId) continue;
    edges.push({
      id: rawEdge.id || `${srcId}->${tgtId}`,
      source: srcId,
      target: tgtId,
      kind: rawEdge.kind || 'imports',
      weight: Number(rawEdge.weight) || 1
    });
    degreeMap.set(srcId, (degreeMap.get(srcId) || 0) + 1);
    degreeMap.set(tgtId, (degreeMap.get(tgtId) || 0) + 1);
  }

  const getDeg = (endpoint) => {
    const id = typeof endpoint === 'object' ? endpoint?.id : endpoint;
    return Math.max(1, degreeMap.get(id) || 1);
  };

  const getLinkDist = (link) => {
    const baseDist = config.linkDistance * LINK_DISTANCE_SCALE;
    if (link.kind === 'contains') {
      return Math.max(46, baseDist * 0.58);
    }
    return baseDist;
  };

  const linkForce = forceLink(edges)
    .id((d) => d.id)
    .distance(getLinkDist)
    .strength((link) => {
      if (link.kind === 'contains') {
        return Math.max(0.05, config.linkStrength * 0.85);
      }
      return config.linkStrength / Math.min(getDeg(link.source), getDeg(link.target));
    });

  const manyBodyForce = forceManyBody()
    .theta(OBSIDIAN_THETA)
    .distanceMin(OBSIDIAN_DISTANCE_MIN)
    .strength((node) => {
      const q = -config.repelStrength * REPEL_FORCE_SCALE;
      if (node.nodeType === 'symbol' && node.parentId) {
        return q * 0.35;
      }
      return q;
    });

  const xForce = forceX(0).strength(config.centerStrength * CENTER_FORCE_SCALE);
  const yForce = forceY(0).strength(config.centerStrength * CENTER_FORCE_SCALE);

  const initialAlpha =
    warmCount === 0 || (newCount > 0 && warmCount < nodes.length * 0.5)
      ? 1.0
      : newCount > 0
        ? 0.45
        : 0.08;

  const simulation = forceSimulation(nodes)
    .alpha(initialAlpha)
    .alphaMin(OBSIDIAN_ALPHA_MIN)
    .alphaDecay(OBSIDIAN_ALPHA_DECAY)
    .alphaTarget(0)
    .velocityDecay(OBSIDIAN_VELOCITY_DECAY)
    .force('x', xForce)
    .force('y', yForce)
    .force('charge', manyBodyForce)
    .force('link', linkForce)
    .stop(); // Manually ticked inside our unified requestAnimationFrame loop for 0% idle CPU

  function applyForces(nextConfig, { reheatAlpha = null } = {}) {
    Object.assign(config, nextConfig);
    xForce.strength(config.centerStrength * CENTER_FORCE_SCALE);
    yForce.strength(config.centerStrength * CENTER_FORCE_SCALE);
    manyBodyForce.strength((node) => {
      const q = -config.repelStrength * REPEL_FORCE_SCALE;
      if (node.nodeType === 'symbol' && node.parentId) {
        return q * 0.35;
      }
      return q;
    });
    linkForce
      .distance(getLinkDist)
      .strength((link) =>
        link.kind === 'contains'
          ? Math.max(0.05, config.linkStrength * 0.85)
          : config.linkStrength / Math.min(getDeg(link.source), getDeg(link.target))
      );
    if (typeof reheatAlpha === 'number' && reheatAlpha > 0) {
      simulation.alpha(Math.max(simulation.alpha(), reheatAlpha));
    }
  }

  function isSleeping() {
    return simulation.alpha() < simulation.alphaMin() && simulation.alphaTarget() === 0;
  }

  function tick(iterations = 1) {
    if (isSleeping()) return false;
    simulation.tick(iterations);
    return !isSleeping();
  }

  function beginDrag(node, wx, wy) {
    if (!node) return;
    node.fx = wx;
    node.fy = wy;
    node.x = wx;
    node.y = wy;
    node.vx = 0;
    node.vy = 0;
    simulation.alphaTarget(OBSIDIAN_DRAG_ALPHA_TARGET);
    if (simulation.alpha() < 0.25) {
      simulation.alpha(0.35);
    }
  }

  function moveDrag(node, wx, wy) {
    if (!node) return;
    node.fx = wx;
    node.fy = wy;
    node.x = wx;
    node.y = wy;
    node.vx = 0;
    node.vy = 0;
  }

  function endDrag(node) {
    if (node) {
      node.fx = null;
      node.fy = null;
    }
    simulation.alphaTarget(0);
  }

  function reheat(alpha = 0.8) {
    simulation.alpha(Math.max(simulation.alpha(), alpha));
  }

  function snapshotPositions() {
    const out = [];
    for (const n of nodes) {
      if (Number.isFinite(n.x) && Number.isFinite(n.y)) {
        out.push({ id: n.id, x: n.x, y: n.y });
      }
    }
    return out;
  }

  function getPositionMap() {
    const map = new Map();
    for (const n of nodes) {
      if (Number.isFinite(n.x) && Number.isFinite(n.y)) {
        map.set(n.id, { x: n.x, y: n.y });
      }
    }
    return map;
  }

  return {
    simulation,
    nodes,
    edges,
    adjacency: buildAdjacencyMap(edges),
    config,
    applyForces,
    tick,
    isSleeping,
    beginDrag,
    moveDrag,
    endDrag,
    reheat,
    snapshotPositions,
    getPositionMap,
    getAlpha: () => simulation.alpha(),
    getAlphaTarget: () => simulation.alphaTarget()
  };
}
