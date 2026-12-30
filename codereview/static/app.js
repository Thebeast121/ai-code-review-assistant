"use strict";

const $ = (id) => document.getElementById(id);
const FIELDS = ["mode", "folder", "base", "name", "code", "focus", "effort"];

// Text always goes in through textContent, so reviewed code can never run as HTML.
function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function show(...nodes) {
  $("result").replaceChildren(...nodes);
}

function updateMode() {
  for (const node of document.querySelectorAll("[data-modes]")) {
    node.hidden = !node.dataset.modes.split(" ").includes($("mode").value);
  }
}

// Splits prose from ``` fenced code.
function formatted(text) {
  return text.split(/^[ \t]*```.*$/m)
    .map((part, i) => ({ code: i % 2 === 1, text: part.replace(/^\n+|\s+$/g, "") }))
    .filter((part) => part.text)
    .map((part) => el(part.code ? "pre" : "p", part.code ? "" : "prose", part.text));
}

function fileList(title, items, describe) {
  const list = el("ul", "files");
  for (const item of items) list.append(el("li", "", describe(item)));
  return [el("h4", "", title), list];
}

function findingView(finding) {
  const box = el("article", "finding");
  const heading = el("h3");
  const severity = finding.severity[0].toUpperCase() + finding.severity.slice(1);
  heading.append(el("span", `severity ${finding.severity}`, severity), ` ${finding.title}`);
  const where = finding.line ? `${finding.file}:${finding.line}` : finding.file;
  box.append(heading, el("p", "where", `${where} (${finding.category})`), ...formatted(finding.explanation));
  if (finding.suggestion.trim()) {
    box.append(el("h4", "", "Suggested fix"), ...formatted(finding.suggestion));
  }
  return box;
}

function copyButton(markdown) {
  const button = el("button", "secondary", "Copy as Markdown");
  button.type = "button";
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(markdown);
      button.textContent = "Copied";
    } catch {
      button.textContent = "Copy failed";
    }
    setTimeout(() => { button.textContent = "Copy as Markdown"; }, 2000);
  });
  return button;
}

function showReview(data) {
  const head = el("div", "head");
  head.append(el("h2", "", data.counts[0].toUpperCase() + data.counts.slice(1)), copyButton(data.markdown));
  const nodes = [head, el("p", "summary", data.summary), ...data.findings.map(findingView)];
  if (data.skipped.length) {
    nodes.push(...fileList("Not reviewed", data.skipped, (s) => `${s.file}: ${s.reason}`));
  }
  nodes.push(el("p", "footer", data.footer));
  show(...nodes);
}

function showPreview(data) {
  const nodes = [el("h2", "", `${data.files.length} file(s) would be sent`)];
  if (data.files.length) {
    nodes.push(...fileList("Sent", data.files, (f) => `${f.file} (${f.characters.toLocaleString()} characters)`));
  }
  if (data.skipped.length) {
    nodes.push(...fileList("Left out", data.skipped, (s) => `${s.file}: ${s.reason}`));
  }
  show(...nodes);
}

async function send(url, render, waiting) {
  const body = Object.fromEntries(FIELDS.map((id) => [id, $(id).value]));
  const buttons = [$("run"), $("preview")];
  buttons.forEach((b) => { b.disabled = true; });
  const started = Date.now();
  const status = el("p", "empty", waiting);
  show(status);
  const timer = setInterval(() => {
    status.textContent = `${waiting} ${Math.round((Date.now() - started) / 1000)}s`;
  }, 1000);
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({ error: `The server returned an error (${response.status}).` }));
    if (response.ok) render(data);
    else show(el("p", "error", data.error));
  } catch {
    show(el("p", "error", "Could not reach the review server. Check that it is still running."));
  } finally {
    clearInterval(timer);
    buttons.forEach((b) => { b.disabled = false; });
  }
}

$("mode").addEventListener("change", updateMode);
$("form").addEventListener("submit", (event) => {
  event.preventDefault();
  send("/api/review", showReview, "Reviewing...");
});
$("preview").addEventListener("click", () => send("/api/preview", showPreview, "Listing files..."));
updateMode();
