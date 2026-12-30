/**
 * Agent Runtime Integration Service (Phase 3)
 *
 * Connects to Intellego's FastAPI sidecar on loopback (127.0.0.1).
 * Conforms strictly to GEMINI.md Section 3 (Platform Hard Rules) & Section 4 (Core Contracts).
 *
 * Ensures only structured ApiResponse error shapes reach the renderer — never raw stack traces.
 */

export const ENGINE_HOST = '127.0.0.1';
export const ENGINE_PORT = 8000;
export const ENGINE_BASE_URL = `http://${ENGINE_HOST}:${ENGINE_PORT}`;
export const WS_STREAM_URL = `ws://${ENGINE_HOST}:${ENGINE_PORT}/chat/stream`;
export const HTTP_STREAM_URL = `http://${ENGINE_HOST}:${ENGINE_PORT}/chat/stream`;

const PREVIEW_TAG = '__INTELLEGO_PREVIEW_JSON__:';

let cachedRuntimeInfo = createRuntimeInfo(ENGINE_HOST, ENGINE_PORT, 'fallback', null);

function createRuntimeInfo(host, port, status = 'fallback', error = null) {
  const safeHost = host === '127.0.0.1' ? '127.0.0.1' : ENGINE_HOST;
  const safePort = Number.isInteger(Number(port)) && Number(port) > 0 && Number(port) <= 65535
    ? Number(port)
    : ENGINE_PORT;
  const baseUrl = `http://${safeHost}:${safePort}`;
  const wsBaseUrl = `ws://${safeHost}:${safePort}`;
  return {
    status,
    host: safeHost,
    port: safePort,
    baseUrl,
    wsBaseUrl,
    wsStreamUrl: `${wsBaseUrl}/chat/stream`,
    httpStreamUrl: `${baseUrl}/chat/stream`,
    error
  };
}

function resolveLoopbackUrlOverride() {
  const winOverride = typeof window !== 'undefined' ? window.__INTELLEGO_ENGINE_URL__ : null;
  let envOverride;
  try {
    envOverride = import.meta?.env?.VITE_ENGINE_URL || null;
  } catch {
    envOverride = null;
  }
  const raw = (winOverride || envOverride || '').toString().trim();
  if (!raw) return null;
  try {
    const parsed = new URL(raw);
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:' && parsed.protocol !== 'ws:' && parsed.protocol !== 'wss:') {
      return null;
    }
    const hostname = parsed.hostname === 'localhost' ? '127.0.0.1' : parsed.hostname;
    if (hostname !== '127.0.0.1') {
      return null;
    }
    const port = parsed.port ? Number(parsed.port) : ENGINE_PORT;
    return createRuntimeInfo('127.0.0.1', port, 'configured', null);
  } catch {
    return null;
  }
}

/**
 * Resolves live loopback engine configuration from Electron preload when running
 * inside the desktop shell, then window.__INTELLEGO_ENGINE_URL__ / VITE_ENGINE_URL
 * (strictly loopback 127.0.0.1), falling back to 127.0.0.1:8000 in browser/Node tests.
 */
export async function getEngineRuntimeInfo() {
  const getConfig = typeof window !== 'undefined' ? window.electronAPI?.getEngineConfig : null;
  if (typeof getConfig !== 'function') {
    const override = resolveLoopbackUrlOverride();
    cachedRuntimeInfo = override || createRuntimeInfo(ENGINE_HOST, ENGINE_PORT, 'fallback', null);
    return { ...cachedRuntimeInfo };
  }

  try {
    const cfg = await getConfig();
    if (cfg && typeof cfg === 'object') {
      cachedRuntimeInfo = createRuntimeInfo(
        cfg.host || ENGINE_HOST,
        cfg.port || ENGINE_PORT,
        cfg.status || 'starting',
        cfg.error || null
      );
    }
  } catch {
    // Keep last known runtime info if IPC temporarily fails
  }
  return { ...cachedRuntimeInfo };
}

export async function getEngineBaseUrl() {
  const info = await getEngineRuntimeInfo();
  return info.baseUrl;
}

export async function getWsStreamUrl() {
  const info = await getEngineRuntimeInfo();
  return info.wsStreamUrl;
}

/**
 * Normalizes any error into the strict ApiResponse error shape defined in SPEC.md Section 8:
 * {
 *   success: false,
 *   message: string,
 *   error: { code: string, detail: string }
 * }
 */
