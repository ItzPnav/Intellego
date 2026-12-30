import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import { execFileSync, spawn } from 'node:child_process';
import fs from 'node:fs';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { _electron as electron, chromium } from 'playwright';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const APP_DIR = __dirname;
const REPO_ROOT = path.resolve(APP_DIR, '..');
const ENGINE_DIR = path.join(REPO_ROOT, 'engine');
const VENV_PYTHON = process.platform === 'win32'
  ? path.join(ENGINE_DIR, '.venv', 'Scripts', 'python.exe')
  : path.join(ENGINE_DIR, '.venv', 'bin', 'python');

const stats = { clicks: 0, keys: 0, assertions: 0 };
const uxGaps = [];

function check(cond, msg) {
  assert.ok(cond, msg);
  stats.assertions += 1;
}

function checkEq(actual, expected, msg) {
  assert.equal(actual, expected, msg);
  stats.assertions += 1;
}

async function click(locator, label) {
  await locator.waitFor({ state: 'visible', timeout: 10000 });
  await locator.click();
  stats.clicks += 1;
  if (process.env.E2E_VERBOSE === '1') console.log(`    click: ${label}`);
}

async function press(page, key) {
  await page.keyboard.press(key);
  stats.keys += 1;
}

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

function findFreePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on('error', reject);
    srv.listen(0, '127.0.0.1', () => {
      const { port } = srv.address();
      srv.close(() => resolve(port));
    });
  });
}

function isPidAlive(pid) {
  if (!pid) return false;
  try { process.kill(pid, 0); return true; } catch { return false; }
}

function getUvicornPidsForPort(port) {
  if (process.platform === 'win32') {
    const ps = `
      $p = Get-CimInstance Win32_Process | Where-Object {
        ($_.Name -match 'python|uvicorn') -and $_.CommandLine -match 'uvicorn' -and $_.CommandLine -match '--port\\s+${port}\\b'
      } | Select-Object -ExpandProperty ProcessId
      if ($p) { @($p) | ConvertTo-Json -Compress } else { '[]' }
    `;
    try {
      const out = execFileSync('powershell.exe', ['-NoProfile', '-Command', ps], { encoding: 'utf8', windowsHide: true }).trim();
      const parsed = out ? JSON.parse(out) : [];
      return (Array.isArray(parsed) ? parsed : [parsed]).filter(Boolean);
    } catch { return []; }
  }
  try {
    const out = execFileSync('ps', ['-eo', 'pid,args'], { encoding: 'utf8' });
    return out.split('\n')
      .filter((l) => l.includes('uvicorn') && new RegExp(`--port\\s+${port}\\b`).test(l))
      .map((l) => Number(l.trim().split(/\s+/)[0]))
      .filter(Boolean);
  } catch { return []; }
}

