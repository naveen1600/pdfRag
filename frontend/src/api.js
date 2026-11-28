// All backend API calls live here — components import from this file rather
// than calling fetch() directly, so there's one place that knows the wire
// format of each endpoint.

// Each browser gets its own random session id, so visitors only ever see
// their own chats. Kept in localStorage so every tab of this browser shares
// it; falls back to a per-page id if storage is blocked.
function loadSessionId() {
  const fresh = crypto.randomUUID().replaceAll("-", "");
  try {
    let id = localStorage.getItem("pdf-rag-session");
    if (!/^[0-9a-f]{32}$/.test(id || "")) {
      id = fresh;
      localStorage.setItem("pdf-rag-session", id);
    }
    return id;
  } catch {
    return fresh;
  }
}

const SESSION_ID = loadSessionId();

function api(path, options = {}) {
  return fetch(path, {
    ...options,
    headers: { ...options.headers, "X-Session-Id": SESSION_ID },
  });
}

async function getJson(res) {
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data;
}

export async function getStatus() {
  const res = await api("/api/status");
  return res.json();
}

export async function getModelStatus() {
  const res = await api("/api/model-status");
  return res.json();
}

function arrayBufferToBase64(buffer) {
  let binary = "";
  const bytes = new Uint8Array(buffer);
  const chunkSize = 0x8000; // avoid call-stack overflow on large files
  for (let i = 0; i < bytes.length; i += chunkSize) {
    binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunkSize));
  }
  return btoa(binary);
}

export async function uploadPdf(file) {
  // Sent as base64 JSON rather than multipart/form-data — see the matching
  // comment on the backend route for why.
  const buffer = await file.arrayBuffer();
  const res = await api("/api/upload", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ filename: file.name, data: arrayBufferToBase64(buffer) }),
  });
  return getJson(res);
}

export async function askQuestion(question, k = 4) {
  const res = await api("/api/query", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question, k }),
  });
  return getJson(res);
}

export async function sendHeartbeat(tabId) {
  await fetch(`/api/heartbeat?session=${SESSION_ID}&tab=${tabId}`, { method: "POST" });
}

// Uses sendBeacon because a normal fetch() is cancelled when the page unloads.
// The session goes in the URL because sendBeacon can't set headers.
export function sendGoodbye(tabId) {
  navigator.sendBeacon(`/api/goodbye?session=${SESSION_ID}&tab=${tabId}`);
}

export async function deactivateDocument() {
  const res = await api("/api/documents/deactivate", { method: "POST" });
  return getJson(res);
}

export async function listChats() {
  const res = await api("/api/chats");
  const data = await getJson(res);
  return data.chats;
}

export async function selectChat(chatId) {
  const res = await api(`/api/chats/${chatId}/select`, { method: "POST" });
  return getJson(res);
}

export async function deleteChat(chatId) {
  const res = await api(`/api/chats/${chatId}`, { method: "DELETE" });
  return getJson(res);
}