export function normalizeApiResponseError(err, fallbackMessage = 'Agent Runtime error') {
  if (err && typeof err === 'object' && err.error && typeof err.error === 'object' && err.error.code) {
    return {
      success: false,
      message: err.message || fallbackMessage,
      error: {
        code: String(err.error.code),
        detail: String(err.error.detail || err.message || 'Unknown error')
      }
    };
  }

  if (err && typeof err === 'object' && typeof err.error === 'string') {
    return {
      success: false,
      message: err.message || fallbackMessage,
      error: {
        code: String(err.code || 'AGENT_RUNTIME_ERROR'),
        detail: err.error
      }
    };
  }

  const message = err?.message || (typeof err === 'string' ? err : err?.detail) || String(err || fallbackMessage);
  let code = 'AGENT_RUNTIME_ERROR';
  let detail = message;

  if (message.includes('Failed to fetch') || message.includes('NetworkError') || message.includes('ECONNREFUSED')) {
    code = 'ENGINE_UNREACHABLE';
    detail = `FastAPI engine sidecar is not responding on ${cachedRuntimeInfo.host}:${cachedRuntimeInfo.port}. Ensure the sidecar process is running on loopback.`;
  } else if (message.includes('WebSocket')) {
    code = 'WS_CONNECTION_ERROR';
    detail = `WebSocket stream could not connect to ${cachedRuntimeInfo.wsStreamUrl}. The endpoint may be offline or rejecting connections.`;
  }

  return {
    success: false,
    message: fallbackMessage,
    error: {
      code,
      detail
    }
  };
}

/**
 * Checks health of the local FastAPI sidecar.
 */
export async function checkEngineHealth(timeoutMs = 1500) {
  const baseUrl = await getEngineBaseUrl();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const res = await fetch(`${baseUrl}/health`, {
      signal: controller.signal
    });
    clearTimeout(timer);
    if (!res.ok) {
      return {
        online: false,
        error: {
          code: `HTTP_${res.status}`,
          detail: `Health check returned status ${res.status} ${res.statusText}`
        }
      };
    }
    const data = await res.json();
    return { online: true, data };
  } catch {
    clearTimeout(timer);
    return {
      online: false,
      error: {
        code: 'SIDE_CAR_OFFLINE',
        detail: `Could not reach ${baseUrl}/health. Engine sidecar is not running.`
      }
    };
  }
}

function storePreviews(previews) {
  if (!Array.isArray(previews) || previews.length === 0) return;
  try {
    if (typeof localStorage !== 'undefined') {
      localStorage.setItem('intellego_active_preview', JSON.stringify(previews[0]));
      localStorage.setItem('intellego_pending_previews', JSON.stringify(previews));
    }
  } catch { /* ignore storage quota/access errors */ }
}

function extractAndStorePreviews(text, onPreviews) {
  if (!text) return '';
  const tagIndex = text.indexOf(PREVIEW_TAG);
  if (tagIndex === -1) return text;

  const jsonStr = text.slice(tagIndex + PREVIEW_TAG.length).trim();
  try {
    const previews = JSON.parse(jsonStr);
    if (Array.isArray(previews) && previews.length > 0) {
      storePreviews(previews);
      onPreviews?.(previews);
    }
  } catch { /* ignore malformed preview JSON trailer */ }
  return text.slice(0, tagIndex).trimEnd();
}

function processStreamChunk(chunk, currentFullText, onPreviews) {
  const combined = currentFullText + chunk;
  const tagIndex = combined.indexOf(PREVIEW_TAG);
  if (tagIndex === -1) return combined;

  const jsonStr = combined.slice(tagIndex + PREVIEW_TAG.length).trim();
  try {
    const previews = JSON.parse(jsonStr);
    if (Array.isArray(previews) && previews.length > 0) {
      storePreviews(previews);
      onPreviews?.(previews);
    }
    return combined.slice(0, tagIndex).trimEnd();
  } catch {
    // JSON may still be streaming across chunks; wait until complete
    return combined.slice(0, tagIndex).trimEnd();
  }
}

/**
 * Streams chat messages using real socket / HTTP stream from Agent Runtime.
 *
 * Protocol handling:
 * 1. Attempts WebSocket connection to `WS /chat/stream` per SPEC.md Section 8.
 *    Supports typed JSON frames (`stage`, `token`, `previews`, `error`) and plain text fallback.
 * 2. If WS is unavailable or rejects before handshake, falls back to chunked HTTP POST streaming.
 * 3. Enforces structured ApiResponse error normalization on all error branches.
 */