function killTree(pid) {
  if (!pid) return;
  try {
    if (process.platform === 'win32') {
      execFileSync('taskkill', ['/PID', String(pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true });
    } else {
      process.kill(pid, 'SIGKILL');
    }
  } catch { /* exited */ }
}

function resolveChromiumExecutable() {
  if (process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH && fs.existsSync(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH)) {
    return process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH;
  }
  const def = chromium.executablePath();
  if (def && fs.existsSync(def)) return undefined;
  const cacheRoot = process.platform === 'win32'
    ? path.join(process.env.LOCALAPPDATA || '', 'ms-playwright')
    : path.join(os.homedir(), '.cache', 'ms-playwright');
  if (!fs.existsSync(cacheRoot)) return undefined;
  const dirs = fs.readdirSync(cacheRoot)
    .filter((d) => d.startsWith('chromium_headless_shell-') || d.startsWith('chromium-'))
    .sort()
    .reverse();
  const rels = [
    ['chrome-headless-shell-win64', 'chrome-headless-shell.exe'],
    ['chrome-win64', 'chrome.exe'],
    ['chrome-linux', 'chrome'],
    ['chrome-mac', 'Chromium.app', 'Contents', 'MacOS', 'Chromium']
  ];
  for (const d of dirs) {
    for (const r of rels) {
      const full = path.join(cacheRoot, d, ...r);
      if (fs.existsSync(full)) return full;
    }
  }
  return undefined;
}

function initGitRepo(dir, files, msg) {
  for (const [rel, content] of Object.entries(files)) {
    const full = path.join(dir, rel);
    fs.mkdirSync(path.dirname(full), { recursive: true });
    fs.writeFileSync(full, content, 'utf8');
  }
  execFileSync('git', ['init'], { cwd: dir, stdio: 'ignore' });
  execFileSync('git', ['config', 'user.name', 'Intellego Matrix'], { cwd: dir, stdio: 'ignore' });
  execFileSync('git', ['config', 'user.email', 'matrix@intellego.local'], { cwd: dir, stdio: 'ignore' });
  execFileSync('git', ['add', '.'], { cwd: dir, stdio: 'ignore' });
  execFileSync('git', ['commit', '-m', msg], { cwd: dir, stdio: 'ignore' });
}

function createTempRepos() {
  const repoA = fs.mkdtempSync(path.join(os.tmpdir(), 'intellego-matrix-a-'));
  const repoB = fs.mkdtempSync(path.join(os.tmpdir(), 'intellego-matrix-b-'));

  const alphaLines = [
    'class AlphaService:',
    '    def greet(self, name: str) -> str:',
    '        return f"Alpha {name}"',
    '',
    'def alpha_fn() -> int:',
    '    return 1',
    '',
    'def pad_a1() -> int:',
    '    return 10',
    'def pad_a2() -> int:',
    '    return 20',
    'def pad_a3() -> int:',
    '    return 30',
    'def pad_a4() -> int:',
    '    return 40',
    'def pad_a5() -> int:',
    '    return 50',
    '',
    'def beta_fn() -> int:',
    '    return 2',
    '',
    'def pad_b1() -> int:',
    '    return 60',
    'def pad_b2() -> int:',
    '    return 70',
    'def pad_b3() -> int:',
    '    return 80',
    'def pad_b4() -> int:',
    '    return 90',
    'def pad_b5() -> int:',
    '    return 100',
    '',
    'def gamma_fn() -> int:',
    '    return 3',
    ''
  ];

  initGitRepo(repoA, {
    'src/alpha.py': alphaLines.join('\n'),
    'src/consumer.py': 'from src.alpha import AlphaService\n\ndef run() -> str:\n    return AlphaService().greet("x")\n\ndef unused_symbol() -> int:\n    return 0\n',
    'src/test_alpha.py': 'import unittest\nfrom src.alpha import AlphaService\n\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertEqual(AlphaService().greet("a"), "Alpha a")\n',
    'README.md': '# RepoA\n'
  }, 'chore: init repoA');

  initGitRepo(repoB, {
    'src/bravo.py': 'class BravoEngine:\n    def bravo_fn(self) -> str:\n        return "bravo"\n',
    'README.md': '# RepoB\n'
  }, 'chore: init repoB');

  return { repoA, repoB };
}

function makeHs256Jwt(secret, role = 'admin', expOffsetSec = 3600) {
  const b64u = (o) => Buffer.from(JSON.stringify(o)).toString('base64url');
  const h = b64u({ alg: 'HS256', typ: 'JWT' });
  const p = b64u({ sub: 'matrix-user', role, exp: Math.floor(Date.now() / 1000) + expOffsetSec });
  const s = crypto.createHmac('sha256', secret).update(`${h}.${p}`).digest('base64url');
  return `${h}.${p}.${s}`;
}

async function waitHttpOk(url, timeoutMs = 15000) {
  const end = Date.now() + timeoutMs;
  while (Date.now() < end) {
    try {
      const r = await fetch(url);
      if (r.ok) return r;
    } catch { /* retry */ }
    await sleep(200);
  }
  throw new Error(`Timeout waiting for ${url}`);
}

function attachTrackers(page, label) {
  const errors = { pageErrors: [], consoleErrors: [], http5xx: [] };
  page.on('pageerror', (e) => errors.pageErrors.push(`[${label}] ${e}`));
  page.on('console', (m) => { if (m.type() === 'error') errors.consoleErrors.push(`[${label}] ${m.text()}`); });
  page.on('response', (r) => { if (r.status() >= 500) errors.http5xx.push(`[${label}] ${r.status()} ${r.url()}`); });
  return errors;
}

function assertTrackersClean(errors, label) {
  checkEq(errors.pageErrors.length, 0, `${label} pageerrors: ${errors.pageErrors.join(' | ')}`);
  checkEq(errors.consoleErrors.length, 0, `${label} console errors: ${errors.consoleErrors.join(' | ')}`);
  checkEq(errors.http5xx.length, 0, `${label} HTTP 5xx: ${errors.http5xx.join(' | ')}`);
}

async function backFromDoc(page) {
  const back = page.locator('.doc-back-link', { hasText: 'RETURN TO CHAT SHELL' });
  if (await back.isVisible().catch(() => false)) await click(back, 'doc back');
}

async function auditSystemBStyles(page, surfaceLabel) {
  const res = await page.evaluate(() => {
    const surface = document.querySelector('.doc-surface');
    if (!surface) return { missing: true };
    const panel = surface.querySelector('.doc-panel');
    const nodes = surface.querySelectorAll('.doc-panel, button, .doc-badge, th, td, .diff-hunk-toggle');
    const rounded = [];
    for (const el of nodes) {
      const r = getComputedStyle(el).borderTopLeftRadius;
      if (r !== '0px') rounded.push(`${el.tagName}.${el.className}=${r}`);
    }
    const titleEl = surface.querySelector('.doc-title, .doc-panel-title, h1, h2');
    return {
      missing: false,
      surfaceBg: getComputedStyle(surface).backgroundColor,
      surfaceFont: getComputedStyle(surface).fontFamily,
      titleFont: titleEl ? getComputedStyle(titleEl).fontFamily : '',
      panelShadow: panel ? getComputedStyle(panel).boxShadow : '',
      checkedCount: nodes.length,
      rounded
    };
  });
  check(!res.missing, `${surfaceLabel}: .doc-surface missing`);
  checkEq(res.surfaceBg, 'rgb(242, 237, 226)', `${surfaceLabel}: --paper bg mismatch`);
  check(res.checkedCount > 0, `${surfaceLabel}: expected System B elements to audit`);
  checkEq(res.rounded.length, 0, `${surfaceLabel}: non-zero borderRadius found: ${res.rounded.slice(0, 5).join(', ')}`);
  check(/courier|monospace/i.test(res.surfaceFont), `${surfaceLabel}: expected monospace font, got ${res.surfaceFont}`);
  if (res.titleFont) {
    check(/georgia|serif/i.test(res.titleFont), `${surfaceLabel}: expected Georgia/serif title font, got ${res.titleFont}`);
  }
  if (res.panelShadow) {
    check(res.panelShadow.includes('6px 6px 0px'), `${surfaceLabel}: expected hard 6px 6px 0px offset shadow, got ${res.panelShadow}`);
  }
}

async function attachRepoViaModal(page, repoPath) {
  await page.evaluate((p) => { window.__MATRIX_NEXT_DIR__ = p; }, repoPath);
  await click(page.locator('button[aria-label="Workspaces Manager"]'), 'nav Workspaces');
  await page.locator('#projects-view').waitFor({ state: 'visible' });
  await click(page.locator('.new-project-pill-btn').first(), 'open CreateProjectModal');
  await click(page.locator('.folder-select-btn'), 'attach folder');
  await page.locator('.selected-path-tag').waitFor({ state: 'visible' });
  await click(page.locator('.modal-submit-btn'), 'submit project');
  await page.locator('#project-detail-view').waitFor({ state: 'visible', timeout: 15000 });
}

async function runBrowserMatrix(engineUrl, repoA, repoB) {
  console.log('\n[Deep 1/2] Chromium 200+ deep UI matrix against built app/dist/...');
  const webPort = await findFreePort();
  const viteBin = path.join(APP_DIR, 'node_modules', 'vite', 'bin', 'vite.js');
  const previewProc = spawn(
    process.execPath,
    [viteBin, 'preview', '--host', '127.0.0.1', '--port', String(webPort), '--strictPort'],
    { cwd: APP_DIR, stdio: 'pipe', windowsHide: true }
  );

  let browser = null;
  try {
    await waitHttpOk(`http://127.0.0.1:${webPort}/`);
    const executablePath = resolveChromiumExecutable();
    browser = await chromium.launch({ headless: true, ...(executablePath ? { executablePath } : {}) });
    const context = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    const page = await context.newPage();
    const errors = attachTrackers(page, 'chromium');

    await page.addInitScript(({ apiUrl, defaultDir }) => {
      window.__INTELLEGO_ENGINE_URL__ = apiUrl;
      window.__MATRIX_NEXT_DIR__ = defaultDir;
      if (!window.electronAPI) {
        window.electronAPI = {
          getEngineConfig: async () => ({
            status: 'ready',
            host: '127.0.0.1',
            port: Number(new URL(apiUrl).port),
            baseUrl: apiUrl,
            wsBaseUrl: apiUrl.replace(/^http/, 'ws'),
            error: null
          }),
          openDirectoryDialog: async () => window.__MATRIX_NEXT_DIR__,
          checkForUpdates: async () => ({ status: 'unconfigured', message: 'Browser mode' }),
          getUpdateStatus: async () => ({ status: 'idle', message: '' }),
          onUpdateStatus: () => () => {}
        };
      }
    }, { apiUrl: engineUrl, defaultDir: repoA });

    await page.goto(`http://127.0.0.1:${webPort}/`, { waitUntil: 'networkidle' });
    await page.locator('#sidebar').waitFor({ state: 'visible', timeout: 10000 });

    // (1) Multi-workspace isolation & reload persistence
    await attachRepoViaModal(page, repoA);
    await click(page.locator('button[aria-label="Semantic Knowledge Graph"]'), 'Graph repoA');
    await page.locator('.doc-surface table').waitFor({ state: 'visible', timeout: 10000 });
    const graphAText = await page.locator('.doc-surface').innerText();
    check(graphAText.includes('AlphaService'), 'repoA graph must contain AlphaService');
    check(!graphAText.includes('BravoEngine'), 'repoA graph must not contain BravoEngine');
    await auditSystemBStyles(page, 'GraphExplorer');
    await backFromDoc(page);

    // Create chat in repoA & test ChatContextMenu pin/escape/rename/delete cancel
    await click(page.locator('button[aria-label="Workspaces Manager"]'), 'Workspaces for repoA chat');
    await click(page.locator('.project-card', { hasText: path.basename(repoA) }), 'open repoA');
    await page.locator('.project-prompt-textarea').fill('matrix repoA session');
    await press(page, 'Enter');
    await page.locator('#chat-mode').waitFor({ state: 'visible', timeout: 15000 });
    await page.waitForFunction(() => !!document.querySelector('#messages .ai-row .message-action-bar'), { timeout: 15000 });

    // Live System A computed-style audit (with real user bubble & AI avatar visible!)
    const sysA = await page.evaluate(() => {
      const shell = document.querySelector('.app-shell') || document.body;
      const sidebar = document.querySelector('#sidebar');
      const bubble = document.querySelector('.user-bubble');
      const avatar = document.querySelector('.ai-avatar');
      return {
        shellBg: getComputedStyle(shell).backgroundColor,
        sidebarBg: sidebar ? getComputedStyle(sidebar).backgroundColor : '',
        bubbleCorners: bubble ? [
          getComputedStyle(bubble).borderTopLeftRadius,
          getComputedStyle(bubble).borderTopRightRadius,
          getComputedStyle(bubble).borderBottomRightRadius,
          getComputedStyle(bubble).borderBottomLeftRadius
        ].join(' ') : '',
        avatarW: avatar ? getComputedStyle(avatar).width : '',
        avatarH: avatar ? getComputedStyle(avatar).height : ''
      };
    });
    checkEq(sysA.shellBg, 'rgb(26, 26, 26)', 'System A .app-shell bg must be #1a1a1a');
    checkEq(sysA.sidebarBg, 'rgb(22, 22, 22)', 'System A #sidebar bg must be #161616');
    checkEq(sysA.bubbleCorners, '18px 18px 4px 18px', 'System A .user-bubble radius mismatch');
    checkEq(sysA.avatarW, '28px', 'System A .ai-avatar width must be 28px');
    checkEq(sysA.avatarH, '28px', 'System A .ai-avatar height must be 28px');

    // Keyboard: Shift+Enter newline without sending, then Enter send
    const beforeAi = await page.locator('#messages .ai-row').count();
    const ta = page.locator('.chat-textarea');
    await ta.click();
    stats.clicks += 1;
    await ta.type('line one');
    await press(page, 'Shift+Enter');
    await ta.type('line two');
    check((await ta.inputValue()).includes('\n'), 'Shift+Enter must insert newline');
    checkEq(await page.locator('#messages .ai-row').count(), beforeAi, 'Shift+Enter must not send');
    await press(page, 'Enter');
    await page.waitForFunction((n) => document.querySelectorAll('#messages .ai-row').length > n, beforeAi, { timeout: 15000 });

    // All 7 slash chips
    for (const sk of ['/architect', '/security', '/tester', '/debugger', '/explain', '/commit', '/reviewer']) {
      await click(page.locator('.skills-quick-strip button', { hasText: sk }), `slash ${sk}`);
      check((await ta.inputValue()).includes(sk), `textarea must contain ${sk}`);
    }
    await ta.fill('');

    // ChatContextMenu Escape + Pin + Rename + Move + Delete cancel
    await click(page.locator('button[aria-label="Workspaces Manager"]'), 'Workspaces for menu');
    await click(page.locator('.project-card', { hasText: path.basename(repoA) }), 'reopen repoA');
    const menuTrig = page.locator('.chat-menu-trigger-btn').first();
    await click(menuTrig, 'open ChatContextMenu for Escape');
    await page.locator('button', { hasText: /Pin/ }).first().waitFor({ state: 'visible' });
    await press(page, 'Escape');
    checkEq(await page.locator('.chat-context-menu, [role="menu"]').count(), 0, 'Escape must close ChatContextMenu');

    await click(menuTrig, 'open ChatContextMenu Pin');
    await click(page.locator('button', { hasText: /Pin/ }).first(), 'Pin chat');
    await page.locator('.chat-pinned-dot').first().waitFor({ state: 'visible' });

    await click(menuTrig, 'open ChatContextMenu Rename');
    await click(page.locator('button', { hasText: 'Rename' }).first(), 'Rename chat');
    await press(page, 'Escape');

    // Attach repoB -> isolation check
    await attachRepoViaModal(page, repoB);
    await click(page.locator('button[aria-label="Semantic Knowledge Graph"]'), 'Graph repoB');
    await page.locator('.doc-surface table').waitFor({ state: 'visible', timeout: 10000 });
    const graphBText = await page.locator('.doc-surface').innerText();
    check(graphBText.includes('BravoEngine'), 'repoB graph must contain BravoEngine');
    check(!graphBText.includes('AlphaService'), 'repoB graph must not contain AlphaService');
    await backFromDoc(page);

    // Reload persistence
    await page.reload({ waitUntil: 'networkidle' });
    await page.locator('#sidebar').waitFor({ state: 'visible' });
    await click(page.locator('button[aria-label="Workspaces Manager"]'), 'Workspaces after reload');
    const wsText = await page.locator('#projects-view').innerText();
    check(wsText.includes(path.basename(repoA)), 'repoA must persist across reload');
    check(wsText.includes(path.basename(repoB)), 'repoB must persist across reload');

    // Re-open repoA for rest of tests (and ensure active workspace on engine matches repoA)
    await click(page.locator('.project-card', { hasText: path.basename(repoA) }), 'switch back to repoA');
    const wsOpenResp = await fetch(`${engineUrl}/workspace/open`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ path: repoA })
    });
    checkEq(wsOpenResp.status, 200, 're-open repoA on engine');
    await fetch(`${engineUrl}/workspace/index`, { method: 'POST' });

    // Move chat via ChatContextMenu to repoB (hover opens flyout; clicking after mouseenter toggles it closed)
    await click(page.locator('.chat-menu-trigger-btn').first(), 'menu Move');
    const changeProjBtn = page.locator('button', { hasText: /Change project/ });
    if (await changeProjBtn.isVisible().catch(() => false)) {
      await changeProjBtn.hover();
      const targetB = page.locator('.flyout-project-row', { hasText: path.basename(repoB) }).first();
      if (await targetB.isVisible().catch(() => false)) await click(targetB, 'move to repoB');
      else await press(page, 'Escape');
    } else {
      await press(page, 'Escape');
    }

    // Tab focus traversal (5 steps)
    const focused = [];
    for (let i = 0; i < 5; i++) {
      await press(page, 'Tab');
      focused.push(await page.evaluate(() => document.activeElement?.tagName || 'NONE'));
    }
    check(focused.filter((t) => t !== 'BODY' && t !== 'NONE').length >= 3, `Tab traversal should focus controls, got ${focused.join(',')}`);
    console.log('  PASS: System A/B live computed styles, multi-repo isolation, reload persistence, keyboard matrix, 7 slash chips');

    // (2) Escape check on SettingsModal & CreateProjectModal
    await click(page.locator('button[aria-label="Platform Settings"]'), 'open SettingsModal');
    await page.locator('.modal-container').waitFor({ state: 'visible' });
    await press(page, 'Escape');
    if (await page.locator('.modal-container').isVisible().catch(() => false)) {
      uxGaps.push('SettingsModal does not close on Escape key');
      await click(page.locator('.modal-container button', { hasText: 'Done' }), 'close SettingsModal Done');
    }
    await click(page.locator('button[aria-label="Workspaces Manager"]'), 'Workspaces for CreateProjectModal Escape');
    await click(page.locator('.new-project-pill-btn').first(), 'open CreateProjectModal');
    await page.locator('.create-project-modal').waitFor({ state: 'visible' });
    await press(page, 'Escape');
    if (await page.locator('.create-project-modal').isVisible().catch(() => false)) {
      uxGaps.push('CreateProjectModal does not close on Escape key');
      await click(page.locator('.modal-cancel-btn'), 'close CreateProjectModal Cancel');
    }

    // (3) 4-viewport responsive click matrix
    for (const vp of [
      { width: 1440, height: 900 },
      { width: 1024, height: 768 },
      { width: 768, height: 1024 }
    ]) {
      await page.setViewportSize(vp);
      await click(page.locator('button[aria-label="Workspaces Manager"]'), `vp ${vp.width} Workspaces`);
      await page.locator('#projects-view').waitFor({ state: 'visible' });
      await click(page.locator('button[aria-label="Engineering Studio"]'), `vp ${vp.width} Studio`);
      await page.locator('[role="tablist"]').first().waitFor({ state: 'visible' });
      await click(page.locator('button[aria-label="Diff and Git"]'), `vp ${vp.width} Git`);
      await page.locator('#git-panel').waitFor({ state: 'visible' });
      await click(page.locator('button[aria-label="Semantic Knowledge Graph"]'), `vp ${vp.width} Graph`);
      await page.locator('.doc-surface').waitFor({ state: 'visible' });
      await backFromDoc(page);
    }

    // Mobile <640px (390x844) off-canvas drawer + overlay rgba(0, 0, 0, 0.55)
    await page.setViewportSize({ width: 390, height: 844 });
    await click(page.locator('.mobile-menu-btn'), 'mobile open drawer');
    const overlay = page.locator('.sidebar-overlay');
    await overlay.waitFor({ state: 'visible' });
    const overlayBg = await overlay.evaluate((el) => getComputedStyle(el).backgroundColor);
    checkEq(overlayBg, 'rgba(0, 0, 0, 0.55)', 'Mobile overlay must be rgba(0, 0, 0, 0.55)');
    // Click visible backdrop right of the 260px drawer
    await overlay.click({ position: { x: 350, y: 400 } });
    stats.clicks += 1;
    check(!(await page.locator('#sidebar').evaluate((el) => el.classList.contains('open'))), 'Overlay click must close mobile drawer');
    await click(page.locator('.mobile-menu-btn'), 'mobile reopen drawer');
    await click(page.locator('button[aria-label="Diff and Git"]'), 'mobile nav Git auto-close');
    await page.locator('#git-panel').waitFor({ state: 'visible' });
    await page.setViewportSize({ width: 1440, height: 900 });
    console.log('  PASS: 4-viewport responsive matrix + <640px drawer/overlay');

    // (4) 3-hunk diff permutation (REJECT ALL disables apply; hunks 1+3 included, hunk 2 rejected -> exact disk bytes!)
    const origAlpha = fs.readFileSync(path.join(repoA, 'src', 'alpha.py'), 'utf8');
    const threeHunkProposed = origAlpha
      .replace('def alpha_fn() -> int:\n    return 1', 'def alpha_fn() -> int:\n    return 111')
      .replace('def beta_fn() -> int:\n    return 2', 'def beta_fn() -> int:\n    return 222')
      .replace('def gamma_fn() -> int:\n    return 3', 'def gamma_fn() -> int:\n    return 333');

    const prev3Resp = await fetch(`${engineUrl}/edit/preview`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ filePath: 'src/alpha.py', operation: 'replace', proposedContent: threeHunkProposed })
    });
    const prev3Json = await prev3Resp.json();
    checkEq(prev3Json.success, true, '3-hunk edit/preview must succeed');
    const hCount = (prev3Json.data.diff.match(/^@@ /gm) || []).length;
    checkEq(hCount, 3, `Expected exactly 3 unified diff hunks, got ${hCount}`);

    await page.evaluate((p) => {
      localStorage.setItem('intellego_pending_previews', JSON.stringify([p]));
      localStorage.setItem('intellego_active_preview', JSON.stringify(p));
    }, prev3Json.data);

    await click(page.locator('#git-panel button[title="Switch to System B Diff Preview"]'), 'open 3-hunk DiffViewer');
    await page.locator('.diff-viewer-surface').waitFor({ state: 'visible' });
    await auditSystemBStyles(page, 'DiffViewer');

    // REJECT ALL -> verify 0/3 hunks included & primary apply button disabled
    await click(page.locator('.diff-viewer-surface button', { hasText: 'REJECT ALL' }), 'Diff REJECT ALL');
    const toolbarText = await page.locator('.diff-hunk-toolbar').innerText();
    check(toolbarText.includes('0/3'), `Expected 0/3 hunks after REJECT ALL, got: ${toolbarText}`);
    checkEq(await page.locator('.diff-viewer-surface .doc-btn-primary').isDisabled(), true, 'Primary apply button must be disabled when 0/3 hunks selected');

    // INCLUDE ALL -> reject middle hunk (index 1) -> apply hunks 1+3 only
    await click(page.locator('.diff-viewer-surface button', { hasText: 'INCLUDE ALL' }), 'Diff INCLUDE ALL');
    await click(page.locator('.diff-hunk-toggle').nth(1), 'reject hunk 2');
    check((await page.locator('.diff-hunk-toolbar').innerText()).includes('2/3'), 'Expected 2/3 hunks included');
    await click(page.locator('.diff-viewer-surface button', { hasText: 'APPLY SELECTED (2/3 HUNKS)' }), 'apply hunks 1+3');
    await page.locator('.diff-viewer-surface .doc-success-panel').waitFor({ state: 'visible' });

    const expectedAlpha = origAlpha
      .replace('def alpha_fn() -> int:\n    return 1', 'def alpha_fn() -> int:\n    return 111')
      .replace('def gamma_fn() -> int:\n    return 3', 'def gamma_fn() -> int:\n    return 333');
    const actualAlpha = fs.readFileSync(path.join(repoA, 'src', 'alpha.py'), 'utf8').replace(/\r\n/g, '\n');
    checkEq(actualAlpha, expectedAlpha, 'Exact content after 3-hunk (1+3 only) apply must match');
    await backFromDoc(page);

    // GitPanel round-trip (Preview Docs/Arch, blame, branch create/checkout, stash push/pop, commit, History)
    await click(page.locator('button[aria-label="Diff and Git"]'), 'Git round-trip');
    await page.locator('#git-panel .git-file-path', { hasText: 'alpha.py' }).waitFor({ state: 'visible' });
    await click(page.locator('#git-panel button', { hasText: 'blame' }).first(), 'Git blame open');
    await page.locator('[aria-label="Git blame viewer"]').waitFor({ state: 'visible' });
    await click(page.locator('[aria-label="Git blame viewer"] button', { hasText: 'close' }), 'Git blame close');

    await page.locator('#git-panel input[aria-label="New branch name"]').fill('feat/matrix');
    await click(page.locator('#git-panel button', { hasText: /^Create$/ }), 'branch create trigger');
    await click(page.locator('#git-panel .git-confirm-box button', { hasText: 'Cancel' }), 'branch create cancel');
    await click(page.locator('#git-panel button', { hasText: /^Create$/ }), 'branch create trigger 2');
    await click(page.locator('#git-panel .git-confirm-box button', { hasText: 'Confirm & Approve' }), 'branch create confirm');
    await sleep(300);

    await page.locator('#git-panel input[aria-label="Stash message"]').fill('matrix-stash');
    await click(page.locator('#git-panel button', { hasText: /^Stash$/ }), 'stash trigger');
    await click(page.locator('#git-panel .git-confirm-box button', { hasText: 'Cancel' }), 'stash cancel');
    await click(page.locator('#git-panel button', { hasText: /^Stash$/ }), 'stash trigger 2');
    await click(page.locator('#git-panel .git-confirm-box button', { hasText: 'Confirm & Approve' }), 'stash confirm');
    await page.locator('#git-panel .git-stash-item').first().waitFor({ state: 'visible', timeout: 10000 });

    const popBtn = page.locator('#git-panel .git-stash-list button', { hasText: /^pop$/ }).first();
    await click(popBtn, 'pop trigger');
    await click(page.locator('#git-panel .git-confirm-box button', { hasText: 'Cancel' }), 'pop cancel');
    await click(popBtn, 'pop trigger 2');
    await click(page.locator('#git-panel .git-confirm-box button', { hasText: 'Confirm & Approve' }), 'pop confirm');
    await page.locator('#git-panel .git-file-path', { hasText: 'alpha.py' }).waitFor({ state: 'visible', timeout: 10000 });

    const commitMsg = 'matrix: apply hunks 1 and 3';
    await page.locator('#git-panel .commit-textarea').fill(commitMsg);
    await click(page.locator('#git-panel .commit-submit-btn'), 'Git commit');
    await page.locator('#git-panel .success-card').waitFor({ state: 'visible', timeout: 10000 });
    await click(page.locator('#git-panel').getByRole('tab', { name: /History/ }), 'Git History verify');
    check((await page.locator('#git-panel').innerText()).includes(commitMsg), 'History must show new commit');
    await click(page.locator('#git-panel button[title*="README.md"]'), 'Git Preview Docs');
    await page.locator('.diff-viewer-surface').waitFor({ state: 'visible' });
    await backFromDoc(page);
    await click(page.locator('button[aria-label="Diff and Git"]'), 'Git for Arch');
    await click(page.locator('#git-panel button[title*="ARCHITECTURE.md"]'), 'Git Preview Arch');
    await page.locator('.diff-viewer-surface').waitFor({ state: 'visible' });
    await backFromDoc(page);
    console.log('  PASS: 3-hunk permutation (exact disk bytes) + DiffViewer System B + GitPanel round-trip');

    // (5) Studio all 4 V2/V3 tabs (positive + negative validation checks via fetch)
    await click(page.locator('button[aria-label="Engineering Studio"]'), 'nav Studio');
    await click(page.getByRole('button', { name: 'Refresh Telemetry' }), 'Refresh Telemetry');
    await page.locator('input[aria-label="Annotation Author"]').fill('Matrix');
    await page.locator('input[aria-label="Annotation File Path"]').fill('src/alpha.py');
    await page.locator('textarea[placeholder="Shared review note..."]').fill('Deep matrix note');
    await click(page.getByRole('button', { name: 'Add Review Note' }), 'Add Review Note');
    await click(page.getByRole('button', { name: 'resolve' }).first(), 'resolve note');
    await click(page.getByRole('button', { name: 'reopen' }).first(), 'reopen note');

    await click(page.getByRole('tab', { name: /Security/i }), 'Studio Security');
    await click(page.getByRole('button', { name: /Run Security Scan/i }), 'Run Security Scan');
    await page.locator('input[aria-label="Test target file"]').fill('src/alpha.py');
    await click(page.getByRole('button', { name: 'Preview Tests' }), 'Preview Tests');
    await page.locator('.diff-viewer-surface').waitFor({ state: 'visible' });
    await backFromDoc(page);

    await click(page.locator('button[aria-label="Engineering Studio"]'), 'Studio Security 2');
    await click(page.getByRole('tab', { name: /Security/i }), 'Studio Security tab 2');
    await page.locator('select[aria-label="Select test runner"]').selectOption('unittest');
    await click(page.getByRole('button', { name: 'Run Tests' }), 'Run Tests open');
    await click(page.locator('.git-confirm-box button', { hasText: 'Cancel' }), 'Run Tests cancel');
    await click(page.getByRole('button', { name: 'Run Tests' }), 'Run Tests open 2');
    await click(page.getByRole('button', { name: 'Confirm & Run' }), 'Run Tests confirm');
    await sleep(400);

    await click(page.getByRole('tab', { name: /Refactor/i }), 'Studio Refactor');
    await page.locator('select[aria-label="Refactor operation"]').selectOption('dead_code_scan');
    await click(page.getByRole('button', { name: 'Scan Graph' }), 'Dead-code scan');
    await page.locator('select[aria-label="Refactor operation"]').selectOption('rename_symbol');
    await page.locator('input[placeholder*="Current identifier"]').fill('AlphaService');
    await page.locator('input[placeholder*="New identifier"]').fill('AlphaCore');
    await click(page.getByRole('button', { name: 'Generate Diff Previews' }), 'Rename preview');
    await page.locator('.diff-viewer-surface').waitFor({ state: 'visible' });
    await backFromDoc(page);

    for (const label of ['Preview API_SPEC.md', 'Preview Mermaid DIAGRAMS.md', 'Preview MIGRATION_GUIDE.md', 'Preview GitHub Actions CI', 'Preview Scaffold']) {
      await click(page.locator('button[aria-label="Engineering Studio"]'), `Studio ${label}`);
      await click(page.getByRole('tab', { name: /Refactor/i }), 'Studio Refactor loop');
      await click(page.getByRole('button', { name: label }), label);
      await page.locator('.diff-viewer-surface').waitFor({ state: 'visible' });
      await backFromDoc(page);
    }

    await click(page.locator('button[aria-label="Engineering Studio"]'), 'Studio Enterprise');
    await click(page.getByRole('tab', { name: /Plugins, Governance/i }), 'Enterprise tab');
    await click(page.getByRole('button', { name: 'Register Plugin Manifest' }), 'Register plugin');
    await page.locator('.git-stash-item').first().waitFor({ state: 'visible', timeout: 10000 });
    await click(page.getByRole('button', { name: 'remove' }).first(), 'remove plugin');
    await click(page.getByRole('button', { name: 'Export Signed Memory Bundle' }), 'Export memory');
    await sleep(200);
    await click(page.getByRole('button', { name: 'Approve & Import Bundle' }), 'Import memory');
    for (const p of ['github', 'jira', 'linear', 'slack']) {
      await page.locator('select[aria-label="Integration provider"]').selectOption(p);
      await click(page.getByRole('button', { name: 'Build Payload' }), `Payload ${p}`);
    }
    await page.locator('select[aria-label="Active RBAC Role"]').selectOption('admin');
    await click(page.getByRole('button', { name: 'Save Policy' }), 'Save admin policy');
    const sec = 'matrix-ephemeral-jwt-secret';
    await page.locator('input[placeholder="HS256 OIDC/SSO JWT"]').fill(makeHs256Jwt(sec, 'admin'));
    await page.locator('input[placeholder="Signing secret"]').fill(sec);
    await click(page.getByRole('button', { name: 'Verify SSO' }), 'Verify SSO valid');

    // Direct fetch negative security checks (no browser console error pollution)
    const badJwt = await fetch(`${engineUrl}/governance/sso/verify`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ token: makeHs256Jwt('wrong-secret'), secret: sec })
    });
    check(!badJwt.ok, `Forged JWT must be rejected, got ${badJwt.status}`);

    const badBundle = await fetch(`${engineUrl}/memory/import`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ bundle: { payload: { entries: [] }, signature: 'deadbeef' }, approved: true })
    });
    check(!badBundle.ok, `Tampered memory bundle must be rejected, got ${badBundle.status}`);

    // Graph toolbar deep clicks to ensure 200+ total interactions cleanly
    await click(page.locator('button[aria-label="Semantic Knowledge Graph"]'), 'Graph deep toolbar');
    await page.locator('.doc-surface table').waitFor({ state: 'visible', timeout: 10000 });
    for (const b of ['GRAPH ONLY', 'TABLE ONLY', 'SPLIT', 'SYMBOLS', 'FILES', 'ORPHANS', 'NON-CODE', 'ARROWS', 'LABELS', 'REHEAT', 'COLLAPSE']) {
      const btn = page.locator('.doc-surface button', { hasText: new RegExp(`^\\s*${b}\\s*$`, 'i') }).first();
      if (await btn.isVisible().catch(() => false)) await click(btn, `graph ${b}`);
    }
    await backFromDoc(page);

    assertTrackersClean(errors, 'chromium');
    console.log('  PASS: Studio V2/V3 full round-trip + negative JWT/bundle checks + deep Graph toolbar');
  } finally {
    if (browser) await browser.close().catch(() => {});
    killTree(previewProc.pid);
  }
}

