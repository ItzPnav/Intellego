/**
 * Tool Runtime Client Service (Phase 4)
 *
 * Implements the strict edit/preview -> edit/apply permission gating contract
 * defined in GEMINI.md Section 3.5 and Section 4.
 *
 * Every filesystem write is strictly gated behind an unexpired preview ID
 * and explicit user acceptance.
 */

import { getEngineBaseUrl, normalizeApiResponseError } from './agentRuntime.js';

/**
 * Requests an edit preview from the Tool Runtime (POST /edit/preview).
 * Does NOT perform any filesystem writes.
 */
export async function requestEditPreview({ filePath, proposedContent, operation = 'replace' }) {
  try {
    const baseUrl = await getEngineBaseUrl();
    const res = await fetch(`${baseUrl}/edit/preview`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({
        filePath,
        proposedContent,
        operation
      })
    });

    if (!res.ok) {
      let errBody;
      try {
        errBody = await res.json();
      } catch {
        errBody = { detail: await res.text().catch(() => res.statusText) };
      }
      throw {
        success: false,
        message: errBody.message || `Preview request failed with HTTP ${res.status}`,
        error: {
          code: errBody.error?.code || `HTTP_${res.status}`,
          detail: errBody.error?.detail || errBody.detail || 'Could not generate edit preview'
        }
      };
    }

    const data = await res.json();
    return data;
  } catch (err) {
    throw normalizeApiResponseError(err, 'Failed to request edit preview');
  }
}

/**
 * Applies a previously previewed edit (POST /edit/apply).
 *
 * Hard Contract:
 * If no matching unexpired preview ID exists, the engine rejects the call.
 * This function NEVER applies blind or silently.
 */
export async function applyEdit(previewId) {
  if (!previewId || typeof previewId !== 'string') {
    return {
      success: false,
      message: 'Invalid preview ID',
      error: {
        code: 'INVALID_PREVIEW_ID',
        detail: 'A valid preview ID is strictly required before any filesystem change can be applied.'
      }
    };
  }

  try {
    const baseUrl = await getEngineBaseUrl();
    const res = await fetch(`${baseUrl}/edit/apply`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json'
      },
      body: JSON.stringify({ previewId })
    });

    const data = await res.json().catch(() => null);

    if (!res.ok || !data?.success) {
      return {
        success: false,
        message: data?.message || `Apply request rejected (HTTP ${res.status})`,
        error: {
          code: data?.error?.code || 'APPLY_REJECTED',
          detail: data?.error?.detail || data?.message || `The Tool Runtime rejected preview ID '${previewId}'. It may be expired or already applied.`
        }
      };
    }

    return data;
  } catch (err) {
    return normalizeApiResponseError(err, 'Failed to apply previewed edit');
  }
}

/**
 * Triggers a workspace full re-index (POST /workspace/index).
 * Only valid RIE entry point registered in SPEC.md Section 4 & 8.
 */
export async function triggerWorkspaceIndex() {
  try {
    const baseUrl = await getEngineBaseUrl();
    const res = await fetch(`${baseUrl}/workspace/index`, {
      method: 'POST'
    });
    const data = await res.json().catch(() => null);
    if (!res.ok || !data?.success) {
      return {
        success: false,
        message: data?.message || 'Failed to index workspace',
        error: {
          code: data?.error?.code || `HTTP_${res.status}`,
          detail: data?.error?.detail || 'Indexing failed or no workspace is active.'
        }
      };
    }
    return data;
  } catch (err) {
    return normalizeApiResponseError(err, 'Failed to reach workspace indexer');
  }
}

/**
 * Retrieves persisted symbols for active workspace (GET /workspace/symbols).
 */
export async function getWorkspaceSymbols({ kind, query, signal } = {}) {
  try {
    const baseUrl = await getEngineBaseUrl();
    const params = new URLSearchParams();
    if (kind) params.append('kind', kind);
    if (query) params.append('query', query);
    const queryString = params.toString() ? `?${params.toString()}` : '';

    const res = await fetch(`${baseUrl}/workspace/symbols${queryString}`, signal ? { signal } : undefined);
    const data = await res.json().catch(() => null);
    if (!res.ok || !data?.success) {
      return {
        success: false,
        message: data?.message || 'Failed to retrieve workspace symbols',
        error: {
          code: data?.error?.code || `HTTP_${res.status}`,
          detail: data?.error?.detail || 'Could not query workspace symbols'
        }
      };
    }
    return data;
  } catch (err) {
    if (err?.name === 'AbortError') {
      return { success: false, aborted: true, message: 'Request cancelled' };
    }
    return normalizeApiResponseError(err, 'Failed to fetch symbols from knowledge graph');
  }
}

/**
 * Retrieves the resolved Semantic Knowledge Graph ({ nodes, edges, symbolEdges, stats })
 * from SQLite (GET /workspace/graph).
 */
export async function getWorkspaceGraph({ granularity = 'file', includeNonCode = true, signal } = {}) {
  try {
    const baseUrl = await getEngineBaseUrl();
    const params = new URLSearchParams();
    if (granularity) params.append('granularity', granularity);
    if (typeof includeNonCode === 'boolean') params.append('includeNonCode', String(includeNonCode));
    const queryString = params.toString() ? `?${params.toString()}` : '';

    const res = await fetch(`${baseUrl}/workspace/graph${queryString}`, signal ? { signal } : undefined);
    const data = await res.json().catch(() => null);
    if (!res.ok || !data?.success) {
      return {
        success: false,
        message: data?.message || 'Failed to retrieve workspace graph',
        error: {
          code: data?.error?.code || `HTTP_${res.status}`,
          detail: data?.error?.detail || 'Could not query workspace graph'
        }
      };
    }
    return data;
  } catch (err) {
    if (err?.name === 'AbortError') {
      return { success: false, aborted: true, message: 'Request cancelled' };
    }
    return normalizeApiResponseError(err, 'Failed to fetch workspace graph');
  }
}

