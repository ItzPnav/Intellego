'use strict';

const LOOPBACK_HOST = '127.0.0.1';

function resolveBaseUrl(port) {
  const safePort = Number.isInteger(Number(port)) && Number(port) > 0 && Number(port) <= 65535
    ? Number(port)
    : 8000;
  return `http://${LOOPBACK_HOST}:${safePort}`;
}

async function querySidecar(port, route, method = 'GET', body = null) {
  const url = `${resolveBaseUrl(port)}${route}`;
  const init = {
    method,
    headers: { 'Content-Type': 'application/json' },
  };
  if (body !== null) {
    init.body = JSON.stringify(body);
  }
  const res = await fetch(url, init);
  return res.json();
}

function activate(context) {
  let vscode;
  try {
    vscode = require('vscode');
  } catch {
    return;
  }

  const getPort = () => vscode.workspace.getConfiguration('intellego').get('sidecarPort', 8000);
  const output = vscode.window.createOutputChannel('Intellego');

  context.subscriptions.push(
    vscode.commands.registerCommand('intellego.lookupSymbol', async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) return;
      const doc = editor.document;
      const pos = editor.selection.active;
      const range = doc.getWordRangeAtPosition(pos);
      const symbolName = range ? doc.getText(range) : '';
      const relPath = vscode.workspace.asRelativePath(doc.uri, false);

      try {
        const resp = await querySidecar(getPort(), '/ide/context', 'POST', {
          filePath: relPath,
          symbolName: symbolName || null,
          line: pos.line + 1,
        });
        output.show(true);
        output.appendLine(`[Intellego Symbol Context] ${relPath} :: ${symbolName || '(file)'}`);
        output.appendLine(JSON.stringify(resp.data || resp.error, null, 2));
      } catch (err) {
        vscode.window.showErrorMessage(`Intellego loopback sidecar unreachable: ${err.message}`);
      }
    }),

    vscode.commands.registerCommand('intellego.securityScan', async () => {
      try {
        const resp = await querySidecar(getPort(), '/security/scan', 'POST', {});
        const total = resp?.data?.summary?.total ?? 0;
        vscode.window.showInformationMessage(`Intellego Security Scan complete: ${total} finding(s).`);
        output.show(true);
        output.appendLine(JSON.stringify(resp.data || resp.error, null, 2));
      } catch (err) {
        vscode.window.showErrorMessage(`Intellego security scan failed: ${err.message}`);
      }
    }),

    vscode.commands.registerCommand('intellego.explainFile', async () => {
      const editor = vscode.window.activeTextEditor;
      if (!editor) return;
      const relPath = vscode.workspace.asRelativePath(editor.document.uri, false);
      try {
        const resp = await querySidecar(getPort(), '/ide/context', 'POST', { filePath: relPath, line: 1 });
        output.show(true);
        output.appendLine(`[Intellego File Overview] ${relPath} (${resp?.data?.fileSymbolCount ?? 0} symbols)`);
        output.appendLine(JSON.stringify(resp?.data?.fileSymbols || [], null, 2));
      } catch (err) {
        vscode.window.showErrorMessage(`Intellego explain file failed: ${err.message}`);
      }
    })
  );
}

function deactivate() {}

module.exports = {
  LOOPBACK_HOST,
  resolveBaseUrl,
  querySidecar,
  activate,
  deactivate,
};
