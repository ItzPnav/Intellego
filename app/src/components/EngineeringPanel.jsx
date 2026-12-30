import { useState, useEffect } from 'react';
import {
  getAnalyticsDashboard,
  runSecurityScan,
  generateTestPreview,
  runWorkspaceTests,
  previewRefactor,
  generateProjectScaffold,
  generateDocsPreview,
  generateCicdWorkflowPreview,
  getSkills,
  getPlugins,
  registerPlugin,
  deletePlugin,
  getGovernancePolicy,
  updateGovernancePolicy,
  getGovernanceAudit,
  verifySsoToken,
  exportTeamMemory,
  importTeamMemory,
  buildIntegrationPayload,
  getIdeCompanions,
  getCollabState,
  createCollabAnnotation,
  resolveCollabAnnotation
} from '../services/workspaceService';

function queuePreviewsIntoDiffViewer(previews, setCurrentView, onToast, label) {
  const list = Array.isArray(previews) ? previews.filter((p) => p && p.id) : [];
  if (list.length === 0) {
    if (onToast) onToast('No file changes produced.');
    return;
  }
  try {
    const existingRaw = localStorage.getItem('intellego_pending_previews');
    const existing = existingRaw ? JSON.parse(existingRaw) : [];
    const newIds = new Set(list.map((p) => p.id));
    const merged = [...list, ...(Array.isArray(existing) ? existing.filter((p) => !newIds.has(p.id)) : [])];
    localStorage.setItem('intellego_active_preview', JSON.stringify(list[0]));
    localStorage.setItem('intellego_pending_previews', JSON.stringify(merged));
  } catch {
    // Ignore storage quota errors
  }
  if (onToast) onToast(`${label}: ${list.length} preview(s) queued in Diff Viewer`);
  setCurrentView('diff');
}

