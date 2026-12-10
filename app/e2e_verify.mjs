import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { _electron as electron } from 'playwright';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const APP_DIR = __dirname;

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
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
        return {
          ProcessId: Number(parts[0]),
          ParentProcessId: Number(parts[1]),
          CommandLine: parts.slice(2).join(' ')
        };
      });
  } catch {
    return [];
  }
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

function isPortListening(port, host = '127.0.0.1') {
  return new Promise((resolve) => {
    const socket = net.createConnection({ port, host });
    const done = (result) => {
      try {
        socket.destroy();
      } catch {}
      resolve(result);
    };
    socket.setTimeout(500);
    socket.on('connect', () => done(true));
    socket.on('timeout', () => done(false));
    socket.on('error', () => done(false));
  });
}

function createTempGitRepo() {
  const repoDir = fs.mkdtempSync(path.join(os.tmpdir(), 'intellego-e2e-repo-'));
  fs.mkdirSync(path.join(repoDir, 'src'), { recursive: true });
  fs.writeFileSync(
    path.join(repoDir, 'src', 'sample.py'),
    [
      'class Greeter:',
      '    def greet(self, name: str) -> str:',
      '        return f"Hello {name}"',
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

  execFileSync('git', ['init'], { cwd: repoDir, stdio: 'ignore' });
  execFileSync('git', ['config', 'user.name', 'Intellego E2E'], { cwd: repoDir, stdio: 'ignore' });
  execFileSync('git', ['config', 'user.email', 'e2e@intellego.local'], { cwd: repoDir, stdio: 'ignore' });
  execFileSync('git', ['add', '.'], { cwd: repoDir, stdio: 'ignore' });
  execFileSync('git', ['commit', '-m', 'chore: initial repo'], { cwd: repoDir, stdio: 'ignore' });
  return repoDir;
}

function buildCleanEnv(overrides = {}) {
  const env = { ...process.env };
  delete env.INTELLEGO_SKIP_SPAWN;
  delete env.INTELLEGO_PYTHON;
  delete env.INTELLEGO_HEALTH_TIMEOUT_MS;
  delete env.INTELLEGO_ENGINE_PORT;
  delete env.ELECTRON_RUN_AS_NODE;
  return {
    ...env,
    NODE_ENV: 'production',
    ...overrides
  };
}

async function runFailurePathCheck() {
  console.log('\n[E2E 1/2] Failure-path check: verifying "Engine failed to start" UI state...');
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'intellego-e2e-fail-'));
  let app = null;

  try {
    app = await electron.launch({
      args: [APP_DIR, `--user-data-dir=${userDataDir}`],
      env: buildCleanEnv({
        INTELLEGO_ENGINE_PORT: '0',
        INTELLEGO_PYTHON: 'nonexistent_intellego_python_binary_xyz',
        INTELLEGO_HEALTH_TIMEOUT_MS: '1500'
      })
    });

    const page = await app.firstWindow();
    const alert = page.locator('.error-card[role="alert"]').filter({ hasText: 'Engine failed to start' });
    await alert.waitFor({ state: 'visible', timeout: 10000 });

    const retryBtn = alert.locator('button', { hasText: 'Retry' });
    assert.equal(await retryBtn.isVisible(), true, 'Retry button should be visible in failed-engine banner');

    const cfg = await page.evaluate(() => window.electronAPI.getEngineConfig());
    assert.equal(cfg.status, 'failed', 'Engine status must report failed when sidecar spawn fails');
    assert.equal(cfg.host, '127.0.0.1', 'Failed engine config must remain loopback-only');
    assert.ok(cfg.error && cfg.error.length > 0, 'Failed engine config must include error detail');

    console.log(`  PASS: "Engine failed to start" banner rendered on failed sidecar spawn (detail: ${cfg.error})`);
  } finally {
    if (app) {
      await app.close().catch(() => {});
    }
    fs.rmSync(userDataDir, { recursive: true, force: true });
  }
}