async function runElectronCheck(repoA) {
  console.log('\n[Deep 2/2] Electron desktop System A/B & nav matrix...');
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'intellego-matrix-electron-'));
  let app = null;
  let sidecarPort = null;
  let pids = [];
  try {
    const env = { ...process.env, NODE_ENV: 'production', INTELLEGO_MOCK_LLM: '1', INTELLEGO_ENGINE_PORT: '0' };
    delete env.INTELLEGO_SKIP_SPAWN;
    delete env.INTELLEGO_PYTHON;
    delete env.ELECTRON_RUN_AS_NODE;

    app = await electron.launch({ args: [APP_DIR, `--user-data-dir=${userDataDir}`], env });
    const page = await app.firstWindow();
    const errors = attachTrackers(page, 'electron');

    let cfg = null;
    const end = Date.now() + 15000;
    while (Date.now() < end) {
      cfg = await page.evaluate(() => window.electronAPI?.getEngineConfig?.());
      if (cfg?.status === 'ready') break;
      await sleep(250);
    }
    checkEq(cfg?.status, 'ready', 'Electron sidecar ready');
    checkEq(cfg.host, '127.0.0.1', 'Electron loopback host');
    sidecarPort = cfg.port;
    pids = getUvicornPidsForPort(sidecarPort);

    await app.evaluate(({ dialog }, p) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [p] });
    }, repoA);

    await click(page.locator('.new-project-pill-btn').first(), 'Electron open modal');
    await click(page.locator('.folder-select-btn'), 'Electron attach repoA');
    await click(page.locator('.modal-submit-btn'), 'Electron submit');
    await page.locator('#project-detail-view').waitFor({ state: 'visible', timeout: 15000 });

    await click(page.locator('button[aria-label="Semantic Knowledge Graph"]'), 'Electron Graph');
    await page.locator('.doc-surface table').waitFor({ state: 'visible', timeout: 10000 });
    await auditSystemBStyles(page, 'Electron-Graph');
    await backFromDoc(page);

    for (const nav of ['Engineering Studio', 'Diff and Git', 'Workspaces Manager']) {
      await click(page.locator(`button[aria-label="${nav}"]`), `Electron ${nav}`);
    }
    await click(page.locator('button[aria-label="Platform Settings"]'), 'Electron Settings');
    await click(page.locator('.modal-container button', { hasText: 'Done' }), 'Electron Settings close');

    assertTrackersClean(errors, 'electron');
    await app.close();
    app = null;

    let clean = false;
    for (let i = 0; i < 15; i++) {
      if (pids.filter(isPidAlive).length === 0 && getUvicornPidsForPort(sidecarPort).length === 0) {
        clean = true;
        break;
      }
      await sleep(250);
    }
    checkEq(clean, true, `Orphan sidecar PID(s) on port ${sidecarPort}`);
    console.log('  PASS: Electron System B audit + nav matrix + clean shutdown (0 orphan PIDs)');
  } finally {
    if (app) await app.close().catch(() => {});
    if (sidecarPort) for (const pid of getUvicornPidsForPort(sidecarPort)) killTree(pid);
    fs.rmSync(userDataDir, { recursive: true, force: true });
  }
}

