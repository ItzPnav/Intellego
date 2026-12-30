import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  GOLDEN_ANGLE,
  OBSIDIAN_ALPHA_MIN,
  OBSIDIAN_DRAG_ALPHA_TARGET,
  computePhyllotaxisPosition,
  computeNodeRadius,
  computeFitCamera,
  createObsidianSimulation,
  buildAdjacencyMap,
  worldToScreen,
  screenToWorld,
  computeZoomToCursorTarget
} from './src/utils/graphPhysics.js';
import {
  parseUnifiedDiffHunks,
  reconstructContentFromHunks,
  applyEdit
} from './src/services/toolRuntime.js';
import {
  getEngineRuntimeInfo,
  getEngineBaseUrl,
  getWsStreamUrl,
  normalizeApiResponseError
} from './src/services/agentRuntime.js';
import { generateChatTitle } from './src/services/workspaceService.js';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const requireApp = createRequire(path.join(__dirname, 'package.json'));
const esbuild = requireApp('esbuild');
const React = requireApp('react');
const ReactDOMServer = requireApp('react-dom/server');

async function loadMarkdownRenderer() {
  const jsxPath = path.join(__dirname, 'src', 'components', 'MarkdownRenderer.jsx');
  const source = fs.readFileSync(jsxPath, 'utf-8');
  const result = await esbuild.transform(source, {
    loader: 'jsx',
    format: 'cjs',
    target: 'node20',
    sourcefile: jsxPath
  });
  const mod = { exports: {} };
  const fn = new Function('require', 'module', 'exports', result.code);
  fn(requireApp, mod, mod.exports);
  return mod.exports.default;
}

const MarkdownRenderer = await loadMarkdownRenderer();

function renderMd(content) {
  return ReactDOMServer.renderToStaticMarkup(React.createElement(MarkdownRenderer, { content }));
}

function assertAllFinite(nodes, label) {
  for (const n of nodes) {
    assert.ok(Number.isFinite(n.x) && Number.isFinite(n.y), `${label}: non-finite pos for ${n.id}`);
    assert.ok(Number.isFinite(n.vx) && Number.isFinite(n.vy), `${label}: non-finite vel for ${n.id}`);
  }
}

// ============================================================================
// 1. graphPhysics.js (8 tests)
// ============================================================================

test('physics: phyllotaxis placement produces finite golden-angle spiral for 0..199', () => {
  let prevR = -1;
  for (let i = 0; i < 200; i += 1) {
    const p = computePhyllotaxisPosition(i);
    assert.ok(Number.isFinite(p.x) && Number.isFinite(p.y));
    const r = Math.hypot(p.x, p.y);
    assert.ok(r > prevR, `Radius must strictly increase at index ${i}`);
    const expectedAngle = (i * GOLDEN_ANGLE) % (2 * Math.PI);
    const actualAngle = (Math.atan2(p.y, p.x) + 2 * Math.PI) % (2 * Math.PI);
    const diff = Math.min(Math.abs(actualAngle - expectedAngle), 2 * Math.PI - Math.abs(actualAngle - expectedAngle));
    assert.ok(diff < 1e-6, `Angle drift at index ${i}: ${diff}`);
    prevR = r;
  }
});

test('physics: Barnes-Hut repulsion + radial gravity + links cool to sleep in ~300 ticks', () => {
  const nodes = Array.from({ length: 20 }, (_, i) => ({
    id: `n${i}`,
    nodeType: 'file',
    fileType: 'code',
    degree: 0
  }));
  const edges = [];
  for (let i = 1; i < 20; i += 1) {
    edges.push({ id: `e${i}`, source: 'n0', target: `n${i}` });
  }
  const sim = createObsidianSimulation(nodes, edges);
  assert.equal(sim.isSleeping(), false);
  let ticks = 0;
  while (!sim.isSleeping() && ticks < 400) {
    sim.tick(1);
    ticks += 1;
  }
  assert.equal(sim.isSleeping(), true);
  assert.ok(ticks >= 295 && ticks <= 305, `Expected ~300 ticks, got ${ticks}`);
  assert.ok(sim.getAlpha() < OBSIDIAN_ALPHA_MIN);
  assertAllFinite(sim.nodes, 'cooling-20');
});

