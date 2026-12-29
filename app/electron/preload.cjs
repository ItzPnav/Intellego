const { contextBridge, ipcRenderer } = require('electron');

// Bridge exposing native OS capabilities (dialogs, platform, sidecar config/status)
// Renderer never executes Python directly per Section 3 platform hard rules
contextBridge.exposeInMainWorld('electronAPI', {
  platform: process.platform,
  openDirectoryDialog: () => ipcRenderer.invoke('dialog:openDirectory'),
  getEngineConfig: () => ipcRenderer.invoke('engine:getConfig'),
  restartEngine: () => ipcRenderer.invoke('engine:restart'),
  onEngineStatus: (cb) => {
    if (typeof cb !== 'function') return () => {};
    const listener = (_event, status) => cb(status);
    ipcRenderer.on('engine:status', listener);
    return () => ipcRenderer.removeListener('engine:status', listener);
  },
  checkForUpdates: () => ipcRenderer.invoke('update:check'),
  getUpdateStatus: () => ipcRenderer.invoke('update:getStatus'),
  onUpdateStatus: (cb) => {
    if (typeof cb !== 'function') return () => {};
    const listener = (_event, status) => cb(status);
    ipcRenderer.on('update:status', listener);
    return () => ipcRenderer.removeListener('update:status', listener);
  }
});
