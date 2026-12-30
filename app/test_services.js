import test from 'node:test';
import assert from 'node:assert';

// Mock localStorage for Node environment
const store = {};
global.localStorage = {
  getItem: (key) => store[key] || null,
  setItem: (key, val) => { store[key] = String(val); },
  removeItem: (key) => { delete store[key]; },
  clear: () => { Object.keys(store).forEach(k => delete store[k]); }
};

import {
  generateChatTitle,
  getSavedWorkspaces,
  saveWorkspaceToList,
  getSavedActiveWorkspace,
  setSavedActiveWorkspace,
  removeSavedWorkspace,
  addProjectChat,
  updateProjectChat,
  deleteProjectChat,
  moveChatToProject,
  getSessionHistory,
  getWorkspaceStatus,
  getGitBranches,
  getGitLog,
  getGitBlame,
  createGitBranch,
  checkoutGitBranch,
  getGitStashes,
  stashGitChanges,
  popGitStash,
  generateDocsPreview
} from './src/services/workspaceService.js';

import {
  ENGINE_HOST,
  ENGINE_PORT,
  ENGINE_BASE_URL,
  WS_STREAM_URL,
  HTTP_STREAM_URL,
  getEngineRuntimeInfo,
  getEngineBaseUrl,
  getWsStreamUrl,
  streamChatMessage,
  normalizeApiResponseError
} from './src/services/agentRuntime.js';

test('generateChatTitle handles various inputs', async () => {
  assert.strictEqual(await generateChatTitle(''), 'New chat');
  assert.strictEqual(await generateChatTitle(null), 'New chat');
  assert.strictEqual(await generateChatTitle('???!!!'), 'New chat');
  assert.strictEqual(await generateChatTitle('hello'), 'Hello');

  const title1 = await generateChatTitle('How can you implement an AST scanner for python?');
  assert.strictEqual(title1, 'Implement Ast Scanner Python');

  const title2 = await generateChatTitle('Fix git status commit bug');
  assert.strictEqual(title2, 'Fix Git Status Commit');
});

test('normalizeApiResponseError formats structured error envelope', () => {
  // Already structured error
  const res1 = normalizeApiResponseError({
    message: 'Directory missing',
    error: { code: 'NOT_FOUND', detail: 'Path not on disk' }
  });
  assert.strictEqual(res1.success, false);
  assert.strictEqual(res1.error.code, 'NOT_FOUND');
  assert.strictEqual(res1.error.detail, 'Path not on disk');

  // Network error
  const res2 = normalizeApiResponseError(new Error('Failed to fetch'));
  assert.strictEqual(res2.success, false);
  assert.strictEqual(res2.error.code, 'ENGINE_UNREACHABLE');

  // WebSocket error
  const res3 = normalizeApiResponseError(new Error('WebSocket stream closed'));
  assert.strictEqual(res3.success, false);
  assert.strictEqual(res3.error.code, 'WS_CONNECTION_ERROR');
});

test('Workspace and Project Chat localStorage persistence lifecycle', () => {
  global.localStorage.clear();

  // 1. Save workspace
  const ws1 = {
    id: 'ws-100',
    name: 'Test Project',
    rootPath: 'C:\\test\\repo',
    state: 'READY',
    chats: []
  };
  saveWorkspaceToList(ws1);
  const list1 = getSavedWorkspaces();
  assert.strictEqual(list1.length, 1);
  assert.strictEqual(list1[0].name, 'Test Project');

  // 2. Active workspace tracking
  setSavedActiveWorkspace(ws1);
  assert.strictEqual(getSavedActiveWorkspace()?.id, 'ws-100');

  // 3. Add chat to project
  const chatObj = {
    id: 'chat-abc',
    title: 'AST Exploration',
    messages: [{ id: 'm1', role: 'user', content: 'hello' }]
  };
  const { newChat } = addProjectChat('ws-100', chatObj);
  assert.strictEqual(newChat.id, 'chat-abc');
  const listWithChat = getSavedWorkspaces();
  assert.strictEqual(listWithChat[0].chats.length, 1);
  assert.strictEqual(listWithChat[0].chats[0].title, 'AST Exploration');

  // 4. Update chat in project
  updateProjectChat('ws-100', 'chat-abc', { title: 'Renamed Chat', pinned: true });
  const listUpdated = getSavedWorkspaces();
  assert.strictEqual(listUpdated[0].chats[0].title, 'Renamed Chat');
  assert.strictEqual(listUpdated[0].chats[0].pinned, true);

  // 5. Move chat to another project
  const ws2 = { id: 'ws-200', name: 'Second Project', chats: [] };
  saveWorkspaceToList(ws2);
  moveChatToProject('ws-100', 'ws-200', 'chat-abc');
  const listAfterMove = getSavedWorkspaces();
  const p1 = listAfterMove.find(p => p.id === 'ws-100');
  const p2 = listAfterMove.find(p => p.id === 'ws-200');
  assert.strictEqual(p1.chats.length, 0);
  assert.strictEqual(p2.chats.length, 1);
  assert.strictEqual(p2.chats[0].title, 'Renamed Chat');

  // 6. Delete chat from project
  deleteProjectChat('ws-200', 'chat-abc');
  const listAfterDelete = getSavedWorkspaces();
  const p2After = listAfterDelete.find(p => p.id === 'ws-200');
  assert.strictEqual(p2After.chats.length, 0);

  // 7. Remove workspace
  removeSavedWorkspace('ws-100');
  const finalList = getSavedWorkspaces();
  assert.strictEqual(finalList.length, 1);
  assert.strictEqual(finalList[0].id, 'ws-200');
});

import { applyEdit } from './src/services/toolRuntime.js';

test('applyEdit validates previewId before making network request', async () => {
  const res1 = await applyEdit(null);
  assert.strictEqual(res1.success, false);
  assert.strictEqual(res1.error.code, 'INVALID_PREVIEW_ID');

  const res2 = await applyEdit('');
  assert.strictEqual(res2.success, false);
  assert.strictEqual(res2.error.code, 'INVALID_PREVIEW_ID');

  const res3 = await applyEdit(12345);
  assert.strictEqual(res3.success, false);
  assert.strictEqual(res3.error.code, 'INVALID_PREVIEW_ID');
});

