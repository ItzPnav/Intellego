import React, { useState, useEffect, useRef, useCallback, useMemo } from 'react';
import {
  triggerWorkspaceIndex,
  getWorkspaceSymbols,
  getWorkspaceGraph,
  saveWorkspaceGraphLayout
} from '../../services/toolRuntime';
import {
  DEFAULT_PHYSICS_CONFIG,
  PHYSICS_DT,
  MAX_PHYSICS_TICKS_PER_FRAME,
  CAMERA_SMOOTHING_LAMBDA,
  CENTER_FORCE_SCALE,
  REPEL_FORCE_SCALE,
  computeNodeRadius,
  computeLabelOpacity,
  filterNonOverlappingLabels,
  stepExponentialSmoothing,
  consumePhysicsTimestep,
  worldToScreen,
  screenToWorld,
  computeZoomToCursorTarget,
  findNodeAtWorldPoint,
  computeFitCamera,
  buildVisibleGraphData,
  createObsidianSimulation
} from '../../utils/graphPhysics';

function parseCssColorToRgb(raw) {
  if (!raw || typeof raw !== 'string') return { r: 22, g: 19, b: 17 };
  const trimmed = raw.trim();
  if (trimmed.startsWith('#')) {
    const hex = trimmed.slice(1);
    const full = hex.length === 3 ? hex.split('').map((c) => c + c).join('') : hex;
    const num = parseInt(full, 16);
    if (Number.isFinite(num)) {
      return { r: (num >> 16) & 255, g: (num >> 8) & 255, b: num & 255 };
    }
  }
  const m = trimmed.match(/rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)/i);
  if (m) {
    return { r: Number(m[1]) || 0, g: Number(m[2]) || 0, b: Number(m[3]) || 0 };
  }
  return { r: 22, g: 19, b: 17 };
}

function rgbaOf(rgb, alpha) {
  const a = Math.max(0, Math.min(1, alpha));
  return `rgba(${rgb.r}, ${rgb.g}, ${rgb.b}, ${a.toFixed(3)})`;
}

function readSystemBPalette(el) {
  const surface = el?.closest?.('.doc-surface') || el || document.documentElement;
  const cs = getComputedStyle(surface);
  const readVar = (name) => cs.getPropertyValue(name).trim();
  const ink = readVar('--ink');
  const paper = readVar('--paper');
  const paperDim = readVar('--paper-dim');
  const line = readVar('--line') || ink;
  const accent = readVar('--accent');
  const accentInk = readVar('--accent-ink');
  const panel = readVar('--panel');
  const muted = readVar('--muted');

  return {
    ink,
    paper,
    paperDim,
    line,
    accent,
    accentInk,
    panel,
    muted,
    inkRgb: parseCssColorToRgb(ink),
    paperRgb: parseCssColorToRgb(paper),
    paperDimRgb: parseCssColorToRgb(paperDim),
    accentRgb: parseCssColorToRgb(accent),
    panelRgb: parseCssColorToRgb(panel),
    mutedRgb: parseCssColorToRgb(muted)
  };
}

function estimateInitialBloomCamera(nodeCount, config, width, height) {
  const n = Math.max(1, nodeCount);
  const q = Math.max(10, (config.repelStrength || 10) * REPEL_FORCE_SCALE);
  const c = Math.max(0.02, (config.centerStrength || 0.52) * CENTER_FORCE_SCALE);
  const estHalo = Math.max(120, Math.sqrt((n * q) / c) * 1.12);
  const k = Math.max(0.18, Math.min(1.25, Math.min(width, height) / (2.35 * estHalo)));
  return { x: width / 2, y: height / 2, k };
}

