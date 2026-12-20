const $ = (id) => document.getElementById(id);
const form = $("notes-form");
const urlInput = $("video-url");
const languageSelect = $("language");
const styleSelect = $("style");
const generateButton = $("generate-btn");
const buttonText = $("button-text");
const errorMessage = $("error-message");
const workspace = $("workspace");
const emptyState = $("empty-state");
const modeLabel = $("mode-label");
let latestResult = null;

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function secondsToClock(value) {
  const total = Math.max(0, Math.floor(Number(value) || 0));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const seconds = total % 60;
  return hours
    ? [hours, minutes, seconds].map((part) => String(part).padStart(2, "0")).join(":")
    : [minutes, seconds].map((part) => String(part).padStart(2, "0")).join(":");
}

function formatDuration(value) {
  const total = Math.max(0, Math.floor(Number(value) || 0));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  return hours ? `${hours}h ${minutes}m` : `${minutes}m ${total % 60}s`;
}

function renderList(id, values, ordered = false) {
  const target = $(id);
  target.replaceChildren();
  (Array.isArray(values) ? values : []).forEach((value) => {
    target.appendChild(node("li", "", String(value)));
  });
  target.hidden = !values || values.length === 0;
}

function renderChapters(chapters, videoId) {
  const target = $("chapters");
  target.replaceChildren();
  if (!Array.isArray(chapters) || chapters.length === 0) {
    target.appendChild(node("p", "empty-copy", "No chapter markers were generated for this video."));
    return;
  }
  chapters.forEach((chapter) => {
    const button = node("button", "chapter-item");
    button.type = "button";
    button.append(
      node("span", "chapter-time", chapter.time || "00:00"),
      node("span", "", chapter.title || "Key section")
    );
    button.addEventListener("click", () => {
      const seconds = Math.max(0, Number(chapter.seconds) || parseTimestamp(chapter.time));
      window.open(
        `https://www.youtube.com/watch?v=${encodeURIComponent(videoId)}&t=${seconds}s`,
        "_blank",
        "noopener,noreferrer"
      );
    });
    target.appendChild(button);
  });
}

function parseTimestamp(value) {
  const parts = String(value || "0").split(":").map(Number);
  if (parts.some((part) => !Number.isFinite(part))) return 0;
  if (parts.length === 3) return parts[0] * 3600 + parts[1] * 60 + parts[2];
  if (parts.length === 2) return parts[0] * 60 + parts[1];
  return parts[0] || 0;
}

function renderTranscript(snippets, videoId) {
  const target = $("transcript-body");
  target.replaceChildren();
  (Array.isArray(snippets) ? snippets : []).forEach((snippet) => {
    const row = node("div", "transcript-line");
    const time = node("button", "transcript-time", secondsToClock(snippet.start));
    time.type = "button";
    time.addEventListener("click", () => {
      window.open(
        `https://www.youtube.com/watch?v=${encodeURIComponent(videoId)}&t=${Math.floor(Number(snippet.start) || 0)}s`,
        "_blank",
        "noopener,noreferrer"
      );
    });
    row.append(time, node("span", "", snippet.text || ""));
    target.appendChild(row);
  });
}

function renderKeywords(values) {
  const target = $("keywords");
  target.replaceChildren();
  (Array.isArray(values) ? values : []).forEach((word) => {
    target.appendChild(node("span", "keyword", String(word)));
  });
  if (!values || values.length === 0) {
    target.appendChild(node("span", "empty-copy", "No keywords yet."));
  }
}