test('Multi-file proposed diff preview queue lifecycle in localStorage', () => {
  global.localStorage.clear();

  const previews = [
    { id: 'prev-1', filePath: 'engine/main.py', diff: '@@ -1 +1 @@\n-old\n+new' },
    { id: 'prev-2', filePath: 'engine/scanner.py', diff: '@@ -5 +5 @@\n-x\n+y' }
  ];

  // Save preview queue
  global.localStorage.setItem('intellego_pending_previews', JSON.stringify(previews));
  global.localStorage.setItem('intellego_active_preview', JSON.stringify(previews[0]));

  const queue = JSON.parse(global.localStorage.getItem('intellego_pending_previews'));
  assert.strictEqual(queue.length, 2);
  assert.strictEqual(queue[0].id, 'prev-1');

  // Advance queue on applying prev-1
  const remaining = queue.filter(p => p.id !== 'prev-1');
  global.localStorage.setItem('intellego_pending_previews', JSON.stringify(remaining));
  global.localStorage.setItem('intellego_active_preview', JSON.stringify(remaining[0]));

  const nextQueue = JSON.parse(global.localStorage.getItem('intellego_pending_previews'));
  assert.strictEqual(nextQueue.length, 1);
  assert.strictEqual(nextQueue[0].id, 'prev-2');
  assert.strictEqual(JSON.parse(global.localStorage.getItem('intellego_active_preview')).id, 'prev-2');

  // Clear when last preview is accepted/rejected
  global.localStorage.removeItem('intellego_pending_previews');
  global.localStorage.removeItem('intellego_active_preview');
  assert.strictEqual(global.localStorage.getItem('intellego_pending_previews'), null);
});

test('Pinned sorting priority for workspaces and chats', () => {
  const projects = [
    { id: 'p1', name: 'Alpha', pinned: false },
    { id: 'p2', name: 'Beta', pinned: true },
    { id: 'p3', name: 'Gamma', pinned: false },
    { id: 'p4', name: 'Delta', pinned: true }
  ];

  const sortedProjects = [...projects].sort((a, b) => {
    if (a.pinned && !b.pinned) return -1;
    if (!a.pinned && b.pinned) return 1;
    return 0;
  });

  assert.strictEqual(sortedProjects[0].id, 'p2');
  assert.strictEqual(sortedProjects[1].id, 'p4');
  assert.strictEqual(sortedProjects[2].id, 'p1');
  assert.strictEqual(sortedProjects[3].id, 'p3');

  const chats = [
    { id: 'c1', title: 'Unpinned Chat 1', pinned: false },
    { id: 'c2', title: 'Important Chat', pinned: true }
  ];

  const sortedChats = [...chats].sort((a, b) => {
    if (a.pinned && !b.pinned) return -1;
    if (!a.pinned && b.pinned) return 1;
    return 0;
  });

  assert.strictEqual(sortedChats[0].id, 'c2');
  assert.strictEqual(sortedChats[1].id, 'c1');
});

test('Dynamic engine URL resolution uses electronAPI port and falls back to 127.0.0.1:8000', async () => {
  const prevWindow = globalThis.window;
  const prevFetch = globalThis.fetch;

  try {
    // 1. Default fallback when electronAPI is unavailable
    delete globalThis.window;
    assert.strictEqual(ENGINE_HOST, '127.0.0.1');
    assert.strictEqual(ENGINE_PORT, 8000);
    assert.strictEqual(ENGINE_BASE_URL, 'http://127.0.0.1:8000');
    assert.strictEqual(WS_STREAM_URL, 'ws://127.0.0.1:8000/chat/stream');
    assert.strictEqual(HTTP_STREAM_URL, 'http://127.0.0.1:8000/chat/stream');

    assert.strictEqual(await getEngineBaseUrl(), 'http://127.0.0.1:8000');
    assert.strictEqual(await getWsStreamUrl(), 'ws://127.0.0.1:8000/chat/stream');

    // 2. Dynamic Electron sidecar port resolution + loopback clamping
    globalThis.window = {
      electronAPI: {
        getEngineConfig: async () => ({
          status: 'ready',
          host: '0.0.0.0', // Must clamp strictly to 127.0.0.1
          port: 45123
        })
      }
    };

    const info = await getEngineRuntimeInfo();
    assert.strictEqual(info.host, '127.0.0.1');
    assert.strictEqual(info.port, 45123);
    assert.strictEqual(await getEngineBaseUrl(), 'http://127.0.0.1:45123');
    assert.strictEqual(await getWsStreamUrl(), 'ws://127.0.0.1:45123/chat/stream');

    // 3. Verify workspaceService & toolRuntime fetch against dynamic port
    const requestedUrls = [];
    globalThis.fetch = async (url) => {
      requestedUrls.push(url);
      return {
        ok: true,
        status: 200,
        json: async () => ({
          success: true,
          message: 'ok',
          data: { messages: [{ id: 'm1', role: 'user', content: 'hi' }] }
        })
      };
    };

    await getWorkspaceStatus();
    const hist = await getSessionHistory('sess-123');
    await applyEdit('prev-dynamic-1');

    assert.strictEqual(requestedUrls[0], 'http://127.0.0.1:45123/workspace/status');
    assert.strictEqual(requestedUrls[1], 'http://127.0.0.1:45123/session/history?sessionId=sess-123');
    assert.strictEqual(requestedUrls[2], 'http://127.0.0.1:45123/edit/apply');
    assert.strictEqual(hist.success, true);
    assert.strictEqual(hist.data.messages.length, 1);
  } finally {
    if (prevWindow === undefined) delete globalThis.window;
    else globalThis.window = prevWindow;
    if (prevFetch === undefined) delete globalThis.fetch;
    else globalThis.fetch = prevFetch;
  }
});

