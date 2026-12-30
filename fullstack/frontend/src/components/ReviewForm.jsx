import { useState } from "react";

export default function ReviewForm({ providers, busy, onSubmit }) {
  const [chosen, setChosen] = useState("");
  const [fileName, setFileName] = useState("");
  const [code, setCode] = useState("");

  // Until someone picks a provider, use the first one that has a key.
  const provider = chosen || providers.find((p) => p.configured)?.id || "";
  const noKeys = providers.length > 0 && !providers.some((p) => p.configured);

  function submit(event) {
    event.preventDefault();
    onSubmit({ provider, fileName, code });
  }

  return (
    <form onSubmit={submit}>
      <fieldset>
        <legend>Reviewed by</legend>
        {providers.map((p) => (
          <label key={p.id} className="choice">
            <input
              type="radio"
              name="provider"
              value={p.id}
              checked={provider === p.id}
              disabled={!p.configured}
              onChange={() => setChosen(p.id)}
            />
            {p.label}
            {!p.configured && <span className="muted"> (no API key)</span>}
          </label>
        ))}
      </fieldset>
      {noKeys && <p className="error">Neither service has an API key. Run start.ps1 again and enter one.</p>}

      <label htmlFor="fileName">File name (optional)</label>
      <input
        id="fileName"
        className="code"
        value={fileName}
        maxLength={255}
        placeholder="app.py"
        spellCheck={false}
        onChange={(e) => setFileName(e.target.value)}
      />

      <label htmlFor="code">Code</label>
      <textarea
        id="code"
        className="code"
        rows={14}
        value={code}
        spellCheck={false}
        onChange={(e) => setCode(e.target.value)}
      />

      <button type="submit" disabled={busy || !provider || !code.trim()}>
        {busy ? "Reviewing..." : "Review"}
      </button>
      <p className="muted">Your code is sent to the service you choose.</p>
    </form>
  );
}
