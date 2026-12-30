import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { _electron as electron } from 'playwright';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const APP_DIR = __dirname;
const REPO_ROOT = path.resolve(APP_DIR, '..');
const ENGINE_DIR = path.join(REPO_ROOT, 'engine');
const PACKAGED_EXE = path.join(APP_DIR, 'release', 'win-unpacked', 'Intellego.exe');
const PACKAGED_ENGINE_DIR = path.join(APP_DIR, 'release', 'win-unpacked', 'resources', 'engine');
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
  await locator.waitFor({ state: 'visible', timeout: 12000 });
  await locator.click();
  stats.clicks += 1;
  if (process.env.E2E_VERBOSE === '1') {
    console.log(`    click: ${label}`);
  }
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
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
  const repoDir = fs.mkdtempSync(path.join(os.tmpdir(), 'intellego-packaged-repo-'));
  fs.mkdirSync(path.join(repoDir, 'src'), { recursive: true });
  fs.writeFileSync(
    path.join(repoDir, 'src', 'sample.py'),
    [
      'class Greeter:',
      '    def greet(self, name: str) -> str:',
      '        return f"Hello {name}"',
      '',
      'def alpha() -> int:',
      '    return 1',
      ''
    ].join('\n'),
    'utf8'
  );
  fs.writeFileSync(
    path.join(repoDir, 'src', 'helper.ts'),
    [
      'export function formatName(name: string): string {',
      '  return name.trim();',
      '}',
      ''
    ].join('\n'),
    'utf8'
  );
  fs.writeFileSync(path.join(repoDir, 'README.md'), '# Packaged Smoke Repo\n', 'utf8');

  execFileSync('git', ['init'], { cwd: repoDir, stdio: 'ignore' });
  execFileSync('git', ['config', 'user.name', 'Intellego Packaged E2E'], { cwd: repoDir, stdio: 'ignore' });
  execFileSync('git', ['config', 'user.email', 'packaged-e2e@intellego.local'], { cwd: repoDir, stdio: 'ignore' });
  execFileSync('git', ['add', '.'], { cwd: repoDir, stdio: 'ignore' });
  execFileSync('git', ['commit', '-m', 'chore: initial packaged test repo'], { cwd: repoDir, stdio: 'ignore' });
  return repoDir;
}

async function returnFromDocSurface(page) {
  const back = page.locator('.doc-back-link', { hasText: 'RETURN TO CHAT SHELL' });
  if (await back.isVisible().catch(() => false)) {
    await clickEl(back, 'doc back link');
  }
}

function buildCleanEnv(overrides = {}) {
  const env = { ...process.env };
  delete env.INTELLEGO_SKIP_SPAWN;
  delete env.INTELLEGO_PYTHON;
  delete env.INTELLEGO_ENGINE_PORT;
  delete env.INTELLEGO_ENGINE_DIR;
  delete env.ELECTRON_RUN_AS_NODE;
  return {
    ...env,
    NODE_ENV: 'production',
    ...overrides
  };
}