test('streamChatMessage handles typed WS frames, forwards sessionId, and prevents JSON leaks', async () => {
  const prevWindow = globalThis.window;
  const prevWebSocket = globalThis.WebSocket;
  global.localStorage.clear();

  let capturedUrl = null;
  let capturedSentPayload = null;

  class MockWebSocket {
    constructor(url) {
      capturedUrl = url;
      queueMicrotask(() => {
        this.onopen?.();
        this.onmessage?.({
          data: JSON.stringify({ type: 'stage', stage: 'planner', detail: 'Planning edits' })
        });
        this.onmessage?.({
          data: JSON.stringify({ type: 'token', token: 'Hello ' })
        });
        this.onmessage?.({
          data: JSON.stringify({ token: 'world!' })
        });
        this.onmessage?.({
          data: JSON.stringify({
            type: 'previews',
            previews: [{ id: 'prev-99', filePath: 'app.py', diff: '+print(1)' }]
          })
        });
        this.onclose?.({ code: 1000 });
      });
    }
    send(payload) {
      capturedSentPayload = JSON.parse(payload);
    }
    close() {}
  }

  try {
    globalThis.window = {
      electronAPI: {
        getEngineConfig: async () => ({ status: 'ready', host: '127.0.0.1', port: 45124 })
      }
    };
    globalThis.WebSocket = MockWebSocket;

    const stages = [];
    const tokens = [];
    let previewsSeen = null;
    let completedText = null;
    let errorSeen = null;
    let thinkingCalled = false;

    await streamChatMessage({
      message: 'Explain AST',
      sessionId: 'sess-xyz',
      onThinking: () => { thinkingCalled = true; },
      onStage: (s) => stages.push(s),
      onToken: (tok, full) => tokens.push({ tok, full }),
      onPreviews: (p) => { previewsSeen = p; },
      onComplete: (text) => { completedText = text; },
      onError: (err) => { errorSeen = err; }
    });

    assert.strictEqual(thinkingCalled, true);
    assert.strictEqual(capturedUrl, 'ws://127.0.0.1:45124/chat/stream');
    assert.deepStrictEqual(capturedSentPayload, { message: 'Explain AST', sessionId: 'sess-xyz' });
    assert.strictEqual(stages.length, 1);
    assert.strictEqual(stages[0].stage, 'planner');
    assert.strictEqual(tokens.length, 2);
    assert.strictEqual(completedText, 'Hello world!');
    assert.strictEqual(errorSeen, null);
    assert.strictEqual(previewsSeen?.length, 1);
    assert.strictEqual(previewsSeen[0].id, 'prev-99');
    assert.strictEqual(JSON.parse(global.localStorage.getItem('intellego_active_preview')).id, 'prev-99');
    assert.strictEqual(JSON.parse(global.localStorage.getItem('intellego_pending_previews')).length, 1);
  } finally {
    if (prevWindow === undefined) delete globalThis.window;
    else globalThis.window = prevWindow;
    if (prevWebSocket === undefined) delete globalThis.WebSocket;
    else globalThis.WebSocket = prevWebSocket;
  }
});

test('streamChatMessage handles typed WS error frames and plain text fallback cleanly', async () => {
  const prevWindow = globalThis.window;
  const prevWebSocket = globalThis.WebSocket;
  const prevFetch = globalThis.fetch;

  try {
    delete globalThis.window;
    let fetchCalled = false;
    globalThis.fetch = async () => {
      fetchCalled = true;
      throw new Error('HTTP fallback should not run after WS error frame');
    };

    // 1. Typed WS error frame
    globalThis.WebSocket = class ErrorMockWebSocket {
      constructor() {
        queueMicrotask(() => {
          this.onopen?.();
          this.onmessage?.({
            data: JSON.stringify({
              type: 'error',
              error: { code: 'NO_ACTIVE_WORKSPACE', detail: 'Open a workspace first' }
            })
          });
        });
      }
      send() {}
      close() {
        this.onclose?.({ code: 1000 });
      }
    };

    let receivedErr = null;
    let completed = false;
    await streamChatMessage({
      message: 'hi',
      sessionId: 'sess-err',
      onComplete: () => { completed = true; },
      onError: (e) => { receivedErr = e; }
    });

    assert.strictEqual(fetchCalled, false);
    assert.strictEqual(completed, false);
    assert.strictEqual(receivedErr?.success, false);
    assert.strictEqual(receivedErr?.error?.code, 'NO_ACTIVE_WORKSPACE');
    assert.strictEqual(receivedErr?.error?.detail, 'Open a workspace first');

    // 2. Non-JSON plain text fallback
    globalThis.WebSocket = class PlainTextWebSocket {
      constructor() {
        queueMicrotask(() => {
          this.onopen?.();
          this.onmessage?.({ data: 'Plain ' });
          this.onmessage?.({ data: 'text chunk' });
          this.onclose?.({ code: 1000 });
        });
      }
      send() {}
      close() {}
    };

    let plainDone = null;
    await streamChatMessage({
      message: 'hello',
      sessionId: 'sess-plain',
      onComplete: (txt) => { plainDone = txt; }
    });
    assert.strictEqual(plainDone, 'Plain text chunk');
  } finally {
    if (prevWindow === undefined) delete globalThis.window;
    else globalThis.window = prevWindow;
    if (prevWebSocket === undefined) delete globalThis.WebSocket;
    else globalThis.WebSocket = prevWebSocket;
    if (prevFetch === undefined) delete globalThis.fetch;
    else globalThis.fetch = prevFetch;
  }
});

import fs from 'node:fs';

test('UI Honesty: INITIAL_MOCK_MESSAGES and INITIAL_PREVIEW do not contain hardcoded fake items', () => {
  const chatModeSrc = fs.readFileSync(new URL('./src/components/ChatMode.jsx', import.meta.url), 'utf-8');
  assert.ok(chatModeSrc.includes('export const INITIAL_MOCK_MESSAGES = [];'), 'INITIAL_MOCK_MESSAGES should be empty array');

  const diffViewerSrc = fs.readFileSync(new URL('./src/components/doc-surface/DiffViewer.jsx', import.meta.url), 'utf-8');
  assert.ok(diffViewerSrc.includes('export const INITIAL_PREVIEW = null;'), 'INITIAL_PREVIEW should be null');
});

