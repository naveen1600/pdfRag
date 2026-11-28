import { useEffect, useState } from "react";
import { deleteChat, listChats, selectChat } from "../api";

export default function ChatList({ refreshKey, onSelected, onDeleted }) {
  const [chats, setChats] = useState([]);
  const [switchingId, setSwitchingId] = useState(null);
  const [selectedId, setSelectedId] = useState(null);

  useEffect(() => {
    listChats().then(setChats).catch(() => {});
    setSelectedId(null);
  }, [refreshKey]);

  async function handleSelect(chatId) {
    if (switchingId) return;
    setSwitchingId(chatId);
    try {
      const chat = await selectChat(chatId);
      setSelectedId(chatId);
      onSelected(chat);
    } finally {
      setSwitchingId(null);
    }
  }

  async function handleDelete(e, chatId) {
    e.stopPropagation(); // don't also trigger handleSelect on the parent button
    if (switchingId) return;
    setSwitchingId(chatId);
    try {
      await deleteChat(chatId);
      setChats(await listChats());
      if (chatId === selectedId) {
        setSelectedId(null);
        onDeleted();
      }
    } finally {
      setSwitchingId(null);
    }
  }

  if (chats.length === 0) {
    return <p className="muted sidebar-empty">Nothing here yet — upload a PDF to get started.</p>;
  }

  return (
    <>
      {chats.map((c) => (
        <button
          type="button"
          key={c.chat_id}
          className={`history-item${c.chat_id === selectedId ? " active" : ""}`}
          onClick={() => handleSelect(c.chat_id)}
          disabled={switchingId === c.chat_id}
        >
          <span>💬</span>
          <span className="history-item-name">{c.filename}</span>
          <span
            role="button"
            tabIndex={0}
            className="history-item-delete"
            title="Delete this chat"
            onClick={(e) => handleDelete(e, c.chat_id)}
          >
            ✕
          </span>
        </button>
      ))}
    </>
  );
}
