import { useCallback, useEffect, useState } from "react";
import * as api from "./api.js";
import History from "./components/History.jsx";
import ReviewForm from "./components/ReviewForm.jsx";
import ReviewResult from "./components/ReviewResult.jsx";

export default function App() {
  const [providers, setProviders] = useState([]);
  const [history, setHistory] = useState([]);
  const [review, setReview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      const [loadedProviders, loadedHistory] = await Promise.all([api.getProviders(), api.getReviews()]);
      setProviders(loadedProviders);
      setHistory(loadedHistory);
      setError("");
    } catch (e) {
      setError(e.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function submit(request) {
    setBusy(true);
    setError("");
    setReview(null);
    try {
      setReview(await api.createReview(request));
      setHistory(await api.getReviews());
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  async function open(id) {
    setError("");
    try {
      setReview(await api.getReview(id));
    } catch (e) {
      setError(e.message);
    }
  }

  async function remove(item) {
    if (!window.confirm(`Delete the review of ${item.fileName}?`)) return;
    try {
      await api.deleteReview(item.id);
      if (review?.id === item.id) setReview(null);
      setHistory(await api.getReviews());
    } catch (e) {
      setError(e.message);
    }
  }

  return (
    <div className="layout">
      <aside>
        <h1>Code review assistant</h1>
        <ReviewForm providers={providers} busy={busy} onSubmit={submit} />
        <History items={history} current={review?.id} busy={busy} onOpen={open} onDelete={remove} />
      </aside>
      <main aria-live="polite">
        {error && (
          <p className="error">
            {error}{" "}
            {providers.length === 0 && (
              <button type="button" className="link" onClick={load}>
                Try again
              </button>
            )}
          </p>
        )}
        {busy && <p className="muted">Reviewing. This can take a few minutes for a long file.</p>}
        {review && <ReviewResult key={review.id} review={review} />}
        {!error && !busy && !review && <p className="muted">The review will appear here.</p>}
      </main>
    </div>
  );
}