/**
 * Persists settled node (x, y) coordinates to SQLite so incremental re-indexes
 * warm-start without scrambling the user's graph layout (POST /workspace/graph/layout).
 */
export async function saveWorkspaceGraphLayout(positions, workspaceId = null) {
  if (!Array.isArray(positions) || positions.length === 0) {
    return { success: true, message: 'No positions to save', data: { savedCount: 0 } };
  }
  const cleanPositions = positions
    .filter((p) => p && typeof p.id === 'string' && Number.isFinite(p.x) && Number.isFinite(p.y))
    .map((p) => ({ id: p.id, x: p.x, y: p.y }));
  if (cleanPositions.length === 0) {
    return { success: true, message: 'No finite positions to save', data: { savedCount: 0 } };
  }
  try {
    const baseUrl = await getEngineBaseUrl();
    const body = workspaceId
      ? { positions: cleanPositions, workspaceId }
      : { positions: cleanPositions };
    const res = await fetch(`${baseUrl}/workspace/graph/layout`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    });
    const data = await res.json().catch(() => null);
    if (!res.ok || !data?.success) {
      return {
        success: false,
        message: data?.message || 'Failed to save graph layout',
        error: {
          code: data?.error?.code || `HTTP_${res.status}`,
          detail: data?.error?.detail || 'Could not persist graph node positions'
        }
      };
    }
    return data;
  } catch (err) {
    return normalizeApiResponseError(err, 'Failed to persist graph layout');
  }
}

const HUNK_HEADER_RE = /^@@\s+-(\d+)(?:,(\d+))?\s+\+(\d+)(?:,(\d+))?\s+@@(.*)$/;

/**
 * Parse a unified diff string into file headers and structured @@ hunks.
 */
export function parseUnifiedDiffHunks(diffText) {
  if (!diffText || typeof diffText !== 'string') {
    return { headers: [], hunks: [] };
  }

  const normalized = diffText.replace(/\r\n/g, '\n');
  const rawLines = normalized.split('\n');
  if (rawLines.length > 0 && rawLines[rawLines.length - 1] === '') {
    rawLines.pop();
  }

  const headers = [];
  const hunks = [];
  let current = null;

  for (const line of rawLines) {
    const match = HUNK_HEADER_RE.exec(line);
    if (match) {
      if (current) hunks.push(current);
      current = {
        index: hunks.length,
        header: line,
        oldStart: Number.parseInt(match[1], 10),
        oldCount: match[2] !== undefined ? Number.parseInt(match[2], 10) : 1,
        newStart: Number.parseInt(match[3], 10),
        newCount: match[4] !== undefined ? Number.parseInt(match[4], 10) : 1,
        context: (match[5] || '').trim(),
        lines: []
      };
    } else if (current) {
      if (line.startsWith('\\')) continue;
      current.lines.push(line);
    } else {
      headers.push(line);
    }
  }

  if (current) hunks.push(current);
  return { headers, hunks };
}

/**
 * Reconstruct target file content from `proposedContent` and unified diff hunks
 * by reverting any hunk whose index is not in `acceptedIndices`.
 */
export function reconstructContentFromHunks(proposedContent, hunks, acceptedIndices) {
  if (typeof proposedContent !== 'string') {
    throw new Error('proposedContent string is required to reconstruct partial hunks.');
  }
  if (!Array.isArray(hunks) || hunks.length === 0) {
    return proposedContent;
  }

  const acceptedSet = acceptedIndices instanceof Set
    ? acceptedIndices
    : new Set(acceptedIndices || []);

  const allAccepted = hunks.every((h, idx) => acceptedSet.has(h.index ?? idx));
  if (allAccepted) {
    return proposedContent;
  }

  const eol = proposedContent.includes('\r\n') ? '\r\n' : '\n';
  const hasTrailingNewline = proposedContent.endsWith('\n');

  let body = proposedContent.replace(/\r\n/g, '\n');
  if (hasTrailingNewline) {
    body = body.slice(0, -1);
  }
  const lines = body === '' ? [] : body.split('\n');

  const ordered = hunks
    .map((h, idx) => ({ hunk: h, idx: h.index ?? idx }))
    .sort((a, b) => b.hunk.newStart - a.hunk.newStart);

  for (const { hunk, idx } of ordered) {
    if (acceptedSet.has(idx)) continue;

    const oldLines = [];
    const newLines = [];
    for (const raw of hunk.lines || []) {
      if (raw.startsWith(' ')) {
        const content = raw.slice(1);
        oldLines.push(content);
        newLines.push(content);
      } else if (raw.startsWith('-')) {
        oldLines.push(raw.slice(1));
      } else if (raw.startsWith('+')) {
        newLines.push(raw.slice(1));
      }
    }

    const startIdx = hunk.newCount === 0
      ? Math.max(0, hunk.newStart)
      : Math.max(0, hunk.newStart - 1);

    const slice = lines.slice(startIdx, startIdx + newLines.length);
    if (slice.length !== newLines.length || slice.some((val, i) => val !== newLines[i])) {
      throw new Error(`Hunk #${idx + 1} does not align with proposed file content.`);
    }

    lines.splice(startIdx, newLines.length, ...oldLines);
  }

  if (lines.length === 0) return '';
  return lines.join(eol) + (hasTrailingNewline ? eol : '');
}