test('Workspace preservation handles backend MD5 hex IDs', () => {
  global.localStorage.clear();
  const backendMd5Id = '5d41402abc4b2a76b9719d911017c592';
  const project = {
    id: backendMd5Id,
    name: 'Real Project',
    rootPath: 'C:\\projects\\my-repo',
    state: 'READY',
    symbolCount: 42,
    chats: []
  };
  saveWorkspaceToList(project);
  const list = getSavedWorkspaces();
  assert.strictEqual(list.length, 1);
  assert.strictEqual(list[0].id, backendMd5Id);
  assert.strictEqual(list[0].symbolCount, 42);
});

import { getWorkspaceGraph, saveWorkspaceGraphLayout } from './src/services/toolRuntime.js';
import {
  GOLDEN_ANGLE,
  OBSIDIAN_ALPHA_MIN,
  OBSIDIAN_DRAG_ALPHA_TARGET,
  PHYSICS_DT,
  MAX_PHYSICS_TICKS_PER_FRAME,
  computePhyllotaxisPosition,
  computeNodeRadius,
  computeLabelOpacity,
  filterNonOverlappingLabels,
  stepExponentialSmoothing,
  consumePhysicsTimestep,
  screenToWorld,
  worldToScreen,
  computeZoomToCursorTarget,
  findNodeAtWorldPoint,
  computeFitCamera,
  buildVisibleGraphData,
  createObsidianSimulation
} from './src/utils/graphPhysics.js';

test('getWorkspaceGraph and saveWorkspaceGraphLayout honor dynamic loopback URL and validate coordinates', async () => {
  const prevWindow = globalThis.window;
  const prevFetch = globalThis.fetch;
  const calls = [];

  try {
    globalThis.window = {
      electronAPI: {
        getEngineConfig: async () => ({ status: 'ready', host: '127.0.0.1', port: 45199 })
      }
    };
    globalThis.fetch = async (url, init) => {
      calls.push({ url, init });
      if (url.includes('/workspace/graph/layout')) {
        const parsed = JSON.parse(init.body);
        return {
          ok: true,
          status: 200,
          json: async () => ({ success: true, message: 'ok', data: { savedCount: parsed.positions.length } })
        };
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          success: true,
          message: 'ok',
          data: { granularity: 'file', nodes: [], edges: [], symbolEdges: [], stats: {} }
        })
      };
    };

    const gRes = await getWorkspaceGraph({ granularity: 'symbol', includeNonCode: false });
    assert.strictEqual(gRes.success, true);
    assert.strictEqual(calls[0].url, 'http://127.0.0.1:45199/workspace/graph?granularity=symbol&includeNonCode=false');

    // Non-finite positions must be filtered before POST, and workspaceId forwarded cleanly
    const saveRes = await saveWorkspaceGraphLayout([
      { id: 'file::a.py', x: 10, y: -20 },
      { id: 'file::bad.py', x: Number.NaN, y: 5 },
      { id: 'file::inf.py', x: Infinity, y: 1 }
    ], 'ws-abc123');
    assert.strictEqual(saveRes.success, true);
    assert.strictEqual(saveRes.data.savedCount, 1);
    assert.strictEqual(calls[1].url, 'http://127.0.0.1:45199/workspace/graph/layout');
    assert.strictEqual(JSON.parse(calls[1].init.body).workspaceId, 'ws-abc123');

    // Aborted signal returns { success: false, aborted: true } cleanly
    const ac = new AbortController();
    ac.abort();
    globalThis.fetch = async (_url, init) => {
      if (init?.signal?.aborted) {
        const e = new Error('Aborted');
        e.name = 'AbortError';
        throw e;
      }
      throw new Error('Expected aborted signal');
    };
    const abortedRes = await getWorkspaceGraph({ granularity: 'file', signal: ac.signal });
    assert.strictEqual(abortedRes.success, false);
    assert.strictEqual(abortedRes.aborted, true);

    // Empty / all-invalid list skips network call cleanly
    const skipRes = await saveWorkspaceGraphLayout([{ id: 'x', x: NaN, y: NaN }]);
    assert.strictEqual(skipRes.success, true);
    assert.strictEqual(skipRes.data.savedCount, 0);
    assert.strictEqual(calls.length, 2);
  } finally {
    if (prevWindow === undefined) delete globalThis.window;
    else globalThis.window = prevWindow;
    if (prevFetch === undefined) delete globalThis.fetch;
    else globalThis.fetch = prevFetch;
  }
});