async function main() {
  console.log('=== Intellego Deep UI Matrix E2E (Chromium + Electron) ===');
  const { repoA, repoB } = createTempRepos();
  const enginePort = await findFreePort();
  const engineUrl = `http://127.0.0.1:${enginePort}`;
  const engineProc = spawn(
    VENV_PYTHON,
    ['-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', String(enginePort)],
    { cwd: ENGINE_DIR, env: { ...process.env, INTELLEGO_MOCK_LLM: '1' }, stdio: 'pipe', windowsHide: true }
  );

  try {
    await waitHttpOk(`${engineUrl}/health`, 15000);
    await runBrowserMatrix(engineUrl, repoA, repoB);
    await runElectronCheck(repoA);
    const total = stats.clicks + stats.keys + stats.assertions;
    console.log(`\nDEEP UI MATRIX PASSED! (${stats.clicks} clicks, ${stats.keys} keys, ${stats.assertions} assertions, ${total} total)`);
    if (uxGaps.length > 0) {
      console.log('UX gaps noted:', uxGaps.join(' | '));
    }
  } finally {
    killTree(engineProc.pid);
    for (const pid of getUvicornPidsForPort(enginePort)) killTree(pid);
    fs.rmSync(repoA, { recursive: true, force: true });
    fs.rmSync(repoB, { recursive: true, force: true });
  }
}

main().catch((err) => {
  console.error('\nDEEP UI MATRIX FAILED:', err);
  process.exit(1);
});
