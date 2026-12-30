import { useState } from "react";
import { providerName } from "../names.js";

function CopyButton({ text }) {
  const [label, setLabel] = useState("Copy");

  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setLabel("Copied");
    } catch {
      setLabel("Copy failed");
    }
    setTimeout(() => setLabel("Copy"), 2000);
  }

  return (
    <button type="button" className="secondary" onClick={copy}>
      {label}
    </button>
  );
}

function Problem({ problem }) {
  const severity = problem.severity.toLowerCase();
  return (
    <article className="problem">
      <h3>
        <span className={severity}>{severity[0].toUpperCase() + severity.slice(1)}</span> {problem.title}
      </h3>
      {problem.line && <p className="muted">Line {problem.line}</p>}
      <p className="prose">{problem.explanation}</p>
      <h4>How to fix it</h4>
      <p className="prose">{problem.solution}</p>
    </article>
  );
}

export default function ReviewResult({ review }) {
  const count = review.problems.length;
  return (
    <>
      <h2>{count === 0 ? "No problems found" : `${count} problem${count === 1 ? "" : "s"} found`}</h2>
      <p className="muted">
        {review.fileName}, reviewed by {providerName(review.provider)} ({review.model}) on{" "}
        {new Date(review.createdAt).toLocaleString()}
      </p>
      <p className="prose">{review.summary}</p>

      {review.problems.map((problem, i) => (
        <Problem key={i} problem={problem} />
      ))}

      {count > 0 && (
        <section className="fixed">
          <div className="heading">
            <h3>Full fixed code</h3>
            <CopyButton text={review.fixedCode} />
          </div>
          <p className="muted">Written by AI. Read and test it before you use it.</p>
          <pre>{review.fixedCode}</pre>
        </section>
      )}

      <details>
        <summary>Original code</summary>
        <pre>{review.originalCode}</pre>
      </details>
    </>
  );
}
