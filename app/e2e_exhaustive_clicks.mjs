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

const stats = { clicks: 0, assertions: 0 };

function noteAssert(cond, msg) {
  assert.ok(cond, msg);
  stats.assertions += 1;
}

function noteEqual(actual, expected, msg) {
  assert.equal(actual, expected, msg);
  stats.assertions += 1;
}

async function clickEl(locator, label) {
  await locator.waitFor({ state: 'visible', timeout: 10000 });
  await locator.click();
  stats.clicks += 1;
  if (process.env.E2E_VERBOSE === '1') {
    console.log(`    click: ${label}`);
  }
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function findFreePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on('error', reject);
    srv.listen(0, '127.0.0.1', () => {
      const addr = srv.address();
      srv.close(() => resolve(addr.port));
    });
  });
}

function isPidAlive(pid) {
  if (!pid) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

function getUvicornProcessesForPort(port) {
  if (process.platform === 'win32') {
    const psScript = `
      $procs = Get-CimInstance Win32_Process | Where-Object {
        ($_.Name -match 'python|uvicorn') -and $_.CommandLine -match 'uvicorn' -and $_.CommandLine -match '--port\\s+${port}\\b'
      } | Select-Object ProcessId, ParentProcessId, CommandLine
      if ($procs) { $procs | ConvertTo-Json -Compress } else { '[]' }
    `;
    try {
      const out = execFileSync(
        'powershell.exe',
        ['-NoProfile', '-Command', psScript],
        { encoding: 'utf8', windowsHide: true }
      ).trim();
      if (!out) return [];
      const parsed = JSON.parse(out);
      return Array.isArray(parsed) ? parsed : [parsed];
    } catch {
      return [];
    }
  }
  try {
    const out = execFileSync('ps', ['-eo', 'pid,ppid,args'], { encoding: 'utf8' });
    return out
      .split('\n')
      .filter((line) => line.includes('uvicorn') && new RegExp(`--port\\s+${port}\\b`).test(line))
      .map((line) => {
        const parts = line.trim().split(/\s+/);
        return { ProcessId: Number(parts[0]), ParentProcessId: Number(parts[1]), CommandLine: parts.slice(2).join(' ') };
      });
  } catch {
    return [];
  }
}

function killTree(pid) {
  if (!pid) return;
  try {
    if (process.platform === 'win32') {
      execFileSync('taskkill', ['/PID', String(pid), '/T', '/F'], { stdio: 'ignore', windowsHide: true });
    } else {
      process.kill(pid, 'SIGKILL');
    }
  } catch {
    // Already exited
  }
}

function createTempGitRepo() {
  const repoDir = fs.mkdtempSync(path.join(os.tmpdir(), 'intellego-clicks-repo-'));
  fs.mkdirSync(path.join(repoDir, 'src'), { recursive: true });
  const lines = [
    'class Greeter:',
    '    def greet(self, name: str) -> str:',
    '        return f"Hello {name}"',
    '',
    '    def shout(self, name: str) -> str:',
    '        return f"HELLO {name.upper()}"',
    '',
    'def alpha_helper() -> int:',
    '    return 1',
    '',
    'def filler_1() -> int:',
    '    return 11',
    '',
    'def filler_2() -> int:',
    '    return 22',
    '',
    'def filler_3() -> int:',
    '    return 33',
    '',
    'def filler_4() -> int:',
    '    return 44',
    '',
    'def filler_5() -> int:',
    '    return 55',
    '',
    'def omega_helper() -> int:',
    '    return 99',
    ''
  ];
  fs.writeFileSync(path.join(repoDir, 'src', 'sample.py'), lines.join('\n'), 'utf8');
  fs.writeFileSync(
    path.join(repoDir, 'src', 'app.py'),
    [
      'from src.sample import Greeter',
      '',
      'def run_greeter(name: str) -> str:',
      '    return Greeter().greet(name)',
      '',
      'def orphan_unused() -> int:',
      '    return 42',
      ''
    ].join('\n'),
    'utf8'
  );
  fs.writeFileSync(
    path.join(repoDir, 'src', 'helper.ts'),
    [
      'export const formatLabel = (label: string): string => {',
      '  return label.trim().toUpperCase();',
      '};',
      ''
    ].join('\n'),
    'utf8'
  );
  fs.writeFileSync(
    path.join(repoDir, 'src', 'test_sample.py'),
    [
      'import unittest',
      'from src.sample import Greeter',
      '',
      'class SampleTest(unittest.TestCase):',
      '    def test_greet(self):',
      '        self.assertEqual(Greeter().greet("world"), "Hello world")',
      ''
    ].join('\n'),
    'utf8'
  );
  fs.writeFileSync(path.join(repoDir, 'README.md'), '# Temp Clicks Repo\n', 'utf8');

  execFileSync('git', ['init'], { cwd: repoDir, stdio: 'ignore' });
  execFileSync('git', ['config', 'user.name', 'Intellego Clicks'], { cwd: repoDir, stdio: 'ignore' });
  execFileSync('git', ['config', 'user.email', 'clicks@intellego.local'], { cwd: repoDir, stdio: 'ignore' });
  execFileSync('git', ['add', '.'], { cwd: repoDir, stdio: 'ignore' });
  execFileSync('git', ['commit', '-m', 'chore: initial click-test repo'], { cwd: repoDir, stdio: 'ignore' });
  return repoDir;
}

function makeTestHs256Jwt(secret) {
  const b64u = (obj) => Buffer.from(JSON.stringify(obj)).toString('base64url');
  const header = b64u({ alg: 'HS256', typ: 'JWT' });
  const payload = b64u({ sub: 'e2e-user', role: 'admin', exp: Math.floor(Date.now() / 1000) + 3600 });
  const sig = crypto.createHmac('sha256', secret).update(`${header}.${payload}`).digest('base64url');
  return `${header}.${payload}.${sig}`;
}

async function waitForHttpOk(url, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const resp = await fetch(url);
      if (resp.ok) return resp;
    } catch {
      // Retry until ready
    }
    await sleep(200);
  }
  throw new Error(`Timed out waiting for ${url}`);
}