test('1:1 Obsidian graph physics: phyllotaxis spiral, 300-tick sleep, orphan halo, drag reheat & warm-start', () => {
  // 1. Phyllotaxis golden-angle spiral formula
  const p0 = computePhyllotaxisPosition(0);
  assert.ok(Math.abs(Math.hypot(p0.x, p0.y) - 10 * Math.sqrt(0.5)) < 1e-9);
  const p7 = computePhyllotaxisPosition(7);
  const expectedR7 = 10 * Math.sqrt(7.5);
  assert.ok(Math.abs(Math.hypot(p7.x, p7.y) - expectedR7) < 1e-9);
  assert.ok(Math.abs(p7.x - expectedR7 * Math.cos(7 * GOLDEN_ANGLE)) < 1e-9);

  // 2. Connected cluster + outer orphan halo + exact 300-tick sleep
  const rawNodes = [];
  const rawEdges = [];
  for (let i = 0; i < 24; i += 1) rawNodes.push({ id: `file::c${i}.py`, nodeType: 'file', fileType: 'code', degree: 0 });
  for (let i = 0; i < 24; i += 1) rawNodes.push({ id: `file::o${i}.md`, nodeType: 'file', fileType: 'doc', degree: 0 });
  for (let i = 1; i < 14; i += 1) rawEdges.push({ id: `e${i}`, source: 'file::c0.py', target: `file::c${i}.py` });
  for (let i = 14; i < 24; i += 1) rawEdges.push({ id: `e${i}`, source: `file::c${(i % 4) + 1}.py`, target: `file::c${i}.py` });

  const sim = createObsidianSimulation(rawNodes, rawEdges);
  assert.strictEqual(sim.isSleeping(), false);
  let ticks = 0;
  while (!sim.isSleeping() && ticks < 400) {
    sim.tick(1);
    ticks += 1;
  }
  assert.strictEqual(sim.isSleeping(), true, 'Simulation must sleep at 0% CPU once alpha < alphaMin');
  assert.ok(ticks >= 295 && ticks <= 305, `Expected ~300 cooling ticks, got ${ticks}`);
  assert.ok(sim.getAlpha() < OBSIDIAN_ALPHA_MIN);

  for (const n of sim.nodes) {
    assert.ok(Number.isFinite(n.x) && Number.isFinite(n.y), `Node ${n.id} must have finite coordinates`);
  }

  const meanConnR = sim.nodes.filter((n) => n.id.includes('::c')).reduce((s, n) => s + Math.hypot(n.x, n.y), 0) / 24;
  const meanOrphR = sim.nodes.filter((n) => n.id.includes('::o')).reduce((s, n) => s + Math.hypot(n.x, n.y), 0) / 24;
  assert.ok(meanOrphR > meanConnR * 1.4, `Orphans (r=${meanOrphR.toFixed(1)}) should form outer ring outside cluster (r=${meanConnR.toFixed(1)})`);

  // 3. Drag pinning & alphaTarget = 0.3 reheat (including zero-latency x/y sync before next physics tick)
  const hub = sim.nodes[0];
  sim.beginDrag(hub, 50, -30);
  assert.strictEqual(hub.fx, 50);
  assert.strictEqual(hub.fy, -30);
  assert.strictEqual(hub.x, 50);
  assert.strictEqual(hub.y, -30);
  assert.strictEqual(sim.getAlphaTarget(), OBSIDIAN_DRAG_ALPHA_TARGET);
  assert.strictEqual(sim.isSleeping(), false);
  sim.moveDrag(hub, 85, -45);
  assert.strictEqual(hub.x, 85, 'Dragged node x must sync immediately for zero-latency display-Hz rendering');
  assert.strictEqual(hub.y, -45, 'Dragged node y must sync immediately for zero-latency display-Hz rendering');
  sim.tick(1);
  assert.strictEqual(hub.x, 85);
  assert.strictEqual(hub.y, -45);
  sim.endDrag(hub);
  assert.strictEqual(hub.fx, null);
  assert.strictEqual(hub.fy, null);
  assert.strictEqual(sim.getAlphaTarget(), 0);

  // 4. Warm-start from persisted SQLite coordinates starts gently without scrambling
  const persistedNodes = sim.snapshotPositions().map((p) => ({
    id: p.id,
    nodeType: 'file',
    fileType: 'code',
    x: p.x,
    y: p.y
  }));
  const warmSim = createObsidianSimulation(persistedNodes, rawEdges);
  assert.ok(warmSim.getAlpha() <= 0.1, `Warm-start alpha should be gentle (<=0.1), got ${warmSim.getAlpha()}`);
  assert.strictEqual(warmSim.nodes[0].x, persistedNodes[0].x);
  assert.strictEqual(warmSim.nodes[0].y, persistedNodes[0].y);

  // 5. Partial persisted layout: minority warm (<50%) triggers full 1.0 bloom; majority warm triggers gentle 0.45 reheat
  const minorityWarm = persistedNodes.map((n, idx) => (idx === 0 ? n : { ...n, x: null, y: null }));
  const minoritySim = createObsidianSimulation(minorityWarm, rawEdges);
  assert.strictEqual(minoritySim.getAlpha(), 1.0, 'Minority persisted layout must trigger full Obsidian bloom');

  const majorityWarm = persistedNodes.map((n, idx) => (idx === 0 ? { ...n, x: null, y: null } : n));
  const majoritySim = createObsidianSimulation(majorityWarm, rawEdges);
  assert.strictEqual(majoritySim.getAlpha(), 0.45, 'Majority persisted layout with few new nodes should gently reheat');
});

