export default function SourcesButton({ sources, onView }) {
  if (!sources || sources.length === 0) return null;
  return (
    <button type="button" className="sources-button" onClick={() => onView(sources)}>
      📚 Sources ({sources.length})
    </button>
  );
}