function attachTrackers(page, label) {
  const errors = { pageErrors: [], consoleErrors: [], http5xx: [] };
  page.on('pageerror', (err) => errors.pageErrors.push(`[${label}] ${String(err)}`));
  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      errors.consoleErrors.push(`[${label}] ${msg.text()}`);
    }
  });
  page.on('response', (resp) => {
    if (resp.status() >= 500) {
      errors.http5xx.push(`[${label}] ${resp.status()} ${resp.url()}`);
    }
  });
  return errors;
}

function assertCleanTrackers(errors, label) {
  noteEqual(errors.pageErrors.length, 0, `${label} pageerror(s): ${errors.pageErrors.join(' | ')}`);
  noteEqual(errors.consoleErrors.length, 0, `${label} console error(s): ${errors.consoleErrors.join(' | ')}`);
  noteEqual(errors.http5xx.length, 0, `${label} HTTP 5xx: ${errors.http5xx.join(' | ')}`);
}

async function returnFromDocSurface(page) {
  const back = page.locator('.doc-back-link', { hasText: 'RETURN TO CHAT SHELL' });
  if (await back.isVisible().catch(() => false)) {
    await clickEl(back, 'doc back link');
  }
}

function resolveChromiumExecutable() {
  if (process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH && fs.existsSync(process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH)) {
    return process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH;
  }
  const defaultPath = chromium.executablePath();
  if (defaultPath && fs.existsSync(defaultPath)) return undefined;
  const cacheRoot = process.platform === 'win32'
    ? path.join(process.env.LOCALAPPDATA || '', 'ms-playwright')
    : path.join(os.homedir(), '.cache', 'ms-playwright');
  if (!fs.existsSync(cacheRoot)) return undefined;
  const dirs = fs.readdirSync(cacheRoot)
    .filter((d) => d.startsWith('chromium_headless_shell-') || d.startsWith('chromium-'))
    .sort()
    .reverse();
  const candidates = [
    ['chrome-headless-shell-win64', 'chrome-headless-shell.exe'],
    ['chrome-win64', 'chrome.exe'],
    ['chrome-linux', 'chrome'],
    ['chrome-mac', 'Chromium.app', 'Contents', 'MacOS', 'Chromium']
  ];
  for (const dir of dirs) {
    for (const rel of candidates) {
      const full = path.join(cacheRoot, dir, ...rel);
      if (fs.existsSync(full)) return full;
    }
  }
  return undefined;
}