test('Graph geometry, click-to-expand symbols, zoom-to-cursor, LOD, and System B zero-hex compliance', () => {
  // 1. World <-> Screen roundtrip & cursor-anchored zoom invariant
  const cam = { x: 400, y: 300, k: 0.85 };
  const wPt = screenToWorld(250, 180, cam);
  const sPt = worldToScreen(wPt.x, wPt.y, cam);
  assert.ok(Math.abs(sPt.x - 250) < 1e-9);
  assert.ok(Math.abs(sPt.y - 180) < 1e-9);

  const zoomed = computeZoomToCursorTarget(cam, 250, 180, 1.5);
  const wAfter = screenToWorld(250, 180, zoomed);
  assert.ok(Math.abs(wAfter.x - wPt.x) < 1e-9, 'World X under cursor must remain anchored during zoom');
  assert.ok(Math.abs(wAfter.y - wPt.y) < 1e-9, 'World Y under cursor must remain anchored during zoom');

  // 2. Exponential camera smoothing approaches target monotonically
  const s1 = stepExponentialSmoothing(0, 100, 0.016, 18);
  assert.ok(s1 > 20 && s1 < 35);

  // 3. World-space hit testing & fit camera
  const testNodes = [
    { id: 'a', nodeType: 'file', degree: 4, x: 100, y: 50 },
    { id: 'b', nodeType: 'file', degree: 0, x: -120, y: -60 }
  ];
  assert.strictEqual(findNodeAtWorldPoint(testNodes, 102, 52, 1.0)?.id, 'a');
  assert.strictEqual(findNodeAtWorldPoint(testNodes, 400, 400, 1.0), null);
  const fit = computeFitCamera(testNodes, 800, 500);
  assert.ok(Number.isFinite(fit.k) && fit.k > 0.1);
  assert.ok(computeNodeRadius(testNodes[0]) > computeNodeRadius(testNodes[1]));

  // 4. Label fade LOD & screen-space AABB collision suppression
  assert.strictEqual(computeLabelOpacity({ k: 0.1, degree: 0, isHovered: true }), 1);
  assert.strictEqual(computeLabelOpacity({ k: 0.1, degree: 0, isHovered: false }), 0);
  assert.strictEqual(computeLabelOpacity({ k: 1.5, degree: 0, isHovered: false }), 1);

  const culled = filterNonOverlappingLabels([
    { id: 'hovered', sx: 200, sy: 100, width: 80, height: 14, alwaysShow: true },
    { id: 'overlap_bg', sx: 210, sy: 102, width: 80, height: 14, alwaysShow: false },
    { id: 'overlap_forced', sx: 205, sy: 101, width: 80, height: 14, alwaysShow: true },
    { id: 'clear_bg', sx: 360, sy: 100, width: 70, height: 14, alwaysShow: false }
  ]);
  assert.deepStrictEqual(
    culled.map((c) => c.id),
    ['hovered', 'overlap_forced', 'clear_bg'],
    'Background overlapping labels must be suppressed while alwaysShow labels remain visible'
  );

  // 5. Click-to-expand child symbols & orphan/non-code filtering
  const mockGraphPayload = {
    granularity: 'file',
    nodes: [
      {
        id: 'file::a.py',
        nodeType: 'file',
        fileType: 'code',
        label: 'a.py',
        filePath: 'a.py',
        degree: 1,
        symbols: [
          { id: 'a.py::fnA', kind: 'function', name: 'fnA', label: 'fnA', filePath: 'a.py' },
          { id: 'a.py::export::fnA', kind: 'export', name: 'fnA', label: 'fnA', filePath: 'a.py' },
          { id: 'a.py::import::b', kind: 'import', name: 'b', label: 'b', filePath: 'a.py' }
        ]
      },
      { id: 'file::b.py', nodeType: 'file', fileType: 'code', label: 'b.py', filePath: 'b.py', degree: 1, symbols: [] },
      { id: 'file::README.md', nodeType: 'file', fileType: 'doc', label: 'README.md', filePath: 'README.md', degree: 0, symbols: [] }
    ],
    edges: [{ id: 'file::a.py->file::b.py', source: 'file::a.py', target: 'file::b.py', kind: 'imports', weight: 1 }],
    symbolEdges: [{ id: 'a.py::fnA->b.py::fnB', source: 'a.py::fnA', target: 'b.py::fnB', sourceFile: 'a.py', targetFile: 'b.py', kind: 'depends_on' }]
  };

  const expanded = buildVisibleGraphData(mockGraphPayload, new Set(['file::a.py']), { showOrphans: false, showNonCode: true });
  const expIds = expanded.nodes.map((n) => n.id);
  assert.ok(expIds.includes('a.py::fnA'), 'Expanded file must show its function symbol');
  assert.ok(!expIds.includes('a.py::export::fnA'), 'Duplicate export wrapper should be deduplicated');
  assert.ok(!expIds.includes('a.py::import::b'), 'Import statements should not clutter expanded symbol moons');
  assert.ok(!expIds.includes('file::README.md'), 'Orphan should be hidden when showOrphans=false');
  assert.ok(expanded.edges.some((e) => e.kind === 'contains' && e.source === 'file::a.py' && e.target === 'a.py::fnA'));
  assert.ok(expanded.edges.some((e) => e.source === 'a.py::fnA' && e.target === 'file::b.py'), 'Expanded symbol should link to target file');

  // 6. System B GEMINI.md §10.3 check: zero hardcoded hex colors in GraphExplorer.jsx
  const geSrc = fs.readFileSync(new URL('./src/components/doc-surface/GraphExplorer.jsx', import.meta.url), 'utf-8');
  const hexMatches = geSrc.match(/#[0-9a-fA-F]{3,8}\b/g) || [];
  assert.deepStrictEqual(hexMatches, [], `GraphExplorer.jsx must use CSS custom properties only, found hex literals: ${hexMatches.join(', ')}`);
});

test('Frame-rate-independent 60Hz physics timestep accumulator stays consistent across 60/120/144/240Hz and caps stalls', () => {
  for (const hz of [60, 120, 144, 240]) {
    let acc = 0;
    let totalTicks = 0;
    const framesForFiveSeconds = hz * 5;
    for (let f = 0; f < framesForFiveSeconds; f += 1) {
      const step = consumePhysicsTimestep(acc, 1 / hz, PHYSICS_DT, MAX_PHYSICS_TICKS_PER_FRAME);
      assert.ok(step.ticks <= MAX_PHYSICS_TICKS_PER_FRAME);
      acc = step.accumulator;
      totalTicks += step.ticks;
    }
    assert.strictEqual(totalTicks, 300, `Expected exactly 300 physics ticks over 5s at ${hz}Hz, got ${totalTicks}`);
  }

  // Realistic 60Hz Chromium rAF jitter (+/-0.5ms) and 59.94Hz must produce 1 tick/frame with zero 0/2-tick beat stutter
  let jAcc = 0;
  let seed = 42;
  const rand = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
  for (let f = 0; f < 300; f += 1) {
    const dt = (16.6667 + (rand() - 0.5) * 1.0) / 1000;
    const step = consumePhysicsTimestep(jAcc, dt, PHYSICS_DT, MAX_PHYSICS_TICKS_PER_FRAME);
    assert.strictEqual(step.ticks, 1, `Expected smooth 1 tick/frame under +/-0.5ms 60Hz jitter at frame ${f}, got ${step.ticks}`);
    jAcc = step.accumulator;
  }

  // Slow frame / tab stall must cap at MAX_PHYSICS_TICKS_PER_FRAME (2) and leave no spiral-of-death backlog
  const stall = consumePhysicsTimestep(0, 0.25, PHYSICS_DT, MAX_PHYSICS_TICKS_PER_FRAME);
  assert.strictEqual(stall.ticks, MAX_PHYSICS_TICKS_PER_FRAME);
  assert.ok(stall.accumulator < PHYSICS_DT);

  // Invalid / non-positive dt produces 0 ticks cleanly
  assert.deepStrictEqual(consumePhysicsTimestep(0, 0), { ticks: 0, accumulator: 0 });
  assert.deepStrictEqual(consumePhysicsTimestep(0, -0.05), { ticks: 0, accumulator: 0 });
  assert.deepStrictEqual(consumePhysicsTimestep(NaN, NaN), { ticks: 0, accumulator: 0 });
});

test('Read-only git helpers (getGitBranches, getGitLog, getGitBlame) honor loopback URL and validate inputs', async () => {
  const prevWindow = globalThis.window;
  const prevFetch = globalThis.fetch;
  const calls = [];

  try {
    globalThis.window = {
      electronAPI: {
        getEngineConfig: async () => ({ status: 'ready', host: '127.0.0.1', port: 45201 })
      }
    };
    globalThis.fetch = async (url) => {
      calls.push(url);
      if (url.includes('/git/branches')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            success: true,
            message: 'ok',
            data: { current: 'main', branches: ['main', 'dev'], detached: false, isGit: true }
          })
        };
      }
      if (url.includes('/git/log')) {
        return {
          ok: true,
          status: 200,
          json: async () => ({
            success: true,
            message: 'ok',
            data: { commits: [{ hash: 'a'.repeat(40), shortHash: 'aaaaaaa', author: 'Dev', date: '2026-01-01T00:00:00Z', subject: 'init' }], isGit: true }
          })
        };
      }
      return {
        ok: true,
        status: 200,
        json: async () => ({
          success: true,
          message: 'ok',
          data: { path: 'src/a.js', lines: [{ line: 1, shortHash: 'aaaaaaa', author: 'Dev', content: 'x=1' }], isGit: true }
        })
      };
    };

    const br = await getGitBranches();
    assert.strictEqual(br.success, true);
    assert.strictEqual(br.data.current, 'main');
    assert.strictEqual(calls[0], 'http://127.0.0.1:45201/git/branches');

    const log = await getGitLog(10);
    assert.strictEqual(log.success, true);
    assert.strictEqual(log.data.commits.length, 1);
    assert.strictEqual(calls[1], 'http://127.0.0.1:45201/git/log?limit=10');

    // Clamps out-of-range limit cleanly
    await getGitLog(9999);
    assert.strictEqual(calls[2], 'http://127.0.0.1:45201/git/log?limit=200');

    const blame = await getGitBlame('src/a.js');
    assert.strictEqual(blame.success, true);
    assert.strictEqual(blame.data.lines[0].line, 1);
    assert.strictEqual(calls[3], 'http://127.0.0.1:45201/git/blame?path=src%2Fa.js');

    // Rejects empty path locally before hitting network
    const badBlame = await getGitBlame('   ');
    assert.strictEqual(badBlame.success, false);
    assert.strictEqual(badBlame.error.code, 'MISSING_FILE_PATH');
    assert.strictEqual(calls.length, 4);
  } finally {
    if (prevWindow === undefined) delete globalThis.window;
    else globalThis.window = prevWindow;
    if (prevFetch === undefined) delete globalThis.fetch;
    else globalThis.fetch = prevFetch;
  }
});