test('physics: orphan outer-halo radius exceeds connected hub cluster radius', () => {
  const nodes = [
    ...Array.from({ length: 16 }, (_, i) => ({ id: `c${i}`, nodeType: 'file', fileType: 'code' })),
    ...Array.from({ length: 16 }, (_, i) => ({ id: `o${i}`, nodeType: 'file', fileType: 'doc' }))
  ];
  const edges = Array.from({ length: 15 }, (_, i) => ({
    id: `e${i}`,
    source: 'c0',
    target: `c${i + 1}`
  }));
  const sim = createObsidianSimulation(nodes, edges);
  for (let t = 0; t < 310; t += 1) sim.tick(1);
  const hubRadius = Math.hypot(sim.nodes[0].x, sim.nodes[0].y);
  const meanConn = sim.nodes.slice(0, 16).reduce((s, n) => s + Math.hypot(n.x, n.y), 0) / 16;
  const meanOrph = sim.nodes.slice(16).reduce((s, n) => s + Math.hypot(n.x, n.y), 0) / 16;
  assert.ok(meanOrph > meanConn * 1.4, `orphan=${meanOrph.toFixed(1)} vs conn=${meanConn.toFixed(1)}`);
  assert.ok(meanOrph > hubRadius, `orphan=${meanOrph.toFixed(1)} vs hub=${hubRadius.toFixed(1)}`);
});

test('physics: drag begin/move/end pins fx/fy, reheats alphaTarget, and unpins cleanly', () => {
  const sim = createObsidianSimulation(
    [{ id: 'a', nodeType: 'file' }, { id: 'b', nodeType: 'file' }],
    [{ id: 'ab', source: 'a', target: 'b' }]
  );
  for (let t = 0; t < 310; t += 1) sim.tick(1);
  assert.equal(sim.isSleeping(), true);

  const nodeA = sim.nodes[0];
  sim.beginDrag(nodeA, 40, -25);
  assert.equal(nodeA.fx, 40);
  assert.equal(nodeA.fy, -25);
  assert.equal(sim.getAlphaTarget(), OBSIDIAN_DRAG_ALPHA_TARGET);
  assert.equal(sim.isSleeping(), false);

  sim.moveDrag(nodeA, 120, 75);
  sim.tick(1);
  assert.equal(nodeA.x, 120);
  assert.equal(nodeA.y, 75);

  sim.endDrag(nodeA);
  assert.equal(nodeA.fx, null);
  assert.equal(nodeA.fy, null);
  assert.equal(sim.getAlphaTarget(), 0);
});

test('physics: 0-node empty graph simulation handles ticks and snapshots safely', () => {
  const sim = createObsidianSimulation([], []);
  assert.equal(sim.nodes.length, 0);
  sim.tick(5);
  assert.deepEqual(sim.snapshotPositions(), []);
  const fit = computeFitCamera([], 800, 600);
  assert.ok(Number.isFinite(fit.k) && fit.k > 0);
});

test('physics: 1-node graph remains centered and finite', () => {
  const sim = createObsidianSimulation([{ id: 'solo', nodeType: 'file' }], []);
  for (let t = 0; t < 120; t += 1) sim.tick(1);
  assertAllFinite(sim.nodes, 'solo');
  assert.ok(Math.hypot(sim.nodes[0].x, sim.nodes[0].y) < 50);
});

test('physics: self-loop edge does not introduce NaN or blow up velocity', () => {
  const nodes = [{ id: 'self', nodeType: 'file' }, { id: 'peer', nodeType: 'file' }];
  const edges = [
    { id: 'loop', source: 'self', target: 'self' },
    { id: 'link', source: 'self', target: 'peer' }
  ];
  const adj = buildAdjacencyMap(edges);
  assert.ok(adj.has('self'));
  const sim = createObsidianSimulation(nodes, edges);
  for (let t = 0; t < 100; t += 1) sim.tick(1);
  assertAllFinite(sim.nodes, 'self-loop');
  assert.ok(computeNodeRadius(sim.nodes[0]) > 0);
});

