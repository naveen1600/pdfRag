import { useEffect, useState } from "react";
import "./App.css";
import { deactivateDocument, getModelStatus, getStatus, selectChat, sendGoodbye, sendHeartbeat } from "./api";
import AskPanel from "./components/AskPanel";
import ChatList from "./components/ChatList";

function getChatIdFromPath(pathname) {
  const match = pathname.match(/^\/chat\/([^/]+)\/?$/);
  return match ? match[1] : null;
}

export default function App() {
  const [ready, setReady] = useState(false);
  const [hasApiKey, setHasApiKey] = useState(true);
  const [historyVersion, setHistoryVersion] = useState(0);
  const [resetKey, setResetKey] = useState(0);
  const [loadedChat, setLoadedChat] = useState(null);
  const [modelReady, setModelReady] = useState(false);
  const [viewingSources, setViewingSources] = useState(null); // sources array | null
  const [hasTurns, setHasTurns] = useState(false);
  const [sidebarWidth, setSidebarWidth] = useState(260);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [resizing, setResizing] = useState(false);

  useEffect(() => {
    getStatus()
      .then((s) => {
        setReady(!!s.ready);
        setHasApiKey(!!s.has_api_key);
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function poll() {
      while (!cancelled) {
        try {
          const s = await getModelStatus();
          if (s.ready) {
            setModelReady(true);
            return;
          }
        } catch {
          // server not up yet, or a transient error — keep polling
        }
        await new Promise((r) => setTimeout(r, 500));
      }
    }
    poll();
    return () => {
      cancelled = true;
    };
  }, []);

  // Tell the server this tab is open, and when it closes. Once no tab is
  // left, the server deletes all files (see backend/main.py).
  useEffect(() => {
    const tabId = crypto.randomUUID();
    const ping = () => sendHeartbeat(tabId).catch(() => {});
    const bye = () => sendGoodbye(tabId);
    ping();
    const id = setInterval(ping, 15000);
    window.addEventListener("pagehide", bye);
    return () => {
      clearInterval(id);
      window.removeEventListener("pagehide", bye);
    };
  }, []);

  useEffect(() => {
    if (!resizing) return;
    function onMouseMove(e) {
      setSidebarWidth(Math.min(480, Math.max(180, e.clientX)));
    }
    function onMouseUp() {
      setResizing(false);
    }
    document.body.style.userSelect = "none";
    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
    return () => {
      document.body.style.userSelect = "";
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
    };
  }, [resizing]);

  // If the page loads on /chat/<id> directly (bookmark, shared link, or a
  // refresh), load that chat — this also reactivates it server-side, same
  // as clicking it in the sidebar.
  useEffect(() => {
    const chatId = getChatIdFromPath(window.location.pathname);
    if (!chatId) return;
    selectChat(chatId)
      .then((chat) => {
        setLoadedChat(chat);
        setReady(true);
      })
      .catch(() => {
        // stale or unknown chat id in the URL — drop back to root without
        // adding a new history entry, since this is a correction, not a
        // real navigation.
        window.history.replaceState(null, "", "/");
      });
  }, []);

  // Browser back/forward: the URL already changed by the time this fires,
  // we just need to sync the app's displayed chat to match it.
  useEffect(() => {
    function onPopState() {
      const chatId = getChatIdFromPath(window.location.pathname);
      if (chatId) {
        selectChat(chatId)
          .then((chat) => {
            setLoadedChat(chat);
            setReady(true);
          })
          .catch(() => {});
      } else {
        setReady(false);
        setLoadedChat(null);
        setResetKey((v) => v + 1);
      }
    }
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  function refreshAfterChange() {
    setReady(true);
    setHistoryVersion((v) => v + 1);
  }

  function handleIndexed(data) {
    refreshAfterChange();
    if (data?.chat_id) {
      window.history.pushState(null, "", `/chat/${data.chat_id}`);
    }
  }

  function handleChatSelected(chat) {
    setLoadedChat(chat);
    setReady(true);
    window.history.pushState(null, "", `/chat/${chat.chat_id}`);
  }

  function handleChatDeleted() {
    // The delete already cleared the active document/chat server-side —
    // just reset the frontend to match (same as "+ New", minus the API call).
    setReady(false);
    setLoadedChat(null);
    setResetKey((v) => v + 1);
    window.history.pushState(null, "", "/");
  }

  async function startNewPage() {
    await deactivateDocument().catch(() => {});
    setReady(false);
    setLoadedChat(null);
    setHistoryVersion((v) => v + 1); // no chat is "active" now — refresh badges
    setResetKey((v) => v + 1); // remounts AskPanel, clearing its question/thread/upload state
    window.history.pushState(null, "", "/");
  }

  return (
    <>
      <aside
        className="sidebar"
        style={{
          width: sidebarCollapsed ? 0 : sidebarWidth,
          transition: resizing ? "none" : "width 0.2s ease",
        }}
      >
        <div className="sidebar-inner" style={{ width: sidebarWidth }}>
          <div className="sidebar-top-row">
            <button type="button" className="new-page-button" onClick={startNewPage}>
              + New
            </button>
            <span
              role="button"
              tabIndex={0}
              className="icon-button sidebar-collapse-btn"
              title="Hide sidebar"
              onClick={() => setSidebarCollapsed(true)}
            >
              ◧
            </span>
          </div>
          <h3 className="sidebar-title">Chats</h3>
          <ChatList
            refreshKey={historyVersion}
            onSelected={handleChatSelected}
            onDeleted={handleChatDeleted}
          />
        </div>
      </aside>
      {!sidebarCollapsed && (
        <div className="sidebar-resize-handle" onMouseDown={() => setResizing(true)} />
      )}
      {sidebarCollapsed && (
        <button
          type="button"
          className="icon-button sidebar-expand-btn"
          title="Show sidebar"
          onClick={() => setSidebarCollapsed(false)}
        >
          ◧
        </button>
      )}
      <div className="content">
        <main>
          {!hasTurns && <h2 className="prompt-heading">Where should we begin?</h2>}
          <AskPanel
            key={resetKey}
            ready={ready}
            onIndexed={handleIndexed}
            onAsked={refreshAfterChange}
            loadedChat={loadedChat}
            onViewSources={setViewingSources}
            onTurnsChange={setHasTurns}
          />
          {!hasApiKey && (
            <p className="muted status warn">
              ⚠ Server has no GEMINI_API_KEY set — asking will fail until it's configured.
            </p>
          )}
        </main>
      </div>
      {viewingSources && (
        <aside className="sources-sidebar">
          <div className="sources-sidebar-header">
            <h3>Sources</h3>
            <span
              role="button"
              tabIndex={0}
              className="history-item-delete"
              title="Close"
              onClick={() => setViewingSources(null)}
            >
              ✕
            </span>
          </div>
          {viewingSources.map((s) => (
            <div className="source" key={s.excerpt}>
              <b>Source {s.excerpt}</b>{" "}
              <span className="badge">page {s.page}</span>{" "}
              <div className="muted" style={{ marginTop: 4 }}>{s.preview}</div>
            </div>
          ))}
        </aside>
      )}
      {!modelReady && (
        <div className="model-loading-overlay">
          <div className="model-loading-box">
            <span className="spinner-ring" role="status" aria-label="Loading model…" />
            <p>Loading the embedding model… this only takes a moment the first time.</p>
          </div>
        </div>
      )}
    </>
  );
}
