import { useState, useEffect } from 'react';
import {
  getEngineConfig,
  getEngineRuntimeInfo,
  updateEngineConfig
} from '../services/workspaceService';

const DEFAULT_MODEL_NAME = 'nvidia/nemotron-3.5-lightning-30b-a3b';

const PROVIDER_DEFAULTS = {
  nemotron: {
    label: 'NVIDIA Nemotron (Build API)',
    model: 'nvidia/nemotron-3.5-lightning-30b-a3b',
    apiBase: 'https://integrate.api.nvidia.com/v1/chat/completions'
  },
  openai: {
    label: 'OpenAI',
    model: 'gpt-4o-mini',
    apiBase: 'https://api.openai.com/v1/chat/completions'
  },
  anthropic: {
    label: 'Anthropic Claude',
    model: 'claude-3-5-sonnet-latest',
    apiBase: 'https://api.anthropic.com/v1/messages'
  },
  google: {
    label: 'Google Gemini',
    model: 'gemini-2.5-flash',
    apiBase: 'https://generativelanguage.googleapis.com/v1beta/models'
  },
  ollama: {
    label: 'Ollama / Local Loopback',
    model: 'llama3.1:8b',
    apiBase: 'http://127.0.0.1:11434/v1/chat/completions'
  }
};

export default function SettingsModal({ isOpen, onClose }) {
  const [config, setConfig] = useState(null);
  const [runtimeInfo, setRuntimeInfo] = useState({ host: '127.0.0.1', port: 8000 });
  const [selectedProvider, setSelectedProvider] = useState('nemotron');
  const [modelInput, setModelInput] = useState(DEFAULT_MODEL_NAME);
  const [apiBaseInput, setApiBaseInput] = useState(PROVIDER_DEFAULTS.nemotron.apiBase);
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [saveBanner, setSaveBanner] = useState(null);
  const [updateStatus, setUpdateStatus] = useState(null);

  useEffect(() => {
    if (isOpen) {
      setSaveBanner(null);
      Promise.all([getEngineConfig(), getEngineRuntimeInfo()]).then(([res, rt]) => {
        if (rt) {
          setRuntimeInfo(rt);
        }
        if (res.success && res.data) {
          setConfig(res.data);
          const pid = res.data.provider || 'nemotron';
          setSelectedProvider(pid);
          setModelInput(res.data.modelName || PROVIDER_DEFAULTS[pid]?.model || DEFAULT_MODEL_NAME);
          setApiBaseInput(res.data.apiBase || PROVIDER_DEFAULTS[pid]?.apiBase || '');
          setApiKeyInput('');
        } else {
          setConfig({
            provider: 'nemotron',
            modelName: DEFAULT_MODEL_NAME,
            apiBase: PROVIDER_DEFAULTS.nemotron.apiBase,
            hasApiKey: false,
            specVersion: 'spec-v1.0.0',
            offline: true
          });
        }
      });
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const resolvedHost = config?.host || runtimeInfo?.host || '127.0.0.1';
  const resolvedPort = config?.port || runtimeInfo?.port || 8000;
  const specVersion = config?.specVersion || 'spec-v1.0.0';

  const handleProviderSelect = (e) => {
    const nextPid = e.target.value;
    setSelectedProvider(nextPid);
    const preset = PROVIDER_DEFAULTS[nextPid] || PROVIDER_DEFAULTS.nemotron;
    setModelInput(preset.model);
    setApiBaseInput(preset.apiBase);
    setApiKeyInput('');
  };

  const handleSaveProviderConfig = async () => {
    setIsSaving(true);
    setSaveBanner(null);
    const res = await updateEngineConfig({
      provider: selectedProvider,
      modelName: modelInput,
      apiBase: apiBaseInput,
      apiKey: apiKeyInput || undefined
    });
    setIsSaving(false);
    if (res.success && res.data) {
      setConfig(res.data);
      setApiKeyInput('');
      setSaveBanner(`Active provider updated to ${res.data.provider} (${res.data.modelName}).`);
    } else {
      setSaveBanner(res.error?.detail || res.message || 'Failed to update configuration.');
    }
  };

  const handleCheckUpdates = async () => {
    const api = typeof window !== 'undefined' ? window.electronAPI : null;
    if (!api?.checkForUpdates) {
      setUpdateStatus('Opt-in auto-updater is available in packaged desktop builds.');
      return;
    }
    try {
      const st = await api.checkForUpdates();
      setUpdateStatus(st?.message || st?.status || 'Checked for updates.');
    } catch (err) {
      setUpdateStatus(err?.message || 'Auto-update check skipped.');
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose} role="dialog" aria-modal="true">
      <div className="modal-container" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div className="modal-title-group">
            <h3 className="modal-title">Settings &amp; Platform Status</h3>
            <span className="modal-subtitle">Platform Hard Rules, Multi-Provider LLM &amp; Guardrail Invariants</span>
          </div>
          <button
            type="button"
            className="modal-close-btn"
            onClick={onClose}
            aria-label="Close settings modal"
          >
            <svg
              width="18"
              height="18"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        <div className="modal-body">
          <div className="guardrail-notice-box">
            <div className="guardrail-badge">PLATFORM GUARDRAIL</div>
            <p className="guardrail-text">
              Per <strong>GEMINI.md §3</strong> and <strong>§6</strong>, the sidecar binds strictly to{' '}
              <code>127.0.0.1</code> and never exposes API keys to the renderer. V3 Multi-Provider
              switching defaults to NVIDIA Nemotron and supports OpenAI, Anthropic, Google, and Ollama.
            </p>
          </div>

          <div className="config-grid">
            <div className="config-row">
              <span className="config-label">Active LLM Model</span>
              <span className="config-value highlight">
                {config?.modelName || DEFAULT_MODEL_NAME} ({config?.provider || 'nemotron'})
              </span>
            </div>

            <div className="config-row">
              <span className="config-label">Active API Base</span>
              <span className="config-value code-font">
                {config?.apiBase || PROVIDER_DEFAULTS.nemotron.apiBase}
              </span>
            </div>

            <div className="config-row">
              <span className="config-label">Sidecar Network Binding</span>
              <span className="config-value code-font">
                {resolvedHost}:{resolvedPort} (Loopback-Only)
              </span>
            </div>

            <div className="config-row">
              <span className="config-label">Provider Credential Status</span>
              <span className="config-value">
                {config?.hasApiKey ? (
                  <span className="status-pill-ok">Active / Ready</span>
                ) : (
                  <span className="status-pill-warn">Mock Parity Mode (No Key)</span>
                )}
              </span>
            </div>

            <div className="config-row">
              <span className="config-label">Safety Discipline</span>
              <span className="config-value highlight">
                edit/preview &rarr; edit/apply (No Silent Writes)
              </span>
            </div>
          </div>

          <div className="settings-provider-section">
            <div className="section-heading studio-heading-md">
              V3 Multi-Provider Configuration
            </div>
            <div className="git-control-row studio-row-gap-sm">
              <select
                className="git-control-select"
                data-testid="settings-provider-select"
                value={selectedProvider}
                onChange={handleProviderSelect}
                aria-label="Select LLM Provider"
              >
                {Object.entries(PROVIDER_DEFAULTS).map(([pid, info]) => (
                  <option key={pid} value={pid}>{info.label}</option>
                ))}
              </select>
              <input
                type="text"
                className="git-control-input"
                data-testid="settings-model-input"
                value={modelInput}
                onChange={(e) => setModelInput(e.target.value)}
                placeholder="Model identifier"
                aria-label="LLM Model Name"
              />
            </div>
            <div className="git-control-row studio-row-gap-sm">
              <input
                type="text"
                className="git-control-input"
                value={apiBaseInput}
                onChange={(e) => setApiBaseInput(e.target.value)}
                placeholder="Provider API Base URL"
                aria-label="Provider API Base URL"
              />
              <input
                type="password"
                className="git-control-input"
                value={apiKeyInput}
                onChange={(e) => setApiKeyInput(e.target.value)}
                placeholder="Optional session API key (write-only)"
                aria-label="Session API Key"
              />
              <button
                type="button"
                className="action-btn secondary"
                data-testid="settings-apply-provider"
                onClick={handleSaveProviderConfig}
                disabled={isSaving}
              >
                {isSaving ? 'Saving...' : 'Apply Provider'}
              </button>
            </div>
            {saveBanner && (
              <p className="commit-discipline-note settings-save-banner">
                {saveBanner}
              </p>
            )}
            <div className="git-control-row studio-mt-sm">
              <button
                type="button"
                className="action-btn secondary"
                onClick={handleCheckUpdates}
              >
                Check Desktop Updates
              </button>
              {updateStatus && (
                <span className="commit-discipline-note">{updateStatus}</span>
              )}
            </div>
          </div>
        </div>

        <div className="modal-footer">
          <span className="footer-spec-version">Specification: {specVersion}</span>
          <button type="button" className="action-btn primary" onClick={onClose}>
            Done
          </button>
        </div>
      </div>
    </div>
  );
}
