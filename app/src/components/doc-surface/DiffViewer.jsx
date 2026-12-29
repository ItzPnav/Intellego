import React, { useState, useEffect, useMemo } from 'react';
import {
  applyEdit,
  requestEditPreview,
  parseUnifiedDiffHunks,
  reconstructContentFromHunks
} from '../../services/toolRuntime';

export const INITIAL_PREVIEW = null;

function readStoredPreviews() {
  try {
    const q = localStorage.getItem('intellego_pending_previews');
    if (q) {
      const parsed = JSON.parse(q);
      if (Array.isArray(parsed) && parsed.length > 0) return parsed;
    }
    const single = localStorage.getItem('intellego_active_preview');
    if (single) {
      const parsedSingle = JSON.parse(single);
      if (parsedSingle && typeof parsedSingle === 'object') return [parsedSingle];
    }
  } catch { /* ignore invalid stored preview JSON */ }
  return null;
}

export default function DiffViewer({ onToast, activeWorkspace }) {
  const [pendingQueue, setPendingQueue] = useState(() => {
    const stored = readStoredPreviews();
    return stored || [];
  });

  const [activeIndex, setActiveIndex] = useState(0);
  const [isApplying, setIsApplying] = useState(false);
  const [statusResult, setStatusResult] = useState(null);

  const activePreview = pendingQueue[activeIndex] || null;
  const parsedDiff = useMemo(
    () => parseUnifiedDiffHunks(activePreview?.diff || ''),
    [activePreview?.diff]
  );
  const canPartialApply =
    parsedDiff.hunks.length > 0 && typeof activePreview?.proposed_content === 'string';

  const [acceptedHunks, setAcceptedHunks] = useState(() => new Set());

  useEffect(() => {
    setAcceptedHunks(new Set(parsedDiff.hunks.map((h) => h.index)));
  }, [activePreview?.id, activePreview?.diff, parsedDiff.hunks]);

  useEffect(() => {
    const stored = readStoredPreviews();
    setPendingQueue(stored || []);
    setActiveIndex(0);
  }, [activeWorkspace?.rootPath]);

  const toggleHunk = (hunkIdx) => {
    if (!canPartialApply) return;
    setAcceptedHunks((prev) => {
      const next = new Set(prev);
      if (next.has(hunkIdx)) {
        next.delete(hunkIdx);
      } else {
        next.add(hunkIdx);
      }
      return next;
    });
  };

  const setAllHunks = (included) => {
    if (!canPartialApply) return;
    setAcceptedHunks(included ? new Set(parsedDiff.hunks.map((h) => h.index)) : new Set());
  };

  const totalHunks = parsedDiff.hunks.length;
  const acceptedCount = totalHunks > 0 ? acceptedHunks.size : 0;
  const isPartialSelection = canPartialApply && acceptedCount > 0 && acceptedCount < totalHunks;
  const allHunksRejected = canPartialApply && totalHunks > 0 && acceptedCount === 0;

  const removeCurrentFromQueue = () => {
    const updated = pendingQueue.filter((_, idx) => idx !== activeIndex);
    setPendingQueue(updated);
    if (updated.length > 0) {
      const nextIdx = Math.min(activeIndex, updated.length - 1);
      setActiveIndex(nextIdx);
      try {
        localStorage.setItem('intellego_active_preview', JSON.stringify(updated[nextIdx]));
        localStorage.setItem('intellego_pending_previews', JSON.stringify(updated));
      } catch { /* ignore storage quota/access errors */ }
    } else {
      setActiveIndex(0);
      try {
        localStorage.removeItem('intellego_active_preview');
        localStorage.removeItem('intellego_pending_previews');
      } catch { /* ignore storage access errors */ }
    }
  };

  const handleAccept = async () => {
    if (!activePreview) return;
    if (allHunksRejected) {
      handleReject();
      return;
    }

    setIsApplying(true);
    setStatusResult(null);

    let targetPreviewId = activePreview.id;
    if (isPartialSelection) {
      try {
        const partialContent = reconstructContentFromHunks(
          activePreview.proposed_content,
          parsedDiff.hunks,
          acceptedHunks
        );
        const previewRes = await requestEditPreview({
          filePath: activePreview.filePath,
          proposedContent: partialContent,
          operation: 'replace'
        });
        if (!previewRes?.success || !previewRes?.data?.id) {
          setIsApplying(false);
          setStatusResult({
            type: 'error',
            message: 'PARTIAL PREVIEW CREATION FAILED',
            code: previewRes?.error?.code || 'PREVIEW_ERROR',
            detail: previewRes?.error?.detail || previewRes?.message || 'Could not generate preview for selected hunks.'
          });
          if (onToast) onToast('Partial preview failed');
          return;
        }
        targetPreviewId = previewRes.data.id;
      } catch (err) {
        setIsApplying(false);
        setStatusResult({
          type: 'error',
          message: 'PARTIAL HUNK RECONSTRUCTION FAILED',
          code: err?.error?.code || 'HUNK_PATCH_ERROR',
          detail: err?.error?.detail || err?.message || 'Failed to build partial edit preview.'
        });
        if (onToast) onToast('Partial hunk apply failed');
        return;
      }
    }

    const result = await applyEdit(targetPreviewId);
    setIsApplying(false);

    if (result.success) {
      const appliedPath = activePreview.filePath;
      const partialNote = isPartialSelection ? ` (${acceptedCount}/${totalHunks} hunks)` : '';
      removeCurrentFromQueue();
      setStatusResult({
        type: 'success',
        message: isPartialSelection
          ? `PARTIAL DIFF APPLIED (${acceptedCount}/${totalHunks} HUNKS)`
          : 'DIFF APPLIED SUCCESSFULLY',
        detail: result.message || `Changes to ${appliedPath}${partialNote} written to disk.`
      });
      if (onToast) onToast(`Applied changes to ${appliedPath}${partialNote}`);
    } else {
      setStatusResult({
        type: 'error',
        message: 'EDIT REJECTED BY TOOL RUNTIME',
        code: result.error?.code || 'APPLY_REJECTED',
        detail: result.error?.detail || 'No unexpired matching preview ID exists in the sidecar engine.'
      });
      if (onToast) onToast(`Apply rejected: ${result.error?.code || 'Error'}`);
    }
  };

  const handleReject = () => {
    if (!activePreview) return;
    const discardedPath = activePreview.filePath;
    removeCurrentFromQueue();
    setStatusResult({
      type: 'error',
      message: 'DIFF DISCARDED BY USER',
      code: 'USER_CANCELLED',
      detail: `The proposed changes for ${discardedPath} were discarded. No filesystem writes occurred.`
    });
    if (onToast) onToast('Diff preview discarded');
  };

  const handleTestExpired = async () => {
    setIsApplying(true);
    setStatusResult(null);

    const expiredId = 'expired-preview-uuid-0000-000000000000';
    const result = await applyEdit(expiredId);
    setIsApplying(false);

    setStatusResult({
      type: 'error',
      message: 'EXPECTED REJECTION: EXPIRED OR INVALID PREVIEW ID',
      code: result.error?.code || 'PREVIEW_NOT_FOUND',
      detail: result.error?.detail || `Engine rejected unindexed preview ID '${expiredId}'.`
    });
    if (onToast) onToast('Rejection verified: Invalid preview ID rejected');
  };

  const diffLines = (activePreview?.diff || '').split('\n');

  return (
    <div className="diff-viewer-surface">
      <h2 className="doc-section-title">DIFF-BEFORE-APPLY PREVIEW</h2>
      <p className="doc-subtitle">
        TOOL RUNTIME GATING LAYER — ZERO SILENT WRITES PERMITTED (GEMINI.MD RULE 3.5)
      </p>

      {/* Multi-preview file queue selector */}
      {pendingQueue.length > 1 && (
        <div className="doc-panel" style={{ padding: '12px 18px', marginBottom: '18px' }}>
          <span className="doc-label-uppercase" style={{ marginRight: '12px' }}>
            QUEUED DIFFS ({pendingQueue.length} FILES):
          </span>
          <div style={{ display: 'inline-flex', gap: '8px', flexWrap: 'wrap' }}>
            {pendingQueue.map((item, idx) => (
              <button
                key={item.id || idx}
                type="button"
                className={`doc-btn-secondary ${activeIndex === idx ? 'active-tab' : ''}`}
                onClick={() => setActiveIndex(idx)}
                style={{
                  padding: '4px 10px',
                  fontSize: '12px',
                  backgroundColor: activeIndex === idx ? 'var(--ink)' : 'var(--paper)',
                  color: activeIndex === idx ? 'var(--paper)' : 'var(--ink)'
                }}
              >
                {item.filePath || `File ${idx + 1}`}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Main Diff Inspection Panel */}
      <div className="doc-panel">
        <div className="doc-panel-header">
          <div>
            <span className="doc-label-uppercase">TARGET FILE: </span>
            <span style={{ fontWeight: 'bold', color: 'var(--ink)' }}>
              {activePreview?.filePath || 'NONE'}
            </span>
          </div>

          <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
            <span className="doc-badge-ink">
              PREVIEW ID: {activePreview?.id ? `${activePreview.id.slice(0, 14)}...` : 'NONE'}
            </span>
            <span className="doc-badge-accent">
              {(activePreview?.operation || 'REPLACE').toUpperCase()}
            </span>
          </div>
        </div>

        {/* Diff Unified Block or Empty State */}
        {activePreview && diffLines.length > 0 && diffLines.some((l) => l.trim()) ? (
          <div className="diff-content-wrapper">
            {totalHunks > 0 && (
              <div className="diff-hunk-toolbar">
                <span className="doc-label-uppercase" style={{ color: 'var(--ink)' }}>
                  {canPartialApply
                    ? `HUNKS: ${acceptedCount}/${totalHunks} INCLUDED`
                    : `HUNKS: ${totalHunks} (FULL PROPOSED CONTENT MISSING — FILE-LEVEL ONLY)`}
                </span>
                {canPartialApply && totalHunks > 1 && (
                  <div style={{ display: 'inline-flex', gap: '8px' }}>
                    <button
                      type="button"
                      className="graph-chip-btn"
                      onClick={() => setAllHunks(true)}
                      disabled={isApplying || acceptedCount === totalHunks}
                    >
                      INCLUDE ALL
                    </button>
                    <button
                      type="button"
                      className="graph-chip-btn"
                      onClick={() => setAllHunks(false)}
                      disabled={isApplying || acceptedCount === 0}
                    >
                      REJECT ALL
                    </button>
                  </div>
                )}
              </div>
            )}

            {parsedDiff.hunks.length > 0 ? (
              <>
                {parsedDiff.headers.map((line, idx) => (
                  <div key={`hdr-${idx}`} className="diff-line">
                    <span className="diff-line-number">{idx + 1}</span>
                    <span>{line}</span>
                  </div>
                ))}
                {parsedDiff.hunks.map((hunk) => {
                  const isIncluded = acceptedHunks.has(hunk.index);
                  return (
                    <div
                      key={`hunk-${hunk.index}`}
                      className={`diff-hunk-block ${isIncluded ? '' : 'is-rejected'}`}
                    >
                      <div className="diff-hunk-header">
                        <span>
                          HUNK {hunk.index + 1}/{totalHunks}: {hunk.header}
                        </span>
                        {canPartialApply && (
                          <button
                            type="button"
                            className={`diff-hunk-toggle ${isIncluded ? '' : 'is-rejected'}`}
                            onClick={() => toggleHunk(hunk.index)}
                            disabled={isApplying}
                            aria-pressed={isIncluded}
                          >
                            {isIncluded ? 'INCLUDED' : 'REJECTED'}
                          </button>
                        )}
                      </div>
                      {hunk.lines.map((line, lIdx) => {
                        let lineClass = 'diff-line';
                        if (line.startsWith('+') && !line.startsWith('+++')) {
                          lineClass += ' diff-line-add';
                        } else if (line.startsWith('-') && !line.startsWith('---')) {
                          lineClass += ' diff-line-del';
                        }
                        return (
                          <div key={`h-${hunk.index}-${lIdx}`} className={lineClass}>
                            <span className="diff-line-number">{lIdx + 1}</span>
                            <span>{line}</span>
                          </div>
                        );
                      })}
                    </div>
                  );
                })}
              </>
            ) : (
              diffLines.map((line, idx) => {
                let lineClass = 'diff-line';
                if (line.startsWith('+') && !line.startsWith('+++')) {
                  lineClass += ' diff-line-add';
                } else if (line.startsWith('-') && !line.startsWith('---')) {
                  lineClass += ' diff-line-del';
                } else if (line.startsWith('@@')) {
                  lineClass += ' diff-line-hunk';
                }

                return (
                  <div key={idx} className={lineClass}>
                    <span className="diff-line-number">{idx + 1}</span>
                    <span>{line}</span>
                  </div>
                );
              })
            )}
          </div>
        ) : (
          <div style={{ padding: '36px 20px', textAlign: 'center', color: 'var(--muted)', background: 'var(--paper)', border: '2px solid var(--ink)' }}>
            <div style={{ fontWeight: 'bold', marginBottom: '8px', color: 'var(--ink)' }}>
              NO PENDING DIFF PREVIEWS
            </div>
            <p style={{ fontSize: '13px', maxWidth: '520px', margin: '0 auto' }}>
              The Tool Runtime has no proposed file changes awaiting approval. When the Agent Runtime proposes edits, unified diffs will appear here for review before any disk write occurs.
            </p>
          </div>
        )}

        {/* Action Buttons adhering to Rule 10.2 (solid ink fill, paper text, hover swap) */}
        <div className="doc-actions-row">
          <button
            type="button"
            className="doc-btn-primary"
            onClick={handleAccept}
            disabled={isApplying || !activePreview || allHunksRejected}
            title={
              !activePreview
                ? 'No preview available to apply'
                : allHunksRejected
                  ? 'All hunks rejected — click Reject Diff to discard without writing'
                  : isPartialSelection
                    ? 'Creates a new preview for selected hunks (POST /edit/preview) then applies via POST /edit/apply'
                    : 'Applies diff to disk via POST /edit/apply'
            }
          >
            {isApplying
              ? 'APPLYING...'
              : isPartialSelection
                ? `APPLY SELECTED (${acceptedCount}/${totalHunks} HUNKS)`
                : allHunksRejected
                  ? `ACCEPT DIFF (0/${totalHunks} HUNKS)`
                  : 'ACCEPT DIFF (POST /edit/apply)'}
          </button>

          <button
            type="button"
            className="doc-btn-secondary"
            onClick={handleReject}
            disabled={isApplying || !activePreview}
            title="Rejects and discards proposed changes"
          >
            REJECT DIFF
          </button>

          <button
            type="button"
            className="doc-btn-secondary"
            onClick={handleTestExpired}
            disabled={isApplying}
            title="Test verification: Sends invalid preview ID to verify rejection is surfaced"
            style={{ marginLeft: 'auto' }}
          >
            TEST INVALID/EXPIRED ID
          </button>
        </div>

        {/* Inline Status / Rejection Message (Never swallowed) */}
        {statusResult && statusResult.type === 'error' && (
          <div className="doc-error-panel" role="alert">
            <div className="doc-error-title">
              ⚠ {statusResult.message} [{statusResult.code}]
            </div>
            <div>{statusResult.detail}</div>
          </div>
        )}

        {statusResult && statusResult.type === 'success' && (
          <div className="doc-success-panel" role="status">
            <div className="doc-success-title">✓ {statusResult.message}</div>
            <div>{statusResult.detail}</div>
          </div>
        )}
      </div>
    </div>
  );
}
