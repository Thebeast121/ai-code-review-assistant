import { providerName } from "../names.js";

export default function History({ items, current, busy, onOpen, onDelete }) {
  return (
    <section>
      <h2>Past reviews</h2>
      {items.length === 0 && <p className="muted">None yet.</p>}
      <ul className="history">
        {items.map((item) => (
          <li key={item.id}>
            <button
              type="button"
              className="entry"
              aria-current={item.id === current}
              disabled={busy}
              onClick={() => onOpen(item.id)}
            >
              <span className="name">{item.fileName}</span>
              <span className="muted">
                {item.problemCount} problem{item.problemCount === 1 ? "" : "s"}, {providerName(item.provider)},{" "}
                {new Date(item.createdAt).toLocaleDateString()}
              </span>
            </button>
            <button type="button" className="link" aria-label={`Delete ${item.fileName}`} onClick={() => onDelete(item)}>
              Delete
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