async function runFullJourneyCheck() {
  console.log('\n[E2E 2/2] Full desktop journey: Electron + FastAPI sidecar + Graph + WS LangGraph + DiffViewer + Git...');
  const tempRepo = createTempGitRepo();
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'intellego-e2e-user-'));
  let app = null;
  let sidecarPort = null;
  let trackedSidecarPids = [];

  try {
    app = await electron.launch({
      args: [APP_DIR, `--user-data-dir=${userDataDir}`],
      env: buildCleanEnv({
        INTELLEGO_MOCK_LLM: '1',
        INTELLEGO_ENGINE_PORT: '0'
      })
    });

    const page = await app.firstWindow();
    const consoleErrors = [];
    const pageErrors = [];
    const wsFrames = [];

    page.on('console', (msg) => {
      if (msg.type() === 'error') consoleErrors.push(msg.text());
    });
    page.on('pageerror', (err) => pageErrors.push(String(err)));
    page.on('websocket', (ws) => {
      ws.on('framereceived', (frame) => {
        if (typeof frame.payload === 'string') {
          wsFrames.push(frame.payload);
        }
      });
    });

    // 1. Wait for sidecar readiness on 127.0.0.1 ephemeral port
    let cfg = null;
    const deadline = Date.now() + 15000;
    while (Date.now() < deadline) {
      cfg = await page.evaluate(() => window.electronAPI?.getEngineConfig?.());
      if (cfg?.status === 'ready') break;
      if (cfg?.status === 'failed') {
        throw new Error(`Engine reported failed status during startup: ${cfg.error}`);
      }
      await sleep(250);
    }
    assert.equal(cfg?.status, 'ready', `Timed out waiting for sidecar ready status; last status: ${JSON.stringify(cfg)}`);
    sidecarPort = cfg.port;
    assert.equal(cfg.host, '127.0.0.1', 'Sidecar must bind strictly to 127.0.0.1');
    assert.ok(Number.isInteger(sidecarPort) && sidecarPort > 0, `Expected valid ephemeral port, got ${sidecarPort}`);
    assert.equal(cfg.baseUrl, `http://127.0.0.1:${sidecarPort}`);
    assert.equal(cfg.wsBaseUrl, `ws://127.0.0.1:${sidecarPort}`);

    const healthResp = await fetch(`${cfg.baseUrl}/health`);
    const healthJson = await healthResp.json();
    assert.equal(healthResp.status, 200);
    assert.equal(healthJson.success, true);
    assert.equal(healthJson.specVersion, 'spec-v1.0.0');
    assert.equal(healthJson.data?.status, 'ok');

    const failBannerCount = await page.locator('.error-card[role="alert"]').filter({ hasText: 'Engine failed to start' }).count();
    assert.equal(failBannerCount, 0, 'Engine failure banner must not appear when healthy');

    const liveProcs = getUvicornProcessesForPort(sidecarPort);
    trackedSidecarPids = liveProcs.map((p) => p.ProcessId).filter(Boolean);
    assert.ok(trackedSidecarPids.length >= 1, `Expected live uvicorn sidecar on port ${sidecarPort}`);
    console.log(`  PASS: Sidecar READY at ${cfg.baseUrl} (PID(s): ${trackedSidecarPids.join(', ')})`);

    // Verify Settings Modal displays dynamic loopback port & spec-v1.0.0
    await page.locator('button[aria-label="Platform Settings"]').click();
    const modalText = await page.locator('.modal-container').innerText();
    assert.ok(modalText.includes(`127.0.0.1:${sidecarPort}`), 'SettingsModal must display resolved loopback host:port');
    assert.ok(modalText.includes('nvidia/nemotron-3.5-lightning-30b-a3b'), 'SettingsModal must show Nemotron model');
    assert.ok(modalText.includes('spec-v1.0.0'), 'SettingsModal must show spec-v1.0.0');
    await page.locator('.modal-container button', { hasText: 'Done' }).click();

    // 2. Open/index temp real git repository via IPC dialog + UI
    await app.evaluate(({ dialog }, repoPath) => {
      dialog.showOpenDialog = async () => ({
        canceled: false,
        filePaths: [repoPath]
      });
    }, tempRepo);

    await page.locator('.new-project-pill-btn').first().click();
    await page.locator('.folder-select-btn').click();
    await page.locator('.selected-path-tag').waitFor({ state: 'visible', timeout: 5000 });
    const selectedTag = await page.locator('.selected-path-tag').innerText();
    assert.equal(selectedTag.trim(), tempRepo);

    await page.locator('.modal-submit-btn').click();
    await page.locator('#project-detail-view').waitFor({ state: 'visible', timeout: 10000 });
    const projTitle = await page.locator('.project-detail-title').innerText();
    assert.equal(projTitle.trim(), path.basename(tempRepo));
    console.log(`  PASS: Workspace opened & indexed via IPC dialog + UI (${tempRepo})`);

    // 3. Open System B Graph Explorer and verify Tree-sitter AST symbols + System B isolation
    await page.locator('button[aria-label="Semantic Knowledge Graph"]').click();
    await page.locator('.doc-surface').waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('.doc-surface table').waitFor({ state: 'visible', timeout: 10000 });

    const graphText = await page.locator('.doc-surface').innerText();
    assert.ok(graphText.includes('Greeter'), 'Graph Explorer should display Python class Greeter');
    assert.ok(graphText.includes('greet'), 'Graph Explorer should display Python method greet');
    assert.ok(graphText.includes('formatLabel'), 'Graph Explorer should display TS function formatLabel');

    const sysBStyles = await page.evaluate(() => {
      const surface = document.querySelector('.doc-surface');
      const panel = document.querySelector('.doc-surface .doc-panel');
      const csSurface = getComputedStyle(surface);
      const csPanel = getComputedStyle(panel);
      return {
        bg: csSurface.backgroundColor,
        radius: csPanel.borderRadius
      };
    });
    assert.equal(sysBStyles.bg, 'rgb(242, 237, 226)', 'System B .doc-surface background must match --paper (#f2ede2)');
    assert.equal(sysBStyles.radius, '0px', 'System B .doc-panel must have 0px square corners');
    console.log('  PASS: System B Graph Explorer displays Tree-sitter AST symbols & isolated paper/ink styling');

    // 4. Return to Chat Shell, send prompt, verify WS multi-stage frames & clean markdown (no JSON leak)
    await page.locator('.doc-back-link', { hasText: 'RETURN TO CHAT SHELL' }).click();
    await page.locator('#chat-mode').waitFor({ state: 'visible', timeout: 5000 });

    const beforeCount = await page.locator('#messages .ai-row').count();
    await page.locator('.chat-textarea').fill('create e2e_created.py');
    await page.locator('.chat-send-btn').click();

    await page.waitForFunction(
      (prevCount) => {
        const rows = document.querySelectorAll('#messages .ai-row');
        if (rows.length <= prevCount) return false;
        const last = rows[rows.length - 1];
        return !!last.querySelector('.message-action-bar');
      },
      beforeCount,
      { timeout: 15000 }
    );

    const lastAiText = await page.locator('#messages .ai-row').last().locator('.ai-markdown-body').innerText();
    assert.ok(lastAiText.includes('e2e_created.py'), `Expected streamed markdown to mention e2e_created.py, got: ${lastAiText}`);
    assert.ok(!lastAiText.includes('"type":"stage"'), 'Raw stage JSON leaked into chat markdown');
    assert.ok(!lastAiText.includes('"type":"token"'), 'Raw token JSON leaked into chat markdown');
    assert.ok(!lastAiText.includes('"type":"previews"'), 'Raw previews JSON leaked into chat markdown');
    assert.ok(!lastAiText.includes('__INTELLEGO_PREVIEW_JSON__'), 'Internal preview marker leaked into chat markdown');
    assert.ok(!lastAiText.includes('<proposed_change'), 'Raw <proposed_change> tag leaked into chat markdown');

    const parsedWsFrames = wsFrames
      .map((raw) => {
        try {
          return JSON.parse(raw);
        } catch {
          return null;
        }
      })
      .filter(Boolean);
    const stages = parsedWsFrames.filter((f) => f.type === 'stage').map((f) => f.stage);
    const tokenFrames = parsedWsFrames.filter((f) => f.type === 'token');
    const previewFrames = parsedWsFrames.filter((f) => f.type === 'previews');

    assert.deepEqual(stages, ['planner', 'coder', 'reviewer'], `Expected 3 LangGraph stages over WS, got: ${JSON.stringify(stages)}`);
    assert.ok(tokenFrames.length > 0, 'Expected typed token frames over WS');
    assert.equal(previewFrames.length, 1, 'Expected 1 previews frame over WS');
    assert.equal(previewFrames[0].previews[0].filePath, 'e2e_created.py');

    const generatedDiskPath = path.join(tempRepo, 'e2e_created.py');
    assert.equal(fs.existsSync(generatedDiskPath), false, 'File MUST NOT be written to disk before explicit Accept Diff');
    console.log('  PASS: WS LangGraph 3-stage stream + clean markdown + preview queued (zero silent disk write)');

    // 5. Open System B DiffViewer -> test invalid/expired rejection -> click ACCEPT DIFF -> verify disk write
    await page.locator('button[aria-label="Diff and Git"]').click();
    await page.locator('#git-panel').waitFor({ state: 'visible', timeout: 5000 });
    await page.locator('button[title="Switch to System B Diff Preview"]').click();
    await page.locator('.diff-viewer-surface').waitFor({ state: 'visible', timeout: 5000 });

    const diffHeaderText = await page.locator('.diff-viewer-surface .doc-panel-header').innerText();
    assert.ok(diffHeaderText.includes('e2e_created.py'), `DiffViewer should show e2e_created.py, got: ${diffHeaderText}`);

    await page.locator('button', { hasText: 'TEST INVALID/EXPIRED ID' }).click();
    const errPanel = page.locator('.diff-viewer-surface .doc-error-panel');
    await errPanel.waitFor({ state: 'visible', timeout: 5000 });
    const errPanelText = await errPanel.innerText();
    assert.ok(errPanelText.includes('EXPECTED REJECTION'), 'Invalid preview ID check must show rejection banner');
    assert.equal(fs.existsSync(generatedDiskPath), false, 'File MUST remain absent after invalid ID test');

    await page.locator('button', { hasText: 'ACCEPT DIFF' }).click();
    const okPanel = page.locator('.diff-viewer-surface .doc-success-panel');
    await okPanel.waitFor({ state: 'visible', timeout: 5000 });
    const okPanelText = await okPanel.innerText();
    assert.ok(okPanelText.includes('DIFF APPLIED SUCCESSFULLY'), `Expected apply success panel, got: ${okPanelText}`);
    assert.equal(fs.existsSync(generatedDiskPath), true, 'e2e_created.py MUST exist on disk after clicking ACCEPT DIFF');
    const writtenContent = fs.readFileSync(generatedDiskPath, 'utf8');
    assert.ok(writtenContent.includes('def hello_world()'), 'Written Python file should contain generated function');
    console.log('  PASS: Invalid preview rejected & ACCEPT DIFF wrote e2e_created.py to temp repo');

    // 6. Open GitPanel -> verify untracked file -> enter commit message -> click Commit -> verify git log
    await page.locator('.doc-back-link', { hasText: 'RETURN TO CHAT SHELL' }).click();
    await page.locator('button[aria-label="Diff and Git"]').click();
    await page.locator('#git-panel').waitFor({ state: 'visible', timeout: 5000 });

    await page.locator('#git-panel .git-file-path', { hasText: 'e2e_created.py' }).waitFor({ state: 'visible', timeout: 5000 });
    const commitMsg = 'e2e: commit approved generated module';
    await page.locator('#git-panel .commit-textarea').fill(commitMsg);
    await page.locator('#git-panel .commit-submit-btn').click();

    await page.locator('#git-panel .success-card').waitFor({ state: 'visible', timeout: 5000 });
    const gitSuccess = await page.locator('#git-panel .success-card').innerText();
    assert.ok(gitSuccess.includes(commitMsg), `Expected commit success banner, got: ${gitSuccess}`);
    await page.locator('#git-panel .git-clean-state').waitFor({ state: 'visible', timeout: 5000 });

    const gitLogSubject = execFileSync('git', ['log', '-n', '1', '--pretty=%s'], {
      cwd: tempRepo,
      encoding: 'utf8'
    }).trim();
    assert.equal(gitLogSubject, commitMsg, `Expected git log subject "${commitMsg}", got "${gitLogSubject}"`);
    console.log(`  PASS: GitPanel committed e2e_created.py and verified git log: "${gitLogSubject}"`);

    assert.equal(pageErrors.length, 0, `Unexpected uncaught page errors: ${pageErrors.join(' | ')}`);
    assert.equal(consoleErrors.length, 0, `Unexpected console errors: ${consoleErrors.join(' | ')}`);

    // 7. Close Electron app and verify zero orphan python/uvicorn PIDs
    await app.close();
    app = null;

    let cleanShutdown = false;
    for (let i = 0; i < 15; i++) {
      const stillAlive = trackedSidecarPids.filter((pid) => isPidAlive(pid));
      const remainingUvicorn = getUvicornProcessesForPort(sidecarPort);
      const stillListening = await isPortListening(sidecarPort);
      if (stillAlive.length === 0 && remainingUvicorn.length === 0 && !stillListening) {
        cleanShutdown = true;
        break;
      }
      await sleep(250);
    }

    assert.equal(
      cleanShutdown,
      true,
      `Orphan sidecar PID(s) or open port ${sidecarPort} detected after Electron close: tracked=${JSON.stringify(trackedSidecarPids)}`
    );
    console.log(`  PASS: Electron closed cleanly — zero orphan uvicorn PIDs and port ${sidecarPort} closed`);
  } finally {
    if (app) {
      await app.close().catch(() => {});
    }
    if (sidecarPort) {
      for (const proc of getUvicornProcessesForPort(sidecarPort)) {
        try {
          if (process.platform === 'win32') {
            execFileSync('taskkill', ['/PID', String(proc.ProcessId), '/T', '/F'], { stdio: 'ignore', windowsHide: true });
          } else {
            process.kill(proc.ProcessId, 'SIGKILL');
          }
        } catch {}
      }
    }
    fs.rmSync(tempRepo, { recursive: true, force: true });
    fs.rmSync(userDataDir, { recursive: true, force: true });
  }
}

async function main() {
  console.log('=== Intellego Electron + Playwright E2E Verification ===');
  await runFailurePathCheck();
  await runFullJourneyCheck();
  console.log('\nALL E2E CHECKS PASSED!');
}

main().catch((err) => {
  console.error('\nE2E VERIFICATION FAILED:', err);
  process.exit(1);
});