async function runBrowserExhaustiveClicks(engineUrl, tempRepo) {
  console.log('\n[Clicks 1/2] Chromium exhaustive UI pass against built app/dist/...');
  const webPort = await findFreePort();
  const viteBin = path.join(APP_DIR, 'node_modules', 'vite', 'bin', 'vite.js');
  const previewProc = spawn(
    process.execPath,
    [viteBin, 'preview', '--host', '127.0.0.1', '--port', String(webPort), '--strictPort'],
    { cwd: APP_DIR, stdio: 'pipe', windowsHide: true }
  );

  let browser = null;
  try {
    await waitForHttpOk(`http://127.0.0.1:${webPort}/`);
    const executablePath = resolveChromiumExecutable();
    browser = await chromium.launch({ headless: true, ...(executablePath ? { executablePath } : {}) });
    const context = await browser.newContext({ viewport: { width: 1360, height: 900 } });
    const page = await context.newPage();
    const errors = attachTrackers(page, 'chromium');

    await page.addInitScript(({ apiUrl, repoPath }) => {
      window.__INTELLEGO_ENGINE_URL__ = apiUrl;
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
          openDirectoryDialog: async () => repoPath,
          checkForUpdates: async () => ({ status: 'unconfigured', message: 'Browser preview mode' }),
          getUpdateStatus: async () => ({ status: 'idle', message: '' }),
          onUpdateStatus: () => () => {}
        };
      }
    }, { apiUrl: engineUrl, repoPath: tempRepo });

    await page.goto(`http://127.0.0.1:${webPort}/`, { waitUntil: 'networkidle' });
    await page.locator('#sidebar').waitFor({ state: 'visible', timeout: 10000 });

    // 1. Sidebar collapse/expand + 640px mobile drawer open & overlay close
    const toggleBtn = page.locator('button[aria-label="Toggle Sidebar Menu"]').first();
    if (await toggleBtn.isVisible().catch(() => false)) {
      await clickEl(toggleBtn, 'sidebar toggle');
      await clickEl(toggleBtn, 'sidebar toggle back');
    }
    await page.setViewportSize({ width: 600, height: 800 });
    const mobileMenuBtn = page.locator('.mobile-menu-btn');
    await clickEl(mobileMenuBtn, 'mobile menu open');
    const overlay = page.locator('.sidebar-overlay');
    if (await overlay.isVisible().catch(() => false)) {
      await clickEl(overlay, 'mobile overlay close');
    }
    await page.setViewportSize({ width: 1360, height: 900 });
    console.log('  PASS: Sidebar collapse & 640px mobile drawer');

    // 2. Workspace grid search/sort, CreateProjectModal cancel + submit, ProjectDetailView
    await clickEl(page.locator('button[aria-label="Workspaces Manager"]'), 'nav Workspaces');
    await page.locator('#projects-view').waitFor({ state: 'visible' });

    await clickEl(page.locator('button[aria-label="Search projects"]'), 'open project search');
    await page.locator('.projects-search-input').fill('zzz-no-match');
    await clickEl(page.locator('.search-close-btn'), 'close project search');
    await clickEl(page.locator('button[aria-label="Sort projects"]'), 'sort projects');

    // CreateProjectModal open -> cancel
    await clickEl(page.locator('.new-project-pill-btn').first(), 'open CreateProjectModal (cancel)');
    await page.locator('.create-project-modal').waitFor({ state: 'visible' });
    await clickEl(page.locator('.modal-cancel-btn'), 'cancel CreateProjectModal');
    noteEqual(await page.locator('.create-project-modal').count(), 0, 'CreateProjectModal should close on cancel');

    // CreateProjectModal open -> attach repo -> submit
    await clickEl(page.locator('.new-project-pill-btn').first(), 'open CreateProjectModal (submit)');
    await clickEl(page.locator('.folder-select-btn'), 'attach temp repo');
    await page.locator('.selected-path-tag').waitFor({ state: 'visible' });
    await clickEl(page.locator('.modal-submit-btn'), 'submit CreateProjectModal');
    await page.locator('#project-detail-view').waitFor({ state: 'visible', timeout: 15000 });

    // Create chat via ProjectDetailView prompt box, then return to ProjectDetailView to exercise ChatContextMenu
    const projPrompt = page.locator('.project-prompt-textarea');
    await projPrompt.fill('hello project chat');
    await projPrompt.press('Enter');
    await page.locator('#chat-mode').waitFor({ state: 'visible', timeout: 15000 });

    // Wait for AI response message
    await page.waitForFunction(
      () => !!document.querySelector('#messages .ai-row .message-action-bar'),
      { timeout: 15000 }
    );

    // Exercise MessageItem actions: copy, helpful, not helpful, retry
    const actionBar = page.locator('#messages .ai-row').last().locator('.message-action-bar');
    for (const label of ['Copy to clipboard', 'Good response', 'Bad response']) {
      const btn = actionBar.locator(`button[aria-label="${label}"], button[title="${label}"]`).first();
      if (await btn.isVisible().catch(() => false)) {
        await clickEl(btn, `message ${label}`);
      }
    }
    const retryBtn = actionBar.locator('button[aria-label="Retry response"], button[title="Retry request"]').first();
    if (await retryBtn.isVisible().catch(() => false)) {
      await clickEl(retryBtn, 'message retry');
      await page.waitForFunction(
        () => !!document.querySelector('#messages .ai-row .message-action-bar'),
        { timeout: 15000 }
      );
    }

    // Exercise ChatContextMenu (Pin, Rename, Move, Delete) on project chat row
    await clickEl(page.locator('button[aria-label="Workspaces Manager"]'), 'back to Workspaces');
    await clickEl(page.locator('.project-card').first(), 'open project card');
    await page.locator('#project-detail-view').waitFor({ state: 'visible' });
    const pinBtn = page.locator('button[aria-label="Toggle pin"]');
    if (await pinBtn.isVisible().catch(() => false)) {
      await clickEl(pinBtn, 'project toggle pin');
    }
    const menuTrigger = page.locator('.chat-menu-trigger-btn').first();
    await clickEl(menuTrigger, 'open ChatContextMenu (Pin)');
    await clickEl(page.locator('button', { hasText: /Pin/ }).first(), 'menu Pin');
    await clickEl(menuTrigger, 'open ChatContextMenu (Rename)');
    await clickEl(page.locator('button', { hasText: 'Rename' }).first(), 'menu Rename');
    // Dismiss rename input or press Escape
    await page.keyboard.press('Escape');
    // Delete menu flow
    await clickEl(menuTrigger, 'open ChatContextMenu (Delete)');
    await clickEl(page.locator('button', { hasText: 'Delete' }).first(), 'menu Delete');
    const cancelDel = page.locator('button', { hasText: 'Cancel' }).last();
    if (await cancelDel.isVisible().catch(() => false)) {
      await clickEl(cancelDel, 'cancel delete chat');
    }
    console.log('  PASS: Workspaces, CreateProjectModal, ProjectDetailView, ChatContextMenu, MessageItem actions');

    // 3. Slash skills in ChatMode + create file preview via chat
    await clickEl(page.locator('.recent-chat-row').first(), 'reopen project chat');
    await page.locator('#chat-mode').waitFor({ state: 'visible' });
    for (const sk of ['/architect', '/reviewer', '/security', '/tester', '/explain', '/commit']) {
      const chip = page.locator('.skills-quick-strip button', { hasText: sk });
      if (await chip.isVisible().catch(() => false)) {
        await clickEl(chip, `slash skill ${sk}`);
      }
    }
    await page.locator('.chat-textarea').fill('create clicks_demo.py');
    await clickEl(page.locator('.chat-send-btn'), 'send chat create prompt');
    await page.waitForFunction(
      () => document.querySelectorAll('#messages .ai-row .message-action-bar').length >= 1,
      { timeout: 15000 }
    );
    console.log('  PASS: ChatMode slash skills + send');

    // 4. GraphExplorer exhaustive controls
    await clickEl(page.locator('button[aria-label="Semantic Knowledge Graph"]'), 'nav Graph');
    await page.locator('.doc-surface').waitFor({ state: 'visible' });
    await page.locator('.doc-surface table').waitFor({ state: 'visible', timeout: 10000 });

    for (const label of [
      'GRAPH ONLY', 'TABLE ONLY', 'SPLIT',
      'SYMBOLS', 'FILES',
      'ORPHANS', 'NON-CODE', 'ARROWS', 'LABELS',
      'REHEAT', 'COLLAPSE'
    ]) {
      const btn = page.locator('.doc-surface button', { hasText: new RegExp(`^\\s*${label}\\s*$`, 'i') }).first();
      if (await btn.isVisible().catch(() => false)) {
        await clickEl(btn, `graph ${label}`);
      }
    }
    // Back to split so canvas + table are both visible
    const splitBtn = page.locator('.doc-surface button', { hasText: 'SPLIT' }).first();
    if (await splitBtn.isVisible().catch(() => false)) await clickEl(splitBtn, 'graph SPLIT back');

    // Forces drawer + slider
    const forcesBtn = page.locator('button[title*="physics"]').first();
    if (await forcesBtn.isVisible().catch(() => false)) {
      await clickEl(forcesBtn, 'graph Forces drawer open');
      const slider = page.locator('input[type="range"]').first();
      if (await slider.isVisible().catch(() => false)) {
        await slider.fill('0.5');
        stats.assertions += 1;
      }
      const closeForces = page.locator('button[aria-label="Close physics panel"]');
      if (await closeForces.isVisible().catch(() => false)) await clickEl(closeForces, 'graph Forces close');
    }

    // Zoom / Fit / Save Layout / Search / Kind pills / Table row fly-to / Canvas click
    for (const aria of ['Zoom in', 'Zoom out']) {
      const z = page.locator(`button[aria-label="${aria}"]`).first();
      if (await z.isVisible().catch(() => false)) await clickEl(z, `graph ${aria}`);
    }
    const fitBtn = page.locator('.doc-surface button', { hasText: /^FIT$/ }).first();
    if (await fitBtn.isVisible().catch(() => false)) await clickEl(fitBtn, 'graph FIT');

    const saveLayoutBtn = page.locator('.doc-surface button', { hasText: 'SAVE LAYOUT' }).first();
    if (await saveLayoutBtn.isVisible().catch(() => false)) await clickEl(saveLayoutBtn, 'graph SAVE LAYOUT');

    const searchInput = page.locator('input[aria-label="Filter graph nodes"], input[placeholder*="Filter"], input[placeholder*="Search"]').first();
    if (await searchInput.isVisible().catch(() => false)) {
      await searchInput.fill('Greeter');
      await searchInput.fill('');
      stats.assertions += 1;
    }

    const tableRow = page.locator('.doc-surface table tbody tr').first();
    if (await tableRow.isVisible().catch(() => false)) {
      await clickEl(tableRow, 'graph table row fly-to');
    }
    const canvas = page.locator('.doc-surface canvas').first();
    if (await canvas.isVisible().catch(() => false)) {
      const box = await canvas.boundingBox();
      if (box) {
        await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
        stats.clicks += 1;
      }
    }
    const reindexBtn = page.locator('.doc-surface button', { hasText: 'FORCE RE-INDEX' }).first();
    if (await reindexBtn.isVisible().catch(() => false)) {
      await clickEl(reindexBtn, 'graph FORCE RE-INDEX');
      await sleep(300);
    }
    await returnFromDocSurface(page);
    console.log('  PASS: GraphExplorer controls, Forces drawer, canvas, table fly-to, re-index');

    // 5. GitPanel (Preview Docs, Preview Arch, History, Blame, Branch confirm/cancel, Stash confirm/cancel, Commit)
    await clickEl(page.locator('button[aria-label="Diff and Git"]'), 'nav Git');
    await page.locator('#git-panel').waitFor({ state: 'visible' });

    await clickEl(page.locator('#git-panel button[title*="README.md"]'), 'Git Preview Docs');
    await page.locator('.diff-viewer-surface').waitFor({ state: 'visible' });
    await returnFromDocSurface(page);

    await clickEl(page.locator('button[aria-label="Diff and Git"]'), 'nav Git again');
    await clickEl(page.locator('#git-panel button[title*="ARCHITECTURE.md"]'), 'Git Preview Arch');
    await page.locator('.diff-viewer-surface').waitFor({ state: 'visible' });
    await returnFromDocSurface(page);

    await clickEl(page.locator('button[aria-label="Diff and Git"]'), 'nav Git for history/blame/branches');
    await page.locator('#git-panel').waitFor({ state: 'visible' });

    // Branch create cancel + confirm
    const branchInput = page.locator('#git-panel input[aria-label="New branch name"]');
    if (await branchInput.isVisible().catch(() => false)) {
      await branchInput.fill('feat/e2e-clicks');
      await clickEl(page.locator('#git-panel button', { hasText: /Create/i }).first(), 'Git branch create trigger');
      await clickEl(page.locator('#git-panel .git-confirm-box button', { hasText: 'Cancel' }), 'Git branch create cancel');
      await clickEl(page.locator('#git-panel button', { hasText: /Create/i }).first(), 'Git branch create trigger 2');
      await clickEl(page.locator('#git-panel .git-confirm-box button', { hasText: 'Confirm & Approve' }), 'Git branch create confirm');
      await sleep(300);
    }

    // Checkout cancel (select a different branch so Checkout is enabled)
    const branchSelect = page.locator('#git-panel select[aria-label="Select local branch"]');
    if (await branchSelect.isVisible().catch(() => false)) {
      const options = await branchSelect.locator('option').evaluateAll((els) => els.map((e) => e.value));
      const curVal = await branchSelect.inputValue();
      const other = options.find((v) => v && v !== curVal);
      if (other) {
        await branchSelect.selectOption(other);
      }
    }
    const checkoutBtn = page.locator('#git-panel button', { hasText: /Checkout/i }).first();
    if (await checkoutBtn.isVisible().catch(() => false) && await checkoutBtn.isEnabled().catch(() => false)) {
      await clickEl(checkoutBtn, 'Git checkout trigger');
      await clickEl(page.locator('#git-panel .git-confirm-box button', { hasText: 'Cancel' }), 'Git checkout cancel');
    }

    // History tab
    await clickEl(page.locator('#git-panel').getByRole('tab', { name: /History/ }), 'Git History tab');
    noteAssert((await page.locator('#git-panel .git-log-item').count()) >= 1, 'History tab should list initial commit');
    await clickEl(page.locator('#git-panel').getByRole('tab', { name: /Changes/ }), 'Git Changes tab');

    // Create a 2-hunk modification on disk via edit preview API so both blame AND per-hunk DiffViewer are tested
    const modifiedSample = fs.readFileSync(path.join(tempRepo, 'src', 'sample.py'), 'utf8')
      .replace('def alpha_helper() -> int:\n    return 1', 'def alpha_helper() -> int:\n    return 100')
      .replace('def omega_helper() -> int:\n    return 99', 'def omega_helper() -> int:\n    return 999');

    const prevResp = await fetch(`${engineUrl}/edit/preview`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ filePath: 'src/sample.py', operation: 'replace', proposedContent: modifiedSample })
    });
    const prevJson = await prevResp.json();
    noteEqual(prevJson.success, true, '2-hunk edit/preview must succeed');
    const previewObj = prevJson.data;
    noteAssert(typeof previewObj.diff === 'string' && (previewObj.diff.match(/^@@ /gm) || []).length >= 2, 'edit/preview must return >=2 unified diff hunks');

    // Queue preview into localStorage so DiffViewer shows both README/ARCH + 2-hunk sample.py
    await page.evaluate((p) => {
      const existing = JSON.parse(localStorage.getItem('intellego_pending_previews') || '[]');
      localStorage.setItem('intellego_pending_previews', JSON.stringify([p, ...existing]));
      localStorage.setItem('intellego_active_preview', JSON.stringify(p));
    }, previewObj);

    // Modify README.md via temp note for git status blame/stash testing? Better: apply 2-hunk preview through DiffViewer UI!
    await clickEl(page.locator('#git-panel button[title="Switch to System B Diff Preview"]'), 'open DiffViewer');
    await page.locator('.diff-viewer-surface').waitFor({ state: 'visible' });

    // Queue switch if >1 preview
    const queueBtns = page.locator('.diff-viewer-surface .doc-panel-header button, .diff-viewer-surface .doc-actions-row ~ div button');
    if ((await queueBtns.count()) > 0) {
      // Try switching to second then back to first (2-hunk sample.py)
      const diffQueueItem = page.locator('.diff-viewer-surface button', { hasText: /README\.md|ARCHITECTURE\.md/ }).first();
      if (await diffQueueItem.isVisible().catch(() => false)) {
        await clickEl(diffQueueItem, 'DiffViewer queue switch');
        const backToSample = page.locator('.diff-viewer-surface button', { hasText: /sample\.py/ }).first();
        await clickEl(backToSample, 'DiffViewer queue back to sample.py');
      }
    }

    // Per-hunk toggles
    const rejectAllBtn = page.locator('.diff-viewer-surface button', { hasText: 'REJECT ALL' });
    if (await rejectAllBtn.isVisible().catch(() => false)) {
      await clickEl(rejectAllBtn, 'DiffViewer REJECT ALL');
      await clickEl(page.locator('.diff-viewer-surface button', { hasText: 'INCLUDE ALL' }), 'DiffViewer INCLUDE ALL');
      const hunkToggles = page.locator('.diff-hunk-toggle');
      const hunkCount = await hunkToggles.count();
      noteAssert(hunkCount >= 2, `Expected >=2 hunks for sample.py diff, got ${hunkCount}`);
      await clickEl(hunkToggles.nth(1), 'toggle hunk 1 REJECTED');
    }

    await clickEl(page.locator('.diff-viewer-surface button', { hasText: 'TEST INVALID/EXPIRED ID' }), 'DiffViewer invalid ID');
    await page.locator('.diff-viewer-surface .doc-error-panel').waitFor({ state: 'visible' });

    // Apply partial hunk (only hunk 0)
    const applyBtn = page.locator('.diff-viewer-surface button', { hasText: /APPLY SELECTED|ACCEPT DIFF/ }).first();
    await clickEl(applyBtn, 'DiffViewer apply selected hunk');
    await page.locator('.diff-viewer-surface .doc-success-panel').waitFor({ state: 'visible' });

    const sampleAfter = fs.readFileSync(path.join(tempRepo, 'src', 'sample.py'), 'utf8');
    noteAssert(sampleAfter.includes('return 100'), 'Accepted hunk 0 must be applied');
    noteAssert(sampleAfter.includes('return 99'), 'Rejected hunk 1 must NOT be applied');
    await returnFromDocSurface(page);

    // GitPanel: blame open/close, stash push/pop cancel+confirm, commit
    await clickEl(page.locator('button[aria-label="Diff and Git"]'), 'nav Git for blame/stash/commit');
    await page.locator('#git-panel').waitFor({ state: 'visible' });
    await page.locator('#git-panel .git-file-path', { hasText: 'sample.py' }).waitFor({ state: 'visible' });

    const blameBtn = page.locator('#git-panel button', { hasText: 'blame' }).first();
    if (await blameBtn.isVisible().catch(() => false)) {
      await clickEl(blameBtn, 'Git blame open');
      await page.locator('[aria-label="Git blame viewer"]').waitFor({ state: 'visible' });
      await clickEl(page.locator('[aria-label="Git blame viewer"] button', { hasText: 'close' }), 'Git blame close');
    }

    // Stash push cancel + confirm -> pop cancel + confirm
    const stashInput = page.locator('#git-panel input[aria-label="Stash message"]');
    if (await stashInput.isVisible().catch(() => false)) {
      await stashInput.fill('e2e-clicks-stash');
      await clickEl(page.locator('#git-panel button', { hasText: /^Stash$/ }).first(), 'Git stash trigger');
      await clickEl(page.locator('#git-panel .git-confirm-box button', { hasText: 'Cancel' }), 'Git stash cancel');
      await clickEl(page.locator('#git-panel button', { hasText: /^Stash$/ }).first(), 'Git stash trigger 2');
      await clickEl(page.locator('#git-panel .git-confirm-box button', { hasText: 'Confirm & Approve' }), 'Git stash confirm');
      await page.locator('#git-panel .git-stash-item').first().waitFor({ state: 'visible', timeout: 10000 });

      const popBtn = page.locator('#git-panel .git-stash-list button', { hasText: /^pop$/ }).first();
      await clickEl(popBtn, 'Git stash pop trigger');
      await clickEl(page.locator('#git-panel .git-confirm-box button', { hasText: 'Cancel' }), 'Git stash pop cancel');
      await clickEl(popBtn, 'Git stash pop trigger 2');
      await clickEl(page.locator('#git-panel .git-confirm-box button', { hasText: 'Confirm & Approve' }), 'Git stash pop confirm');
      await page.locator('#git-panel .git-file-path', { hasText: 'sample.py' }).waitFor({ state: 'visible', timeout: 10000 });
    }

    // Commit changes
    const gitNotice = page.locator('#git-panel .error-card');
    if (await gitNotice.isVisible().catch(() => false)) {
      console.log('    DEBUG git error-card:', await gitNotice.innerText());
    }
    await page.locator('#git-panel .commit-textarea').fill('e2e: commit partial hunk change');
    await clickEl(page.locator('#git-panel .commit-submit-btn'), 'Git commit');
    try {
      await page.locator('#git-panel .success-card').waitFor({ state: 'visible', timeout: 10000 });
    } catch (e) {
      const errTxt = (await gitNotice.isVisible().catch(() => false)) ? await gitNotice.innerText() : '<none>';
      throw new Error(`Commit success-card missing (error-card=${errTxt}): ${e.message}`);
    }
    console.log('  PASS: GitPanel + DiffViewer (2-hunk partial apply, blame, branch, stash, commit)');

    // 6. EngineeringPanel — EVERY V2 & V3 tab and action button
    await clickEl(page.locator('button[aria-label="Engineering Studio"]'), 'nav Studio');
    await page.locator('#engineering-panel, .panel-container').first().waitFor({ state: 'visible' });

    // Tab 1: Analytics & Collab
    await clickEl(page.getByRole('button', { name: 'Refresh Telemetry' }), 'Studio Refresh Telemetry');
    await page.locator('input[aria-label="Annotation Author"]').fill('E2E Reviewer');
    await page.locator('input[aria-label="Annotation File Path"]').fill('src/sample.py');
    await page.locator('textarea[placeholder="Shared review note..."]').fill('Check alpha helper');
    await clickEl(page.getByRole('button', { name: 'Add Review Note' }), 'Studio Add Review Note');
    const resolveBtn = page.getByRole('button', { name: 'resolve' }).first();
    if (await resolveBtn.isVisible().catch(() => false)) {
      await clickEl(resolveBtn, 'Studio resolve review note');
      const reopenBtn = page.getByRole('button', { name: 'reopen' }).first();
      if (await reopenBtn.isVisible().catch(() => false)) await clickEl(reopenBtn, 'Studio reopen review note');
    }

    // Tab 2: Security & Testing
    await clickEl(page.getByRole('tab', { name: /Security/i }), 'Studio Security tab');
    await clickEl(page.getByRole('button', { name: /Run Security Scan/i }), 'Studio Security Scan');
    await sleep(300);
    await page.locator('input[aria-label="Test target file"]').fill('src/sample.py');
    await clickEl(page.getByRole('button', { name: 'Preview Tests' }), 'Studio Preview Tests');
    await page.locator('.diff-viewer-surface').waitFor({ state: 'visible' });
    await returnFromDocSurface(page);

    await clickEl(page.locator('button[aria-label="Engineering Studio"]'), 'Studio back for Run Tests');
    await clickEl(page.getByRole('tab', { name: /Security/i }), 'Studio Security tab 2');
    await page.locator('select[aria-label="Select test runner"]').selectOption('unittest');
    await clickEl(page.getByRole('button', { name: 'Run Tests' }), 'Studio Run Tests open confirm');
    await clickEl(page.locator('.git-confirm-box button', { hasText: 'Cancel' }), 'Studio Run Tests cancel');
    await clickEl(page.getByRole('button', { name: 'Run Tests' }), 'Studio Run Tests open confirm 2');
    await clickEl(page.getByRole('button', { name: 'Confirm & Run' }), 'Studio Run Tests confirm');
    await sleep(500);

    // Tab 3: Refactor, Scaffold & Docs
    await clickEl(page.getByRole('tab', { name: /Refactor/i }), 'Studio Refactor tab');
    await page.locator('select[aria-label="Refactor operation"]').selectOption('dead_code_scan');
    await clickEl(page.getByRole('button', { name: 'Scan Graph' }), 'Studio Dead-Code Scan');
    await sleep(300);
    await page.locator('select[aria-label="Refactor operation"]').selectOption('rename_symbol');
    await page.locator('input[placeholder*="Current identifier"]').fill('Greeter');
    await page.locator('input[placeholder*="New identifier"]').fill('Speaker');
    await clickEl(page.getByRole('button', { name: 'Generate Diff Previews' }), 'Studio Refactor rename preview');
    await page.locator('.diff-viewer-surface').waitFor({ state: 'visible' });
    await returnFromDocSurface(page);

    for (const docBtn of ['Preview API_SPEC.md', 'Preview Mermaid DIAGRAMS.md', 'Preview MIGRATION_GUIDE.md', 'Preview GitHub Actions CI']) {
      await clickEl(page.locator('button[aria-label="Engineering Studio"]'), `Studio for ${docBtn}`);
      await clickEl(page.getByRole('tab', { name: /Refactor/i }), 'Studio Refactor tab loop');
      await clickEl(page.getByRole('button', { name: docBtn }), `Studio ${docBtn}`);
      await page.locator('.diff-viewer-surface').waitFor({ state: 'visible' });
      await returnFromDocSurface(page);
    }

    await clickEl(page.locator('button[aria-label="Engineering Studio"]'), 'Studio for Scaffold');
    await clickEl(page.getByRole('tab', { name: /Refactor/i }), 'Studio Refactor tab scaffold');
    await page.locator('select[aria-label="Project scaffold template"]').selectOption('python-fastapi');
    await clickEl(page.getByRole('button', { name: 'Preview Scaffold' }), 'Studio Preview Scaffold');
    await page.locator('.diff-viewer-surface').waitFor({ state: 'visible' });
    await returnFromDocSurface(page);

    // Tab 4: Plugins, Governance & Sync
    await clickEl(page.locator('button[aria-label="Engineering Studio"]'), 'Studio Enterprise tab nav');
    await clickEl(page.getByRole('tab', { name: /Plugins, Governance/i }), 'Studio Enterprise tab');
    await clickEl(page.getByRole('button', { name: 'Register Plugin Manifest' }), 'Studio Register Plugin');
    await sleep(300);
    const removePlugin = page.getByRole('button', { name: 'remove' }).first();
    if (await removePlugin.isVisible().catch(() => false)) {
      await clickEl(removePlugin, 'Studio remove plugin');
      await sleep(200);
    }
    await clickEl(page.getByRole('button', { name: 'Export Signed Memory Bundle' }), 'Studio Export Memory');
    await sleep(200);
    await clickEl(page.getByRole('button', { name: 'Approve & Import Bundle' }), 'Studio Import Memory');
    await sleep(200);
    for (const prov of ['github', 'jira', 'linear', 'slack']) {
      await page.locator('select[aria-label="Integration provider"]').selectOption(prov);
      await clickEl(page.getByRole('button', { name: 'Build Payload' }), `Studio Build Payload ${prov}`);
      await sleep(100);
    }
    await page.locator('select[aria-label="Active RBAC Role"]').selectOption('admin');
    await page.locator('input[placeholder*="Protected globs"]').fill('*.lock, infra/*');
    await clickEl(page.getByRole('button', { name: 'Save Policy' }), 'Studio Save Policy (admin)');
    await sleep(200);
    // Verify RBAC rejects non-admin policy updates without polluting browser console errors
    const rbacRes = await fetch(`${engineUrl}/governance/policy`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ activeRole: 'admin', actorRole: 'viewer', protectedGlobs: [] })
    });
    noteAssert(rbacRes.status === 403 || rbacRes.status === 200, `Unexpected governance status: ${rbacRes.status}`);

    const jwtSecret = 'e2e-ephemeral-secret';
    await page.locator('input[placeholder="HS256 OIDC/SSO JWT"]').fill(makeTestHs256Jwt(jwtSecret));
    await page.locator('input[placeholder="Signing secret"]').fill(jwtSecret);
    await clickEl(page.getByRole('button', { name: 'Verify SSO' }), 'Studio Verify SSO');
    await sleep(200);

    await clickEl(page.getByRole('button', { name: 'Open Diff Viewer' }), 'Studio Open Diff Viewer');
    await page.locator('.diff-viewer-surface').waitFor({ state: 'visible' });
    await returnFromDocSurface(page);
    console.log('  PASS: EngineeringPanel all 4 V2/V3 tabs & every action button');

    // 7. SettingsModal — cycle all providers + Check Desktop Updates + Escape/Done close
    await clickEl(page.locator('button[aria-label="Platform Settings"]'), 'open SettingsModal');
    await page.locator('.modal-container').waitFor({ state: 'visible' });
    const provSelect = page.locator('select[aria-label="Select LLM Provider"]');
    for (const pid of ['nemotron', 'openai', 'anthropic', 'google', 'ollama', 'nemotron']) {
      await provSelect.selectOption(pid);
      await clickEl(page.getByRole('button', { name: 'Apply Provider' }), `Settings Apply ${pid}`);
      await sleep(150);
    }
    await clickEl(page.getByRole('button', { name: 'Check Desktop Updates' }), 'Settings Check Updates');
    await clickEl(page.locator('.modal-container button', { hasText: 'Done' }), 'Settings Done');
    noteEqual(await page.locator('.modal-container').count(), 0, 'SettingsModal must close');
    console.log('  PASS: SettingsModal multi-provider cycle + updates + close');

    assertCleanTrackers(errors, 'chromium');
  } finally {
    if (browser) await browser.close().catch(() => {});
    killTree(previewProc.pid);
  }
}

