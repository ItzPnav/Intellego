import { useState, useRef, useEffect } from 'react';
import MessageItem from './MessageItem';
import { streamChatMessage } from '../services/agentRuntime';

export const INITIAL_MOCK_MESSAGES = [];

export default function ChatMode({ messages, setMessages, onToast, pendingPrompt, onClearPendingPrompt, sessionId }) {
  const [inputText, setInputText] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [stageLabel, setStageLabel] = useState(null);
  const [agentMode, setAgentMode] = useState('core');
  const textareaRef = useRef(null);
  const messagesEndRef = useRef(null);

  const QUICK_SKILLS = ['/architect', '/security', '/tester', '/debugger', '/explain', '/commit', '/reviewer'];

  // Auto-scroll on new message or streaming chunk
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  useEffect(() => {
    if (pendingPrompt) {
      executeAgentStream(pendingPrompt);
      onClearPendingPrompt?.();
    }
  }, [pendingPrompt]);

  // Textarea auto-grow up to max height
  const handleInputChange = (e) => {
    setInputText(e.target.value);
    const textarea = textareaRef.current;
    if (textarea) {
      textarea.style.height = 'auto';
      textarea.style.height = `${Math.min(textarea.scrollHeight, 160)}px`;
    }
  };

  /**
   * Dispatches a real streamed prompt to the Agent Runtime.
   */
  const executeAgentStream = async (promptText) => {
    if (!promptText || isStreaming) return;
    setIsStreaming(true);
    setStageLabel(null);

    const asstMsgId = `asst-${Date.now()}`;
    let generatedPreviewsCount = 0;

    // Place placeholder assistant message in thinking state
    setMessages((prev) => [
      ...prev,
      {
        id: asstMsgId,
        role: 'assistant',
        status: 'thinking',
        content: '',
        error: null
      }
    ]);

    await streamChatMessage({
      message: promptText,
      sessionId: sessionId || null,
      agentMode,
      onThinking: () => {
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === asstMsgId ? { ...msg, status: 'thinking' } : msg
          )
        );
      },
      onStage: (frame) => {
        const label = frame?.detail || frame?.stage;
        if (label) setStageLabel(String(label));
      },
      onPreviews: (previews) => {
        if (Array.isArray(previews)) {
          generatedPreviewsCount = previews.length;
        }
      },
      onToken: (token, fullText) => {
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === asstMsgId
              ? { ...msg, status: 'streaming', content: fullText }
              : msg
          )
        );
      },
      onComplete: (finalText) => {
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === asstMsgId
              ? { ...msg, status: 'done', content: finalText }
              : msg
          )
        );
        setStageLabel(null);
        setIsStreaming(false);
        if (onToast) {
          onToast(
            generatedPreviewsCount > 0
              ? `Response complete · ${generatedPreviewsCount} diff preview(s) ready`
              : 'Response complete'
          );
        }
      },
      onError: (structuredError) => {
        // Enforce Section 4: Only structured ApiResponse error reaches the DOM
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === asstMsgId
              ? {
                  ...msg,
                  status: 'done',
                  error: structuredError.error || {
                    code: 'UNKNOWN_ERROR',
                    detail: structuredError.message || 'An error occurred'
                  }
                }
              : msg
          )
        );
        setStageLabel(null);
        setIsStreaming(false);
        if (onToast) onToast(`Agent error: ${structuredError.error?.code || 'Failed'}`);
      }
    });
  };

  const handleSend = () => {
    const trimmed = inputText.trim();
    if (!trimmed || isStreaming) return;

    const userMsg = {
      id: `user-${Date.now()}`,
      role: 'user',
      content: trimmed
    };

    setMessages((prev) => [...prev, userMsg]);
    setInputText('');
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
    }

    // Call real Agent Runtime
    executeAgentStream(trimmed);
  };

  const handleKeyDown = (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  /**
   * Rule 4: Wire retry button to resubmit the last user message through the real socket.
   */
  const handleRetry = (failedMessage) => {
    if (isStreaming) return;

    // Find the closest preceding user message
    let lastUserPrompt = '';
    const failedIndex = messages.findIndex((m) => m.id === failedMessage.id);
    for (let i = failedIndex - 1; i >= 0; i--) {
      if (messages[i].role === 'user') {
        lastUserPrompt = messages[i].content;
        break;
      }
    }

    if (!lastUserPrompt) {
      lastUserPrompt = 'Please retry the last request';
    }

    // Remove the failed message and re-execute
    setMessages((prev) => prev.filter((m) => m.id !== failedMessage.id));
    executeAgentStream(lastUserPrompt);
    if (onToast) onToast('Retrying message with Agent Runtime...');
  };

  const hasContent = inputText.trim().length > 0;

  return (
    <div id="chat-mode">
      {/* Messages Scrollable Region (#messages) */}
      <div id="messages" tabIndex={0} role="region" aria-label="Chat messages">
        <div className="messages-inner">
          {messages.map((msg) => (
            <MessageItem
              key={msg.id}
              message={msg}
              onToast={onToast}
              onRetry={handleRetry}
            />
          ))}
          <div ref={messagesEndRef} />
        </div>
      </div>

      {/* Input Bar Region (#bottom-bar) */}
      <div id="bottom-bar">
        <div className="skills-quick-strip">
          {QUICK_SKILLS.map((sk) => (
            <button
              key={sk}
              type="button"
              className="quality-chip quality-chip-btn"
              disabled={isStreaming}
              onClick={() => {
                setInputText((prev) => {
                  const stripped = prev.replace(/^\/[a-z0-9_-]+\s*/i, '');
                  return `${sk} ${stripped}`;
                });
                textareaRef.current?.focus();
              }}
              title={`Insert ${sk} V2 specialist skill`}
            >
              <span className="chip-label">{sk}</span>
            </button>
          ))}
        </div>
        <div className="input-wrapper-chat">
          {/* Main auto-grow textarea */}
          <textarea
            ref={textareaRef}
            className="chat-textarea"
            rows={1}
            placeholder="Ask Nemotron about this workspace, repository AST, or plan diff..."
            value={inputText}
            onChange={handleInputChange}
            onKeyDown={handleKeyDown}
            disabled={isStreaming}
            aria-label="Message prompt input"
          />

          {/* Bottom Bar Controls: model pill, quality pill, attach button, send button */}
          <div className="bottom-bar-controls">
            <div className="controls-left">
              {/* Sole V1 Model Pill */}
              <div className="model-chip" title="NVIDIA Nemotron (Sole V1 LLM Provider)">
                <span className="chip-dot" />
                <span className="chip-label">Nemotron</span>
              </div>

              {/* Quality / Multi-Agent Mode Pill */}
              <button
                type="button"
                className="quality-chip quality-chip-btn"
                onClick={() => setAgentMode((prev) => (prev === 'core' ? 'full' : 'core'))}
                title="Toggle between Core 3-Agent (Planner -> Coder -> Reviewer) and V2 Full Multi-Agent Swarm"
              >
                <span className="chip-label">
                  {agentMode === 'full' ? 'V2 Full Swarm (8 Agents)' : 'Precise (Tree-sitter AST)'}
                </span>
              </button>

              {isStreaming && stageLabel && (
                <div className="quality-chip" aria-live="polite" title="LangGraph Agent Stage">
                  <span className="chip-label">{stageLabel}</span>
                </div>
              )}

              {/* Non-functional attach icon button */}
              <button
                type="button"
                className="attach-btn"
                aria-label="Attach File (Not in scope for V1)"
                title="File attach (Out of scope for V1)"
                onClick={() => onToast && onToast('File attach is out of scope for V1')}
              >
                <svg
                  width="15"
                  height="15"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48" />
                </svg>
              </button>
            </div>

            <div className="controls-right">
              {/* Send Button enabled/disabled strictly on textarea content */}
              <button
                type="button"
                className={`chat-send-btn ${hasContent && !isStreaming ? 'active' : 'disabled'}`}
                disabled={!hasContent || isStreaming}
                onClick={handleSend}
                aria-label="Send Message"
                title={hasContent ? 'Send message to Agent Runtime' : 'Type a prompt to send'}
              >
                <svg
                  width="16"
                  height="16"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <line x1="12" y1="19" x2="12" y2="5" />
                  <polyline points="5 12 12 5 19 12" />
                </svg>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