test('physics: 300-node stress simulation stays finite and camera round-trips accurately', () => {
  const nodes = Array.from({ length: 300 }, (_, i) => ({
    id: `file::m${i}.py`,
    nodeType: 'file',
    fileType: i % 5 === 0 ? 'doc' : 'code'
  }));
  const edges = [];
  for (let i = 1; i < 240; i += 1) {
    edges.push({ id: `e${i}`, source: `file::m${i % 12}.py`, target: `file::m${i}.py` });
  }
  const sim = createObsidianSimulation(nodes, edges);
  for (let t = 0; t < 40; t += 1) sim.tick(1);
  assertAllFinite(sim.nodes, 'stress-300');
  const fit = computeFitCamera(sim.nodes, 1280, 720);
  const w = screenToWorld(640, 360, fit);
  const s = worldToScreen(w.x, w.y, fit);
  assert.ok(Math.abs(s.x - 640) < 1e-6 && Math.abs(s.y - 360) < 1e-6);
  const z = computeZoomToCursorTarget(fit, 320, 180, 1.4);
  const wAfter = screenToWorld(320, 180, z);
  const wBefore = screenToWorld(320, 180, fit);
  assert.ok(Math.abs(wAfter.x - wBefore.x) < 1e-6 && Math.abs(wAfter.y - wBefore.y) < 1e-6);
});

// ============================================================================
// 2. toolRuntime.js hunk reconstruction (6 tests, incl. all 2^4 = 16 bitmasks)
// ============================================================================

test('hunks: all 2^4 = 16 inclusion/rejection permutations reconstruct exact line-by-line content', () => {
  const origLines = Array.from({ length: 40 }, (_, i) => `orig_${String(i + 1).padStart(2, '0')}`);
  const hunkDefs = [
    { idx: 1, oldLine: 'orig_02', newLine: 'NEW_02' },
    { idx: 11, oldLine: 'orig_12', newLine: 'NEW_12' },
    { idx: 21, oldLine: 'orig_22', newLine: 'NEW_22' },
    { idx: 31, oldLine: 'orig_32', newLine: 'NEW_32' }
  ];
  const propLines = [...origLines];
  for (const h of hunkDefs) propLines[h.idx] = h.newLine;
  const proposed = propLines.join('\n') + '\n';

  const diffLines = ['--- a/four.txt', '+++ b/four.txt'];
  for (const h of hunkDefs) {
    const start = h.idx; // 1-based line before modified line (since idx is 0-based)
    diffLines.push(`@@ -${start},3 +${start},3 @@`);
    diffLines.push(` ${origLines[h.idx - 1]}`);
    diffLines.push(`-${h.oldLine}`);
    diffLines.push(`+${h.newLine}`);
    diffLines.push(` ${origLines[h.idx + 1]}`);
  }

  const parsed = parseUnifiedDiffHunks(diffLines.join('\n'));
  assert.equal(parsed.hunks.length, 4);

  for (let mask = 0; mask < 16; mask += 1) {
    const accepted = [];
    const expectedLines = [...origLines];
    for (let bit = 0; bit < 4; bit += 1) {
      if ((mask & (1 << bit)) !== 0) {
        accepted.push(bit);
        expectedLines[hunkDefs[bit].idx] = hunkDefs[bit].newLine;
      }
    }
    const actual = reconstructContentFromHunks(proposed, parsed.hunks, accepted);
    assert.equal(
      actual,
      expectedLines.join('\n') + '\n',
      `Bitmask 0b${mask.toString(2).padStart(4, '0')} mismatch`
    );
  }
});

test('hunks: preserves CRLF and LF line endings and trailing newline status', () => {
  const diff = [
    '--- a/crlf.txt',
    '+++ b/crlf.txt',
    '@@ -1,3 +1,3 @@',
    ' keep1',
    '-old',
    '+new',
    ' keep2'
  ].join('\r\n');
  const parsed = parseUnifiedDiffHunks(diff);
  assert.equal(
    reconstructContentFromHunks('keep1\r\nnew\r\nkeep2\r\n', parsed.hunks, []),
    'keep1\r\nold\r\nkeep2\r\n'
  );
  assert.equal(
    reconstructContentFromHunks('keep1\nnew\nkeep2', parsed.hunks, []),
    'keep1\nold\nkeep2'
  );
});

