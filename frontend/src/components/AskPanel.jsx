import { useEffect, useRef, useState } from "react";
import { askQuestion, uploadPdf } from "../api";
import SourcesButton from "./SourcesButton";

export default function AskPanel({ ready, onIndexed, onAsked, loadedChat, onViewSources, onTurnsChange }) {
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [askError, setAskError] = useState(null);
  const [turns, setTurns] = useState([]); // [{ question, answer, sources }]

  const [uploading, setUploading] = useState(false);
  const [uploadedFile, setUploadedFile] = useState(null); // { filename, chunks } | null
  const [uploadError, setUploadError] = useState(null);
  const fileInputRef = useRef(null);

  useEffect(() => {
    if (!loadedChat) return;
    setTurns(loadedChat.turns || []);
    setUploadedFile({ filename: loadedChat.filename, chunks: loadedChat.chunks });
    setUploadError(null);
    setAskError(null);
    setQuestion("");
  }, [loadedChat]);

  useEffect(() => {
    onTurnsChange?.(turns.length > 0);
  }, [turns, onTurnsChange]);

  async function handleFileChange(e) {
    const file = e.target.files[0];
    if (!file) return;
    setUploading(true);
    setUploadError(null);
    try {
      const data = await uploadPdf(file);
      setUploadedFile({ filename: data.filename, chunks: data.chunks });
      setTurns([]); // a fresh upload starts a brand-new chat
      setAskError(null);
      onIndexed(data);
    } catch (err) {
      setUploadError(err.message);
    } finally {
      setUploading(false);
      e.target.value = ""; // allow re-selecting the same file later
    }
  }

  async function ask() {
    const q = question.trim();
    if (!q) return;
    setAsking(true);
    setAskError(null);
    try {
      const data = await askQuestion(q, 4);
      setTurns((prev) => [...prev, { question: q, answer: data.answer, sources: data.sources }]);
      setQuestion("");
      onAsked();
    } catch (e) {
      setAskError(e.message);
    } finally {
      setAsking(false);
    }
  }

  return (
    <section className={`panel${turns.length > 0 ? " panel-no-bg" : ""}`}>
      {uploading && (
        <div style={{ marginBottom: 10 }}>
          <span className="spinner-ring" role="status" aria-label="Parsing and embedding…" />
        </div>
      )}

      {!uploading && uploadError && (
        <div className="status warn" style={{ marginBottom: 8 }}>{uploadError}</div>
      )}

      {!uploading && uploadedFile && turns.length === 0 && (
        <div className="file-chip" style={{ marginBottom: 8 }}>
          <span>📄</span>
          <span>{uploadedFile.filename}</span>
        </div>
      )}

      {turns.length > 0 && (
        <div className="thread">
          {turns.map((t, i) => (
            <div className="turn" key={i}>
              <div className="turn-question-row">
                <div className="turn-question">
                  {i === 0 && uploadedFile && (
                    <div className="turn-question-file">
                      <span>📄</span>
                      <span>{uploadedFile.filename}</span>
                    </div>
                  )}
                  <div>{t.question}</div>
                </div>
              </div>
              <div className="turn-answer-row">
                <div className="turn-answer-group">
                  <div className="turn-answer">{t.answer}</div>
                  <SourcesButton sources={t.sources} onView={onViewSources} />
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {asking && (
        <div style={{ marginTop: 14, marginBottom: 14 }}>
          <span className="spinner">Thinking…</span>
        </div>
      )}

      {!asking && askError && (
        <div style={{ marginTop: 14, marginBottom: 14 }}>Error: {askError}</div>
      )}

      <div
        className={`row${turns.length > 0 ? " row-panel" : ""}`}
        style={{ marginTop: turns.length > 0 ? 14 : 0 }}
      >
        <input
          type="file"
          accept="application/pdf"
          ref={fileInputRef}
          onChange={handleFileChange}
          disabled={uploading}
          style={{ display: "none" }}
        />
        <button
          type="button"
          className="icon-button"
          title="Upload a PDF"
          onClick={() => fileInputRef.current?.click()}
          disabled={uploading}
        >
          📎
        </button>
        <input
          type="text"
          placeholder="Ask a question about the PDF…"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && ready && ask()}
        />
        <button type="button" title="Ask" onClick={ask} disabled={!ready || asking}>
          ➤
        </button>
      </div>
    </section>
  );
}