function renderResult(result) {
  latestResult = result;
  const { video, notes, stats } = result;
  $("video-thumb").src = video.thumbnail || "";
  $("video-title").textContent = video.title || "YouTube video";
  $("video-author").textContent = video.author || "YouTube creator";
  $("video-meta").textContent =
    `${formatDuration(video.duration_seconds)} · ${Number(stats.word_count || 0).toLocaleString()} transcript words · ${stats.language || "unknown"}`;
  $("open-video").href = video.url || "#";
  $("summary-text").textContent = notes.summary || "No summary was returned.";

  renderList("key-points", notes.key_points, true);
  renderList("takeaways", notes.takeaways);
  renderList("study-questions", notes.study_questions, true);
  renderList("action-items", notes.action_items);
  $("study-card").hidden = !(notes.study_questions || []).length;
  $("actions-card").hidden = !(notes.action_items || []).length;
  renderChapters(notes.chapters, video.id);
  renderKeywords(notes.keywords);
  renderTranscript(result.transcript || [], video.id);

  const notice = $("mode-notice");
  const messages = [`Generated with ${result.mode || "local notes"}.`];
  if (result.warning) messages.push(`AI note: ${result.warning}`);
  if (stats.auto_generated) messages.push("The source captions are auto-generated by YouTube.");
  if (stats.was_clipped_for_ai) messages.push("The transcript was long, so only its first section was sent to the AI summarizer.");
  notice.textContent = messages.join(" ");
  notice.classList.add("visible");

  workspace.hidden = false;
  emptyState.hidden = true;
  workspace.scrollIntoView({ behavior: "smooth", block: "start" });
  modeLabel.textContent = result.mode || "Ready";
}

function setLoading(isLoading) {
  generateButton.disabled = isLoading;
  buttonText.textContent = isLoading ? "Working on it…" : "Generate notes";
  const icon = generateButton.querySelector("svg");
  if (icon) icon.style.display = isLoading ? "none" : "block";
  modeLabel.textContent = isLoading ? "Reading video captions" : "Ready to take notes";
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  errorMessage.hidden = true;
  errorMessage.textContent = "";
  const url = urlInput.value.trim();
  if (!url) return;

  setLoading(true);
  try {
    const response = await fetch("/api/notes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url,
        language: languageSelect.value,
        style: styleSelect.value
      })
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.detail || "Could not generate notes. Please try again.");
    renderResult(payload);
  } catch (error) {
    errorMessage.textContent = error.message || "Could not generate notes. Please try again.";
    errorMessage.hidden = false;
  } finally {
    setLoading(false);
  }
});

$("transcript-toggle").addEventListener("click", (event) => {
  const body = $("transcript-body");
  const opening = body.hidden;
  body.hidden = !opening;
  event.currentTarget.textContent = opening ? "Hide" : "Show";
  event.currentTarget.setAttribute("aria-expanded", String(opening));
});

function buildMarkdown(result) {
  const { video, notes, stats } = result;
  const lines = [
    `# ${video.title || "YouTube notes"}`,
    "",
    `**Channel:** ${video.author || "Unknown"}`,
    `**Video:** ${video.url || ""}`,
    `**Duration:** ${formatDuration(video.duration_seconds)}`,
    `**Notes mode:** ${result.mode || "Local notes"}`,
    "",
    "## Summary",
    notes.summary || "",
    "",
    "## Key points",
    ...(notes.key_points || []).map((item) => `- ${item}`),
    "",
    "## Key takeaways",
    ...(notes.takeaways || []).map((item) => `- ${item}`),
    "",
    "## Chapters",
    ...(notes.chapters || []).map((item) => `- **${item.time}** — ${item.title}`)
  ];
  if ((notes.action_items || []).length) lines.push("", "## Action items", ...notes.action_items.map((item) => `- ${item}`));
  if ((notes.study_questions || []).length) lines.push("", "## Study questions", ...notes.study_questions.map((item) => `- ${item}`));
  if ((notes.keywords || []).length) lines.push("", "## Keywords", notes.keywords.join(", "));
  lines.push("", "---", `Generated by YouTube Smart Notes · Transcript language: ${stats.language || "unknown"}`);
  return lines.join("\n");
}

$("copy-btn").addEventListener("click", async (event) => {
  if (!latestResult) return;
  try {
    await navigator.clipboard.writeText(buildMarkdown(latestResult));
    const button = event.currentTarget;
    const original = button.textContent;
    button.textContent = "Copied!";
    setTimeout(() => { button.textContent = original; }, 1500);
  } catch {
    errorMessage.textContent = "Clipboard access was blocked by your browser. Use Download .md instead.";
    errorMessage.hidden = false;
  }
});

$("download-btn").addEventListener("click", () => {
  if (!latestResult) return;
  const blob = new Blob([buildMarkdown(latestResult)], { type: "text/markdown;charset=utf-8" });
  const objectUrl = URL.createObjectURL(blob);
  const anchor = node("a");
  anchor.href = objectUrl;
  anchor.download = "youtube-smart-notes.md";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(objectUrl);
});