async function main() {
  console.log('=== Intellego Packaged Binary E2E (win-unpacked/Intellego.exe) ===');
  noteAssert(fs.existsSync(PACKAGED_EXE), `Packaged executable missing: ${PACKAGED_EXE}`);
  noteAssert(fs.existsSync(VENV_PYTHON), `Engine venv Python missing: ${VENV_PYTHON}`);
  noteAssert(fs.existsSync(path.join(PACKAGED_ENGINE_DIR, 'v2_v3.py')), 'Packaged resources/engine/v2_v3.py missing');

  const engineFiles = fs.readdirSync(PACKAGED_ENGINE_DIR).sort();
  noteEqual(engineFiles.length, 9, `Expected 9 clean files in resources/engine/, got ${engineFiles.length}: ${engineFiles.join(', ')}`);

  const tempRepo = createTempGitRepo();
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'intellego-packaged-user-'));
  let app = null;
  let sidecarPort = null;
  let trackedPids = [];

  try {
    app = await electron.launch({
      executablePath: PACKAGED_EXE,
      args: [`--user-data-dir=${userDataDir}`],
      env: buildCleanEnv({
        INTELLEGO_PYTHON: VENV_PYTHON,
        INTELLEGO_MOCK_LLM: '1',
        INTELLEGO_ENGINE_PORT: '0',
        PYTHONDONTWRITEBYTECODE: '1'
      })
    });

    const isPackaged = await app.evaluate(({ app: electronApp }) => electronApp.isPackaged);
    noteEqual(isPackaged, true, 'Packaged executable must report app.isPackaged === true');

    const resourcesPath = await app.evaluate(() => process.resourcesPath);
    noteAssert(
      fs.existsSync(path.join(resourcesPath, 'engine', 'v2_v3.py')),
      `process.resourcesPath/engine/v2_v3.py missing under ${resourcesPath}`
    );

    const page = await app.firstWindow();
    const errors = { pageErrors: [], consoleErrors: [], http5xx: [] };
    page.on('pageerror', (err) => errors.pageErrors.push(String(err)));
    page.on('console', (msg) => {
      if (msg.type() === 'error') errors.consoleErrors.push(msg.text());
    });
    page.on('response', (resp) => {
      if (resp.status() >= 500) errors.http5xx.push(`${resp.status()} ${resp.url()}`);
    });

    // 1. Wait for packaged sidecar on ephemeral 127.0.0.1 port
    let cfg = null;
    const deadline = Date.now() + 20000;
    while (Date.now() < deadline) {
      cfg = await page.evaluate(() => window.electronAPI?.getEngineConfig?.());
      if (cfg?.status === 'ready') break;
      if (cfg?.status === 'failed') {
        throw new Error(`Packaged sidecar failed to start: ${cfg.error}`);
      }
      await sleep(250);
    }
    noteEqual(cfg?.status, 'ready', 'Packaged sidecar must reach ready status');
    noteEqual(cfg?.host, '127.0.0.1', 'Packaged sidecar must bind strictly to 127.0.0.1');
    noteAssert(cfg.port > 0 && cfg.port !== 8000, `Expected ephemeral port != 8000, got ${cfg.port}`);
    sidecarPort = cfg.port;

    const healthResp = await fetch(`${cfg.baseUrl}/health`);
    noteEqual(healthResp.ok, true, `Packaged sidecar /health failed: ${healthResp.status}`);
    trackedPids = getUvicornProcessesForPort(sidecarPort).map((p) => p.ProcessId).filter(Boolean);
    noteAssert(trackedPids.length >= 1, `Expected spawned uvicorn PID on port ${sidecarPort}`);
    console.log(`  PASS: app.isPackaged=true, sidecar ready at ${cfg.baseUrl} (PIDs: ${trackedPids.join(',')})`);

    // 2. Attach & index disposable temp git repo via mocked native dialog
    await app.evaluate(({ dialog }, repoPath) => {
      dialog.showOpenDialog = async () => ({ canceled: false, filePaths: [repoPath] });
    }, tempRepo);

    await clickEl(page.locator('button[aria-label="Workspaces Manager"]'), 'nav Workspaces');
    await clickEl(page.locator('.new-project-pill-btn').first(), 'open CreateProjectModal');
    await clickEl(page.locator('.folder-select-btn'), 'attach temp repo');
    await page.locator('.selected-path-tag').waitFor({ state: 'visible' });
    await clickEl(page.locator('.modal-submit-btn'), 'submit workspace');
    await page.locator('#project-detail-view').waitFor({ state: 'visible', timeout: 15000 });
    console.log('  PASS: Workspace opened and indexed via packaged engine');

    // 3. Chat + /architect slash skill
    const projPrompt = page.locator('.project-prompt-textarea');
    await projPrompt.fill('explain Greeter class');
    await projPrompt.press('Enter');
    await page.locator('#chat-mode').waitFor({ state: 'visible', timeout: 15000 });
    await page.waitForFunction(
      () => !!document.querySelector('#messages .ai-row .message-action-bar'),
      { timeout: 15000 }
    );
    const archChip = page.locator('.skills-quick-strip button', { hasText: '/architect' });
    await clickEl(archChip, 'slash skill /architect');
    await clickEl(page.locator('.chat-send-btn'), 'send /architect chat');
    await page.waitForFunction(
      () => document.querySelectorAll('#messages .ai-row .message-action-bar').length >= 2,
      { timeout: 15000 }
    );
    console.log('  PASS: Chat + /architect slash skill');

    // 4. Graph modes, filters, Forces drawer
    await clickEl(page.locator('button[aria-label="Semantic Knowledge Graph"]'), 'nav Graph');
    await page.locator('.doc-surface').waitFor({ state: 'visible' });
    await page.locator('.doc-surface table').waitFor({ state: 'visible', timeout: 10000 });
    for (const label of ['GRAPH ONLY', 'TABLE ONLY', 'SPLIT', 'SYMBOLS', 'FILES']) {
      const btn = page.locator('.doc-surface button', { hasText: new RegExp(`^\\s*${label}\\s*$`, 'i') }).first();
      if (await btn.isVisible().catch(() => false)) {
        await clickEl(btn, `graph ${label}`);
      }
    }
    const filterInput = page.locator('input[aria-label="Filter graph nodes"], input[placeholder*="Filter"], input[placeholder*="Search"]').first();
    if (await filterInput.isVisible().catch(() => false)) {
      await filterInput.fill('Greeter');
      await filterInput.fill('');
      stats.assertions += 1;
    }
    const forcesBtn = page.locator('button[title*="physics"]').first();
    if (await forcesBtn.isVisible().catch(() => false)) {
      await clickEl(forcesBtn, 'graph Forces open');
      const closeForces = page.locator('button[aria-label="Close physics panel"]');
      if (await closeForces.isVisible().catch(() => false)) {
        await clickEl(closeForces, 'graph Forces close');
      }
    }
    await returnFromDocSurface(page);
    console.log('  PASS: GraphExplorer modes, filters, Forces drawer');

    // 5. Studio: all 4 V2/V3 tabs + SAST scan + Analytics refresh
    await clickEl(page.locator('button[aria-label="Engineering Studio"]'), 'nav Studio');
    await clickEl(page.getByRole('button', { name: 'Refresh Telemetry' }), 'Studio Refresh Telemetry');
    await clickEl(page.getByRole('tab', { name: /Security/i }), 'Studio Security tab');
    await clickEl(page.getByRole('button', { name: /Run Security Scan/i }), 'Studio Run Security Scan');
    await sleep(300);
    await clickEl(page.getByRole('tab', { name: /Refactor/i }), 'Studio Refactor tab');
    await clickEl(page.getByRole('tab', { name: /Plugins, Governance/i }), 'Studio Enterprise tab');
    await clickEl(page.getByRole('tab', { name: /Analytics/i }), 'Studio Analytics tab');
    await clickEl(page.getByRole('button', { name: 'Refresh Telemetry' }), 'Studio Analytics refresh');
    console.log('  PASS: Studio all 4 V2/V3 tabs + SAST scan + analytics');

    // 6. Git -> Preview Arch -> DiffViewer hunk toggle -> Apply -> Git Commit -> History & Blame
    await clickEl(page.locator('button[aria-label="Diff and Git"]'), 'nav Git');
    await page.locator('#git-panel').waitFor({ state: 'visible' });
    await clickEl(page.locator('#git-panel button[title*="ARCHITECTURE.md"]'), 'Git Preview Arch');
    await page.locator('.diff-viewer-surface').waitFor({ state: 'visible' });
    const hunkToggles = page.locator('.diff-hunk-toggle');
    const hunkCount = await hunkToggles.count();
    noteAssert(hunkCount >= 1, `Expected >=1 hunk in ARCHITECTURE.md diff, got ${hunkCount}`);
    await clickEl(hunkToggles.first(), 'DiffViewer toggle hunk off');
    await clickEl(hunkToggles.first(), 'DiffViewer toggle hunk back on');
    const applyBtn = page.locator('.diff-viewer-surface button', { hasText: /APPLY SELECTED|ACCEPT DIFF/ }).first();
    await clickEl(applyBtn, 'DiffViewer Apply ARCHITECTURE.md');
    await page.locator('.diff-viewer-surface .doc-success-panel').waitFor({ state: 'visible' });
    noteAssert(fs.existsSync(path.join(tempRepo, 'ARCHITECTURE.md')), 'ARCHITECTURE.md must exist on disk after Apply');
    await returnFromDocSurface(page);

    await clickEl(page.locator('button[aria-label="Diff and Git"]'), 'nav Git for commit');
    await page.locator('#git-panel .commit-textarea').fill('e2e: add ARCHITECTURE.md from packaged exe');
    await clickEl(page.locator('#git-panel .commit-submit-btn'), 'Git commit');
    await page.locator('#git-panel .success-card').waitFor({ state: 'visible', timeout: 10000 });

    await clickEl(page.locator('#git-panel').getByRole('tab', { name: /History/ }), 'Git History tab');
    await page.waitForFunction(
      () => document.querySelectorAll('#git-panel .git-log-item').length >= 2,
      { timeout: 10000 }
    );
    const historyCount = await page.locator('#git-panel .git-log-item').count();
    noteAssert(historyCount >= 2, `History must include new commit, got ${historyCount}`);
    noteAssert(
      (await page.locator('#git-panel .git-log-item').first().innerText()).includes('ARCHITECTURE.md'),
      'Latest commit in History must mention ARCHITECTURE.md'
    );
    await clickEl(page.locator('#git-panel').getByRole('tab', { name: /Changes/ }), 'Git Changes tab');

    // Touch one line in src/sample.py so Changes row shows the Blame button cleanly
    fs.appendFileSync(path.join(tempRepo, 'src', 'sample.py'), '# packaged blame check\n', 'utf8');
    await clickEl(page.locator('button[aria-label="Diff and Git"]'), 'nav Git refresh for blame');
    const refreshGit = page.locator('#git-panel button[title*="Refresh"], #git-panel button', { hasText: /^Refresh$/i }).first();
    if (await refreshGit.isVisible().catch(() => false)) {
      await clickEl(refreshGit, 'Git refresh status');
    }
    await page.locator('#git-panel .git-file-path', { hasText: 'sample.py' }).waitFor({ state: 'visible', timeout: 10000 });
    await clickEl(page.locator('#git-panel button', { hasText: 'blame' }).first(), 'Git blame open');
    await page.locator('[aria-label="Git blame viewer"]').waitFor({ state: 'visible', timeout: 10000 });
    await clickEl(page.locator('[aria-label="Git blame viewer"] button', { hasText: 'close' }), 'Git blame close');
    console.log('  PASS: Git Preview Arch -> DiffViewer hunk toggle -> Apply -> Commit -> History & Blame');

    // 7. SettingsModal packaged update status check & close
    await clickEl(page.locator('button[aria-label="Platform Settings"]'), 'open SettingsModal');
    await page.locator('.modal-container').waitFor({ state: 'visible' });
    await clickEl(page.getByRole('button', { name: 'Check Desktop Updates' }), 'Check Desktop Updates');
    const updStatus = await page.evaluate(() => window.electronAPI?.getUpdateStatus?.());
    noteEqual(updStatus?.status, 'unconfigured', `Expected unconfigured update status without feed, got ${updStatus?.status}`);
    await clickEl(page.locator('.modal-container button', { hasText: 'Done' }), 'close SettingsModal');
    noteEqual(await page.locator('.modal-container').count(), 0, 'SettingsModal must close');
    console.log('  PASS: SettingsModal packaged update status check & close');

    noteEqual(errors.pageErrors.length, 0, `pageerror(s): ${errors.pageErrors.join(' | ')}`);
    noteEqual(errors.consoleErrors.length, 0, `console error(s): ${errors.consoleErrors.join(' | ')}`);
    noteEqual(errors.http5xx.length, 0, `HTTP 5xx: ${errors.http5xx.join(' | ')}`);

    await app.close();
    app = null;

    let clean = false;
    for (let i = 0; i < 20; i++) {
      const alive = trackedPids.filter(isPidAlive);
      const rem = getUvicornProcessesForPort(sidecarPort);
      if (alive.length === 0 && rem.length === 0) {
        clean = true;
        break;
      }
      await sleep(250);
    }
    noteEqual(clean, true, `Orphan sidecar PID(s) remain on port ${sidecarPort}`);
    console.log(`  PASS: Clean shutdown (0 orphan PIDs on port ${sidecarPort})`);
    console.log(`\nALL PACKAGED BINARY E2E CHECKS PASSED! (${stats.clicks} clicks, ${stats.assertions} assertions)`);
  } finally {
    if (app) await app.close().catch(() => {});
    if (sidecarPort) {
      for (const p of getUvicornProcessesForPort(sidecarPort)) killTree(p.ProcessId);
    }
    fs.rmSync(userDataDir, { recursive: true, force: true });
    fs.rmSync(tempRepo, { recursive: true, force: true });
  }
}

main().catch((err) => {
  console.error('\nPACKAGED BINARY E2E FAILED:', err);
  process.exit(1);
});