test('hunks: pure-create hunk (@@ -0,0 +1,N @@) accepted vs rejected', () => {
  const diff = '--- a/new.py\n+++ b/new.py\n@@ -0,0 +1,3 @@\n+a = 1\n+b = 2\n+c = 3\n';
  const parsed = parseUnifiedDiffHunks(diff);
  assert.equal(parsed.hunks[0].oldStart, 0);
  assert.equal(parsed.hunks[0].oldCount, 0);
  assert.equal(reconstructContentFromHunks('a = 1\nb = 2\nc = 3\n', parsed.hunks, [0]), 'a = 1\nb = 2\nc = 3\n');
  assert.equal(reconstructContentFromHunks('a = 1\nb = 2\nc = 3\n', parsed.hunks, []), '');
});

test('hunks: pure-delete hunk (@@ -1,K +0,0 @@) restores deleted lines when rejected', () => {
  const diff = '--- a/del.py\n+++ b/del.py\n@@ -1,3 +0,0 @@\n-line1\n-line2\n-line3\n';
  const parsed = parseUnifiedDiffHunks(diff);
  assert.equal(parsed.hunks[0].newCount, 0);
  assert.equal(reconstructContentFromHunks('', parsed.hunks, [0]), '');
  assert.equal(reconstructContentFromHunks('', parsed.hunks, []), 'line1\nline2\nline3');
});

test('hunks: misaligned hunk and non-string proposedContent throw explicit errors', () => {
  const diff = '--- a/x.txt\n+++ b/x.txt\n@@ -1,2 +1,2 @@\n-a\n+b\n c\n';
  const parsed = parseUnifiedDiffHunks(diff);
  assert.throws(() => reconstructContentFromHunks('CORRUPT\nc\n', parsed.hunks, []), /does not align/);
  assert.throws(() => reconstructContentFromHunks(null, parsed.hunks, []), /proposedContent/);
});

test('toolRuntime: applyEdit rejects empty, null, and non-string preview IDs locally', async () => {
  for (const bad of ['', null, undefined, 123, {}]) {
    const res = await applyEdit(bad);
    assert.equal(res.success, false);
    assert.equal(res.error.code, 'INVALID_PREVIEW_ID');
  }
});

// ============================================================================
// 3. MarkdownRenderer.jsx SSR + XSS tests (6 tests)
// ============================================================================

test('markdown: renders headings, bold, italic, and inline code', () => {
  const html = renderMd('# Title\n\n## Sub\n\n### Small\n\n**bold** *ital* `code`');
  assert.match(html, /<h2 class="ai-heading-1">Title<\/h2>/);
  assert.match(html, /<h3 class="ai-heading-2">Sub<\/h3>/);
  assert.match(html, /<h4 class="ai-heading-3">Small<\/h4>/);
  assert.match(html, /<strong>bold<\/strong>/);
  assert.match(html, /<em>ital<\/em>/);
  assert.match(html, /<code class="ai-inline-code">code<\/code>/);
});

test('markdown: renders language-tagged fenced code blocks cleanly', () => {
  const html = renderMd('```python\ndef add(a, b):\n    return a + b\n```');
  assert.match(html, /<span class="ai-code-lang">python<\/span>/);
  assert.match(html, /<pre class="ai-code-block"><code>def add\(a, b\):/);
});

test('markdown: renders safe http, https, mailto, and relative links', () => {
  const html = renderMd('[Docs](https://example.com) [HTTP](http://127.0.0.1:8000) [Mail](mailto:a@b.com) [Local](./a.md)');
  assert.match(html, /href="https:\/\/example\.com"/);
  assert.match(html, /href="http:\/\/127\.0\.0\.1:8000"/);
  assert.match(html, /href="mailto:a@b\.com"/);
  assert.match(html, /href="\.\/a\.md"/);
});

test('markdown XSS: escapes <script>alert(1)</script> in paragraphs and code blocks', () => {
  const html = renderMd('hi <script>alert(1)</script>\n\n```html\n<script>alert(1)</script>\n```');
  assert.ok(!html.includes('<script>'), 'raw <script> tag must never appear');
  assert.ok(html.includes('&lt;script&gt;alert(1)&lt;/script&gt;'));
});

test('markdown XSS: escapes <img src=x onerror=alert(1)> payload', () => {
  const html = renderMd('<img src=x onerror=alert(1)>');
  assert.ok(!html.includes('<img'), 'raw <img> tag must never appear');
  assert.ok(html.includes('&lt;img src=x onerror=alert(1)&gt;'));
});