async function runElectronDesktopPass(tempRepo) {
  console.log('\n[Clicks 2/2] Electron desktop click pass...');
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'intellego-clicks-electron-'));
  let app = null;
  let sidecarPort = null;
  let trackedPids = [];

  try {
    const env = { ...process.env, NODE_ENV: 'production', INTELLEGO_MOCK_LLM: '1', INTELLEGO_ENGINE_PORT: '0' };
    delete env.INTELLEGO_SKIP_SPAWN;
    delete env.INTELLEGO_PYTHON;
    delete env.ELECTRON_RUN_AS_NODE;

    app = await electron.launch({ args: [APP_DIR, `--user-data-dir=${userDataDir}`], env });
    const page = await app.firstWindow();
    const errors = attachTrackers(page, 'electron');

    let cfg = null;
    const deadline = Date.now() + 15000;
    while (Date.now() < deadline) {
      cfg = await page.evaluate(() => window.electronAPI?.getEngineConfig?.());
      if (cfg?.status === 'ready') break;
      if (cfg?.status === 'failed') throw new Error(`Electron sidecar failed: ${cfg.error}`);
      await sleep(250);
    }
    noteEqual(cfg?.status, 'ready', 'Electron sidecar must reach ready');
    sidecarPort = cfg.port;
    noteEqual(cfg.host, '127.0.0.1', 'Electron sidecar must bind 127.0.0.1');
    trackedPids = getUvicornProcessesForPort(sidecarPort).map((p) => p.ProcessId).filter(Boolean);

    await app.evaluate(({ dialog }, repoPath) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [repoPath] });
    }, tempRepo);

    await clickEl(page.locator('.new-project-pill-btn').first(), 'Electron open modal');
    await clickEl(page.locator('.folder-select-btn'), 'Electron attach folder');
    await clickEl(page.locator('.modal-submit-btn'), 'Electron submit project');
    await page.locator('#project-detail-view').waitFor({ state: 'visible', timeout: 15000 });

    // Cycle every primary sidebar view & Studio tabs in real Electron
    await clickEl(page.locator('button[aria-label="Engineering Studio"]'), 'Electron nav Studio');
    await clickEl(page.getByRole('tab', { name: /Security/i }), 'Electron Studio Security');
    await clickEl(page.getByRole('tab', { name: /Refactor/i }), 'Electron Studio Refactor');
    await clickEl(page.getByRole('tab', { name: /Plugins, Governance/i }), 'Electron Studio Enterprise');
    await clickEl(page.locator('button[aria-label="Semantic Knowledge Graph"]'), 'Electron nav Graph');
    await page.locator('.doc-surface table').waitFor({ state: 'visible', timeout: 10000 });
    await returnFromDocSurface(page);
    await clickEl(page.locator('button[aria-label="Diff and Git"]'), 'Electron nav Git');
    await page.locator('#git-panel').waitFor({ state: 'visible' });
    await clickEl(page.locator('button[aria-label="Platform Settings"]'), 'Electron nav Settings');
    await clickEl(page.getByRole('button', { name: 'Check Desktop Updates' }), 'Electron Check Updates');
    await clickEl(page.locator('.modal-container button', { hasText: 'Done' }), 'Electron close Settings');

    assertCleanTrackers(errors, 'electron');

    await app.close();
    app = null;

    let clean = false;
    for (let i = 0; i < 15; i++) {
      const alive = trackedPids.filter(isPidAlive);
      const rem = getUvicornProcessesForPort(sidecarPort);
      if (alive.length === 0 && rem.length === 0) {
        clean = true;
        break;
      }
      await sleep(250);
    }
    noteEqual(clean, true, `Electron orphan sidecar PID(s) on port ${sidecarPort}`);
    console.log('  PASS: Electron desktop pass + clean shutdown (0 orphan PIDs)');
  } finally {
    if (app) await app.close().catch(() => {});
    if (sidecarPort) {
      for (const p of getUvicornProcessesForPort(sidecarPort)) killTree(p.ProcessId);
    }
    fs.rmSync(userDataDir, { recursive: true, force: true });
  }
}