export async function streamChatMessage({
  message,
  sessionId,
  agentMode,
  onThinking,
  onStage,
  onToken,
  onPreviews,
  onComplete,
  onError
}) {
  onThinking?.();

  const [wsUrl, baseUrl] = await Promise.all([getWsStreamUrl(), getEngineBaseUrl()]);
  const httpStreamUrl = `${baseUrl}/chat/stream`;

  // Try WebSocket connection first per SPEC.md Section 8
  const tryWebSocket = () => {
    return new Promise((resolve, reject) => {
      let ws;
      let connected = false;
      let hasError = false;
      let fullText = '';
      const connectionTimer = setTimeout(() => {
        if (!connected) {
          try {
            ws?.close();
          } catch { /* ignore close errors on timeout */ }
          reject(new Error('WebSocket connection timed out'));
        }
      }, 2500);

      try {
        ws = new WebSocket(wsUrl);
      } catch (err) {
        clearTimeout(connectionTimer);
        return reject(err);
      }

      ws.onopen = () => {
        connected = true;
        clearTimeout(connectionTimer);
        const payloadObj = {
          message,
          sessionId: sessionId || null
        };
        if (agentMode && agentMode !== 'core') {
          payloadObj.agentMode = agentMode;
        }
        ws.send(JSON.stringify(payloadObj));
      };

      ws.onmessage = (event) => {
        const raw = event.data;
        if (typeof raw === 'string' && raw.trim().startsWith('{') && !raw.includes(PREVIEW_TAG)) {
          try {
            const parsed = JSON.parse(raw);
            if (parsed && typeof parsed === 'object') {
              if (parsed.type === 'error' || parsed.error) {
                hasError = true;
                onError?.(normalizeApiResponseError(parsed, 'Agent Runtime error from WebSocket'));
                try { ws?.close(); } catch { /* ignore close errors on error frame */ }
                return;
              }
              if (parsed.type === 'stage') {
                onStage?.(parsed);
                return;
              }
              if (parsed.type === 'previews') {
                const list = Array.isArray(parsed.previews) ? parsed.previews : [];
                storePreviews(list);
                onPreviews?.(list);
                return;
              }
              if (parsed.type === 'token' || typeof parsed.token === 'string') {
                const tok = typeof parsed.token === 'string' ? parsed.token : '';
                if (tok.length > 0) {
                  fullText = processStreamChunk(tok, fullText, onPreviews);
                  onToken?.(tok, fullText);
                }
                return;
              }
              if (typeof parsed.type === 'string') {
                return;
              }
            }
          } catch {
            // Non-JSON string starting with '{' falls through to plain text handling
          }
        }

        const chunkStr = typeof raw === 'string' ? raw : String(raw ?? '');
        fullText = processStreamChunk(chunkStr, fullText, onPreviews);
        onToken?.(chunkStr, fullText);
      };

      ws.onerror = () => {
        clearTimeout(connectionTimer);
        if (hasError) return;
        reject(new Error('WebSocket stream connection failed'));
      };

      ws.onclose = (event) => {
        clearTimeout(connectionTimer);
        if (hasError) {
          resolve(null);
          return;
        }
        if (connected) {
          const cleanedText = extractAndStorePreviews(fullText, onPreviews);
          onComplete?.(cleanedText);
          resolve(cleanedText);
        } else {
          reject(new Error(`WebSocket closed before handshake (code ${event.code})`));
        }
      };
    });
  };

  // Fallback to HTTP POST stream if WebSocket is unavailable
  const tryHttpStream = async () => {
    let response;
    try {
      response = await fetch(httpStreamUrl, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'text/plain, application/json'
        },
        body: JSON.stringify({
          message,
          sessionId: sessionId || null,
          ...(agentMode && agentMode !== 'core' ? { agentMode } : {})
        })
      });
    } catch (networkErr) {
      throw normalizeApiResponseError(networkErr, 'Failed to connect to FastAPI Agent Runtime');
    }

    if (!response.ok) {
      let errBody;
      try {
        errBody = await response.json();
      } catch {
        const text = await response.text().catch(() => '');
        errBody = { detail: text || response.statusText };
      }

      throw {
        success: false,
        message: errBody.message || `Agent Runtime returned HTTP ${response.status}`,
        error: {
          code: errBody.error?.code || (response.status === 400 && errBody.detail?.includes('workspace') ? 'NO_ACTIVE_WORKSPACE' : `HTTP_${response.status}`),
          detail: errBody.error?.detail || errBody.detail || `Server responded with HTTP ${response.status} ${response.statusText}`
        }
      };
    }

    if (!response.body) {
      throw {
        success: false,
        message: 'Empty response stream from Agent Runtime',
        error: { code: 'EMPTY_STREAM', detail: 'Server did not return a readable stream.' }
      };
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let rawFullText = '';

    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        const chunk = decoder.decode(value, { stream: true });
        rawFullText += chunk;
        const displayFullText = extractAndStorePreviews(rawFullText);
        const cleanChunk = chunk.includes(PREVIEW_TAG) ? chunk.slice(0, chunk.indexOf(PREVIEW_TAG)) : chunk;
        onToken?.(cleanChunk, displayFullText);
      }
      const cleanedText = extractAndStorePreviews(rawFullText, onPreviews);
      onComplete?.(cleanedText);
      return cleanedText;
    } catch (streamErr) {
      throw normalizeApiResponseError(streamErr, 'Stream read interrupted');
    }
  };

  // Execute WS first, fall back to HTTP stream
  try {
    await tryWebSocket();
  } catch {
    try {
      await tryHttpStream();
    } catch (httpErr) {
      const normalized = normalizeApiResponseError(httpErr, 'Agent Runtime failed to respond');
      onError?.(normalized);
    }
  }
}