test('Approval-gated git helpers and generateDocsPreview enforce explicit gates and targets', async () => {
  const prevWindow = globalThis.window;
  const prevFetch = globalThis.fetch;
  const requests = [];

  try {
    globalThis.window = {
      electronAPI: {
        getEngineConfig: async () => ({ status: 'ready', host: '127.0.0.1', port: 45202 })
      }
    };
    globalThis.fetch = async (url, init) => {
      requests.push({ url, init });
      return {
        ok: true,
        status: 200,
        json: async () => ({ success: true, message: 'ok', data: { ok: true, previewId: 'prev-doc-1' } })
      };
    };

    // Unapproved mutations must reject client-side without touching network
    assert.strictEqual((await createGitBranch('feat/x', false)).error.code, 'APPROVAL_REQUIRED');
    assert.strictEqual((await checkoutGitBranch('main', false)).error.code, 'APPROVAL_REQUIRED');
    assert.strictEqual((await stashGitChanges('wip', false)).error.code, 'APPROVAL_REQUIRED');
    assert.strictEqual((await popGitStash('stash@{0}', false)).error.code, 'APPROVAL_REQUIRED');
    assert.strictEqual((await generateDocsPreview('../evil.md')).error.code, 'INVALID_DOC_TARGET');
    assert.strictEqual(requests.length, 0);

    // Approved calls hit exact loopback endpoints
    assert.strictEqual((await createGitBranch('feat/x', true)).success, true);
    assert.strictEqual((await checkoutGitBranch('feat/x', true)).success, true);
    assert.strictEqual((await getGitStashes()).success, true);
    assert.strictEqual((await stashGitChanges('wip', true)).success, true);
    assert.strictEqual((await popGitStash('stash@{0}', true)).success, true);
    const docRes = await generateDocsPreview('ARCHITECTURE.md');
    assert.strictEqual(docRes.success, true);
    assert.strictEqual(requests.length, 6);
    assert.strictEqual(requests[0].url, 'http://127.0.0.1:45202/git/branch/create');
    assert.strictEqual(JSON.parse(requests[0].init.body).approved, true);
    assert.strictEqual(requests[1].url, 'http://127.0.0.1:45202/git/checkout');
    assert.strictEqual(requests[2].url, 'http://127.0.0.1:45202/git/stashes');
    assert.strictEqual(requests[3].url, 'http://127.0.0.1:45202/git/stash');
    assert.strictEqual(requests[4].url, 'http://127.0.0.1:45202/git/stash/pop');
    assert.strictEqual(requests[5].url, 'http://127.0.0.1:45202/docs/generate');
    assert.strictEqual(JSON.parse(requests[5].init.body).target, 'ARCHITECTURE.md');
  } finally {
    if (prevWindow === undefined) delete globalThis.window;
    else globalThis.window = prevWindow;
    if (prevFetch === undefined) delete globalThis.fetch;
    else globalThis.fetch = prevFetch;
  }
});

