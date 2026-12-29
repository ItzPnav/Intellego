const { app, BrowserWindow, dialog, ipcMain } = require('electron');
const path = require('path');
const fs = require('fs');
const net = require('net');
const http = require('http');
const { spawn, execFileSync } = require('child_process');

let updateState = {
  status: 'idle', // 'idle' | 'unconfigured' | 'checking' | 'available' | 'none' | 'error'
  currentVersion: app.getVersion(),
  availableVersion: null,
  error: null
};
let autoUpdaterInstance = null;

function isUpdateFeedConfigured() {
  if (process.env.INTELLEGO_UPDATE_URL) {
    return true;
  }
  if (!app.isPackaged) {
    return false;
  }
  try {
    return fs.existsSync(path.join(process.resourcesPath, 'app-update.yml'));
  } catch {
    return false;
  }
}

function setUpdateState(partial) {
  updateState = { ...updateState, ...partial };
  const snapshot = { ...updateState };
  for (const win of BrowserWindow.getAllWindows()) {
    if (!win.isDestroyed()) {
      win.webContents.send('update:status', snapshot);
    }
  }
}

function getAutoUpdater() {
  if (autoUpdaterInstance) return autoUpdaterInstance;
  const { autoUpdater } = require('electron-updater');
  autoUpdater.autoDownload = false;
  autoUpdater.autoInstallOnAppQuit = false;
  if (process.env.INTELLEGO_UPDATE_URL) {
    autoUpdater.setFeedURL({ provider: 'generic', url: process.env.INTELLEGO_UPDATE_URL });
  }
  autoUpdater.on('checking-for-update', () => {
    setUpdateState({ status: 'checking', error: null });
  });
  autoUpdater.on('update-available', (info) => {
    setUpdateState({ status: 'available', availableVersion: info?.version || null, error: null });
  });
  autoUpdater.on('update-not-available', () => {
    setUpdateState({ status: 'none', availableVersion: null, error: null });
  });
  autoUpdater.on('error', (err) => {
    setUpdateState({ status: 'error', error: err?.message || String(err) });
  });
  autoUpdaterInstance = autoUpdater;
  return autoUpdaterInstance;
}

async function checkForUpdates() {
  if (!app.isPackaged || !isUpdateFeedConfigured()) {
    setUpdateState({ status: 'unconfigured', error: null });
    return { ...updateState };
  }
  try {
    const updater = getAutoUpdater();
    await updater.checkForUpdates();
  } catch (err) {
    setUpdateState({ status: 'error', error: err?.message || String(err) });
  }
  return { ...updateState };
}

let sidecarProc = null;
let engineGeneration = 0;

let engineState = {
  status: 'starting', // 'starting' | 'ready' | 'failed'
  host: '127.0.0.1',
  port: 8000,
  baseUrl: 'http://127.0.0.1:8000',
  wsBaseUrl: 'ws://127.0.0.1:8000',
  error: null
};

function emitEngineStatus() {
  const snapshot = { ...engineState };
  for (const win of BrowserWindow.getAllWindows()) {
    if (!win.isDestroyed()) {
      win.webContents.send('engine:status', snapshot);
    }
  }
}

function setEngineState(partial) {
  engineState = { ...engineState, ...partial };
  emitEngineStatus();
}

function resolveEngineDir() {
  if (process.env.INTELLEGO_ENGINE_DIR) {
    return process.env.INTELLEGO_ENGINE_DIR;
  }
  if (app.isPackaged) {
    return path.join(process.resourcesPath, 'engine');
  }
  return path.resolve(__dirname, '../../engine');
}

function resolvePythonExecutable(engineDir = resolveEngineDir()) {
  if (process.env.INTELLEGO_PYTHON) {
    return { executable: process.env.INTELLEGO_PYTHON, fallbackToSystem: false };
  }
  const isWin = process.platform === 'win32';
  const relVenv = isWin
    ? path.join('.venv', 'Scripts', 'python.exe')
    : path.join('.venv', 'bin', 'python');
  const venvPython = path.join(engineDir, relVenv);
  if (fs.existsSync(venvPython)) {
    return { executable: venvPython, fallbackToSystem: false };
  }
  if (app.isPackaged) {
    const resourcesVenv = path.join(process.resourcesPath, relVenv);
    if (fs.existsSync(resourcesVenv)) {
      return { executable: resourcesVenv, fallbackToSystem: false };
    }
  }
  return { executable: isWin ? 'python' : 'python3', fallbackToSystem: true };
}