test('markdown XSS: strips javascript:, data:, vbscript:, control-char, and // links', () => {
  const payloads = [
    '[bad1](javascript:alert(1))',
    '[bad2](JaVaScRiPt:alert(1))',
    '[bad3](java\tscript:alert(1))',
    '[bad4](data:text/html,<script>alert(1)</script>)',
    '[bad5](vbscript:msgbox(1))',
    '[bad6](//evil.example/x)'
  ];
  const html = renderMd(payloads.join(' '));
  assert.ok(!html.includes('href='), `unsafe link rendered href in: ${html}`);
  assert.ok(!html.includes('<script>'));
  for (let i = 1; i <= 6; i += 1) {
    assert.ok(html.includes(`bad${i}`), `label bad${i} should remain as escaped text`);
  }
});

// ============================================================================
// 4. Loopback enforcement, error normalization & session titles (6 tests)
// ============================================================================

test('loopback: rejects non-loopback overrides and normalizes localhost -> 127.0.0.1', async () => {
  const prevWindow = globalThis.window;
  try {
    for (const bad of ['https://evil.com', 'http://192.168.1.9:8000', 'ftp://127.0.0.1:8000', 'not-a-url']) {
      globalThis.window = { __INTELLEGO_ENGINE_URL__: bad };
      assert.equal(await getEngineBaseUrl(), 'http://127.0.0.1:8000', `Must reject ${bad}`);
      assert.equal(await getWsStreamUrl(), 'ws://127.0.0.1:8000/chat/stream');
    }
    globalThis.window = { __INTELLEGO_ENGINE_URL__: 'http://localhost:45901' };
    const info = await getEngineRuntimeInfo();
    assert.equal(info.host, '127.0.0.1');
    assert.equal(info.port, 45901);
    assert.equal(info.baseUrl, 'http://127.0.0.1:45901');
  } finally {
    if (prevWindow === undefined) delete globalThis.window;
    else globalThis.window = prevWindow;
  }
});

test('loopback: electronAPI returning non-loopback host is coerced to 127.0.0.1', async () => {
  const prevWindow = globalThis.window;
  try {
    globalThis.window = {
      electronAPI: {
        getEngineConfig: async () => ({ status: 'ready', host: '0.0.0.0', port: 45902 })
      }
    };
    assert.equal(await getEngineBaseUrl(), 'http://127.0.0.1:45902');
  } finally {
    if (prevWindow === undefined) delete globalThis.window;
    else globalThis.window = prevWindow;
  }
});

test('error normalization: preserves HTTP 400/403/404/500 structured envelopes', () => {
  for (const status of [400, 403, 404, 500]) {
    const raw = {
      success: false,
      message: `HTTP ${status} failure`,
      error: { code: `ERR_${status}`, detail: `Detail for ${status}` }
    };
    const out = normalizeApiResponseError(raw, 'fallback');
    assert.equal(out.success, false);
    assert.equal(out.message, `HTTP ${status} failure`);
    assert.equal(out.error.code, `ERR_${status}`);
    assert.equal(out.error.detail, `Detail for ${status}`);
  }
});

test('error normalization: wraps plain Error and string without leaking stack traces', () => {
  const fromErr = normalizeApiResponseError(new Error('Connection refused'), 'Engine offline');
  assert.equal(fromErr.success, false);
  assert.ok(fromErr.error.detail.includes('Connection refused'));
  assert.equal(fromErr.stack, undefined);

  const fromStr = normalizeApiResponseError('boom', 'Engine offline');
  assert.equal(fromStr.success, false);
  assert.ok(typeof fromStr.message === 'string' && fromStr.message.length > 0);
});

test('session titles: handles empty, non-string, stop-word-only, and punctuation-heavy inputs', async () => {
  assert.equal(await generateChatTitle(''), 'New chat');
  assert.equal(await generateChatTitle(null), 'New chat');
  assert.equal(await generateChatTitle('!!! ???'), 'New chat');
  assert.equal(await generateChatTitle('how can you help me'), 'How Can You Help');
  assert.equal(await generateChatTitle('refactor auth middleware tokens urgently'), 'Refactor Auth Middleware Tokens');
});

test('markdown: returns null for empty/null content', () => {
  assert.equal(renderMd(''), '');
  assert.equal(renderMd(null), '');
});
