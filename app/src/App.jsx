import React, { useState, useEffect, useRef } from 'react';
import Sidebar from './components/Sidebar';
import TopHeader from './components/TopHeader';
import ChatArea from './components/ChatArea';
import Toast from './components/Toast';
import WorkspacePanel from './components/WorkspacePanel';
import ProjectDetailView from './components/ProjectDetailView';
import CreateProjectModal from './components/CreateProjectModal';
import GitPanel from './components/GitPanel';
import SettingsModal from './components/SettingsModal';
import DocSurfaceContainer from './components/doc-surface/DocSurfaceContainer';
import {
  getWorkspaceStatus,
  getSavedActiveWorkspace,
  openWorkspace,
  getSavedWorkspaces,
  saveWorkspaceToList,
  addProjectChat,
  updateProjectChat,
  deleteProjectChat,
  moveChatToProject,
  generateChatTitle,
  getSessionHistory,
  getActiveEngineSessionId
} from './services/workspaceService';

class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidCatch(error, errorInfo) {
    console.error('ErrorBoundary caught rendering error:', error, errorInfo);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div style={{
          padding: '40px',
          color: 'var(--color-text)',
          backgroundColor: 'var(--color-bg)',
          height: '100%',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          fontFamily: 'var(--font-body)'
        }}>
          <h2 style={{ fontFamily: "var(--font-display)", fontSize: '28px', marginBottom: '12px', color: 'var(--color-accent)' }}>
            Something went wrong
          </h2>
          <p style={{ color: 'var(--color-text-dim)', fontSize: '14px', marginBottom: '20px', maxWidth: '500px', textAlign: 'center' }}>
            {this.state.error?.message || 'An unexpected rendering error occurred.'}
          </p>
          <button
            type="button"
            onClick={() => this.setState({ hasError: false, error: null })}
            style={{
              padding: '8px 18px',
              backgroundColor: 'var(--color-surface-2)',
              color: 'var(--color-text)',
              border: '1px solid var(--color-border-light)',
              borderRadius: 'var(--radius-sm)',
              cursor: 'pointer'
            }}
          >
            Reload View
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}