function probePort(port, host = '127.0.0.1') {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on('error', (err) => reject(err));
    srv.listen(port, host, () => {
      const address = srv.address();
      const boundPort = typeof address === 'object' && address ? address.port : port;
      srv.close((closeErr) => {
        if (closeErr) reject(closeErr);
        else resolve(boundPort);
      });
    });
  });
}

async function resolveEnginePort() {
  const envPort = process.env.INTELLEGO_ENGINE_PORT;
  if (envPort !== undefined && envPort !== '') {
    const parsed = Number(envPort);
    if (parsed === 0) {
      return await probePort(0, '127.0.0.1');
    }
    if (Number.isInteger(parsed) && parsed > 0 && parsed <= 65535) {
      return parsed;
    }
  }
  try {
    return await probePort(8000, '127.0.0.1');
  } catch {
    return await probePort(0, '127.0.0.1');
  }
}

function probeHealth(url) {
  return new Promise((resolve) => {
    const req = http.get(url, { timeout: 1000 }, (res) => {
      res.resume();
      resolve(res.statusCode >= 200 && res.statusCode < 300);
    });
    req.on('timeout', () => {
      req.destroy();
      resolve(false);
    });
    req.on('error', () => {
      resolve(false);
    });
  });
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function killSidecarSync() {
  const proc = sidecarProc;
  sidecarProc = null;
  if (!proc || !proc.pid) return;

  const pid = proc.pid;
  if (process.platform === 'win32') {
    try {
      execFileSync('taskkill', ['/PID', String(pid), '/T', '/F'], {
        stdio: 'ignore',
        windowsHide: true
      });
    } catch {
      try {
        proc.kill('SIGKILL');
      } catch {}
    }
  } else {
    try {
      process.kill(-pid, 'SIGTERM');
    } catch {
      try {
        proc.kill('SIGTERM');
      } catch {}
    }
  }
}

async function startEngine() {
  const gen = ++engineGeneration;
  killSidecarSync();

  let port = 8000;
  try {
    port = await resolveEnginePort();
  } catch (err) {
    setEngineState({
      status: 'failed',
      host: '127.0.0.1',
      port: 8000,
      baseUrl: 'http://127.0.0.1:8000',
      wsBaseUrl: 'ws://127.0.0.1:8000',
      error: `Failed to resolve loopback port: ${err?.message || String(err)}`
    });
    return { ...engineState };
  }

  if (gen !== engineGeneration) return { ...engineState };

  const baseUrl = `http://127.0.0.1:${port}`;
  const wsBaseUrl = `ws://127.0.0.1:${port}`;

  setEngineState({
    status: 'starting',
    host: '127.0.0.1',
    port,
    baseUrl,
    wsBaseUrl,
    error: null
  });

  let earlyExitError = null;
  const skipSpawn = process.env.INTELLEGO_SKIP_SPAWN === '1';

  if (!skipSpawn) {
    const engineDir = resolveEngineDir();
    if (!fs.existsSync(engineDir)) {
      setEngineState({
        status: 'failed',
        error: `Engine directory not found: ${engineDir}`
      });
      return { ...engineState };
    }

    const { executable: pythonExec, fallbackToSystem } = resolvePythonExecutable(engineDir);
    const missingVenvHint = app.isPackaged && fallbackToSystem
      ? ` (bundled Python .venv not found under ${engineDir}; install engine dependencies or set INTELLEGO_PYTHON)`
      : '';
    const args = [
      '-m', 'uvicorn', 'main:app',
      '--host', '127.0.0.1',
      '--port', String(port),
      '--log-level', 'warning'
    ];

    let proc;
    try {
      proc = spawn(pythonExec, args, {
        cwd: engineDir,
        env: {
          ...process.env,
          ENGINE_PORT: String(port),
          PYTHONUNBUFFERED: '1'
        },
        stdio: ['ignore', 'pipe', 'pipe'],
        windowsHide: true,
        detached: process.platform !== 'win32'
      });
    } catch (spawnErr) {
      setEngineState({
        status: 'failed',
        error: `Failed to spawn Python sidecar (${pythonExec}): ${spawnErr.message}${missingVenvHint}`
      });
      return { ...engineState };
    }

    sidecarProc = proc;
    let stderrLog = '';

    proc.stdout?.on('data', (chunk) => {
      stderrLog = (stderrLog + chunk.toString()).slice(-2048);
    });

    proc.stderr?.on('data', (chunk) => {
      stderrLog = (stderrLog + chunk.toString()).slice(-2048);
    });

    proc.on('error', (err) => {
      if (gen === engineGeneration) {
        const errorMsg = `Sidecar process error (${pythonExec}): ${err.message}${missingVenvHint}`;
        earlyExitError = errorMsg;
        if (engineState.status === 'ready') {
          setEngineState({
            status: 'failed',
            error: errorMsg
          });
        }
      }
    });

    proc.on('exit', (code, signal) => {
      if (sidecarProc === proc) {
        sidecarProc = null;
      }
      if (gen === engineGeneration) {
        const detail = stderrLog.trim();
        const exitMsg = `Sidecar exited prematurely (code=${code}, signal=${signal})${detail ? `: ${detail}` : ''}${missingVenvHint}`;
        if (engineState.status === 'starting') {
          earlyExitError = exitMsg;
        } else if (engineState.status === 'ready') {
          setEngineState({
            status: 'failed',
            error: exitMsg
          });
        }
      }
    });
  }

  const timeoutMs = Number(process.env.INTELLEGO_HEALTH_TIMEOUT_MS) || 15000;
  const pollIntervalMs = 250;
  const deadline = Date.now() + timeoutMs;

  while (Date.now() < deadline) {
    if (gen !== engineGeneration) return { ...engineState };

    if (earlyExitError) {
      setEngineState({
        status: 'failed',
        error: earlyExitError
      });
      return { ...engineState };
    }

    const ok = await probeHealth(`${baseUrl}/health`);
    if (gen !== engineGeneration) return { ...engineState };

    if (ok) {
      setEngineState({
        status: 'ready',
        error: null
      });
      return { ...engineState };
    }

    await delay(pollIntervalMs);
  }

  if (gen === engineGeneration) {
    setEngineState({
      status: 'failed',
      error: earlyExitError || `Timed out waiting for sidecar health check at ${baseUrl}/health after ${timeoutMs}ms`
    });
  }
  return { ...engineState };
}

async function restartEngine() {
  engineGeneration++;
  killSidecarSync();
  await delay(150);
  return await startEngine();
}

function createWindow() {
  const win = new BrowserWindow({
    width: 1200,
    height: 800,
    minWidth: 800,
    minHeight: 600,
    backgroundColor: '#1a1a1a',
    title: 'Intellego',
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      nodeIntegration: false,
      contextIsolation: true
    }
  });

  win.webContents.on('did-finish-load', () => {
    if (!win.isDestroyed() && engineState.status !== 'starting') {
      win.webContents.send('engine:status', { ...engineState });
    }
  });

  const isDev = !app.isPackaged && process.env.NODE_ENV !== 'production';

  if (isDev) {
    win.loadURL('http://localhost:5173').catch(() => {
      // Fallback if dev server is not yet ready or loaded directly
      win.loadFile(path.join(__dirname, '../dist/index.html'));
    });
  } else {
    win.loadFile(path.join(__dirname, '../dist/index.html'));
  }
}

// Native OS folder picker handler per SPEC.md Section 1
ipcMain.handle('dialog:openDirectory', async () => {
  const { canceled, filePaths } = await dialog.showOpenDialog({
    title: 'Select Workspace Root',
    properties: ['openDirectory', 'createDirectory']
  });
  if (canceled || !filePaths || filePaths.length === 0) {
    return null;
  }
  return filePaths[0];
});

ipcMain.handle('engine:getConfig', () => ({ ...engineState }));

ipcMain.handle('engine:restart', async () => {
  return await restartEngine();
});

ipcMain.handle('update:getStatus', () => ({ ...updateState }));

ipcMain.handle('update:check', async () => {
  return await checkForUpdates();
});

app.whenReady().then(() => {
  startEngine();
  createWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
});

app.on('before-quit', () => {
  engineGeneration++;
  killSidecarSync();
});

app.on('will-quit', () => {
  engineGeneration++;
  killSidecarSync();
});

process.on('exit', () => {
  killSidecarSync();
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});