export default function GraphExplorer({ onToast, activeWorkspace }) {
  // Layout / View Mode ('split' shows both interactive canvas AND keyboard-accessible table)
  const [viewMode, setViewMode] = useState('split');
  const [granularity, setGranularity] = useState('file');
  const [showOrphans, setShowOrphans] = useState(true);
  const [showNonCode, setShowNonCode] = useState(true);
  const [showArrows, setShowArrows] = useState(false);
  const [showLabels, setShowLabels] = useState(true);
  const [showPhysicsDrawer, setShowPhysicsDrawer] = useState(false);
  const [physicsConfig, setPhysicsConfig] = useState(() => ({ ...DEFAULT_PHYSICS_CONFIG }));
  const [graphSearch, setGraphSearch] = useState('');
  const [expandedFileIds, setExpandedFileIds] = useState(() => new Set());

  // Backend Graph State
  const [rawGraphData, setRawGraphData] = useState(null);
  const [isLoadingGraph, setIsLoadingGraph] = useState(false);
  const [graphError, setGraphError] = useState(null);
  const [inspectedNode, setInspectedNode] = useState(null);
  const [focusedFilePath, setFocusedFilePath] = useState(null);
  const [simStatus, setSimStatus] = useState({ sleeping: true, alpha: 0 });
  const [zoomPercent, setZoomPercent] = useState(100);
  const [canvasCursor, setCanvasCursor] = useState('grab');

  // Persisted Symbols Archive Table State
  const [indexing, setIndexing] = useState(false);
  const [indexResult, setIndexResult] = useState(null);
  const [symbols, setSymbols] = useState([]);
  const [totalSymbols, setTotalSymbols] = useState(0);
  const [isLoadingSymbols, setIsLoadingSymbols] = useState(false);
  const [searchFilter, setSearchFilter] = useState('');
  const [kindFilter, setKindFilter] = useState('all');

  // Hot-path 60fps Canvas/Physics Refs
  const stageRef = useRef(null);
  const canvasRef = useRef(null);
  const paletteRef = useRef(null);
  const simRef = useRef(null);
  const viewportRef = useRef({ width: 880, height: 540, dpr: 1 });
  const cameraRef = useRef({ x: 440, y: 270, k: 0.7 });
  const targetCameraRef = useRef({ x: 440, y: 270, k: 0.7 });
  const hoveredIdRef = useRef(null);
  const selectedIdRef = useRef(null);
  const expandedSetRef = useRef(expandedFileIds);
  const searchMatchIdsRef = useRef(new Set());
  const hoverMixRef = useRef(0);
  const displayFlagsRef = useRef({ showArrows: false, showLabels: true, config: DEFAULT_PHYSICS_CONFIG });
  const dragRef = useRef({
    mode: 'none',
    node: null,
    pointerId: null,
    startX: 0,
    startY: 0,
    lastX: 0,
    lastY: 0,
    grabOffsetX: 0,
    grabOffsetY: 0,
    moved: 0
  });
  const rafIdRef = useRef(null);
  const lastFrameRef = useRef(0);
  const physicsAccRef = useRef(0);
  const lastBadgeUpdateRef = useRef(0);
  const layoutDirtyRef = useRef(false);
  const saveTimerRef = useRef(null);
  const clickExpandTimerRef = useRef(null);
  const pendingFlyTargetRef = useRef(null);
  const stageMeasuredRef = useRef(false);
  const shouldAutoFitOnSettleRef = useRef(false);
  const rawGraphDataRef = useRef(rawGraphData);
  const filterFlagsRef = useRef({ showOrphans, showNonCode });
  const lastLoadedKeyRef = useRef(null);
  const lastLoadedWsIdRef = useRef(null);
  const graphAbortRef = useRef(null);
  const graphReqSeqRef = useRef(0);
  const symbolAbortRef = useRef(null);
  const symbolReqSeqRef = useRef(0);

  expandedSetRef.current = expandedFileIds;
  rawGraphDataRef.current = rawGraphData;
  filterFlagsRef.current = { showOrphans, showNonCode };

  // Derived search matches on current visible nodes
  const visibleGraph = useMemo(() => {
    if (!rawGraphData) return { nodes: [], edges: [] };
    return buildVisibleGraphData(rawGraphData, expandedFileIds, {
      showOrphans,
      showNonCode
    });
  }, [rawGraphData, expandedFileIds, showOrphans, showNonCode]);

  const scheduleLayoutSave = useCallback(() => {
    if (saveTimerRef.current) {
      clearTimeout(saveTimerRef.current);
    }
    const targetWsId = lastLoadedWsIdRef.current;
    saveTimerRef.current = setTimeout(async () => {
      saveTimerRef.current = null;
      const sim = simRef.current;
      if (!sim || !sim.nodes.length) return;
      if (targetWsId && lastLoadedWsIdRef.current !== targetWsId) return;
      const snapshot = sim.snapshotPositions();
      if (!snapshot.length) return;
      layoutDirtyRef.current = false;
      await saveWorkspaceGraphLayout(snapshot, targetWsId);
    }, 650);
  }, []);

  const drawFrame = useCallback(() => {
    const canvas = canvasRef.current;
    const sim = simRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    if (!paletteRef.current) {
      paletteRef.current = readSystemBPalette(stageRef.current || canvas);
    }
    const pal = paletteRef.current;
    const { width, height, dpr } = viewportRef.current;
    const cam = cameraRef.current;
    const { showArrows: arrowsOn, showLabels: labelsOn, config } = displayFlagsRef.current;
    const sizeScale = config.nodeSizeScale || 1.0;

    ctx.save();
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    // Pass 0: System B Paper background
    ctx.fillStyle = pal.paper;
    ctx.fillRect(0, 0, width, height);

    if (!sim || sim.nodes.length === 0) {
      ctx.restore();
      return;
    }

    // Precompute world-space viewport frustum bounds for high-FPS culling
    const topLeft = screenToWorld(0, 0, cam);
    const botRight = screenToWorld(width, height, cam);
    const padWorld = 36 / Math.max(0.08, cam.k);
    const viewMinX = topLeft.x - padWorld;
    const viewMaxX = botRight.x + padWorld;
    const viewMinY = topLeft.y - padWorld;
    const viewMaxY = botRight.y + padWorld;

    const isEdgeVisible = (e) => {
      const x1 = e.source.x;
      const y1 = e.source.y;
      const x2 = e.target.x;
      const y2 = e.target.y;
      if (x1 < viewMinX && x2 < viewMinX) return false;
      if (x1 > viewMaxX && x2 > viewMaxX) return false;
      if (y1 < viewMinY && y2 < viewMinY) return false;
      if (y1 > viewMaxY && y2 > viewMaxY) return false;
      return true;
    };

    // Apply camera transform (World -> Screen: S = W * k + (x, y))
    ctx.translate(cam.x, cam.y);
    ctx.scale(cam.k, cam.k);

    // Subtle archival registration crosshairs (calm cartographic zine touch)
    if (cam.k >= 0.24) {
      const gridStep = 160;
      const startX = Math.floor(topLeft.x / gridStep) * gridStep;
      const startY = Math.floor(topLeft.y / gridStep) * gridStep;
      const tickHalf = 4 / cam.k;
      const gridAlpha = Math.min(0.65, Math.max(0.15, (cam.k - 0.24) * 1.1));
      ctx.beginPath();
      for (let gx = startX; gx <= botRight.x; gx += gridStep) {
        for (let gy = startY; gy <= botRight.y; gy += gridStep) {
          ctx.moveTo(gx - tickHalf, gy);
          ctx.lineTo(gx + tickHalf, gy);
          ctx.moveTo(gx, gy - tickHalf);
          ctx.lineTo(gx, gy + tickHalf);
        }
      }
      ctx.strokeStyle = rgbaOf(pal.paperDimRgb, gridAlpha);
      ctx.lineWidth = 1 / cam.k;
      ctx.stroke();
    }

    const hoveredId = hoveredIdRef.current;
    const selectedId = selectedIdRef.current;
    const focusId = hoveredId || selectedId;
    const searchMatches = searchMatchIdsRef.current;
    const hasSearch = searchMatches.size > 0;
    const hasFocus = Boolean(focusId) || hasSearch;
    const focusMix = hoverMixRef.current;
    const focusNeighbors = focusId ? (sim.adjacency.get(focusId) || new Set()) : new Set();

    const isHighlightedEdge = (edge) => {
      if (!focusId) return false;
      return edge.source.id === focusId || edge.target.id === focusId;
    };

    const isNodeFocused = (node) => {
      if (focusId && node.id === focusId) return true;
      if (hasSearch && searchMatches.has(node.id)) return true;
      return false;
    };

    const isNodeNeighbor = (node) => {
      if (focusId && focusNeighbors.has(node.id)) return true;
      return false;
    };

    // Keep stroke widths razor-crisp across all zoom levels (never chunky at 500% zoom)
    const invZoomCurve = 1 / Math.pow(Math.max(0.1, cam.k), 0.85);

    // Pass 1: Batched normal edges (single stroke call + viewport frustum culling)
    const normalEdgeAlpha = 0.54 * (1 - 0.77 * focusMix);
    ctx.beginPath();
    for (let i = 0; i < sim.edges.length; i += 1) {
      const e = sim.edges[i];
      if (e.kind === 'contains' || isHighlightedEdge(e) || !isEdgeVisible(e)) continue;
      ctx.moveTo(e.source.x, e.source.y);
      ctx.lineTo(e.target.x, e.target.y);
    }
    ctx.strokeStyle = rgbaOf(pal.mutedRgb, normalEdgeAlpha);
    ctx.lineWidth = Math.max(0.25, 1.15 * invZoomCurve);
    ctx.stroke();

    // Pass 2: Batched expanded file -> symbol contains tethers (crisp dashed ink)
    let hasContains = false;
    ctx.beginPath();
    for (let i = 0; i < sim.edges.length; i += 1) {
      const e = sim.edges[i];
      if (e.kind !== 'contains' || isHighlightedEdge(e) || !isEdgeVisible(e)) continue;
      hasContains = true;
      ctx.moveTo(e.source.x, e.source.y);
      ctx.lineTo(e.target.x, e.target.y);
    }
    if (hasContains) {
      ctx.save();
      ctx.setLineDash([4.5 / cam.k, 3.5 / cam.k]);
      ctx.strokeStyle = rgbaOf(pal.inkRgb, 0.45 * (1 - 0.65 * focusMix));
      ctx.lineWidth = Math.max(0.25, 1.0 * invZoomCurve);
      ctx.stroke();
      ctx.restore();
    }

    // Pass 3: Batched incident edges in System B --accent token (keeping contains tethers dashed)
    if (focusId) {
      let hasFocusedContains = false;
      ctx.beginPath();
      for (let i = 0; i < sim.edges.length; i += 1) {
        const e = sim.edges[i];
        if (!isHighlightedEdge(e) || !isEdgeVisible(e)) continue;
        if (e.kind === 'contains') {
          hasFocusedContains = true;
          continue;
        }
        ctx.moveTo(e.source.x, e.source.y);
        ctx.lineTo(e.target.x, e.target.y);
      }
      ctx.strokeStyle = rgbaOf(pal.accentRgb, 0.22 + 0.78 * focusMix);
      ctx.lineWidth = Math.max(0.45, 2.0 * invZoomCurve);
      ctx.stroke();

      if (hasFocusedContains) {
        ctx.save();
        ctx.beginPath();
        for (let i = 0; i < sim.edges.length; i += 1) {
          const e = sim.edges[i];
          if (e.kind !== 'contains' || !isHighlightedEdge(e) || !isEdgeVisible(e)) continue;
          ctx.moveTo(e.source.x, e.source.y);
          ctx.lineTo(e.target.x, e.target.y);
        }
        ctx.setLineDash([4.5 / cam.k, 3.5 / cam.k]);
        ctx.strokeStyle = rgbaOf(pal.accentRgb, 0.28 + 0.72 * focusMix);
        ctx.lineWidth = Math.max(0.4, 1.55 * invZoomCurve);
        ctx.stroke();
        ctx.restore();
      }
    }

    // Pass 4: Directional arrowheads (always on hovered incident edges; optional on all edges)
    if ((arrowsOn && cam.k >= 0.3) || (focusId && cam.k >= 0.26)) {
      const arrowLen = Math.max(2.6, 8.2 * invZoomCurve);
      const arrowHalfW = arrowLen * 0.44;
      for (let i = 0; i < sim.edges.length; i += 1) {
        const e = sim.edges[i];
        const highlighted = isHighlightedEdge(e);
        if (!highlighted && !arrowsOn) continue;
        if (e.kind === 'contains' || !isEdgeVisible(e)) continue;
        const dx = e.target.x - e.source.x;
        const dy = e.target.y - e.source.y;
        const dist = Math.hypot(dx, dy);
        if (dist < 1) continue;
        const tgtR = computeNodeRadius(e.target, sizeScale) + 2.2 / cam.k;
        if (dist <= tgtR + arrowLen) continue;
        const ux = dx / dist;
        const uy = dy / dist;
        const tipX = e.target.x - ux * tgtR;
        const tipY = e.target.y - uy * tgtR;
        const baseX = tipX - ux * arrowLen;
        const baseY = tipY - uy * arrowLen;
        const px = -uy * arrowHalfW;
        const py = ux * arrowHalfW;

        ctx.beginPath();
        ctx.moveTo(tipX, tipY);
        ctx.lineTo(baseX + px, baseY + py);
        ctx.lineTo(baseX - px, baseY - py);
        ctx.closePath();
        ctx.fillStyle = highlighted
          ? rgbaOf(pal.accentRgb, 0.25 + 0.75 * focusMix)
          : rgbaOf(pal.mutedRgb, normalEdgeAlpha);
        ctx.fill();
      }
    }

    // Pass 5: Draw visible nodes in layered order (dimmed -> normal -> focused on top)
    // Frustum-culled and layer-alpha-batched (zero per-node save/restore overhead).
    const dimmedLayer = [];
    const normalLayer = [];
    const activeLayer = [];

    for (let i = 0; i < sim.nodes.length; i += 1) {
      const n = sim.nodes[i];
      if (n.x < viewMinX || n.x > viewMaxX || n.y < viewMinY || n.y > viewMaxY) continue;
      if (isNodeFocused(n)) {
        activeLayer.push(n);
      } else if (hasFocus && !isNodeNeighbor(n)) {
        dimmedLayer.push(n);
      } else {
        normalLayer.push(n);
      }
    }

    const strokeW = Math.max(0.35, 1.65 * invZoomCurve);
    const drawKnockout = cam.k >= 0.35;

    const drawNodeCircle = (n) => {
      const r = computeNodeRadius(n, sizeScale);
      const focused = isNodeFocused(n);
      const isExpandedFile = n.nodeType === 'file' && expandedSetRef.current.has(n.id);

      // Crisp paper knock-out halo so edges stay visually clean behind nodes
      if (drawKnockout || focused) {
        ctx.beginPath();
        ctx.arc(n.x, n.y, r + strokeW * 0.9, 0, Math.PI * 2);
        ctx.fillStyle = pal.paper;
        ctx.fill();
      }

      // Main node body by System B taxonomy
      ctx.beginPath();
      ctx.arc(n.x, n.y, r, 0, Math.PI * 2);

      if (focused) {
        ctx.fillStyle = pal.accent;
        ctx.fill();
        ctx.lineWidth = strokeW * 1.1;
        ctx.strokeStyle = pal.ink;
        ctx.stroke();

        // Concentric target ring for unmistakable Obsidian/System B active focus
        ctx.beginPath();
        ctx.arc(n.x, n.y, r + Math.max(1.6, 3.8 * invZoomCurve), 0, Math.PI * 2);
        ctx.lineWidth = Math.max(0.35, 1.45 * invZoomCurve);
        ctx.strokeStyle = pal.accent;
        ctx.stroke();
      } else if (n.nodeType === 'symbol') {
        ctx.fillStyle = pal.panel;
        ctx.fill();
        ctx.lineWidth = strokeW;
        ctx.strokeStyle = n.kind === 'class' ? pal.accent : pal.ink;
        ctx.stroke();

        if (r * cam.k >= 2.5) {
          ctx.beginPath();
          ctx.arc(n.x, n.y, Math.max(1.1, r * 0.28), 0, Math.PI * 2);
          ctx.fillStyle = n.kind === 'class' ? pal.accent : pal.ink;
          ctx.fill();
        }
      } else if ((n.degree || 0) === 0) {
        // Disconnected orphan outer-ring styling (respecting doc/config outline cues)
        ctx.fillStyle = n.fileType === 'doc' ? pal.paper : n.fileType === 'config' || n.fileType === 'style' ? pal.paperDim : pal.muted;
        ctx.fill();
        ctx.lineWidth = Math.max(0.35, strokeW * 0.95);
        ctx.strokeStyle = pal.muted;
        ctx.stroke();

        if (n.fileType === 'doc' && r * cam.k >= 2.5) {
          ctx.beginPath();
          ctx.arc(n.x, n.y, Math.max(1.2, r * 0.28), 0, Math.PI * 2);
          ctx.fillStyle = pal.muted;
          ctx.fill();
        }
      } else if (n.fileType === 'doc') {
        ctx.fillStyle = pal.paper;
        ctx.fill();
        ctx.lineWidth = strokeW;
        ctx.strokeStyle = pal.ink;
        ctx.stroke();

        if (r * cam.k >= 2.5) {
          ctx.beginPath();
          ctx.arc(n.x, n.y, Math.max(1.4, r * 0.3), 0, Math.PI * 2);
          ctx.fillStyle = pal.ink;
          ctx.fill();
        }
      } else if (n.fileType === 'config' || n.fileType === 'style') {
        ctx.fillStyle = pal.paperDim;
        ctx.fill();
        ctx.lineWidth = strokeW;
        ctx.strokeStyle = pal.ink;
        ctx.stroke();
      } else {
        ctx.fillStyle = pal.ink;
        ctx.fill();
      }

      // Expanded file collar ring
      if (isExpandedFile && !focused) {
        ctx.beginPath();
        ctx.arc(n.x, n.y, r + Math.max(1.4, 3.2 * invZoomCurve), 0, Math.PI * 2);
        ctx.lineWidth = Math.max(0.4, 1.55 * invZoomCurve);
        ctx.strokeStyle = pal.accent;
        ctx.stroke();
      }
    };

    const dimOpacity = 1 - 0.85 * focusMix; // Smoothly dims to 0.15 on hover focus
    if (dimmedLayer.length > 0) {
      ctx.globalAlpha = dimOpacity;
      for (let i = 0; i < dimmedLayer.length; i += 1) drawNodeCircle(dimmedLayer[i]);
    }
    if (normalLayer.length > 0) {
      ctx.globalAlpha = 1;
      for (let i = 0; i < normalLayer.length; i += 1) drawNodeCircle(normalLayer[i]);
    }
    if (activeLayer.length > 0) {
      ctx.globalAlpha = 1;
      for (let i = 0; i < activeLayer.length; i += 1) drawNodeCircle(activeLayer[i]);
    }
    ctx.globalAlpha = 1;

    // Pass 6: Crisp Screen-Space Zoom-LOD Labels with Priority Collision Culling
    // Drawn in screen space so text stays sharp & legible from 12% to 600% zoom with zero overlap soup.
    if (labelsOn) {
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.textAlign = 'center';
      ctx.textBaseline = 'top';
      ctx.lineJoin = 'round';

      const baseFontPx = 11.5;
      const activeFontPx = 12.5;
      const charWidthApprox = 6.9;
      const candidates = [];

      const collectCandidates = (layer) => {
        for (let i = 0; i < layer.length; i += 1) {
          const n = layer[i];
          const isHov = hoveredId === n.id;
          const isSel = selectedId === n.id;
          const isMatch = hasSearch && searchMatches.has(n.id);
          const isNeigh = isNodeNeighbor(n);
          const alwaysShow = isHov || isSel || isMatch;

          const baseAlpha = computeLabelOpacity({
            k: cam.k,
            degree: n.degree || 0,
            textFadeThreshold: config.textFadeThreshold,
            isHovered: isHov,
            isSelected: isSel,
            isSearchMatch: isMatch,
            isNeighbor: isNeigh,
            hasActiveFocus: false
          });
          let labelAlpha = baseAlpha;
          if (alwaysShow) {
            labelAlpha = 1;
          } else if (hasFocus) {
            labelAlpha = isNeigh
              ? baseAlpha + (Math.max(baseAlpha, 0.92) - baseAlpha) * focusMix
              : baseAlpha * (1 - 0.85 * focusMix);
          }
          if (labelAlpha < 0.04) continue;

          const r = computeNodeRadius(n, sizeScale);
          const scr = worldToScreen(n.x, n.y, cam);
          const sy = Math.round(scr.y + r * cam.k + 5);
          const sx = Math.round(scr.x);
          if (sx < -140 || sx > width + 140 || sy < -30 || sy > height + 30) continue;

          const labelText = n.label || n.name || n.id;
          const fontPx = alwaysShow ? activeFontPx : baseFontPx;
          const priority =
            (isHov ? 10000 : 0) +
            (isSel ? 5000 : 0) +
            (isMatch ? 3000 : 0) +
            (isNeigh ? 1000 : 0) +
            (n.degree || 0) * 10 +
            (n.nodeType === 'file' ? 2 : 0);

          candidates.push({
            node: n,
            labelText,
            sx,
            sy,
            width: Math.max(24, labelText.length * charWidthApprox),
            height: fontPx + 2,
            fontPx,
            alpha: Math.max(0, Math.min(1, labelAlpha)),
            alwaysShow,
            isEmphasized: alwaysShow,
            isHover: isHov,
            bold: alwaysShow || (n.degree || 0) >= 6,
            priority
          });
        }
      };

      collectCandidates(activeLayer);
      collectCandidates(normalLayer);
      collectCandidates(dimmedLayer);

      candidates.sort((a, b) => b.priority - a.priority);
      const visibleLabels = filterNonOverlappingLabels(candidates);

      // Draw lowest priority first so hovered/selected labels paint cleanly on top
      for (let i = visibleLabels.length - 1; i >= 0; i -= 1) {
        const item = visibleLabels[i];
        ctx.globalAlpha = item.alpha;
        ctx.font = `${item.bold ? 'bold ' : ''}${item.fontPx}px "Courier New", ui-monospace, monospace`;
        ctx.lineWidth = 3.5;
        ctx.strokeStyle = pal.paper;
        ctx.strokeText(item.labelText, item.sx, item.sy);
        ctx.fillStyle = item.isEmphasized ? pal.accent : pal.ink;
        ctx.fillText(item.labelText, item.sx, item.sy);

        // Micro affordance hint on hovered expandable file nodes
        const n = item.node;
        const expCount = n.expandableSymbolCount ?? n.symbolCount ?? 0;
        if (item.isHover && n.nodeType === 'file' && expCount > 0) {
          const isExp = expandedSetRef.current.has(n.id);
          const hint = isExp
            ? `[COLLAPSE ${expCount} SYM]`
            : `[+${expCount} SYM · CLICK]`;
          ctx.font = 'bold 9.5px "Courier New", ui-monospace, monospace';
          ctx.lineWidth = 3;
          ctx.strokeText(hint, item.sx, item.sy + item.fontPx + 3);
          ctx.fillStyle = pal.muted;
          ctx.fillText(hint, item.sx, item.sy + item.fontPx + 3);
        }
      }
      ctx.globalAlpha = 1;
    }

    ctx.restore();
  }, []);

  const wakeLoop = useCallback(() => {
    if (rafIdRef.current !== null) return;
    lastFrameRef.current = performance.now();
    physicsAccRef.current = 0;

    const step = (now) => {
      const dt = Math.min(0.05, Math.max(0.001, (now - lastFrameRef.current) / 1000));
      lastFrameRef.current = now;

      // Frame-rate-independent 60Hz fixed-timestep physics accumulator (identical bloom & drag viscosity at 60/120/144/240Hz)
      const sim = simRef.current;
      let physicsActive = false;
      if (sim && !sim.isSleeping()) {
        const { ticks, accumulator } = consumePhysicsTimestep(
          physicsAccRef.current,
          dt,
          PHYSICS_DT,
          MAX_PHYSICS_TICKS_PER_FRAME
        );
        physicsAccRef.current = accumulator;
        if (ticks > 0) {
          sim.tick(ticks);
          layoutDirtyRef.current = true;
        }
        physicsActive = !sim.isSleeping();
        if (!physicsActive) {
          physicsAccRef.current = 0;
        }
      } else {
        physicsAccRef.current = 0;
      }

      // Keep dragged node glued to cursor at full display Hz even on frames with 0 physics ticks
      const activeDrag = dragRef.current;
      if (
        activeDrag.mode === 'node' &&
        activeDrag.node &&
        Number.isFinite(activeDrag.node.fx) &&
        Number.isFinite(activeDrag.node.fy)
      ) {
        activeDrag.node.x = activeDrag.node.fx;
        activeDrag.node.y = activeDrag.node.fy;
      }

      // Auto-fit once fresh bloom has settled smoothly (before camMoving check so interpolation starts immediately)
      if (shouldAutoFitOnSettleRef.current && sim && sim.getAlpha() < 0.04) {
        shouldAutoFitOnSettleRef.current = false;
        const { width, height } = viewportRef.current;
        targetCameraRef.current = computeFitCamera(
          sim.nodes,
          width,
          height,
          64,
          displayFlagsRef.current.config.nodeSizeScale
        );
      }

      // Smooth exponential camera interpolation (f = 1 - exp(-lambda * dt))
      const cam = cameraRef.current;
      const target = targetCameraRef.current;
      const camMoving =
        Math.abs(target.x - cam.x) > 0.05 ||
        Math.abs(target.y - cam.y) > 0.05 ||
        Math.abs(target.k - cam.k) > 0.0005;

      if (camMoving) {
        cam.x = stepExponentialSmoothing(cam.x, target.x, dt, CAMERA_SMOOTHING_LAMBDA);
        cam.y = stepExponentialSmoothing(cam.y, target.y, dt, CAMERA_SMOOTHING_LAMBDA);
        cam.k = stepExponentialSmoothing(cam.k, target.k, dt, CAMERA_SMOOTHING_LAMBDA);
      } else {
        cam.x = target.x;
        cam.y = target.y;
        cam.k = target.k;
      }

      // Smooth Obsidian hover focus dimming transition
      const hasFocus = Boolean(hoveredIdRef.current || selectedIdRef.current || searchMatchIdsRef.current.size > 0);
      const targetFocus = hasFocus ? 1 : 0;
      const focusMoving = Math.abs(targetFocus - hoverMixRef.current) > 0.004;
      if (focusMoving) {
        hoverMixRef.current = stepExponentialSmoothing(hoverMixRef.current, targetFocus, dt, 14);
      } else {
        hoverMixRef.current = targetFocus;
      }

      drawFrame();

      // Throttled status badge & zoom readout updates (~6Hz max)
      if (now - lastBadgeUpdateRef.current > 160) {
        lastBadgeUpdateRef.current = now;
        const pct = Math.round(cam.k * 100);
        setZoomPercent((prev) => (prev === pct ? prev : pct));
        if (sim) {
          const sleeping = sim.isSleeping();
          const alpha = Number(sim.getAlpha().toFixed(3));
          setSimStatus((prev) =>
            prev.sleeping === sleeping && Math.abs(prev.alpha - alpha) < 0.005
              ? prev
              : { sleeping, alpha }
          );
        }
      }

      const dragging = dragRef.current.mode === 'node' || dragRef.current.mode === 'pan';
      if (physicsActive || camMoving || focusMoving || dragging) {
        rafIdRef.current = requestAnimationFrame(step);
      } else {
        rafIdRef.current = null;
        if (sim) {
          const finalAlpha = Number(sim.getAlpha().toFixed(3));
          setSimStatus((prev) =>
            prev.sleeping === true && Math.abs(prev.alpha - finalAlpha) < 0.001
              ? prev
              : { sleeping: true, alpha: finalAlpha }
          );
          const finalPct = Math.round(cam.k * 100);
          setZoomPercent((prev) => (prev === finalPct ? prev : finalPct));
        }
        if (layoutDirtyRef.current && sim && sim.nodes.length > 0) {
          scheduleLayoutSave();
        }
      }
    };

    rafIdRef.current = requestAnimationFrame(step);
  }, [drawFrame, scheduleLayoutSave]);

  // Fly camera smoothly to a specific node
  const flyToNode = useCallback((node, targetZoom = 1.15) => {
    if (!node || !Number.isFinite(node.x) || !Number.isFinite(node.y)) return;
    const { width, height } = viewportRef.current;
    const nextK = Math.max(targetCameraRef.current.k, targetZoom);
    shouldAutoFitOnSettleRef.current = false;
    targetCameraRef.current = {
      x: width / 2 - node.x * nextK,
      y: height / 2 - node.y * nextK,
      k: nextK
    };
    selectedIdRef.current = node.id;
    setInspectedNode({ ...node });
    setFocusedFilePath(node.filePath || null);
    wakeLoop();
  }, [wakeLoop]);

  const consumePendingFlyTarget = useCallback(() => {
    const pending = pendingFlyTargetRef.current;
    const sim = simRef.current;
    const rawNodes = rawGraphDataRef.current?.nodes;
    if (!pending || !sim || !Array.isArray(rawNodes) || rawNodes.length === 0 || !canvasRef.current || !stageMeasuredRef.current) {
      return;
    }

    const direct = sim.nodes.find((n) => n.id === pending.symId);
    const fileNode = direct ? null : sim.nodes.find((n) => n.id === `file::${pending.filePath}`);
    const targetNode = direct || fileNode;

    if (targetNode) {
      pendingFlyTargetRef.current = null;
      flyToNode(targetNode, direct ? 1.2 : 1.1);
      const stage = stageRef.current;
      if (stage && typeof stage.getBoundingClientRect === 'function') {
        const rect = stage.getBoundingClientRect();
        if (rect.top < 0 || rect.bottom < 120) {
          stage.scrollIntoView?.({ behavior: 'smooth', block: 'nearest' });
        }
      }
      return;
    }

    // If node exists in raw graph data but is hidden behind ORPHANS / NON-CODE filters, reveal it cleanly
    const rawTarget = rawNodes.find(
      (n) => n.id === pending.symId || n.id === `file::${pending.filePath}`
    );
    if (rawTarget) {
      const { showOrphans: orphansOn, showNonCode: nonCodeOn } = filterFlagsRef.current;
      const needOrphans = !orphansOn && (Number(rawTarget.degree) || 0) === 0;
      const needNonCode = !nonCodeOn && Boolean(rawTarget.fileType && rawTarget.fileType !== 'code');
      if (needOrphans || needNonCode) {
        if (!pending.revealedFilters) {
          pending.revealedFilters = true;
          if (needOrphans) setShowOrphans(true);
          if (needNonCode) setShowNonCode(true);
          if (onToast) {
            const enabled = [needOrphans && 'ORPHANS', needNonCode && 'NON-CODE'].filter(Boolean).join(' & ');
            onToast(`Enabled ${enabled} filter to focus ${rawTarget.label || pending.filePath}`);
          }
        }
        // Keep pending intact until filter state updates commit and sim rebuilds with the target node
        return;
      }
    }

    pendingFlyTargetRef.current = null;
  }, [flyToNode, onToast]);

  // Fetch graph from GET /workspace/graph with abort + sequence guard against rapid toggles
  const fetchGraph = useCallback(async (targetGran = granularity) => {
    if (graphAbortRef.current) {
      graphAbortRef.current.abort();
    }
    const controller = new AbortController();
    graphAbortRef.current = controller;
    const reqSeq = ++graphReqSeqRef.current;

    setIsLoadingGraph(true);
    setGraphError(null);
    try {
      const res = await getWorkspaceGraph({
        granularity: targetGran,
        includeNonCode: true,
        signal: controller.signal
      });
      if (reqSeq !== graphReqSeqRef.current || res.aborted) return;
      if (res.success && res.data) {
        setRawGraphData(res.data);
      } else {
        setGraphError(res.error?.detail || res.message || 'Could not load workspace graph');
      }
    } catch {
      if (reqSeq !== graphReqSeqRef.current) return;
      setGraphError('Engine unreachable while loading graph');
    } finally {
      if (reqSeq === graphReqSeqRef.current) {
        setIsLoadingGraph(false);
      }
    }
  }, [granularity]);

  // Fetch flat symbols for keyboard-accessible archive table (GET /workspace/symbols)
  const fetchSymbols = useCallback(async (kind = kindFilter, search = searchFilter) => {
    if (symbolAbortRef.current) {
      symbolAbortRef.current.abort();
    }
    const controller = new AbortController();
    symbolAbortRef.current = controller;
    const reqSeq = ++symbolReqSeqRef.current;

    setIsLoadingSymbols(true);
    try {
      const res = await getWorkspaceSymbols({
        kind: kind !== 'all' ? kind : undefined,
        query: search ? search.trim() : undefined,
        signal: controller.signal
      });
      if (reqSeq !== symbolReqSeqRef.current || res.aborted) return;
      if (res.success && res.data) {
        setSymbols(res.data.symbols || []);
        setTotalSymbols(res.data.total ?? (res.data.symbols || []).length);
      }
    } catch {
      // Degrade gracefully
    } finally {
      if (reqSeq === symbolReqSeqRef.current) {
        setIsLoadingSymbols(false);
      }
    }
  }, [kindFilter, searchFilter]);

  useEffect(() => {
    fetchSymbols();
  }, [activeWorkspace?.id, activeWorkspace?.rootPath, activeWorkspace?.lastIndexedAt]);

  // Reset expanded/selected state only when switching workspaces or granularity (not on same-workspace re-index)
  useEffect(() => {
    if (saveTimerRef.current) {
      clearTimeout(saveTimerRef.current);
      saveTimerRef.current = null;
    }
    if (clickExpandTimerRef.current) {
      clearTimeout(clickExpandTimerRef.current);
      clickExpandTimerRef.current = null;
    }
    selectedIdRef.current = null;
    hoveredIdRef.current = null;
    pendingFlyTargetRef.current = null;
    layoutDirtyRef.current = false;
    setInspectedNode(null);
    setFocusedFilePath(null);
    setExpandedFileIds(new Set());
  }, [activeWorkspace?.id, activeWorkspace?.rootPath, granularity]);

  useEffect(() => {
    fetchGraph(granularity);
  }, [activeWorkspace?.id, activeWorkspace?.rootPath, activeWorkspace?.lastIndexedAt, granularity, fetchGraph]);

  // Keep displayFlagsRef synced and wake canvas whenever arrows/labels/physicsConfig change
  useEffect(() => {
    displayFlagsRef.current = { showArrows, showLabels, config: physicsConfig };
    wakeLoop();
  }, [showArrows, showLabels, physicsConfig, wakeLoop]);

  // Rebuild / warm-start simulation whenever visible graph topology changes
  useEffect(() => {
    const wsId = rawGraphData?.workspaceId ?? null;
    const gran = rawGraphData?.granularity ?? granularity;
    const topologyKey = `${wsId ?? ''}::${gran}`;
    const isFreshView = lastLoadedKeyRef.current !== topologyKey;

    if (lastLoadedWsIdRef.current && lastLoadedWsIdRef.current !== wsId && saveTimerRef.current) {
      clearTimeout(saveTimerRef.current);
      saveTimerRef.current = null;
    }

    const prevPositions =
      simRef.current && !isFreshView
        ? simRef.current.getPositionMap()
        : null;

    lastLoadedKeyRef.current = topologyKey;
    lastLoadedWsIdRef.current = wsId;

    // Clear any in-flight drag pointing to the previous simulation's node objects
    if (dragRef.current.mode !== 'none') {
      dragRef.current = {
        mode: 'none',
        node: null,
        pointerId: null,
        startX: 0,
        startY: 0,
        lastX: 0,
        lastY: 0,
        grabOffsetX: 0,
        grabOffsetY: 0,
        moved: 0
      };
      setCanvasCursor('grab');
    }

    const activeConfig = displayFlagsRef.current.config;
    const sim = createObsidianSimulation(
      visibleGraph.nodes,
      visibleGraph.edges,
      activeConfig,
      prevPositions
    );
    simRef.current = sim;
    physicsAccRef.current = 0;
    lastBadgeUpdateRef.current = 0;
    if (!sim.isSleeping()) {
      const initAlpha = Number(sim.getAlpha().toFixed(3));
      setSimStatus({ sleeping: false, alpha: initAlpha });
    }

    const { width, height } = viewportRef.current;
    if (visibleGraph.nodes.length > 0 && (isFreshView || !prevPositions)) {
      let persistedCount = 0;
      for (let i = 0; i < visibleGraph.nodes.length; i += 1) {
        const vn = visibleGraph.nodes[i];
        if (Number.isFinite(vn.x) && Number.isFinite(vn.y)) persistedCount += 1;
      }
      const mostlyPersisted = persistedCount >= visibleGraph.nodes.length * 0.5;
      if (mostlyPersisted) {
        const fit = computeFitCamera(sim.nodes, width, height, 64, activeConfig.nodeSizeScale);
        cameraRef.current = { ...fit };
        targetCameraRef.current = { ...fit };
        shouldAutoFitOnSettleRef.current = false;
      } else {
        const est = estimateInitialBloomCamera(sim.nodes.length, activeConfig, width, height);
        cameraRef.current = { ...est };
        targetCameraRef.current = { ...est };
        shouldAutoFitOnSettleRef.current = true;
      }
      setZoomPercent(Math.round(cameraRef.current.k * 100));
    }

    // Refresh inspected node reference if still present
    if (selectedIdRef.current) {
      const found = sim.nodes.find((n) => n.id === selectedIdRef.current) || null;
      if (!found) {
        selectedIdRef.current = null;
        setInspectedNode(null);
      } else {
        setInspectedNode({ ...found });
      }
    }

    consumePendingFlyTarget();
    wakeLoop();
  }, [visibleGraph, rawGraphData?.workspaceId, rawGraphData?.granularity, consumePendingFlyTarget, wakeLoop]);

  // Update search highlight set smoothly without rebuilding simulation
  useEffect(() => {
    const q = graphSearch.trim().toLowerCase();
    const matches = new Set();
    if (q && simRef.current) {
      for (const n of simRef.current.nodes) {
        if (
          (n.label || '').toLowerCase().includes(q) ||
          (n.filePath || '').toLowerCase().includes(q) ||
          (n.kind || '').toLowerCase().includes(q)
        ) {
          matches.add(n.id);
        }
      }
    }
    searchMatchIdsRef.current = matches;
    wakeLoop();
  }, [graphSearch, visibleGraph, wakeLoop]);

  // High-DPI ResizeObserver + non-passive wheel listener for smooth zoom-to-cursor
  useEffect(() => {
    if (viewMode === 'table') {
      stageMeasuredRef.current = false;
      return undefined;
    }
    const stage = stageRef.current;
    const canvas = canvasRef.current;
    if (!stage || !canvas) {
      stageMeasuredRef.current = false;
      return undefined;
    }

    paletteRef.current = readSystemBPalette(stage);

    const syncSize = () => {
      const rect = stage.getBoundingClientRect();
      // Ignore transient 0x0 pre-layout frames; ResizeObserver will re-measure once laid out
      if (rect.width < 1 || rect.height < 1) return false;
      const w = Math.max(200, Math.round(rect.width));
      const h = Math.max(200, Math.round(rect.height));
      const dpr = Math.min(2.5, window.devicePixelRatio || 1);
      const prev = viewportRef.current;

      // Preserve visual center across resizes
      if (prev.width > 0 && prev.height > 0 && (prev.width !== w || prev.height !== h)) {
        const dx = (w - prev.width) / 2;
        const dy = (h - prev.height) / 2;
        cameraRef.current.x += dx;
        cameraRef.current.y += dy;
        targetCameraRef.current.x += dx;
        targetCameraRef.current.y += dy;
      }

      viewportRef.current = { width: w, height: h, dpr };
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      stageMeasuredRef.current = true;
      consumePendingFlyTarget();
      wakeLoop();
      return true;
    };

    syncSize();
    const ro = new ResizeObserver(syncSize);
    ro.observe(stage);

    const handleWheel = (e) => {
      e.preventDefault();
      const rect = canvas.getBoundingClientRect();
      const cursorX = e.clientX - rect.left;
      const cursorY = e.clientY - rect.top;
      const delta = -Math.max(-180, Math.min(180, e.deltaY));
      const zoomFactor = Math.exp(delta * 0.0018);
      shouldAutoFitOnSettleRef.current = false;
      targetCameraRef.current = computeZoomToCursorTarget(
        targetCameraRef.current,
        cursorX,
        cursorY,
        zoomFactor
      );
      wakeLoop();
    };

    canvas.addEventListener('wheel', handleWheel, { passive: false });

    return () => {
      stageMeasuredRef.current = false;
      ro.disconnect();
      canvas.removeEventListener('wheel', handleWheel);
    };
  }, [viewMode, consumePendingFlyTarget, wakeLoop]);

  // Cleanup rAF, timers, and in-flight abort controllers on unmount
  useEffect(() => {
    return () => {
      if (rafIdRef.current !== null) {
        cancelAnimationFrame(rafIdRef.current);
        rafIdRef.current = null;
      }
      if (saveTimerRef.current) {
        clearTimeout(saveTimerRef.current);
        saveTimerRef.current = null;
      }
      if (clickExpandTimerRef.current) {
        clearTimeout(clickExpandTimerRef.current);
        clickExpandTimerRef.current = null;
      }
      if (graphAbortRef.current) {
        graphAbortRef.current.abort();
      }
      if (symbolAbortRef.current) {
        symbolAbortRef.current.abort();
      }
    };
  }, []);

  const handleFitView = useCallback(() => {
    const sim = simRef.current;
    if (!sim || !sim.nodes.length) return;
    const { width, height } = viewportRef.current;
    shouldAutoFitOnSettleRef.current = false;
    targetCameraRef.current = computeFitCamera(
      sim.nodes,
      width,
      height,
      64,
      displayFlagsRef.current.config.nodeSizeScale
    );
    wakeLoop();
  }, [wakeLoop]);

  const handleZoomStep = useCallback((factor) => {
    const { width, height } = viewportRef.current;
    shouldAutoFitOnSettleRef.current = false;
    targetCameraRef.current = computeZoomToCursorTarget(
      targetCameraRef.current,
      width / 2,
      height / 2,
      factor
    );
    wakeLoop();
  }, [wakeLoop]);

  const handlePhysicsSlider = useCallback((key, rawVal) => {
    const val = Number(rawVal);
    if (!Number.isFinite(val)) return;
    if (displayFlagsRef.current.config[key] === val) return;
    const next = { ...displayFlagsRef.current.config, [key]: val };
    displayFlagsRef.current = { ...displayFlagsRef.current, config: next };
    setPhysicsConfig((prev) => (prev[key] === val ? prev : { ...prev, [key]: val }));
    const sim = simRef.current;
    const isForceKey = key !== 'textFadeThreshold' && key !== 'nodeSizeScale';
    if (sim && isForceKey) {
      sim.applyForces(next, { reheatAlpha: 0.55 });
      layoutDirtyRef.current = true;
      setSimStatus({ sleeping: false, alpha: Number(sim.getAlpha().toFixed(3)) });
    }
    wakeLoop();
  }, [wakeLoop]);

  const handleResetPhysics = useCallback(() => {
    const fresh = { ...DEFAULT_PHYSICS_CONFIG };
    displayFlagsRef.current = { ...displayFlagsRef.current, config: fresh };
    setPhysicsConfig(fresh);
    const sim = simRef.current;
    if (sim) {
      sim.applyForces(fresh, { reheatAlpha: 0.75 });
      layoutDirtyRef.current = true;
      setSimStatus({ sleeping: false, alpha: Number(sim.getAlpha().toFixed(3)) });
    }
    wakeLoop();
    if (onToast) onToast('Graph physics reset to Obsidian defaults');
  }, [wakeLoop, onToast]);

  const handleReheat = useCallback(() => {
    const sim = simRef.current;
    if (!sim) return;
    sim.reheat(0.85);
    layoutDirtyRef.current = true;
    setSimStatus({ sleeping: false, alpha: Number(sim.getAlpha().toFixed(3)) });
    wakeLoop();
  }, [wakeLoop]);

  const handleSaveLayoutNow = useCallback(async () => {
    const sim = simRef.current;
    if (!sim || !sim.nodes.length) return;
    const res = await saveWorkspaceGraphLayout(sim.snapshotPositions(), lastLoadedWsIdRef.current);
    if (res.success) {
      layoutDirtyRef.current = false;
      if (onToast) onToast(`Saved ${res.data?.savedCount || sim.nodes.length} node positions to SQLite`);
    } else if (onToast) {
      onToast(res.error?.detail || 'Could not save graph layout');
    }
  }, [onToast]);

  const toggleExpandFile = useCallback((fileNodeId) => {
    setExpandedFileIds((prev) => {
      const next = new Set(prev);
      if (next.has(fileNodeId)) {
        next.delete(fileNodeId);
      } else {
        next.add(fileNodeId);
      }
      return next;
    });
  }, []);

  // Pointer handlers (zero-snap deferred node dragging, canvas pan, click-to-expand, hover focus)
  const getCanvasPointerCoords = (e) => {
    const rect = canvasRef.current.getBoundingClientRect();
    const sx = e.clientX - rect.left;
    const sy = e.clientY - rect.top;
    const world = screenToWorld(sx, sy, cameraRef.current);
    return { sx, sy, wx: world.x, wy: world.y };
  };

  const handlePointerDown = (e) => {
    if (e.button !== 0 || !simRef.current) return;
    const { sx, sy, wx, wy } = getCanvasPointerCoords(e);
    const hit = findNodeAtWorldPoint(
      simRef.current.nodes,
      wx,
      wy,
      cameraRef.current.k,
      displayFlagsRef.current.config.nodeSizeScale
    );

    canvasRef.current?.setPointerCapture?.(e.pointerId);
    shouldAutoFitOnSettleRef.current = false;

    if (hit) {
      // Defer sim.beginDrag() until actual drag movement (>= 4px) so plain clicks stay 0% CPU and never snap
      dragRef.current = {
        mode: 'node-pending',
        node: hit,
        pointerId: e.pointerId,
        startX: sx,
        startY: sy,
        lastX: sx,
        lastY: sy,
        grabOffsetX: hit.x - wx,
        grabOffsetY: hit.y - wy,
        moved: 0
      };
      hoveredIdRef.current = hit.id;
      setInspectedNode({ ...hit });
      setCanvasCursor('grabbing');
    } else {
      dragRef.current = {
        mode: 'pan',
        node: null,
        pointerId: e.pointerId,
        startX: sx,
        startY: sy,
        lastX: sx,
        lastY: sy,
        grabOffsetX: 0,
        grabOffsetY: 0,
        moved: 0
      };
      setCanvasCursor('grabbing');
    }
    wakeLoop();
  };

  const handlePointerMove = (e) => {
    if (!simRef.current || !canvasRef.current) return;
    const { sx, sy, wx, wy } = getCanvasPointerCoords(e);
    const drag = dragRef.current;

    if ((drag.mode === 'node-pending' || drag.mode === 'node') && drag.node) {
      drag.moved += Math.hypot(sx - drag.lastX, sy - drag.lastY);
      drag.lastX = sx;
      drag.lastY = sy;
      const targetWx = wx + drag.grabOffsetX;
      const targetWy = wy + drag.grabOffsetY;

      if (drag.mode === 'node-pending') {
        if (drag.moved < 4) return;
        if (clickExpandTimerRef.current) {
          clearTimeout(clickExpandTimerRef.current);
          clickExpandTimerRef.current = null;
        }
        drag.mode = 'node';
        simRef.current.beginDrag(drag.node, targetWx, targetWy);
      } else {
        simRef.current.moveDrag(drag.node, targetWx, targetWy);
      }
      layoutDirtyRef.current = true;
      wakeLoop();
      return;
    }

    if (drag.mode === 'pan') {
      const dx = sx - drag.lastX;
      const dy = sy - drag.lastY;
      drag.moved += Math.hypot(dx, dy);
      drag.lastX = sx;
      drag.lastY = sy;
      cameraRef.current.x += dx;
      cameraRef.current.y += dy;
      targetCameraRef.current.x = cameraRef.current.x;
      targetCameraRef.current.y = cameraRef.current.y;
      wakeLoop();
      return;
    }

    // Idle hover hit-test
    const hit = findNodeAtWorldPoint(
      simRef.current.nodes,
      wx,
      wy,
      cameraRef.current.k,
      displayFlagsRef.current.config.nodeSizeScale
    );
    const nextHoverId = hit ? hit.id : null;
    if (hoveredIdRef.current !== nextHoverId) {
      hoveredIdRef.current = nextHoverId;
      setCanvasCursor(nextHoverId ? 'pointer' : 'grab');
      if (hit) {
        setInspectedNode({ ...hit });
      } else if (selectedIdRef.current) {
        const sel = simRef.current.nodes.find((n) => n.id === selectedIdRef.current);
        setInspectedNode(sel ? { ...sel } : null);
      } else {
        setInspectedNode(null);
      }
      wakeLoop();
    }
  };

  const handlePointerUp = (e) => {
    const drag = dragRef.current;
    if (drag.mode === 'none') return;

    try {
      canvasRef.current?.releasePointerCapture?.(drag.pointerId);
    } catch { /* ignore if pointer capture already released */ }

    const wasClick = drag.moved < 5;

    if (drag.mode === 'node' && drag.node && simRef.current) {
      simRef.current.endDrag(drag.node);
      layoutDirtyRef.current = true;
    } else if (drag.mode === 'node-pending' && drag.node && wasClick) {
      const clickedNode = drag.node;
      selectedIdRef.current = clickedNode.id;
      setInspectedNode({ ...clickedNode });
      setFocusedFilePath(clickedNode.filePath || null);

      // Click-to-expand AST symbols on file nodes, disambiguated cleanly from double-click focus
      const expCount = clickedNode.expandableSymbolCount ?? clickedNode.symbolCount ?? 0;
      if (granularity === 'file' && clickedNode.nodeType === 'file' && expCount > 0) {
        if (clickExpandTimerRef.current) {
          clearTimeout(clickExpandTimerRef.current);
        }
        const nodeIdToToggle = clickedNode.id;
        clickExpandTimerRef.current = setTimeout(() => {
          clickExpandTimerRef.current = null;
          toggleExpandFile(nodeIdToToggle);
        }, 190);
      }
    } else if (drag.mode === 'pan' && wasClick) {
      selectedIdRef.current = null;
      setFocusedFilePath(null);
      if (!hoveredIdRef.current) {
        setInspectedNode(null);
      }
    }

    dragRef.current = {
      mode: 'none',
      node: null,
      pointerId: null,
      startX: 0,
      startY: 0,
      lastX: 0,
      lastY: 0,
      grabOffsetX: 0,
      grabOffsetY: 0,
      moved: 0
    };
    setCanvasCursor(hoveredIdRef.current ? 'pointer' : 'grab');
    wakeLoop();
  };

  const handlePointerLeave = () => {
    if (dragRef.current.mode !== 'none') return;
    if (hoveredIdRef.current !== null) {
      hoveredIdRef.current = null;
      setCanvasCursor('grab');
      if (!selectedIdRef.current) {
        setInspectedNode(null);
      } else if (simRef.current) {
        const sel = simRef.current.nodes.find((n) => n.id === selectedIdRef.current);
        setInspectedNode(sel ? { ...sel } : null);
      }
      wakeLoop();
    }
  };

  const handleDoubleClick = (e) => {
    if (clickExpandTimerRef.current) {
      clearTimeout(clickExpandTimerRef.current);
      clickExpandTimerRef.current = null;
    }
    if (!simRef.current) return;
    const { wx, wy } = getCanvasPointerCoords(e);
    const hit = findNodeAtWorldPoint(
      simRef.current.nodes,
      wx,
      wy,
      cameraRef.current.k,
      displayFlagsRef.current.config.nodeSizeScale
    );
    if (hit) {
      flyToNode(hit, 1.25);
    } else {
      handleFitView();
    }
  };

  const handleCanvasKeyDown = (e) => {
    if (e.key === '+' || e.key === '=') {
      e.preventDefault();
      handleZoomStep(1.22);
    } else if (e.key === '-' || e.key === '_') {
      e.preventDefault();
      handleZoomStep(1 / 1.22);
    } else if (e.key === '0' || e.key.toLowerCase() === 'f') {
      e.preventDefault();
      handleFitView();
    } else if (e.key === 'Escape') {
      selectedIdRef.current = null;
      setInspectedNode(null);
      setFocusedFilePath(null);
      setGraphSearch('');
      wakeLoop();
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      targetCameraRef.current.x += 60;
      wakeLoop();
    } else if (e.key === 'ArrowRight') {
      e.preventDefault();
      targetCameraRef.current.x -= 60;
      wakeLoop();
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      targetCameraRef.current.y += 60;
      wakeLoop();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      targetCameraRef.current.y -= 60;
      wakeLoop();
    }
  };

  const handleGraphSearchKeyDown = (e) => {
    if (e.key === 'Enter' && simRef.current && searchMatchIdsRef.current.size > 0) {
      const firstId = searchMatchIdsRef.current.values().next().value;
      const target = simRef.current.nodes.find((n) => n.id === firstId);
      if (target) flyToNode(target, 1.15);
    } else if (e.key === 'Escape') {
      setGraphSearch('');
    }
  };

  // Click a row in the AST Symbols Archive table -> fly camera to that file/symbol in canvas!
  const handleSymbolRowClick = (sym) => {
    const filePath = (sym.filePath || sym.file_path || '').replace(/\\/g, '/');
    setFocusedFilePath(filePath);
    pendingFlyTargetRef.current = { symId: sym.id, filePath, revealedFilters: false };
    if (viewMode === 'table') {
      setViewMode('split');
      return;
    }
    consumePendingFlyTarget();
  };

  // Trigger full repository re-index (POST /workspace/index) — preserves warm-start SQLite coords!
  const handleTriggerIndex = async () => {
    setIndexing(true);
    setIndexResult(null);

    const result = await triggerWorkspaceIndex();
    setIndexing(false);

    if (result.success) {
      setIndexResult({
        type: 'success',
        message: 'INDEXING COMPLETE',
        detail: `Indexed ${result.data?.symbolCount || 0} AST symbols at ${result.data?.lastIndexedAt || new Date().toISOString()}`
      });
      if (onToast) onToast('Workspace re-indexed');
      fetchSymbols();
      fetchGraph(granularity);
    } else {
      setIndexResult({
        type: 'error',
        message: 'INDEXING REJECTED',
        code: result.error?.code || 'INDEX_FAILED',
        detail: result.error?.detail || 'Workspace indexing failed or no workspace is active.'
      });
      if (onToast) onToast('Indexing error');
    }
  };

  const handleKindChange = (k) => {
    setKindFilter(k);
    fetchSymbols(k, searchFilter);
  };

  const handleSearchChange = (e) => {
    const val = e.target.value;
    setSearchFilter(val);
    fetchSymbols(kindFilter, val);
  };

  const kinds = ['all', 'class', 'function', 'variable', 'import', 'export'];
  const stats = rawGraphData?.stats || {
    fileCount: 0,
    symbolCount: 0,
    nodeCount: 0,
    edgeCount: 0,
    orphanCount: 0
  };
  const showCanvasPanel = viewMode === 'split' || viewMode === 'graph';
  const showTablePanel = viewMode === 'split' || viewMode === 'table';

  return (
    <div className="graph-explorer-surface">
      <h2 className="doc-section-title">SEMANTIC KNOWLEDGE GRAPH EXPLORER</h2>
      <p className="doc-subtitle">
        REPOSITORY INTELLIGENCE ENGINE (RIE) — FORCE-DIRECTED GRAPH &amp; SQLITE AST ARCHIVE
        {activeWorkspace?.name ? ` — ACTIVE: ${activeWorkspace.name.toUpperCase()}` : ''}
      </p>

      {/* =====================================================================
          HERO PANEL: Interactive High-DPI Canvas2D Force Graph (1:1 Obsidian Physics)
          ===================================================================== */}
      {showCanvasPanel && (
        <div className="doc-panel graph-stage-panel">
          <div className="graph-header-bar">
            <div className="graph-stats-strip">
              <span className="doc-label-uppercase">FORCE GRAPH</span>
              <span className="doc-badge-ink">
                {visibleGraph.nodes.length} NODES · {visibleGraph.edges.length} EDGES
              </span>
              <span className="doc-badge-accent">
                {simStatus.sleeping ? (
                  'PHYSICS IDLE · 0% CPU'
                ) : (
                  <>
                    SIM <span style={{ textTransform: 'none' }}>α</span>={simStatus.alpha.toFixed(3)}
                  </>
                )}
              </span>
              <span className="doc-label-uppercase">
                FILES: {stats.fileCount} · ORPHANS: {stats.orphanCount}
              </span>
            </div>

            <div className="graph-btn-group">
              <button
                type="button"
                className={`graph-chip-btn ${viewMode === 'split' ? 'is-active' : ''}`}
                onClick={() => setViewMode('split')}
                title="Show interactive force graph alongside keyboard-accessible archive table"
              >
                GRAPH + TABLE
              </button>
              <button
                type="button"
                className={`graph-chip-btn ${viewMode === 'graph' ? 'is-active' : ''}`}
                onClick={() => setViewMode('graph')}
                title="Expand interactive force graph canvas"
              >
                GRAPH ONLY
              </button>
              <button
                type="button"
                className={`graph-chip-btn ${viewMode === 'table' ? 'is-active' : ''}`}
                onClick={() => setViewMode('table')}
                title="Switch to keyboard-accessible symbol table only"
              >
                TABLE ONLY
              </button>
              <button
                type="button"
                className={`graph-chip-btn ${showPhysicsDrawer ? 'is-accent' : ''}`}
                onClick={() => setShowPhysicsDrawer((v) => !v)}
                aria-expanded={showPhysicsDrawer}
                title="Open Obsidian 1:1 physics & display tuning controls"
              >
                {showPhysicsDrawer ? 'HIDE PHYSICS' : 'PHYSICS & DISPLAY'}
              </button>
            </div>
          </div>

          {/* Search, Granularity & Quick Toggles Toolbar */}
          <div className="graph-toolbar">
            <input
              type="text"
              className="graph-search-input"
              placeholder="Filter & highlight graph nodes (Enter to focus)..."
              value={graphSearch}
              onChange={(e) => setGraphSearch(e.target.value)}
              onKeyDown={handleGraphSearchKeyDown}
              aria-label="Filter graph nodes"
            />

            <div className="graph-btn-group">
              <button
                type="button"
                className={`graph-chip-btn ${granularity === 'file' ? 'is-active' : ''}`}
                onClick={() => setGranularity('file')}
                title="File/module granularity with click-to-expand symbols"
              >
                FILES
              </button>
              <button
                type="button"
                className={`graph-chip-btn ${granularity === 'symbol' ? 'is-active' : ''}`}
                onClick={() => setGranularity('symbol')}
                title="All AST symbols granularity"
              >
                SYMBOLS
              </button>
            </div>

            <div className="graph-btn-group">
              <button
                type="button"
                className={`graph-chip-btn ${showOrphans ? 'is-active' : ''}`}
                onClick={() => setShowOrphans((v) => !v)}
                title="Toggle disconnected orphan files (outer ring)"
              >
                ORPHANS
              </button>
              <button
                type="button"
                className={`graph-chip-btn ${showNonCode ? 'is-active' : ''}`}
                onClick={() => setShowNonCode((v) => !v)}
                title="Toggle non-code files (.md, .json, .css, .html)"
              >
                NON-CODE
              </button>
              <button
                type="button"
                className={`graph-chip-btn ${showArrows ? 'is-active' : ''}`}
                onClick={() => setShowArrows((v) => !v)}
                title="Toggle directional import/dependency arrows"
              >
                ARROWS
              </button>
              <button
                type="button"
                className={`graph-chip-btn ${showLabels ? 'is-active' : ''}`}
                onClick={() => setShowLabels((v) => !v)}
                title="Toggle zoom-LOD node labels"
              >
                LABELS
              </button>
            </div>

            <div className="graph-btn-group">
              <button
                type="button"
                className="graph-chip-btn"
                onClick={handleReheat}
                title="Reheat force simulation"
              >
                REHEAT
              </button>
              {expandedFileIds.size > 0 && (
                <button
                  type="button"
                  className="graph-chip-btn is-accent"
                  onClick={() => setExpandedFileIds(new Set())}
                  title="Collapse all expanded file symbol clusters"
                >
                  COLLAPSE ALL ({expandedFileIds.size})
                </button>
              )}
            </div>
          </div>

          {/* High-DPI Canvas Stage */}
          <div
            ref={stageRef}
            className={`graph-canvas-stage ${viewMode === 'graph' ? 'is-expanded-stage' : ''}`}
          >
            <canvas
              ref={canvasRef}
              className={`graph-canvas-el ${
                canvasCursor === 'pointer'
                  ? 'is-hovering-node'
                  : canvasCursor === 'grabbing'
                    ? 'is-dragging'
                    : ''
              }`}
              tabIndex={0}
              role="application"
              aria-label="Interactive force-directed repository knowledge graph canvas. Use mouse drag to move nodes or pan, wheel to zoom, arrow keys to pan, plus or minus to zoom, F to fit view."
              onPointerDown={handlePointerDown}
              onPointerMove={handlePointerMove}
              onPointerUp={handlePointerUp}
              onPointerCancel={handlePointerUp}
              onPointerLeave={handlePointerLeave}
              onDoubleClick={handleDoubleClick}
              onKeyDown={handleCanvasKeyDown}
            />

            {/* Empty / Loading Overlay */}
            {isLoadingGraph ? (
              <div className="graph-canvas-empty">
                <span className="doc-badge-ink">LOADING GET /workspace/graph</span>
                <div>READING RESOLVED GRAPH NODES &amp; EDGES FROM SQLITE...</div>
              </div>
            ) : graphError ? (
              <div className="graph-canvas-empty">
                <span className="doc-badge-accent">GRAPH LOAD ERROR</span>
                <div>{graphError}</div>
              </div>
            ) : visibleGraph.nodes.length === 0 ? (
              <div className="graph-canvas-empty">
                <span className="doc-badge-ink">EMPTY GRAPH</span>
                <div>
                  NO INDEXED FILES AVAILABLE. OPEN A WORKSPACE OR CLICK &quot;FORCE RE-INDEX&quot; BELOW.
                </div>
              </div>
            ) : null}

            {/* Collapsible Obsidian 1:1 Physics & Display Drawer */}
            {showPhysicsDrawer && (
              <div className="graph-physics-drawer" aria-label="Graph Physics Controls">
                <div className="graph-drawer-header">
                  <span className="doc-label-uppercase" style={{ color: 'var(--ink)' }}>
                    FORCES &amp; DISPLAY
                  </span>
                  <button
                    type="button"
                    className="graph-chip-btn"
                    onClick={() => setShowPhysicsDrawer(false)}
                    aria-label="Close physics panel"
                  >
                    ✕
                  </button>
                </div>

                <div className="graph-drawer-section">PHYSICS (1:1 OBSIDIAN)</div>

                <div className="graph-slider-row">
                  <div className="graph-slider-label">
                    <span>CENTER FORCE</span>
                    <span className="graph-slider-value">{physicsConfig.centerStrength.toFixed(2)}</span>
                  </div>
                  <input
                    type="range"
                    aria-label="Center force"
                    className="graph-range-input"
                    min="0"
                    max="1"
                    step="0.02"
                    value={physicsConfig.centerStrength}
                    onChange={(e) => handlePhysicsSlider('centerStrength', e.target.value)}
                  />
                </div>

                <div className="graph-slider-row">
                  <div className="graph-slider-label">
                    <span>REPEL FORCE</span>
                    <span className="graph-slider-value">{physicsConfig.repelStrength.toFixed(1)}</span>
                  </div>
                  <input
                    type="range"
                    aria-label="Repel force"
                    className="graph-range-input"
                    min="0"
                    max="20"
                    step="0.5"
                    value={physicsConfig.repelStrength}
                    onChange={(e) => handlePhysicsSlider('repelStrength', e.target.value)}
                  />
                </div>

                <div className="graph-slider-row">
                  <div className="graph-slider-label">
                    <span>LINK FORCE</span>
                    <span className="graph-slider-value">{physicsConfig.linkStrength.toFixed(2)}</span>
                  </div>
                  <input
                    type="range"
                    aria-label="Link force"
                    className="graph-range-input"
                    min="0"
                    max="1"
                    step="0.05"
                    value={physicsConfig.linkStrength}
                    onChange={(e) => handlePhysicsSlider('linkStrength', e.target.value)}
                  />
                </div>

                <div className="graph-slider-row">
                  <div className="graph-slider-label">
                    <span>LINK DISTANCE</span>
                    <span className="graph-slider-value">{Math.round(physicsConfig.linkDistance)}</span>
                  </div>
                  <input
                    type="range"
                    aria-label="Link distance"
                    className="graph-range-input"
                    min="30"
                    max="500"
                    step="10"
                    value={physicsConfig.linkDistance}
                    onChange={(e) => handlePhysicsSlider('linkDistance', e.target.value)}
                  />
                </div>

                <div className="graph-drawer-section">DISPLAY LOD</div>

                <div className="graph-slider-row">
                  <div className="graph-slider-label">
                    <span>TEXT FADE THRESHOLD</span>
                    <span className="graph-slider-value">{physicsConfig.textFadeThreshold.toFixed(2)}</span>
                  </div>
                  <input
                    type="range"
                    aria-label="Text fade threshold"
                    className="graph-range-input"
                    min="0.2"
                    max="2.5"
                    step="0.05"
                    value={physicsConfig.textFadeThreshold}
                    onChange={(e) => handlePhysicsSlider('textFadeThreshold', e.target.value)}
                  />
                </div>

                <div className="graph-slider-row">
                  <div className="graph-slider-label">
                    <span>NODE SIZE SCALE</span>
                    <span className="graph-slider-value">{physicsConfig.nodeSizeScale.toFixed(2)}x</span>
                  </div>
                  <input
                    type="range"
                    aria-label="Node size scale"
                    className="graph-range-input"
                    min="0.5"
                    max="2.0"
                    step="0.05"
                    value={physicsConfig.nodeSizeScale}
                    onChange={(e) => handlePhysicsSlider('nodeSizeScale', e.target.value)}
                  />
                </div>

                <div style={{ display: 'flex', gap: '8px', marginTop: '10px' }}>
                  <button
                    type="button"
                    className="graph-chip-btn"
                    style={{ flex: 1 }}
                    onClick={handleResetPhysics}
                  >
                    RESET
                  </button>
                  <button
                    type="button"
                    className="graph-chip-btn is-active"
                    style={{ flex: 1 }}
                    onClick={handleSaveLayoutNow}
                  >
                    SAVE LAYOUT
                  </button>
                </div>
              </div>
            )}

            {/* Archival Corner Legend */}
            <div className="graph-legend-overlay" aria-hidden="true">
              <span className="graph-legend-item">
                <span className="graph-legend-swatch swatch-code" /> CODE
              </span>
              <span className="graph-legend-item">
                <span className="graph-legend-swatch swatch-doc" /> DOC
              </span>
              <span className="graph-legend-item">
                <span className="graph-legend-swatch swatch-config" /> CONFIG/CSS
              </span>
              <span className="graph-legend-item">
                <span className="graph-legend-swatch swatch-orphan" /> ORPHAN
              </span>
              <span className="graph-legend-item">
                <span className="graph-legend-swatch swatch-accent" /> FOCUS/EXPANDED
              </span>
            </div>

            {/* Bottom-Right Zoom Controls */}
            <div className="graph-zoom-controls">
              <span className="graph-zoom-readout">{zoomPercent}%</span>
              <button
                type="button"
                className="graph-zoom-btn"
                onClick={() => handleZoomStep(1.25)}
                title="Zoom in (+)"
                aria-label="Zoom in"
              >
                +
              </button>
              <button
                type="button"
                className="graph-zoom-btn"
                onClick={() => handleZoomStep(1 / 1.25)}
                title="Zoom out (-)"
                aria-label="Zoom out"
              >
                −
              </button>
              <button
                type="button"
                className="graph-zoom-btn"
                onClick={handleFitView}
                title="Fit entire graph in view (F)"
              >
                FIT
              </button>
            </div>
          </div>

          {/* Node Inspector Bar */}
          <div className="graph-inspector-bar">
            {inspectedNode ? (
              <>
                <div className="graph-inspector-meta">
                  <span className="doc-badge-accent">
                    {(inspectedNode.nodeType === 'symbol'
                      ? inspectedNode.kind
                      : inspectedNode.fileType || 'file'
                    ).toUpperCase()}
                  </span>
                  <strong style={{ color: 'var(--ink)' }}>{inspectedNode.label}</strong>
                  <span style={{ color: 'var(--muted)' }}>{inspectedNode.filePath}</span>
                  <span className="doc-badge-ink">
                    DEG {inspectedNode.degree || 0} (IN {inspectedNode.inDegree || 0} / OUT {inspectedNode.outDegree || 0})
                  </span>
                  {inspectedNode.nodeType === 'file' && (() => {
                    const symCnt = inspectedNode.expandableSymbolCount ?? inspectedNode.symbolCount ?? 0;
                    return (
                      <span style={{ color: 'var(--muted)' }}>
                        {symCnt} {symCnt === 1 ? 'SYMBOL' : 'SYMBOLS'}
                      </span>
                    );
                  })()}
                </div>

                <div className="graph-btn-group">
                  {granularity === 'file' &&
                    inspectedNode.nodeType === 'file' &&
                    (inspectedNode.expandableSymbolCount ?? inspectedNode.symbolCount ?? 0) > 0 && (() => {
                      const symCnt = inspectedNode.expandableSymbolCount ?? inspectedNode.symbolCount;
                      return (
                        <button
                          type="button"
                          className="graph-chip-btn is-active"
                          onClick={() => toggleExpandFile(inspectedNode.id)}
                        >
                          {expandedFileIds.has(inspectedNode.id)
                            ? 'COLLAPSE SYMBOLS'
                            : `EXPAND ${symCnt} ${symCnt === 1 ? 'SYMBOL' : 'SYMBOLS'}`}
                        </button>
                      );
                    })()}
                  <button
                    type="button"
                    className="graph-chip-btn"
                    onClick={() => {
                      const pathQuery = inspectedNode.filePath || inspectedNode.label || '';
                      setSearchFilter(pathQuery);
                      fetchSymbols(kindFilter, pathQuery);
                      if (viewMode === 'graph') setViewMode('split');
                    }}
                  >
                    FILTER TABLE
                  </button>
                </div>
              </>
            ) : (
              <div style={{ color: 'var(--muted)' }}>
                Click a file node to expand AST symbols · Drag nodes to reheat physics · Scroll to zoom to cursor · Double-click to focus
              </div>
            )}
          </div>
        </div>
      )}

      {/* =====================================================================
          SECOND PANEL: Keyboard-Accessible Persisted AST Symbols Archive Table
          ===================================================================== */}
      {showTablePanel && (
        <div className="doc-panel">
          <div className="doc-panel-header">
            <div>
              <span className="doc-label-uppercase">PERSISTED AST SYMBOLS </span>
              <span style={{ fontWeight: 'bold', color: 'var(--ink)' }}>
                ({totalSymbols} RECORD{totalSymbols === 1 ? '' : 'S'})
              </span>
            </div>
            <div style={{ display: 'flex', gap: '8px', alignItems: 'center', flexWrap: 'wrap' }}>
              {viewMode === 'table' && (
                <button
                  type="button"
                  className="graph-chip-btn is-active"
                  onClick={() => setViewMode('split')}
                >
                  SHOW FORCE GRAPH
                </button>
              )}
              <span className="doc-badge-accent">SQLITE PERSISTED</span>
              <span className="doc-badge-ink">GET /workspace/symbols</span>
            </div>
          </div>

          {/* Search & Kind Filters */}
          <div style={{ display: 'flex', gap: '12px', flexWrap: 'wrap', marginBottom: '16px', alignItems: 'center' }}>
            <input
              type="text"
              className="doc-search-input"
              placeholder="Search symbols or paths (Ctrl+F accessible)..."
              value={searchFilter}
              onChange={handleSearchChange}
              style={{
                flex: '1',
                minWidth: '220px',
                padding: '8px 12px',
                background: 'var(--paper)',
                color: 'var(--ink)',
                border: '2px solid var(--ink)',
                fontFamily: "'Courier New', ui-monospace, monospace",
                fontSize: '13px',
                textTransform: 'none'
              }}
            />

            <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
              {kinds.map((k) => (
                <button
                  key={k}
                  type="button"
                  className={`doc-btn-secondary ${kindFilter === k ? 'active-kind' : ''}`}
                  onClick={() => handleKindChange(k)}
                  style={{
                    padding: '4px 10px',
                    fontSize: '11px',
                    backgroundColor: kindFilter === k ? 'var(--ink)' : 'var(--paper)',
                    color: kindFilter === k ? 'var(--paper)' : 'var(--ink)',
                    borderColor: 'var(--ink)'
                  }}
                >
                  {k.toUpperCase()}
                </button>
              ))}
            </div>
          </div>

          {/* Symbols Table */}
          <div style={{ overflowX: 'auto', border: '2px solid var(--ink)', background: 'var(--paper)', maxHeight: '360px', overflowY: 'auto' }}>
            {isLoadingSymbols ? (
              <div style={{ padding: '24px', textAlign: 'center', color: 'var(--muted)' }}>
                LOADING PERSISTED SYMBOLS FROM SQLITE...
              </div>
            ) : symbols.length > 0 ? (
              <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px', textAlign: 'left' }}>
                <thead>
                  <tr style={{ background: 'var(--paper-dim)', borderBottom: '2px solid var(--ink)' }}>
                    <th style={{ padding: '8px 12px', borderRight: '1px solid var(--ink)', width: '25%' }}>SYMBOL NAME</th>
                    <th style={{ padding: '8px 12px', borderRight: '1px solid var(--ink)', width: '15%' }}>KIND</th>
                    <th style={{ padding: '8px 12px', borderRight: '1px solid var(--ink)', width: '35%' }}>FILE PATH</th>
                    <th style={{ padding: '8px 12px', width: '25%' }}>DEPENDS ON</th>
                  </tr>
                </thead>
                <tbody>
                  {symbols.map((sym, idx) => {
                    const fpath = sym.filePath || sym.file_path;
                    const deps = sym.dependsOn || sym.depends_on;
                    const isFocused = focusedFilePath && fpath === focusedFilePath;
                    return (
                      <tr
                        key={sym.id || idx}
                        className={`graph-table-row-clickable ${isFocused ? 'is-focused-row' : ''}`}
                        style={{ borderBottom: '1px solid var(--paper-dim)' }}
                        onClick={() => handleSymbolRowClick(sym)}
                        title="Click to focus this file/symbol on the force graph"
                      >
                        <td style={{ padding: '8px 12px', fontWeight: 'bold', borderRight: '1px solid var(--paper-dim)', wordBreak: 'break-all' }}>
                          {sym.name}
                        </td>
                        <td style={{ padding: '8px 12px', borderRight: '1px solid var(--paper-dim)' }}>
                          <span className="doc-badge-accent" style={{ fontSize: '10px', padding: '2px 6px' }}>
                            {(sym.kind || 'unknown').toUpperCase()}
                          </span>
                        </td>
                        <td style={{ padding: '8px 12px', borderRight: '1px solid var(--paper-dim)', color: 'var(--muted)', wordBreak: 'break-all' }}>
                          {fpath}
                        </td>
                        <td style={{ padding: '8px 12px', color: 'var(--muted)', wordBreak: 'break-all' }}>
                          {Array.isArray(deps) && deps.length > 0 ? deps.join(', ') : '—'}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            ) : (
              <div style={{ padding: '32px 24px', textAlign: 'center', color: 'var(--muted)' }}>
                NO SYMBOLS FOUND MATCHING FILTER. CLICK &quot;FORCE RE-INDEX&quot; BELOW TO SCAN REPOSITORY.
              </div>
            )}
          </div>

          <div className="doc-actions-row">
            <button
              type="button"
              className="doc-btn-primary"
              onClick={handleTriggerIndex}
              disabled={indexing}
              title="Triggers full repository AST re-index via POST /workspace/index"
            >
              {indexing ? 'INDEXING REPO...' : 'FORCE RE-INDEX (POST /workspace/index)'}
            </button>
          </div>

          {/* Status result */}
          {indexResult && indexResult.type === 'error' && (
            <div className="doc-error-panel" role="alert">
              <div className="doc-error-title">
                ⚠ {indexResult.message} [{indexResult.code}]
              </div>
              <div>{indexResult.detail}</div>
            </div>
          )}

          {indexResult && indexResult.type === 'success' && (
            <div className="doc-success-panel" role="status">
              <div className="doc-success-title">✓ {indexResult.message}</div>
              <div>{indexResult.detail}</div>
            </div>
          )}
        </div>
      )}

      {/* Graph & SymbolNode Spec Sheet */}
      <div className="doc-panel">
        <div className="doc-panel-header">
          <span className="doc-label-uppercase">GRAPH CONTRACT &amp; SPEC.MD §9 — SYMBOLNODE</span>
          <span className="doc-badge-ink">GET /workspace/graph</span>
        </div>

        <div className="graph-spec-sheet">
          <div className="graph-spec-row">
            <span className="graph-spec-key">GET /workspace/graph</span>
            <span className="graph-spec-val">{'{ nodes, edges, symbolEdges, stats }'} — file/symbol granularity with persisted (x, y) warm-start</span>
          </div>
          <div className="graph-spec-row">
            <span className="graph-spec-key">POST /workspace/graph/layout</span>
            <span className="graph-spec-val">Persists settled node (x, y) coordinates into SQLite graph_layout table</span>
          </div>
          <div className="graph-spec-row">
            <span className="graph-spec-key">SymbolNode.id</span>
            <span className="graph-spec-val">string (deterministic path-scoped symbol identifier)</span>
          </div>
          <div className="graph-spec-row">
            <span className="graph-spec-key">SymbolNode.kind</span>
            <span className="graph-spec-val">&quot;class&quot; | &quot;function&quot; | &quot;variable&quot; | &quot;import&quot; | &quot;export&quot;</span>
          </div>
          <div className="graph-spec-row">
            <span className="graph-spec-key">SymbolNode.dependsOn</span>
            <span className="graph-spec-val">string[] (import/path-scoped resolved SymbolNode IDs)</span>
          </div>
        </div>
      </div>
    </div>
  );
}