export default function App() {
  const [currentView, setCurrentView] = useState('workspace'); // default to 'workspace' per user request
  const [messages, setMessages] = useState([]);
  const [activeWorkspace, setActiveWorkspace] = useState(null);
  const [selectedProject, setSelectedProject] = useState(null);
  const [selectedChat, setSelectedChat] = useState(null);
  const [allProjects, setAllProjects] = useState([]);
  const [isSettingsOpen, setIsSettingsOpen] = useState(false);
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [toast, setToast] = useState({ visible: false, message: '' });
  const [pendingPrompt, setPendingPrompt] = useState(null);
  const [engineSessionId, setEngineSessionId] = useState(null);
  const [engineStatus, setEngineStatus] = useState(() => ({
    status: typeof window !== 'undefined' && window.electronAPI?.getEngineConfig ? 'starting' : 'ready',
    host: '127.0.0.1',
    port: 8000,
    error: null
  }));
  const [isRetryingEngine, setIsRetryingEngine] = useState(false);
  const toastTimeoutRef = useRef(null);
  const syncedForReadyRef = useRef(false);
  const activeChatRef = useRef(null);

  const syncWorkspaceWithEngine = async () => {
    try {
      const res = await getWorkspaceStatus();
      if (res.success && res.data?.id) {
        setActiveWorkspace((prev) => ({
          ...prev,
          ...res.data
        }));
        if (res.data?.sessionId) {
          setEngineSessionId(res.data.sessionId);
        }
      } else {
        const saved = getSavedActiveWorkspace();
        if (saved?.rootPath) {
          setActiveWorkspace(saved);
          try {
            const openRes = await openWorkspace(saved.rootPath);
            if (openRes.success && openRes.data) {
              setActiveWorkspace({
                ...saved,
                ...openRes.data
              });
              if (openRes.data.sessionId) {
                setEngineSessionId(openRes.data.sessionId);
              }
            }
          } catch (e) {
            console.warn('Auto-reconnect workspace on startup failed:', e);
          }
        }
      }
    } catch (e) {
      console.warn('Workspace status sync failed:', e);
    }
  };

  // Wait for Electron sidecar readiness before querying /workspace/status
  useEffect(() => {
    const list = getSavedWorkspaces();
    setAllProjects(list);

    const api = typeof window !== 'undefined' ? window.electronAPI : null;
    if (!api?.getEngineConfig) {
      syncedForReadyRef.current = true;
      syncWorkspaceWithEngine();
      return undefined;
    }

    let active = true;
    const handleEngineStatus = (statusObj) => {
      if (!active || !statusObj) return;
      setEngineStatus({
        status: statusObj.status || 'starting',
        host: statusObj.host || '127.0.0.1',
        port: statusObj.port || 8000,
        error: statusObj.error || null
      });
      if (statusObj.status === 'ready') {
        if (!syncedForReadyRef.current) {
          syncedForReadyRef.current = true;
          syncWorkspaceWithEngine();
        }
      } else {
        syncedForReadyRef.current = false;
      }
    };

    const unsubscribe = typeof api.onEngineStatus === 'function'
      ? api.onEngineStatus(handleEngineStatus)
      : null;

    api.getEngineConfig().then((cfg) => {
      if (active && cfg) {
        handleEngineStatus(cfg);
      }
    }).catch(() => {});

    return () => {
      active = false;
      if (typeof unsubscribe === 'function') unsubscribe();
    };
  }, []);

  // Keep workspace-level engineSessionId in sync when no chat is explicitly selected
  useEffect(() => {
    if (!selectedChat) {
      const wsSessionId = activeWorkspace?.sessionId || getActiveEngineSessionId();
      if (wsSessionId) {
        setEngineSessionId(wsSessionId);
      }
    }
  }, [activeWorkspace?.rootPath, activeWorkspace?.sessionId, selectedChat]);

  const handleRetryEngine = async () => {
    const api = typeof window !== 'undefined' ? window.electronAPI : null;
    if (!api?.restartEngine || isRetryingEngine) return;
    setIsRetryingEngine(true);
    syncedForReadyRef.current = false;
    setEngineStatus((prev) => ({ ...prev, status: 'starting', error: null }));
    try {
      const nextState = await api.restartEngine();
      if (nextState) {
        setEngineStatus({
          status: nextState.status || 'failed',
          host: nextState.host || '127.0.0.1',
          port: nextState.port || 8000,
          error: nextState.error || null
        });
        if (nextState.status === 'ready' && !syncedForReadyRef.current) {
          syncedForReadyRef.current = true;
          syncWorkspaceWithEngine();
          showToast('Engine connected');
        }
      }
    } catch (err) {
      setEngineStatus((prev) => ({
        ...prev,
        status: 'failed',
        error: err?.message || 'Failed to restart engine sidecar'
      }));
    } finally {
      setIsRetryingEngine(false);
    }
  };

  const showToast = (message) => {
    if (toastTimeoutRef.current) {
      clearTimeout(toastTimeoutRef.current);
    }
    setToast({ visible: true, message });
    toastTimeoutRef.current = setTimeout(() => {
      setToast((prev) => ({ ...prev, visible: false }));
    }, 4000);
  };

  const closeToast = () => {
    if (toastTimeoutRef.current) {
      clearTimeout(toastTimeoutRef.current);
    }
    setToast((prev) => ({ ...prev, visible: false }));
  };

  // Open an existing chat session from recents list and hydrate from GET /session/history when available
  const handleOpenChat = async (chat) => {
    const targetSessionId = chat.sessionId || chat.id || activeWorkspace?.sessionId || getActiveEngineSessionId() || null;
    activeChatRef.current = chat.id;
    setSelectedChat(chat);
    setEngineSessionId(targetSessionId);

    if (chat.messages && chat.messages.length > 0) {
      const normalized = chat.messages.map((m) => ({
        ...m,
        role: m.role || (m.sender === 'user' ? 'user' : 'assistant'),
        content: m.content ?? m.text ?? ''
      }));
      setMessages(normalized);
    } else {
      setMessages([
        {
          id: `seed-${Date.now()}`,
          role: 'assistant',
          content: `Loaded conversation **${chat.title}** for project **${selectedProject?.name || 'Workspace'}**. Ready for your next request!`,
          timestamp: chat.dateStr || 'Recent'
        }
      ]);
    }
    setCurrentView('chat');

    if (targetSessionId) {
      try {
        const historyRes = await getSessionHistory(targetSessionId);
        if (
          activeChatRef.current === chat.id &&
          historyRes?.success &&
          Array.isArray(historyRes.data?.messages) &&
          historyRes.data.messages.length > 0
        ) {
          // Normalize and deduplicate consecutive identical user turns from retry / fallback
          const normalizedHistory = [];
          for (const m of historyRes.data.messages) {
            const role = m.role || (m.sender === 'user' ? 'user' : 'assistant');
            const content = m.content ?? m.text ?? '';
            const last = normalizedHistory[normalizedHistory.length - 1];
            if (last && last.role === 'user' && role === 'user' && last.content === content) {
              continue; // Avoid rendering duplicate recorded turn
            }
            normalizedHistory.push({
              ...m,
              role,
              content,
              status: 'done'
            });
          }
          setMessages(normalizedHistory);
        }
      } catch { /* ignore history load failure */ }
    }
  };

  // Create a new chat session with prompt typed in ProjectDetailView
  const handleNewChatWithPrompt = async (promptText) => {
    showToast('Starting conversation with Nemotron...');

    // 1. Generate 3-4 word AI title
    const aiTitle = await generateChatTitle(promptText);

    const userMessage = {
      id: `msg-${Date.now()}`,
      role: 'user',
      content: promptText,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    };

    const chatId = `chat-${Date.now()}`;
    const newChatObj = {
      id: chatId,
      sessionId: chatId,
      title: aiTitle,
      dateStr: new Date().toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
      pinned: false,
      messages: [userMessage]
    };

    activeChatRef.current = chatId;
    setEngineSessionId(chatId);

    const currentProj = selectedProject || activeWorkspace;
    if (currentProj) {
      const { newChat } = addProjectChat(currentProj.id, newChatObj);
      setSelectedChat(newChat);

      const updated = {
        ...currentProj,
        chats: [newChat, ...(currentProj.chats || [])]
      };
      setSelectedProject(updated);
      if (activeWorkspace?.id === currentProj.id) {
        setActiveWorkspace(updated);
      }
      setAllProjects(getSavedWorkspaces());
    }

    setMessages([userMessage]);
    setPendingPrompt(promptText);
    setCurrentView('chat');
  };

  // Sync conversation changes into project memory & localStorage, saving welcome chats to recents
  useEffect(() => {
    if (messages.length === 0) return;

    let currentProj = selectedProject || activeWorkspace;
    if (!currentProj) {
      const existing = getSavedWorkspaces();
      if (existing.length > 0) {
        currentProj = existing[0];
        setSelectedProject(currentProj);
      } else {
        const defaultProj = {
          id: `ws-${Date.now()}`,
          name: 'Workspace',
          description: 'Default project workspace',
          dateStr: new Date().toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
          chats: []
        };
        saveWorkspaceToList(defaultProj);
        setAllProjects(getSavedWorkspaces());
        currentProj = defaultProj;
        setSelectedProject(defaultProj);
      }
    }

    if (selectedChat?.id) {
      updateProjectChat(currentProj.id, selectedChat.id, { messages });
      const updatedChats = (currentProj.chats || []).map((c) =>
        c.id === selectedChat.id ? { ...c, messages } : c
      );
      if (selectedProject) {
        setSelectedProject((prev) => (prev ? { ...prev, chats: updatedChats } : prev));
      }
      if (activeWorkspace?.id === currentProj.id) {
        setActiveWorkspace((prev) => (prev ? { ...prev, chats: updatedChats } : prev));
      }
      setAllProjects(getSavedWorkspaces());
    } else {
      // Welcome-view conversation: create and save new chat session to recents in localStorage
      const firstUserMsg = messages.find((m) => m.role === 'user');
      const promptText = firstUserMsg?.content || 'New conversation';
      const chatId = `chat-${Date.now()}`;
      const newChatObj = {
        id: chatId,
        sessionId: chatId,
        title: 'New conversation',
        dateStr: new Date().toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
        pinned: false,
        messages
      };
      const { newChat } = addProjectChat(currentProj.id, newChatObj);
      setSelectedChat(newChat);
      activeChatRef.current = newChat.id;
      setEngineSessionId(chatId);

      const updatedChats = [newChat, ...(currentProj.chats || [])];
      if (selectedProject) {
        setSelectedProject((prev) => (prev ? { ...prev, chats: updatedChats } : prev));
      }
      if (activeWorkspace?.id === currentProj.id) {
        setActiveWorkspace((prev) => (prev ? { ...prev, chats: updatedChats } : prev));
      }
      setAllProjects(getSavedWorkspaces());

      generateChatTitle(promptText).then((title) => {
        updateProjectChat(currentProj.id, chatId, { title });
        setSelectedChat((prev) => (prev?.id === chatId ? { ...prev, title } : prev));
        setAllProjects(getSavedWorkspaces());
      }).catch(() => {});
    }
  }, [messages, selectedChat?.id]);

  // Handle moving a chat to another project
  const handleMoveChat = (chat, targetProjectId) => {
    const currentProj = selectedProject || activeWorkspace;
    if (currentProj) {
      moveChatToProject(currentProj.id, targetProjectId, chat.id);
      const updatedChats = (currentProj.chats || []).filter((c) => c.id !== chat.id);
      const updated = { ...currentProj, chats: updatedChats };
      setSelectedProject(updated);
      if (activeWorkspace?.id === currentProj.id) {
        setActiveWorkspace(updated);
      }
      setAllProjects(getSavedWorkspaces());
      showToast(`Moved "${chat.title}"`);
    }
  };

  // Handle deleting a chat
  const handleDeleteChat = (projectId, chatId) => {
    deleteProjectChat(projectId, chatId);
    const currentProj = selectedProject || activeWorkspace;
    if (currentProj && currentProj.id === projectId) {
      const updatedChats = (currentProj.chats || []).filter((c) => c.id !== chatId);
      const updated = { ...currentProj, chats: updatedChats };
      setSelectedProject(updated);
      if (activeWorkspace?.id === currentProj.id) {
        setActiveWorkspace(updated);
      }
      setAllProjects(getSavedWorkspaces());
    }
    if (selectedChat?.id === chatId) {
      setSelectedChat(null);
      setMessages([]);
    }
  };

  // Create project from modal preserving backend MD5 hex workspace ID
  const handleCreateProjectFromModal = async ({ name, description, rootPath }) => {
    let symbolCount = 0;
    let state = 'READY';
    let sessionId = null;
    let backendId = null;

    if (rootPath) {
      const res = await openWorkspace(rootPath);
      if (res.success) {
        backendId = res.data?.id || null;
        symbolCount = res.data?.symbolCount || 0;
        sessionId = res.data?.sessionId || null;
      }
    }

    const newProject = {
      id: backendId || `ws-${Date.now()}`,
      name,
      description: description || (rootPath ? `Repository workspace at ${rootPath}` : 'Project workspace'),
      rootPath: rootPath || undefined,
      state,
      symbolCount,
      sessionId: sessionId || undefined,
      dateStr: new Date().toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
      chats: []
    };

    saveWorkspaceToList(newProject);
    setAllProjects(getSavedWorkspaces());
    setSelectedChat(null);
    activeChatRef.current = null;
    if (sessionId) {
      setEngineSessionId(sessionId);
    }
    setSelectedProject(newProject);
    setActiveWorkspace(newProject);
    setCurrentView('project-detail');
    showToast(`Project "${name}" created!`);
  };

  const isDocSurfaceView = currentView === 'diff' || currentView === 'graph';

  const allRecentSessions = (
    selectedProject?.chats?.length
      ? selectedProject.chats
      : allProjects.flatMap((p) => p.chats || [])
  ).slice(0, 10);

  const handleOpenRecentFromSidebar = async (chat) => {
    const parentProj = allProjects.find((p) => (p.chats || []).some((c) => c.id === chat.id));
    if (parentProj) {
      setSelectedProject(parentProj);
      if (parentProj.rootPath && parentProj.rootPath !== activeWorkspace?.rootPath) {
        try {
          // Reopen backend workspace when switching between chats with different root paths, avoiding redundant re-index if already active
          const statusRes = await getWorkspaceStatus();
          if (statusRes?.success && statusRes.data?.rootPath === parentProj.rootPath) {
            const updated = {
              ...parentProj,
              ...statusRes.data,
              id: statusRes.data.id || parentProj.id
            };
            setActiveWorkspace(updated);
          } else {
            const res = await openWorkspace(parentProj.rootPath);
            if (res.success && res.data) {
              const updated = {
                ...parentProj,
                ...res.data,
                id: res.data.id || parentProj.id,
                state: res.data.state || 'READY',
                symbolCount: res.data.symbolCount ?? parentProj.symbolCount
              };
              setActiveWorkspace(updated);
            }
          }
        } catch (e) {
          console.warn('Switching backend workspace on chat click failed:', e);
        }
      }
    }
    handleOpenChat(chat);
  };

  return (
    <div className="app-shell">
      {/* Mobile drawer background overlay */}
      <div
        className="sidebar-overlay"
        aria-hidden="true"
        onClick={() => {
          const sidebar = document.getElementById('sidebar');
          const overlay = document.querySelector('.sidebar-overlay');
          sidebar?.classList.remove('open');
          overlay?.classList.remove('open');
        }}
      />

      {/* Primary Sidebar (System A) */}
      <Sidebar
        currentView={currentView}
        setCurrentView={setCurrentView}
        onToast={showToast}
        activeWorkspace={activeWorkspace}
        onOpenSettings={() => setIsSettingsOpen(true)}
        recentSessions={allRecentSessions}
        onSelectChat={handleOpenRecentFromSidebar}
      />

      {/* Main Surface Routing */}
      <ErrorBoundary>
        {isDocSurfaceView ? (
          /* System B Isolated Tree (.doc-surface) per Section 10.2 & 10.3 */
          <DocSurfaceContainer
            view={currentView}
            setCurrentView={setCurrentView}
            onToast={showToast}
            activeWorkspace={activeWorkspace}
          />
        ) : (
          /* System A Primary Shell */
          <div className="main-shell">
            <TopHeader
              currentView={currentView}
              setCurrentView={setCurrentView}
              onToast={showToast}
              activeWorkspace={activeWorkspace}
              selectedProject={selectedProject}
              onOpenSettings={() => setIsSettingsOpen(true)}
            />

            {engineStatus.status === 'failed' && (
              <div
                className="error-card"
                role="alert"
                style={{ margin: '12px 20px 0', flexShrink: 0 }}
              >
                <div className="error-card-header" style={{ justifyContent: 'space-between' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                    <svg
                      width="16"
                      height="16"
                      viewBox="0 0 24 24"
                      fill="none"
                      stroke="currentColor"
                      strokeWidth="2"
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      aria-hidden="true"
                    >
                      <circle cx="12" cy="12" r="10" />
                      <line x1="12" y1="8" x2="12" y2="12" />
                      <line x1="12" y1="16" x2="12.01" y2="16" />
                    </svg>
                    <span>Engine failed to start</span>
                  </div>
                  <button
                    type="button"
                    className="action-btn primary"
                    onClick={handleRetryEngine}
                    disabled={isRetryingEngine}
                  >
                    {isRetryingEngine ? 'Retrying...' : 'Retry'}
                  </button>
                </div>
                <div className="error-detail-text">
                  {engineStatus.error || 'FastAPI sidecar failed to respond on 127.0.0.1.'}
                </div>
              </div>
            )}

            {currentView === 'workspace' || (currentView === 'project-detail' && !(selectedProject || activeWorkspace)) ? (
              <WorkspacePanel
                activeWorkspace={activeWorkspace}
                setActiveWorkspace={setActiveWorkspace}
                setCurrentView={setCurrentView}
                onSelectProject={(proj) => {
                  setSelectedChat(null);
                  activeChatRef.current = null;
                  setSelectedProject(proj);
                  const nextSession = proj?.sessionId || getActiveEngineSessionId();
                  if (nextSession) setEngineSessionId(nextSession);
                  setCurrentView('project-detail');
                }}
                onToast={showToast}
                onStartNewProject={() => setIsCreateModalOpen(true)}
              />
            ) : currentView === 'project-detail' ? (
              <ProjectDetailView
                project={selectedProject || activeWorkspace}
                allProjects={allProjects}
                onBack={() => setCurrentView('workspace')}
                onOpenChat={handleOpenChat}
                onNewChatWithPrompt={handleNewChatWithPrompt}
                onUpdateProject={(updated) => {
                  setSelectedProject(updated);
                  saveWorkspaceToList(updated);
                  setAllProjects(getSavedWorkspaces());
                }}
                onMoveChat={handleMoveChat}
                onDeleteChat={handleDeleteChat}
                onStartNewProject={() => setIsCreateModalOpen(true)}
                onToast={showToast}
              />
            ) : currentView === 'git' ? (
              <GitPanel
                activeWorkspace={activeWorkspace}
                setCurrentView={setCurrentView}
                onToast={showToast}
              />
            ) : (
              <ChatArea
                currentView={currentView}
                setCurrentView={setCurrentView}
                messages={messages}
                setMessages={setMessages}
                onToast={showToast}
                activeWorkspace={activeWorkspace}
                sessionId={engineSessionId}
                pendingPrompt={pendingPrompt}
                onClearPendingPrompt={() => setPendingPrompt(null)}
              />
            )}
          </div>
        )}
      </ErrorBoundary>

      {/* Create Project Modal (Image 2) */}
      <CreateProjectModal
        isOpen={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        onCreateProject={handleCreateProjectFromModal}
      />

      {/* Settings / System Invariants Modal */}
      <SettingsModal
        isOpen={isSettingsOpen}
        onClose={() => setIsSettingsOpen(false)}
      />

      {/* Toast Notification */}
      <Toast
        message={toast.message}
        visible={toast.visible}
        onClose={closeToast}
      />
    </div>
  );
}