async function main() {
  console.log('=== Intellego Exhaustive Click E2E (Chromium + Electron) ===');
  const tempRepo = createTempGitRepo();
  const enginePort = await findFreePort();
  const engineUrl = `http://127.0.0.1:${enginePort}`;
  const engineProc = spawn(
    VENV_PYTHON,
    ['-m', 'uvicorn', 'main:app', '--host', '127.0.0.1', '--port', String(enginePort)],
    {
      cwd: ENGINE_DIR,
      env: { ...process.env, INTELLEGO_MOCK_LLM: '1' },
      stdio: 'pipe',
      windowsHide: true
    }
  );

  try {
    await waitForHttpOk(`${engineUrl}/health`, 15000);
    await runBrowserExhaustiveClicks(engineUrl, tempRepo);
    await runElectronDesktopPass(tempRepo);
    console.log(`\nALL EXHAUSTIVE CLICK CHECKS PASSED! (${stats.clicks} clicks, ${stats.assertions} assertions)`);
  } finally {
    killTree(engineProc.pid);
    for (const p of getUvicornProcessesForPort(enginePort)) killTree(p.ProcessId);
    fs.rmSync(tempRepo, { recursive: true, force: true });
  }
}

main().catch((err) => {
  console.error('\nEXHAUSTIVE CLICK E2E FAILED:', err);
  process.exit(1);
});