import {
  updateEngineConfig,
  getProviders,
  getAgents,
  getSkills,
  runSecurityScan,
  generateTestPreview,
  runWorkspaceTests,
  previewRefactor,
  generateProjectScaffold,
  exportTeamMemory,
  importTeamMemory,
  getGovernancePolicy,
  getGovernanceAudit,
  getAnalyticsDashboard,
  dispatchIntegrationWebhook
} from './src/services/workspaceService.js';

import { createRequire } from 'node:module';
const requireCjs = createRequire(import.meta.url);

test('V2 & V3 service helpers enforce approval gates, advanced doc targets, agentMode WS forwarding, and System A zero-hex compliance', async () => {
  const prevWindow = globalThis.window;
  const prevFetch = globalThis.fetch;
  const prevWebSocket = globalThis.WebSocket;
  const requests = [];

  try {
    globalThis.window = {
      electronAPI: {
        getEngineConfig: async () => ({ status: 'ready', host: '127.0.0.1', port: 45300 })
      }
    };
    globalThis.fetch = async (url, init = {}) => {
      requests.push({ url, method: init.method || 'GET', body: init.body ? JSON.parse(init.body) : null });
      return {
        ok: true,
        status: 200,
        json: async () => ({ success: true, message: 'ok', data: { ok: true } })
      };
    };

    // 1. Unapproved mutations reject client-side before touching network
    assert.strictEqual((await runWorkspaceTests({ runner: 'unittest', approved: false })).error.code, 'APPROVAL_REQUIRED');
    assert.strictEqual((await importTeamMemory({ bundle: {}, approved: false })).error.code, 'APPROVAL_REQUIRED');
    assert.strictEqual((await dispatchIntegrationWebhook({ provider: 'slack', webhookUrl: 'https://hooks.slack.com/x', approved: false })).error.code, 'APPROVAL_REQUIRED');
    assert.strictEqual((await generateTestPreview('')).error.code, 'MISSING_FILE_PATH');
    assert.strictEqual((await previewRefactor({})).error.code, 'REFACTOR_REJECTED');
    assert.strictEqual(requests.length, 0);

    // 2. Advanced V2 doc targets (API_SPEC.md, DIAGRAMS.md, MIGRATION_GUIDE.md) are accepted
    for (const target of ['API_SPEC.md', 'DIAGRAMS.md', 'MIGRATION_GUIDE.md']) {
      const r = await generateDocsPreview(target);
      assert.strictEqual(r.success, true);
    }
    assert.strictEqual(requests.length, 3);

    // 3. V2 & V3 loopback endpoints resolve dynamic port 45300 cleanly
    await updateEngineConfig({ provider: 'anthropic', modelName: 'claude-3-5-sonnet-latest' });
    await getProviders();
    await getAgents();
    await getSkills();
    await runSecurityScan({ subpath: 'src' });
    await generateTestPreview('calc.py');
    await runWorkspaceTests({ runner: 'unittest', approved: true });
    await previewRefactor({ operation: 'rename_symbol', oldName: 'A', newName: 'B' });
    await generateProjectScaffold({ template: 'python-fastapi', projectName: 'Demo' });
    await exportTeamMemory();
    await getGovernancePolicy();
    await getGovernanceAudit(15);
    await getAnalyticsDashboard();

    assert.ok(requests.every((r) => r.url.startsWith('http://127.0.0.1:45300/')));

    // 4. streamChatMessage forwards agentMode='full' when explicitly selected
    let sentWsPayload = null;
    globalThis.WebSocket = class {
      constructor() {
        queueMicrotask(() => {
          this.onopen?.();
          this.onmessage?.({ data: JSON.stringify({ type: 'token', token: 'Swarm OK' }) });
          this.onclose?.({ code: 1000 });
        });
      }
      send(raw) { sentWsPayload = JSON.parse(raw); }
      close() {}
    };
    await streamChatMessage({ message: '/architect map repo', sessionId: 's-v2', agentMode: 'full' });
    assert.deepStrictEqual(sentWsPayload, {
      message: '/architect map repo',
      sessionId: 's-v2',
      agentMode: 'full'
    });

    // 5. System A GEMINI.md §10.3 check: zero hardcoded hex literals in EngineeringPanel.jsx & SettingsModal.jsx
    for (const relPath of ['./src/components/EngineeringPanel.jsx', './src/components/SettingsModal.jsx']) {
      const src = fs.readFileSync(new URL(relPath, import.meta.url), 'utf-8');
      const hexMatches = src.match(/#[0-9a-fA-F]{3,8}\b/g) || [];
      assert.deepStrictEqual(hexMatches, [], `${relPath} must use CSS custom properties only, found: ${hexMatches.join(', ')}`);
    }

    // 6. VS Code IDE companion enforces strict 127.0.0.1 loopback URL resolution
    const vscodeExt = requireCjs('../extensions/vscode/extension.js');
    assert.strictEqual(vscodeExt.LOOPBACK_HOST, '127.0.0.1');
    assert.strictEqual(vscodeExt.resolveBaseUrl(9123), 'http://127.0.0.1:9123');
    assert.strictEqual(vscodeExt.resolveBaseUrl(-1), 'http://127.0.0.1:8000');

    // 7. Browser __INTELLEGO_ENGINE_URL__ override honors loopback and rejects non-loopback hosts
    globalThis.window = { __INTELLEGO_ENGINE_URL__: 'http://127.0.0.1:45399' };
    assert.strictEqual(await getEngineBaseUrl(), 'http://127.0.0.1:45399');
    globalThis.window = { __INTELLEGO_ENGINE_URL__: 'http://evil.example.com:9000' };
    assert.strictEqual(await getEngineBaseUrl(), 'http://127.0.0.1:8000');
  } finally {
    if (prevWindow === undefined) delete globalThis.window;
    else globalThis.window = prevWindow;
    if (prevFetch === undefined) delete globalThis.fetch;
    else globalThis.fetch = prevFetch;
    if (prevWebSocket === undefined) delete globalThis.WebSocket;
    else globalThis.WebSocket = prevWebSocket;
  }
});