export default function EngineeringPanel({ activeWorkspace, setCurrentView, onToast }) {
  const [activeTab, setActiveTab] = useState('analytics');
  const [errorMsg, setErrorMsg] = useState(null);
  const [statusMsg, setStatusMsg] = useState(null);

  // Analytics & Live Collaboration state
  const [analytics, setAnalytics] = useState(null);
  const [collab, setCollab] = useState({ peers: [], annotations: [] });
  const [annAuthor, setAnnAuthor] = useState('Kattu');
  const [annPath, setAnnPath] = useState('');
  const [annText, setAnnText] = useState('');

  // Security & Testing state
  const [securityReport, setSecurityReport] = useState(null);
  const [isScanning, setIsScanning] = useState(false);
  const [testTargetFile, setTestTargetFile] = useState('');
  const [testRunner, setTestRunner] = useState('unittest');
  const [confirmTestRun, setConfirmTestRun] = useState(false);
  const [testRunResult, setTestRunResult] = useState(null);

  // Refactor, Scaffold & Docs state
  const [refactorOp, setRefactorOp] = useState('rename_symbol');
  const [oldSymbol, setOldSymbol] = useState('');
  const [newSymbol, setNewSymbol] = useState('');
  const [extractSource, setExtractSource] = useState('');
  const [extractTarget, setExtractTarget] = useState('');
  const [extractSymbol, setExtractSymbol] = useState('');
  const [deadCodeResult, setDeadCodeResult] = useState(null);
  const [scaffoldTemplate, setScaffoldTemplate] = useState('python-fastapi');
  const [scaffoldName, setScaffoldName] = useState('');

  // Plugins, Governance, Sync & Integrations state
  const [skills, setSkills] = useState([]);
  const [plugins, setPlugins] = useState([]);
  const [pluginJson, setPluginJson] = useState(
    JSON.stringify(
      {
        id: 'custom-team-kit',
        name: 'Team Engineering Kit',
        version: '1.0.0',
        skills: [
          {
            slash: '/perf',
            name: 'Performance Reviewer',
            agent: 'architect',
            description: 'Analyze Algorithmic & DB hotspots'
          }
        ]
      },
      null,
      2
    )
  );
  const [policy, setPolicy] = useState({
    activeRole: 'admin',
    activeActor: 'local-owner',
    protectedGlobs: []
  });
  const [protectedGlobsInput, setProtectedGlobsInput] = useState('');
  const [auditLog, setAuditLog] = useState({ entries: [], chainValid: true, total: 0 });
  const [ssoToken, setSsoToken] = useState('');
  const [ssoSecret, setSsoSecret] = useState('');
  const [exportedBundleJson, setExportedBundleJson] = useState('');
  const [integrationProvider, setIntegrationProvider] = useState('github');
  const [integrationOutput, setIntegrationOutput] = useState('');
  const [ideInfo, setIdeInfo] = useState(null);

  const refreshOverview = async () => {
    setErrorMsg(null);
    const [anRes, colRes, skRes, plRes, polRes, audRes, ideRes] = await Promise.all([
      getAnalyticsDashboard(),
      getCollabState(),
      getSkills(),
      getPlugins(),
      getGovernancePolicy(),
      getGovernanceAudit(25),
      getIdeCompanions()
    ]);

    if (anRes.success) setAnalytics(anRes.data);
    if (colRes.success) setCollab(colRes.data || { peers: [], annotations: [] });
    if (skRes.success) setSkills(skRes.data?.skills || []);
    if (plRes.success) setPlugins(plRes.data?.plugins || []);
    if (polRes.success && polRes.data) {
      setPolicy(polRes.data);
      setProtectedGlobsInput((polRes.data.protectedGlobs || []).join(', '));
    }
    if (audRes.success && audRes.data) setAuditLog(audRes.data);
    if (ideRes.success) setIdeInfo(ideRes.data);
  };

  useEffect(() => {
    if (activeWorkspace?.rootPath) {
      refreshOverview();
    }
  }, [activeWorkspace?.rootPath]);

  const handleSecurityScan = async () => {
    setIsScanning(true);
    setErrorMsg(null);
    const res = await runSecurityScan();
    setIsScanning(false);
    if (res.success) {
      setSecurityReport(res.data);
      setStatusMsg(`Scanned ${res.data.scannedFiles} file(s): ${res.data.summary.total} finding(s).`);
    } else {
      setErrorMsg(res.error?.detail || res.message);
    }
  };

  const handleGenerateTests = async () => {
    setErrorMsg(null);
    const res = await generateTestPreview(testTargetFile);
    if (res.success && res.data?.preview) {
      queuePreviewsIntoDiffViewer([res.data.preview], setCurrentView, onToast, 'Test Preview');
    } else {
      setErrorMsg(res.error?.detail || res.message);
    }
  };

  const handleApprovedTestRun = async () => {
    setConfirmTestRun(false);
    setErrorMsg(null);
    const res = await runWorkspaceTests({
      runner: testRunner,
      target: testTargetFile || null,
      approved: true
    });
    if (res.success) {
      setTestRunResult(res.data);
      setStatusMsg(res.data.passed ? `Tests passed (${res.data.durationMs} ms)` : 'Test suite reported failures');
    } else {
      setErrorMsg(res.error?.detail || res.message);
    }
  };

  const handleRefactorPreview = async () => {
    setErrorMsg(null);
    setDeadCodeResult(null);
    const res = await previewRefactor({
      operation: refactorOp,
      oldName: oldSymbol,
      newName: newSymbol,
      sourceFile: extractSource,
      targetFile: extractTarget,
      symbolName: extractSymbol
    });
    if (!res.success) {
      setErrorMsg(res.error?.detail || res.message);
      return;
    }
    if (refactorOp === 'dead_code_scan') {
      setDeadCodeResult(res.data);
      setStatusMsg(`Dead-code scan found ${res.data.candidateCount} candidate symbol(s).`);
      return;
    }
    queuePreviewsIntoDiffViewer(res.data?.previews || [], setCurrentView, onToast, 'Multi-File Refactor');
  };

  const handleScaffoldPreview = async () => {
    setErrorMsg(null);
    const res = await generateProjectScaffold({
      template: scaffoldTemplate,
      projectName: scaffoldName || undefined
    });
    if (res.success) {
      queuePreviewsIntoDiffViewer(res.data?.previews || [], setCurrentView, onToast, 'Project Scaffold');
    } else {
      setErrorMsg(res.error?.detail || res.message);
    }
  };

  const handleAdvancedDocs = async (target) => {
    setErrorMsg(null);
    const res = await generateDocsPreview(target);
    if (res.success && res.data?.id) {
      queuePreviewsIntoDiffViewer([res.data], setCurrentView, onToast, target);
    } else {
      setErrorMsg(res.error?.detail || res.message);
    }
  };

  const handleCicdPreview = async () => {
    setErrorMsg(null);
    const res = await generateCicdWorkflowPreview();
    if (res.success && res.data?.preview) {
      queuePreviewsIntoDiffViewer([res.data.preview], setCurrentView, onToast, 'CI/CD Workflow');
    } else {
      setErrorMsg(res.error?.detail || res.message);
    }
  };

  const handleRegisterPlugin = async () => {
    setErrorMsg(null);
    let parsed;
    try {
      parsed = JSON.parse(pluginJson);
    } catch (e) {
      setErrorMsg(`Invalid JSON manifest: ${e.message}`);
      return;
    }
    const res = await registerPlugin(parsed);
    if (res.success) {
      setStatusMsg(res.message);
      refreshOverview();
    } else {
      setErrorMsg(res.error?.detail || res.message);
    }
  };

  const handleDeletePlugin = async (id) => {
    const res = await deletePlugin(id);
    if (res.success) {
      setStatusMsg(res.message);
      refreshOverview();
    } else {
      setErrorMsg(res.error?.detail || res.message);
    }
  };

  const handleSaveGovernance = async () => {
    setErrorMsg(null);
    const globs = protectedGlobsInput
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    const res = await updateGovernancePolicy({
      activeRole: policy.activeRole,
      activeActor: policy.activeActor,
      protectedGlobs: globs,
      requireReview: true
    });
    if (res.success) {
      setPolicy(res.data);
      setStatusMsg(`Governance role active: ${res.data.activeRole} (${res.data.activeActor})`);
      refreshOverview();
    } else {
      setErrorMsg(res.error?.detail || res.message);
    }
  };

  const handleVerifySso = async () => {
    setErrorMsg(null);
    const res = await verifySsoToken({
      token: ssoToken,
      secret: ssoSecret,
      activateSeat: true
    });
    if (res.success) {
      setStatusMsg(`SSO Verified: ${res.data.subject} (${res.data.role})`);
      refreshOverview();
    } else {
      setErrorMsg(res.error?.detail || res.message);
    }
  };

  const handleExportMemory = async () => {
    setErrorMsg(null);
    const res = await exportTeamMemory();
    if (res.success) {
      setExportedBundleJson(JSON.stringify(res.data, null, 2));
      setStatusMsg(`Exported ${res.data.itemCount} memory item(s) with SHA-256 checksum.`);
    } else {
      setErrorMsg(res.error?.detail || res.message);
    }
  };

  const handleImportMemory = async () => {
    setErrorMsg(null);
    let parsed;
    try {
      parsed = JSON.parse(exportedBundleJson);
    } catch (e) {
      setErrorMsg(`Bundle JSON invalid: ${e.message}`);
      return;
    }
    const res = await importTeamMemory({ bundle: parsed, strategy: 'last_write_wins', approved: true });
    if (res.success) {
      setStatusMsg(`Imported ${res.data.importedCount} shared team memory item(s).`);
      refreshOverview();
    } else {
      setErrorMsg(res.error?.detail || res.message);
    }
  };

  const handleBuildIntegration = async () => {
    setErrorMsg(null);
    const res = await buildIntegrationPayload({
      provider: integrationProvider,
      title: 'Intellego Automated Repository Audit',
      summary: 'Generated from local Semantic Knowledge Graph & Security Auditor.',
      includeSecurityFindings: true
    });
    if (res.success) {
      setIntegrationOutput(JSON.stringify(res.data.payload, null, 2));
      setStatusMsg(`Prepared ${res.data.provider.toUpperCase()} payload.`);
    } else {
      setErrorMsg(res.error?.detail || res.message);
    }
  };

  const handleAddAnnotation = async (e) => {
    e.preventDefault();
    setErrorMsg(null);
    const res = await createCollabAnnotation({
      author: annAuthor,
      targetPath: annPath,
      content: annText
    });
    if (res.success) {
      setAnnText('');
      refreshOverview();
    } else {
      setErrorMsg(res.error?.detail || res.message);
    }
  };

  const handleToggleAnnotation = async (ann) => {
    const res = await resolveCollabAnnotation(ann.id, !ann.resolved);
    if (res.success) refreshOverview();
  };

  return (
    <div className="panel-container" id="engineering-studio-panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Engineering Studio (V2 &amp; V3)</h2>
          <p className="panel-subtitle">
            Multi-agent automation, SAST security, graph refactoring, analytics, governance, and team sync — strictly preview-gated on 127.0.0.1.
          </p>
        </div>
        <div className="panel-header-actions">
          <button
            type="button"
            className="action-btn secondary"
            onClick={refreshOverview}
          >
            Refresh Telemetry
          </button>
          <button
            type="button"
            className="action-btn secondary"
            onClick={() => setCurrentView('diff')}
          >
            Open Diff Viewer
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="error-card" role="alert">
          <div className="error-card-header">
            <span className="error-title">Studio Notice</span>
          </div>
          <div className="error-detail-text">{errorMsg}</div>
        </div>
      )}

      {statusMsg && !errorMsg && (
        <div className="success-card" role="status">
          <span>{statusMsg}</span>
        </div>
      )}

      <div className="git-tabs studio-tabs" role="tablist" aria-label="Engineering Studio Views">
        <button
          type="button"
          role="tab"
          data-testid="studio-tab-analytics"
          aria-selected={activeTab === 'analytics'}
          className={`git-tab-btn${activeTab === 'analytics' ? ' active' : ''}`}
          onClick={() => setActiveTab('analytics')}
        >
          Analytics &amp; Collab
        </button>
        <button
          type="button"
          role="tab"
          data-testid="studio-tab-security"
          aria-selected={activeTab === 'security'}
          className={`git-tab-btn${activeTab === 'security' ? ' active' : ''}`}
          onClick={() => setActiveTab('security')}
        >
          Security &amp; Testing
        </button>
        <button
          type="button"
          role="tab"
          data-testid="studio-tab-refactor"
          aria-selected={activeTab === 'refactor'}
          className={`git-tab-btn${activeTab === 'refactor' ? ' active' : ''}`}
          onClick={() => setActiveTab('refactor')}
        >
          Refactor, Scaffold &amp; Docs
        </button>
        <button
          type="button"
          role="tab"
          data-testid="studio-tab-enterprise"
          aria-selected={activeTab === 'enterprise'}
          className={`git-tab-btn${activeTab === 'enterprise' ? ' active' : ''}`}
          onClick={() => setActiveTab('enterprise')}
        >
          Plugins, Governance &amp; Sync
        </button>
      </div>

      {activeTab === 'analytics' && (
        <div className="git-content-layout">
          <div className="git-changes-section">
            <h3 className="section-heading studio-heading-lg">Repository Intelligence Analytics</h3>
            {analytics ? (
              <>
                <div className="config-grid studio-grid-gap">
                  <div className="config-row">
                    <span className="config-label">Indexed Files / Symbols</span>
                    <span className="config-value highlight">
                      {analytics.totals.files} files · {analytics.totals.symbols} symbols
                    </span>
                  </div>
                  <div className="config-row">
                    <span className="config-label">Cross-File Dependency Edges</span>
                    <span className="config-value">{analytics.totals.crossFileEdges}</span>
                  </div>
                  <div className="config-row">
                    <span className="config-label">Context Engine Token Savings</span>
                    <span className="config-value highlight">
                      {analytics.tokenEfficiency.savingsPct}% ({analytics.tokenEfficiency.graphSliceTokens} vs {analytics.tokenEfficiency.baselineTokens} baseline tokens)
                    </span>
                  </div>
                  <div className="config-row">
                    <span className="config-label">Circular File Dependencies</span>
                    <span className="config-value">{analytics.totals.circularDependencyCount}</span>
                  </div>
                  <div className="config-row">
                    <span className="config-label">Audit Chain Integrity</span>
                    <span className="config-value">
                      {analytics.totals.auditChainValid ? 'SHA-256 Chain Verified' : 'Integrity Alert'} ({analytics.totals.auditEntries} events)
                    </span>
                  </div>
                </div>

                {analytics.hotspotsFanIn?.length > 0 && (
                  <div className="studio-block-sm">
                    <div className="section-heading studio-heading-sm">Architectural Hotspots (Top Fan-In)</div>
                    <div className="git-file-list">
                      {analytics.hotspotsFanIn.map((h) => (
                        <div key={h.filePath} className="git-file-item">
                          <span className="git-file-path">{h.filePath}</span>
                          <span className="repo-badge">in:{h.inDegree} · out:{h.outDegree}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </>
            ) : (
              <p className="commit-discipline-note">Open and index a workspace to view repository analytics.</p>
            )}
          </div>

          <div className="git-side-column">
            <div className="git-commit-section">
              <h3 className="section-heading">Live Collaboration &amp; Review Notes</h3>
              <p className="commit-discipline-note">
                Active Loopback Peers: {collab.peers?.length || 0} · Shared Annotations: {collab.annotations?.length || 0}
              </p>
              <form onSubmit={handleAddAnnotation} className="commit-form">
                <div className="git-control-row">
                  <input
                    type="text"
                    className="git-control-input"
                    value={annAuthor}
                    onChange={(e) => setAnnAuthor(e.target.value)}
                    placeholder="Author"
                    aria-label="Annotation Author"
                  />
                  <input
                    type="text"
                    className="git-control-input"
                    value={annPath}
                    onChange={(e) => setAnnPath(e.target.value)}
                    placeholder="Relative file path (e.g. src/app.py)"
                    aria-label="Annotation File Path"
                  />
                </div>
                <textarea
                  className="commit-textarea"
                  rows={2}
                  value={annText}
                  onChange={(e) => setAnnText(e.target.value)}
                  placeholder="Shared review note..."
                />
                <button
                  type="submit"
                  className="action-btn primary"
                  disabled={!annPath.trim() || !annText.trim()}
                >
                  Add Review Note
                </button>
              </form>
              {collab.annotations?.length > 0 && (
                <div className="git-stash-list studio-mt-md">
                  {collab.annotations.slice(0, 8).map((a) => (
                    <div key={a.id} className="git-stash-item">
                      <div className="git-stash-meta">
                        <span className="git-stash-ref">{a.author} · {a.targetPath}</span>
                        <span className="git-stash-msg">{a.resolved ? `[Resolved] ${a.content}` : a.content}</span>
                      </div>
                      <button
                        type="button"
                        className="view-diff-link"
                        onClick={() => handleToggleAnnotation(a)}
                      >
                        {a.resolved ? 'reopen' : 'resolve'}
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}

      {activeTab === 'security' && (
        <div className="git-content-layout">
          <div className="git-changes-section">
            <div className="section-title-row">
              <span className="section-heading">V2 Workspace Security Auditor (SAST + Secrets)</span>
              <button
                type="button"
                className="action-btn primary"
                onClick={handleSecurityScan}
                disabled={isScanning}
              >
                {isScanning ? 'Scanning...' : 'Run Security Scan'}
              </button>
            </div>
            {securityReport ? (
              <div className="studio-block-sm">
                <p className="commit-discipline-note">
                  Critical: {securityReport.summary.critical} · High: {securityReport.summary.high} · Medium: {securityReport.summary.medium} · Low: {securityReport.summary.low}
                </p>
                {securityReport.findings.length > 0 ? (
                  <div className="git-file-list">
                    {securityReport.findings.slice(0, 25).map((f) => (
                      <div key={f.id} className="git-file-item studio-finding-item">
                        <div className="git-file-meta">
                          <span className="repo-badge">{f.severity.toUpperCase()} · {f.cwe}</span>
                          <span className="git-file-path">{f.filePath}:{f.line} ({f.category})</span>
                        </div>
                        <span className="commit-discipline-note studio-finding-note">{f.remediation}</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="git-clean-state">
                    <p>Zero security vulnerabilities detected across {securityReport.scannedFiles} file(s).</p>
                  </div>
                )}
              </div>
            ) : (
              <p className="commit-discipline-note">Run a static security scan to detect hardcoded secrets, SQLi, XSS, command injection, and unsafe deserialization.</p>
            )}
          </div>

          <div className="git-side-column">
            <div className="git-commit-section">
              <h3 className="section-heading">V2 Testing Automation</h3>
              <p className="commit-discipline-note">
                Generated unit tests are queued strictly as Diff Previews. Test execution requires explicit approval and runs with secrets scrubbed.
              </p>
              <div className="git-control-row">
                <input
                  type="text"
                  className="git-control-input"
                  value={testTargetFile}
                  onChange={(e) => setTestTargetFile(e.target.value)}
                  placeholder="Source or test path (e.g. calc.py)"
                  aria-label="Test target file"
                />
                <button
                  type="button"
                  className="action-btn secondary"
                  onClick={handleGenerateTests}
                  disabled={!testTargetFile.trim()}
                >
                  Preview Tests
                </button>
              </div>
              <div className="git-control-row studio-mt-sm">
                <select
                  className="git-control-select"
                  value={testRunner}
                  onChange={(e) => setTestRunner(e.target.value)}
                  aria-label="Select test runner"
                >
                  <option value="unittest">Python unittest</option>
                  <option value="pytest">Python pytest</option>
                  <option value="node">Node.js --test</option>
                </select>
                <button
                  type="button"
                  className="action-btn secondary"
                  onClick={() => setConfirmTestRun(true)}
                >
                  Run Tests
                </button>
              </div>
              {confirmTestRun && (
                <div className="git-confirm-box studio-mt-md" role="alertdialog">
                  <span className="git-confirm-text">Approve executing {testRunner} in workspace?</span>
                  <div className="git-confirm-actions">
                    <button type="button" className="action-btn primary" onClick={handleApprovedTestRun}>
                      Confirm &amp; Run
                    </button>
                    <button type="button" className="action-btn secondary" onClick={() => setConfirmTestRun(false)}>
                      Cancel
                    </button>
                  </div>
                </div>
              )}
              {testRunResult && (
                <pre className="commit-discipline-note studio-test-output">
                  {testRunResult.output || `Exit code: ${testRunResult.exitCode}`}
                </pre>
              )}
            </div>
          </div>
        </div>
      )}

      {activeTab === 'refactor' && (
        <div className="git-content-layout">
          <div className="git-changes-section">
            <h3 className="section-heading studio-heading-md">V2 Multi-File Refactoring Engine</h3>
            <div className="git-control-row studio-row-gap-md">
              <select
                className="git-control-select"
                value={refactorOp}
                onChange={(e) => setRefactorOp(e.target.value)}
                aria-label="Refactor operation"
              >
                <option value="rename_symbol">Rename Symbol Across Graph</option>
                <option value="extract_module">Extract Symbol to Module</option>
                <option value="dead_code_scan">Dead-Code Graph Scan</option>
              </select>
              <button type="button" className="action-btn primary" onClick={handleRefactorPreview}>
                {refactorOp === 'dead_code_scan' ? 'Scan Graph' : 'Generate Diff Previews'}
              </button>
            </div>

            {refactorOp === 'rename_symbol' && (
              <div className="git-control-row">
                <input
                  type="text"
                  className="git-control-input"
                  value={oldSymbol}
                  onChange={(e) => setOldSymbol(e.target.value)}
                  placeholder="Current identifier (e.g. Calculator)"
                />
                <input
                  type="text"
                  className="git-control-input"
                  value={newSymbol}
                  onChange={(e) => setNewSymbol(e.target.value)}
                  placeholder="New identifier (e.g. MathEngine)"
                />
              </div>
            )}

            {refactorOp === 'extract_module' && (
              <div className="git-control-row">
                <input
                  type="text"
                  className="git-control-input"
                  value={extractSource}
                  onChange={(e) => setExtractSource(e.target.value)}
                  placeholder="Source file (e.g. calc.py)"
                />
                <input
                  type="text"
                  className="git-control-input"
                  value={extractTarget}
                  onChange={(e) => setExtractTarget(e.target.value)}
                  placeholder="Target file (e.g. helpers.py)"
                />
                <input
                  type="text"
                  className="git-control-input"
                  value={extractSymbol}
                  onChange={(e) => setExtractSymbol(e.target.value)}
                  placeholder="Symbol name (e.g. multiply)"
                />
              </div>
            )}

            {deadCodeResult && (
              <div className="git-file-list studio-block-sm">
                {deadCodeResult.candidates.map((c) => (
                  <div key={c.symbolId} className="git-file-item">
                    <span className="git-file-path">{c.name} ({c.filePath})</span>
                    <span className="repo-badge">{c.kind}</span>
                  </div>
                ))}
              </div>
            )}

            <div className="studio-block-lg">
              <h3 className="section-heading studio-heading-md">V2 Advanced Documentation &amp; V3 CI/CD Previews</h3>
              <div className="git-control-row studio-row-wrap">
                <button type="button" className="action-btn secondary" onClick={() => handleAdvancedDocs('API_SPEC.md')}>
                  Preview API_SPEC.md
                </button>
                <button type="button" className="action-btn secondary" onClick={() => handleAdvancedDocs('DIAGRAMS.md')}>
                  Preview Mermaid DIAGRAMS.md
                </button>
                <button type="button" className="action-btn secondary" onClick={() => handleAdvancedDocs('MIGRATION_GUIDE.md')}>
                  Preview MIGRATION_GUIDE.md
                </button>
                <button type="button" className="action-btn secondary" onClick={handleCicdPreview}>
                  Preview GitHub Actions CI
                </button>
              </div>
            </div>
          </div>

          <div className="git-side-column">
            <div className="git-commit-section">
              <h3 className="section-heading">V2 Empty-Repo Project Generation</h3>
              <p className="commit-discipline-note">
                Planner &rarr; Architect &rarr; Scaffold &rarr; Coder &rarr; Reviewer blueprint queued as multi-file Diff Previews.
              </p>
              <div className="git-control-row studio-row-gap-sm">
                <select
                  className="git-control-select"
                  value={scaffoldTemplate}
                  onChange={(e) => setScaffoldTemplate(e.target.value)}
                  aria-label="Project scaffold template"
                >
                  <option value="python-fastapi">Python FastAPI Microservice</option>
                  <option value="react-vite">React + Vite Application</option>
                  <option value="node-service">Node.js Service</option>
                </select>
              </div>
              <div className="git-control-row">
                <input
                  type="text"
                  className="git-control-input"
                  value={scaffoldName}
                  onChange={(e) => setScaffoldName(e.target.value)}
                  placeholder="Project name (optional)"
                />
                <button type="button" className="action-btn primary" onClick={handleScaffoldPreview}>
                  Preview Scaffold
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {activeTab === 'enterprise' && (
        <div className="git-content-layout">
          <div className="git-changes-section">
            <h3 className="section-heading studio-heading-sm">
              V2 Plugin SDK &amp; Skills ({skills.length} skills · {plugins.length} custom plugins)
            </h3>
            <textarea
              className="commit-textarea"
              rows={6}
              value={pluginJson}
              onChange={(e) => setPluginJson(e.target.value)}
              aria-label="Plugin SDK JSON manifest"
            />
            <div className="git-control-row studio-row-plugin-actions">
              <button type="button" className="action-btn primary" onClick={handleRegisterPlugin}>
                Register Plugin Manifest
              </button>
            </div>
            {plugins.length > 0 && (
              <div className="git-stash-list studio-mb-lg">
                {plugins.map((p) => (
                  <div key={p.id} className="git-stash-item">
                    <span className="git-stash-ref">{p.name} v{p.version} ({p.id})</span>
                    <button type="button" className="view-diff-link" onClick={() => handleDeletePlugin(p.id)}>
                      remove
                    </button>
                  </div>
                ))}
              </div>
            )}

            <h3 className="section-heading studio-heading-sm">
              V3 Shared Team Memory Bundle &amp; CI/CD Ticket Payloads
            </h3>
            <div className="git-control-row studio-row-gap-sm studio-row-wrap">
              <button type="button" className="action-btn secondary" onClick={handleExportMemory}>
                Export Signed Memory Bundle
              </button>
              <button
                type="button"
                className="action-btn secondary"
                onClick={handleImportMemory}
                disabled={!exportedBundleJson.trim()}
              >
                Approve &amp; Import Bundle
              </button>
              <select
                className="git-control-select"
                value={integrationProvider}
                onChange={(e) => setIntegrationProvider(e.target.value)}
                aria-label="Integration provider"
              >
                <option value="github">GitHub Issue</option>
                <option value="jira">Jira ADF Task</option>
                <option value="linear">Linear GraphQL</option>
                <option value="slack">Slack Block Kit</option>
              </select>
              <button type="button" className="action-btn secondary" onClick={handleBuildIntegration}>
                Build Payload
              </button>
            </div>
            <textarea
              className="commit-textarea"
              rows={5}
              value={exportedBundleJson || integrationOutput}
              onChange={(e) => setExportedBundleJson(e.target.value)}
              placeholder="Exported team memory bundle or Jira/Linear/Slack/GitHub integration JSON..."
            />
          </div>

          <div className="git-side-column">
            <div className="git-commit-section">
              <h3 className="section-heading">V3 Enterprise Governance &amp; SSO</h3>
              <div className="git-control-row studio-row-gap-sm">
                <select
                  className="git-control-select"
                  value={policy.activeRole}
                  onChange={(e) => setPolicy((prev) => ({ ...prev, activeRole: e.target.value }))}
                  aria-label="Active RBAC Role"
                >
                  <option value="admin">admin</option>
                  <option value="maintainer">maintainer</option>
                  <option value="developer">developer</option>
                  <option value="viewer">viewer (read-only)</option>
                </select>
                <input
                  type="text"
                  className="git-control-input"
                  value={policy.activeActor}
                  onChange={(e) => setPolicy((prev) => ({ ...prev, activeActor: e.target.value }))}
                  placeholder="Seat actor"
                />
              </div>
              <div className="git-control-row studio-row-gap-sm">
                <input
                  type="text"
                  className="git-control-input"
                  value={protectedGlobsInput}
                  onChange={(e) => setProtectedGlobsInput(e.target.value)}
                  placeholder="Protected globs (e.g. *.lock, infra/*)"
                />
                <button type="button" className="action-btn secondary" onClick={handleSaveGovernance}>
                  Save Policy
                </button>
              </div>
              <div className="git-control-row">
                <input
                  type="text"
                  className="git-control-input"
                  value={ssoToken}
                  onChange={(e) => setSsoToken(e.target.value)}
                  placeholder="HS256 OIDC/SSO JWT"
                />
                <input
                  type="password"
                  className="git-control-input"
                  value={ssoSecret}
                  onChange={(e) => setSsoSecret(e.target.value)}
                  placeholder="Signing secret"
                />
                <button
                  type="button"
                  className="action-btn secondary"
                  onClick={handleVerifySso}
                  disabled={!ssoToken.trim()}
                >
                  Verify SSO
                </button>
              </div>
              {ideInfo && (
                <p className="commit-discipline-note studio-mt-md">
                  IDE Loopback Bridge: <code>{ideInfo.bridgeBaseUrl}</code> ({ideInfo.companions?.length || 3} companions ready)
                </p>
              )}
              {auditLog.entries?.length > 0 && (
                <div className="git-stash-list studio-mt-md">
                  {auditLog.entries.slice(0, 5).map((entry) => (
                    <div key={entry.id} className="git-stash-item">
                      <span className="git-stash-ref">{entry.action} ({entry.role})</span>
                      <span className="git-stash-msg" title={entry.entryHash}>
                        {entry.target} · #{entry.entryHash.slice(0, 8)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
