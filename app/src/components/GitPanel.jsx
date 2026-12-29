import React, { useState, useEffect } from 'react';
import {
  getGitStatus,
  getGitBranches,
  getGitLog,
  getGitBlame,
  getGitStashes,
  createGitBranch,
  checkoutGitBranch,
  stashGitChanges,
  popGitStash,
  generateDocsPreview,
  commitGit
} from '../services/workspaceService';

function formatCommitDate(isoDate) {
  if (!isoDate) return '';
  const d = new Date(isoDate);
  if (Number.isNaN(d.getTime())) return isoDate;
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
}

export default function GitPanel({ activeWorkspace, setCurrentView, onToast }) {
  const [gitData, setGitData] = useState({ status: 'unknown', changes: [] });
  const [branchData, setBranchData] = useState({ current: null, branches: [], detached: false, isGit: false });
  const [commits, setCommits] = useState([]);
  const [stashes, setStashes] = useState([]);
  const [activeTab, setActiveTab] = useState('changes');
  const [isLoading, setIsLoading] = useState(false);
  const [commitMessage, setCommitMessage] = useState('');
  const [isCommitting, setIsCommitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState(null);
  const [lastCommitted, setLastCommitted] = useState(null);

  // Approval-gated branch / stash controls
  const [newBranchName, setNewBranchName] = useState('');
  const [selectedBranch, setSelectedBranch] = useState('');
  const [stashMessage, setStashMessage] = useState('');
  const [pendingAction, setPendingAction] = useState(null); // { type, label, value }
  const [isRunningAction, setIsRunningAction] = useState(false);

  // Read-only in-panel blame state
  const [blameState, setBlameState] = useState(null); // { path, lines, loading }

  // Docs preview state
  const [isGeneratingDoc, setIsGeneratingDoc] = useState(false);

  const fetchStatus = async () => {
    setIsLoading(true);
    setErrorMessage(null);
    const [statusRes, branchRes, logRes, stashRes] = await Promise.all([
      getGitStatus(),
      getGitBranches(),
      getGitLog(20),
      getGitStashes()
    ]);
    setIsLoading(false);

    if (statusRes.success) {
      setGitData(statusRes.data || { status: 'tracked', changes: [] });
    } else {
      setErrorMessage(statusRes.error?.detail || statusRes.message);
    }

    if (branchRes.success) {
      const bData = branchRes.data || { current: null, branches: [], detached: false, isGit: false };
      setBranchData(bData);
      setSelectedBranch((prev) =>
        prev && bData.branches?.includes(prev) ? prev : bData.current || bData.branches?.[0] || ''
      );
    } else {
      setBranchData({ current: null, branches: [], detached: false, isGit: false });
    }

    setCommits(logRes.success ? logRes.data?.commits || [] : []);
    setStashes(stashRes.success ? stashRes.data?.stashes || [] : []);
  };

  useEffect(() => {
    fetchStatus();
    setBlameState(null);
    setPendingAction(null);
  }, [activeWorkspace?.rootPath]);

  const handleCommit = async (e) => {
    e.preventDefault();
    if (!commitMessage.trim()) {
      if (onToast) onToast('Please enter a commit message');
      return;
    }

    setIsCommitting(true);
    setErrorMessage(null);

    // Explicit click on "Commit" acts as the required approval gate.
    const res = await commitGit(commitMessage.trim());
    setIsCommitting(false);

    if (res.success) {
      setLastCommitted(commitMessage.trim());
      setCommitMessage('');
      if (onToast) onToast('Changes committed successfully');
      fetchStatus();
    } else {
      setErrorMessage(res.error?.detail || res.message);
      if (onToast) onToast(`Commit failed: ${res.message}`);
    }
  };

  const handleInspectBlame = async (filePath) => {
    setErrorMessage(null);
    setBlameState({ path: filePath, lines: [], loading: true });
    const res = await getGitBlame(filePath);
    if (res.success) {
      setBlameState({ path: res.data?.path || filePath, lines: res.data?.lines || [], loading: false });
    } else {
      setBlameState(null);
      setErrorMessage(res.error?.detail || res.message);
    }
  };

  const executePendingAction = async () => {
    if (!pendingAction) return;
    setIsRunningAction(true);
    setErrorMessage(null);
    let res;
    if (pendingAction.type === 'branch-create') {
      res = await createGitBranch(pendingAction.value, true);
    } else if (pendingAction.type === 'checkout') {
      res = await checkoutGitBranch(pendingAction.value, true);
    } else if (pendingAction.type === 'stash') {
      res = await stashGitChanges(pendingAction.value, true);
    } else if (pendingAction.type === 'stash-pop') {
      res = await popGitStash(pendingAction.value, true);
    }
    setIsRunningAction(false);
    setPendingAction(null);

    if (res?.success) {
      if (res.message && onToast) onToast(res.message);
      if (pendingAction.type === 'branch-create') setNewBranchName('');
      if (pendingAction.type === 'stash') setStashMessage('');
      fetchStatus();
    } else if (res) {
      setErrorMessage(res.error?.detail || res.message);
      if (onToast) onToast(res.message || 'Git action failed');
    }
  };

  const handleGenerateDocs = async (target) => {
    setIsGeneratingDoc(true);
    setErrorMessage(null);
    const res = await generateDocsPreview(target);
    setIsGeneratingDoc(false);

    if (res.success && res.data?.id) {
      try {
        const previewObj = res.data;
        localStorage.setItem('intellego_active_preview', JSON.stringify(previewObj));
        const existingRaw = localStorage.getItem('intellego_pending_previews');
        const existing = existingRaw ? JSON.parse(existingRaw) : [];
        const filtered = Array.isArray(existing) ? existing.filter((p) => p.id !== previewObj.id) : [];
        localStorage.setItem('intellego_pending_previews', JSON.stringify([previewObj, ...filtered]));
      } catch {
        // Ignore storage quota errors
      }
      if (onToast) onToast(`Preview generated for ${target}`);
      setCurrentView('diff');
    } else {
      setErrorMessage(res.error?.detail || res.message);
      if (onToast) onToast(`Docs preview failed: ${res.message}`);
    }
  };

  const getStatusBadge = (state) => {
    switch (state) {
      case 'M':
        return <span className="git-badge modified">Modified</span>;
      case 'A':
        return <span className="git-badge added">Added</span>;
      case 'D':
        return <span className="git-badge deleted">Deleted</span>;
      case '??':
        return <span className="git-badge untracked">Untracked</span>;
      default:
        return <span className="git-badge">{state}</span>;
    }
  };

  const hasChanges = (gitData.changes || []).length > 0;

  return (
    <div className="panel-container" id="git-panel">
      <div className="panel-header">
        <div>
          <h2 className="panel-title">Git Status &amp; Commit</h2>
          <p className="panel-subtitle">
            Track repository status, inspect blame/history, and gate every git or doc write behind explicit approval.
          </p>
        </div>

        <div className="panel-header-actions">
          <button
            type="button"
            className="action-btn secondary"
            onClick={fetchStatus}
            disabled={isLoading}
            title="Refresh Git status"
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M21.5 2v6h-6M21.34 15.57a10 10 0 1 1-.57-8.38l5.67-5.67" />
            </svg>
            <span>{isLoading ? 'Checking...' : 'Refresh'}</span>
          </button>

          <button
            type="button"
            className="action-btn secondary"
            onClick={() => handleGenerateDocs('README.md')}
            disabled={isGeneratingDoc}
            title="Generate README.md edit preview (never writes directly)"
          >
            <span>{isGeneratingDoc ? 'Generating...' : 'Preview Docs'}</span>
          </button>

          <button
            type="button"
            className="action-btn secondary"
            onClick={() => handleGenerateDocs('ARCHITECTURE.md')}
            disabled={isGeneratingDoc}
            title="Generate ARCHITECTURE.md edit preview (never writes directly)"
          >
            <span>Preview Arch</span>
          </button>

          <button
            type="button"
            className="action-btn secondary"
            onClick={() => setCurrentView('diff')}
            title="Switch to System B Diff Preview"
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <line x1="6" y1="3" x2="6" y2="15" />
              <circle cx="18" cy="6" r="3" />
              <circle cx="6" cy="18" r="3" />
              <path d="M18 9a9 9 0 0 1-9 9" />
            </svg>
            <span>View Diff Preview</span>
          </button>
        </div>
      </div>

      {errorMessage && (
        <div className="error-card" role="alert">
          <div className="error-card-header">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="12" cy="12" r="10" />
              <line x1="12" y1="8" x2="12" y2="12" />
              <line x1="12" y1="16" x2="12.01" y2="16" />
            </svg>
            <span className="error-title">Git Operation Notice</span>
          </div>
          <div className="error-detail-text">{errorMessage}</div>
        </div>
      )}

      {lastCommitted && !errorMessage && (
        <div className="success-card" role="status">
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14" />
            <polyline points="22 4 12 14.01 9 11.01" />
          </svg>
          <span>
            Successfully committed: <strong>&ldquo;{lastCommitted}&rdquo;</strong>
          </span>
        </div>
      )}

      {pendingAction && (
        <div className="git-confirm-box" role="alertdialog" aria-label="Confirm git action">
          <span className="git-confirm-text">{pendingAction.label}</span>
          <div className="git-confirm-actions">
            <button
              type="button"
              className="action-btn primary"
              onClick={executePendingAction}
              disabled={isRunningAction}
            >
              {isRunningAction ? 'Running...' : 'Confirm & Approve'}
            </button>
            <button
              type="button"
              className="action-btn secondary"
              onClick={() => setPendingAction(null)}
              disabled={isRunningAction}
            >
              Cancel
            </button>
          </div>
        </div>
      )}

      <div className="git-content-layout">
        <div className="git-changes-section">
          <div className="section-title-row">
            <span className="section-heading">
              {activeTab === 'changes'
                ? `Working Directory Changes (${gitData.changes?.length || 0})`
                : `Recent Commits (${commits.length})`}
            </span>
            <div className="git-meta-badges">
              {branchData.current && (
                <span
                  className="git-branch-badge"
                  title={
                    branchData.branches?.length
                      ? `Local branches: ${branchData.branches.join(', ')}`
                      : `Current branch: ${branchData.current}`
                  }
                >
                  <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <line x1="6" y1="3" x2="6" y2="15" />
                    <circle cx="18" cy="6" r="3" />
                    <circle cx="6" cy="18" r="3" />
                    <path d="M18 9a9 9 0 0 1-9 9" />
                  </svg>
                  <span>{branchData.current}</span>
                </span>
              )}
              <span className="repo-badge">
                {gitData.status === 'tracked' ? 'GIT TRACKED' : 'UNTRACKED'}
              </span>
            </div>
          </div>

          <div className="git-tabs" role="tablist" aria-label="Git repository views">
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'changes'}
              className={`git-tab-btn${activeTab === 'changes' ? ' active' : ''}`}
              onClick={() => setActiveTab('changes')}
            >
              Changes ({gitData.changes?.length || 0})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === 'history'}
              className={`git-tab-btn${activeTab === 'history' ? ' active' : ''}`}
              onClick={() => setActiveTab('history')}
            >
              History ({commits.length})
            </button>
          </div>

          {activeTab === 'changes' ? (
            hasChanges ? (
              <div className="git-file-list">
                {gitData.changes.map((item, idx) => (
                  <div key={idx} className="git-file-item">
                    <div className="git-file-meta">
                      {getStatusBadge(item.state)}
                      <span className="git-file-path" title={item.file}>
                        {item.file}
                      </span>
                    </div>
                    <div className="git-file-actions">
                      {item.state !== '??' && item.state !== 'A' && (
                        <button
                          type="button"
                          className="view-diff-link"
                          onClick={() => handleInspectBlame(item.file)}
                        >
                          blame
                        </button>
                      )}
                      <button
                        type="button"
                        className="view-diff-link"
                        onClick={() => setCurrentView('diff')}
                      >
                        inspect diff
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="git-clean-state">
                <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <polyline points="20 6 9 17 4 12" />
                </svg>
                <p>Working tree clean. No uncommitted modifications detected.</p>
              </div>
            )
          ) : commits.length > 0 ? (
            <div className="git-log-list">
              {commits.map((commit) => (
                <div key={commit.hash} className="git-log-item">
                  <div className="git-log-top">
                    <span className="git-commit-hash" title={commit.hash}>
                      {commit.shortHash}
                    </span>
                    <span className="git-commit-subject" title={commit.subject}>
                      {commit.subject}
                    </span>
                  </div>
                  <div className="git-log-meta">
                    <span>{commit.author}</span>
                    <span className="git-commit-date">{formatCommitDate(commit.date)}</span>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <div className="git-clean-state">
              <p>No commit history available for this repository.</p>
            </div>
          )}

          {blameState && (
            <div className="git-blame-panel" aria-label="Git blame viewer">
              <div className="git-blame-header">
                <span>Blame: {blameState.path}</span>
                <button
                  type="button"
                  className="view-diff-link"
                  onClick={() => setBlameState(null)}
                >
                  close
                </button>
              </div>
              {blameState.loading ? (
                <p className="commit-discipline-note">Loading blame annotations...</p>
              ) : (
                <div className="git-blame-table">
                  {blameState.lines.map((row) => (
                    <div key={`${row.line}-${row.hash}`} className="git-blame-row">
                      <span className="git-blame-lineno">{row.line}</span>
                      <span className="git-blame-hash" title={row.summary || row.hash}>
                        {row.shortHash}
                      </span>
                      <span className="git-blame-author" title={row.author}>
                        {row.author}
                      </span>
                      <span className="git-blame-code">{row.content}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        <div className="git-side-column">
          <div className="git-commit-section">
            <h3 className="section-heading">Commit Staged Changes</h3>
            <p className="commit-discipline-note">
              Per GEMINI.md §3 Rule 5 &amp; §4: Git mutation requires your explicit commit submission.
            </p>

            <form onSubmit={handleCommit} className="commit-form">
              <textarea
                className="commit-textarea"
                placeholder="Commit message (e.g. 'implement AST scanner fallback')..."
                value={commitMessage}
                onChange={(e) => setCommitMessage(e.target.value)}
                rows={3}
                disabled={isCommitting || !hasChanges}
              />

              <button
                type="submit"
                className="action-btn primary commit-submit-btn"
                disabled={isCommitting || !hasChanges || !commitMessage.trim()}
              >
                {isCommitting ? (
                  <>
                    <div className="dots-loader mini">
                      <span />
                      <span />
                      <span />
                    </div>
                    <span>Committing...</span>
                  </>
                ) : (
                  <>
                    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                      <circle cx="12" cy="12" r="4" />
                      <line x1="1.05" y1="12" x2="7" y2="12" />
                      <line x1="17.01" y1="12" x2="22.96" y2="12" />
                    </svg>
                    <span>Commit Approved Changes</span>
                  </>
                )}
              </button>
            </form>
          </div>

          <div className="git-commit-section">
            <h3 className="section-heading">Branches</h3>
            <div className="git-control-row">
              <select
                className="git-control-select"
                value={selectedBranch}
                onChange={(e) => setSelectedBranch(e.target.value)}
                disabled={!branchData.branches?.length}
                aria-label="Select local branch"
              >
                {(branchData.branches || []).map((b) => (
                  <option key={b} value={b}>{b}</option>
                ))}
              </select>
              <button
                type="button"
                className="action-btn secondary"
                disabled={!selectedBranch || selectedBranch === branchData.current}
                onClick={() =>
                  setPendingAction({
                    type: 'checkout',
                    value: selectedBranch,
                    label: `Approve checkout to branch '${selectedBranch}'?`
                  })
                }
              >
                Checkout
              </button>
            </div>
            <div className="git-control-row">
              <input
                type="text"
                className="git-control-input"
                placeholder="New branch name..."
                value={newBranchName}
                onChange={(e) => setNewBranchName(e.target.value)}
                aria-label="New branch name"
              />
              <button
                type="button"
                className="action-btn secondary"
                disabled={!newBranchName.trim() || !branchData.isGit}
                onClick={() =>
                  setPendingAction({
                    type: 'branch-create',
                    value: newBranchName.trim(),
                    label: `Approve creating branch '${newBranchName.trim()}'?`
                  })
                }
              >
                Create
              </button>
            </div>
          </div>

          <div className="git-commit-section">
            <h3 className="section-heading">Stashes ({stashes.length})</h3>
            <div className="git-control-row">
              <input
                type="text"
                className="git-control-input"
                placeholder="Stash message (optional)..."
                value={stashMessage}
                onChange={(e) => setStashMessage(e.target.value)}
                aria-label="Stash message"
              />
              <button
                type="button"
                className="action-btn secondary"
                disabled={!hasChanges || !branchData.isGit}
                onClick={() =>
                  setPendingAction({
                    type: 'stash',
                    value: stashMessage.trim(),
                    label: `Approve stashing current tracked changes${stashMessage.trim() ? ` as '${stashMessage.trim()}'` : ''}?`
                  })
                }
              >
                Stash
              </button>
            </div>
            {stashes.length > 0 && (
              <div className="git-stash-list">
                {stashes.map((s) => (
                  <div key={s.ref} className="git-stash-item">
                    <div className="git-stash-meta">
                      <span className="git-stash-ref">{s.ref}</span>
                      <span className="git-stash-msg" title={s.message}>{s.message}</span>
                    </div>
                    <button
                      type="button"
                      className="view-diff-link"
                      onClick={() =>
                        setPendingAction({
                          type: 'stash-pop',
                          value: s.ref,
                          label: `Approve popping '${s.ref}' onto working tree?`
                        })
                      }
                    >
                      pop
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
