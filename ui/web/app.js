"use strict";
/* PageProof web app: talks to the FastAPI server that serves it. No build step, no external requests. */
const API = "/api/v1";
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => {
  const node = Object.assign(document.createElement(tag), props);
  for (const k of kids) node.append(k);
  return node;
};
const fmtS = (s) => (s == null ? "" : s < 10 ? `${s.toFixed(1)} s` : `${Math.round(s)} s`);
let turnCount = 0;
let busy = false;

/* ---------- key and requests ---------- */
// A link like http://localhost:8000/app/#key=... stores the key and removes it from the address bar (a fragment is never sent to the server).
const fromHash = new URLSearchParams(location.hash.slice(1)).get("key");
if (fromHash) { localStorage.setItem("pageproof.key", fromHash); history.replaceState(null, "", location.pathname + location.search); }
const getKey = () => localStorage.getItem("pageproof.key") || "";
const headers = (extra = {}) => ({ "X-API-Key": getKey(), ...extra });

async function api(path, options = {}) {
  const res = await fetch(API + path, { ...options, headers: headers(options.headers) });
  if (res.status === 401 || res.status === 503 && !getKey()) { showKeyNotice(); throw new Error("API key needed"); }
  if (!res.ok) {
    let detail = res.statusText;
    try { detail = (await res.json()).detail || detail; } catch { /* keep the status text */ }
    throw new Error(detail);
  }
  return res.json();
}

function showKeyNotice(message) {
  $("key-notice").hidden = false;
  setStatus(message || "API key needed", "error");
  $("key-input").focus();
}

/* ---------- status, info, speed panel ---------- */
function setStatus(text, state) {
  const s = $("status");
  s.textContent = text;
  s.dataset.state = state || "";
}

async function refreshInfo() {
  try {
    const info = await api("/info");
    $("key-notice").hidden = true;
    const health = await fetch("/health").then((r) => r.json()).catch(() => ({}));
    setStatus(health.models_loaded ? `Ready, model ${info.model}` : "Loading models, the first answer may take a moment", health.models_loaded ? "ready" : "");
    $("max-mb").textContent = info.uploads.max_mb;
    $("library-info").textContent = info.library.chunks
      ? `${info.library.chunks.toLocaleString("en")} text passages from the tender library are indexed.`
      : "No tender library is indexed on this server.";
    renderStats(info);
    return info;
  } catch (e) {
    if (e.message !== "API key needed") setStatus("Server not reachable", "error");
    return null;
  }
}

function renderStats(info) {
  const body = $("stats-body");
  const l = info.latency || {};
  const c = info.cache || {};
  const rows = ["search", "rerank", "llm", "total"].filter((k) => l[k]);
  const label = { search: "Search", rerank: "Rerank", llm: "Answer model", total: "Whole answer" };
  body.replaceChildren();
  if (!rows.length && !l.cached_total) {
    body.append(el("p", { className: "muted", textContent: "Ask a question to see timings." }));
  } else {
    const table = el("table");
    table.append(el("tr", {}, el("th", { textContent: "Stage", scope: "col" }), el("th", { textContent: "Median", scope: "col" }), el("th", { textContent: "Slowest 5%", scope: "col" })));
    for (const k of rows) table.append(el("tr", {}, el("td", { textContent: label[k] }), el("td", { textContent: fmtS(l[k].p50) }), el("td", { textContent: fmtS(l[k].p95) })));
    if (l.cached_total) table.append(el("tr", {}, el("td", { textContent: "From cache" }), el("td", { textContent: `${(l.cached_total.p50 * 1000).toFixed(0)} ms` }), el("td", { textContent: `${(l.cached_total.p95 * 1000).toFixed(0)} ms` })));
    body.append(table);
  }
  const rate = c.hit_rate == null ? "no repeats yet" : `${Math.round(c.hit_rate * 100)}% of questions`;
  body.append(el("p", { className: "muted", textContent: `Answer cache: ${c.entries || 0} stored, ${rate}. Running now: ${l.active || 0}, waiting: ${l.waiting || 0}.` }));
  const clear = el("button", { className: "link-btn", type: "button", textContent: "Empty the cache" });
  clear.addEventListener("click", async () => { await api("/cache/clear", { method: "POST" }); refreshInfo(); });
  body.append(clear);
}

/* ---------- documents ---------- */
async function loadDocuments() {
  const box = $("docs");
  try {
    const { documents } = await api("/documents");
    box.replaceChildren();
    if (!documents.length) {
      box.append(el("p", { className: "empty-line", textContent: "No documents yet. Add a file above to ask about it." }));
      return;
    }
    const list = el("ul", { className: "doclist" });
    for (const d of documents) {
      const del = el("button", { className: "link-btn", type: "button", textContent: "Delete" });
      let timer;
      del.addEventListener("click", async () => {
        if (del.dataset.armed !== "true") {
          del.dataset.armed = "true"; del.textContent = "Confirm delete";
          timer = setTimeout(() => { del.dataset.armed = "false"; del.textContent = "Delete"; }, 4000);
          return;
        }
        clearTimeout(timer);
        try { await api(`/documents/${d.id}`, { method: "DELETE" }); } catch (e) { setStatus(e.message, "error"); }
        loadDocuments(); refreshInfo();
      });
      list.append(el("li", { className: "doc" },
        el("div", {}, el("div", { className: "doc-name", textContent: d.name }), el("div", { className: "doc-meta", textContent: `${d.pages} ${d.pages === 1 ? "page" : "pages"}, ${d.chunks} passages` })),
        del));
    }
    box.append(list);
  } catch (e) {
    box.replaceChildren(el("p", { className: "empty-line", textContent: e.message === "API key needed" ? "Enter the API key to see your documents." : `Could not load documents: ${e.message}` }));
  }
}

function addJob(name) {
  const bar = el("progress", { max: 1, value: 0 });
  const stage = el("span", { className: "job-stage muted", textContent: "uploading" });
  const li = el("li", { className: "job" }, el("span", { className: "job-name", textContent: name }), bar, stage);
  $("jobs").append(li);
  return {
    set(p, text) { bar.value = p; if (text) stage.textContent = text; },
    fail(text) { li.dataset.state = "failed"; stage.textContent = text; bar.hidden = true; setTimeout(() => li.remove(), 8000); },
    done() { li.remove(); },
  };
}

function uploadFile(file) {
  const job = addJob(file.name);
  const xhr = new XMLHttpRequest();
  xhr.open("POST", `${API}/documents?filename=${encodeURIComponent(file.name)}`);
  xhr.setRequestHeader("X-API-Key", getKey());
  xhr.setRequestHeader("Content-Type", "application/octet-stream");
  xhr.upload.onprogress = (e) => e.lengthComputable && job.set(0.2 * (e.loaded / e.total), "uploading");
  xhr.onerror = () => job.fail("Upload failed: server not reachable");
  xhr.onload = () => {
    let body = {};
    try { body = JSON.parse(xhr.responseText); } catch { /* not JSON */ }
    if (xhr.status === 401) { job.fail("API key needed"); showKeyNotice(); return; }
    if (xhr.status !== 202) { job.fail(body.detail || `Upload failed (${xhr.status})`); return; }
    poll(body.id, job);
  };
  xhr.send(file);
}

async function poll(id, job) {
  for (;;) {
    await new Promise((r) => setTimeout(r, 800));
    let j;
    try { j = await api(`/documents/jobs/${id}`); } catch (e) { job.fail(e.message); return; }
    job.set(Math.max(0.2, j.progress), j.stage);
    if (j.status === "ready") { job.done(); loadDocuments(); refreshInfo(); setStatus(`${j.filename} is ready`, "ready"); return; }
    if (j.status === "failed") { job.fail(j.error || "Failed"); return; }
  }
}

function setupUploads() {
  const drop = $("drop"), input = $("file-input");
  input.addEventListener("change", () => { [...input.files].forEach(uploadFile); input.value = ""; });
  for (const ev of ["dragenter", "dragover"]) drop.addEventListener(ev, (e) => { e.preventDefault(); drop.dataset.over = "true"; });
  for (const ev of ["dragleave", "drop"]) drop.addEventListener(ev, (e) => { e.preventDefault(); drop.dataset.over = "false"; });
  drop.addEventListener("drop", (e) => [...e.dataTransfer.files].forEach(uploadFile));
}

/* ---------- conversation ---------- */
const CITE = /\[([^\[\]]+?):p(\d+)(?:-(\d+))?\]/g;

// Two tenders often hold a file with the same name: take the one whose tender id was named last before the link.
function proofFor(citations, label, before) {
  const named = (c) => (c.tender_id ? before.lastIndexOf(c.tender_id) : -1);
  return citations.filter((c) => c.label === label && c.rel_path).sort((a, b) => named(b) - named(a))[0];
}

function renderAnswer(box, text, cards, citations = []) {
  box.replaceChildren();
  let last = 0;
  for (const m of text.matchAll(CITE)) {
    box.append(text.slice(last, m.index));
    const page = Number(m[2]);
    const chip = el("button", { className: "cite", type: "button", textContent: `${m[1]}, page ${page}` });
    const proof = proofFor(citations, m[0].slice(1, -1), text.slice(0, m.index));
    if (proof) chip.title = proof.quote ? `Open the page with this marked: ${proof.quote}` : "Open the page";
    chip.addEventListener("click", () => {
      if (proof) { openSource({ ...proof, file: m[1] }, page, proof.quote); return; }
      const target = cards.find((c) => c.dataset.file === m[1].trim() && Number(c.dataset.start) <= page && page <= Number(c.dataset.end)) || cards.find((c) => c.dataset.file === m[1].trim());
      if (!target) return;
      target.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
      target.dataset.flash = "true"; setTimeout(() => delete target.dataset.flash, 1600);
    });
    box.append(chip);
    last = m.index + m[0].length;
  }
  box.append(text.slice(last));
}

async function openSource(s, page, quote) {
  const tab = window.open("", "_blank");
  try {
    const query = new URLSearchParams({ collection: s.collection, rel_path: s.rel_path });
    if (quote && page) { query.set("quote", quote.slice(0, 2500)); query.set("page", page); query.set("page_end", s.page_end || page); }
    const res = await fetch(`${API}/source?${query}`, { headers: headers() });
    if (!res.ok) throw new Error("File not found");
    const marked = Number(res.headers.get("X-Highlight-Page"));
    if (quote && !marked) setStatus("The page opened, but the passage could not be marked on it", "");
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    if (s.file.toLowerCase().endsWith(".pdf") && tab) { tab.location = `${url}#page=${marked || page || 1}`; return; }
    tab?.close();
    el("a", { href: url, download: s.file }).click();
  } catch (e) { tab?.close(); setStatus(e.message, "error"); }
}

function proofNote(data) {
  const quote = (data.citations || []).find((c) => c.quote)?.quote;
  const note = el("div", { className: "proof" }, el("strong", { textContent: data.verified ? "Quote found in the source" : "Quote not found, please read the source" }));
  note.dataset.ok = data.verified;
  if (quote) note.append(el("q", { textContent: quote }));
  return note;
}

function sourceCard(s) {
  const pages = s.page_start == null ? "" : s.page_end && s.page_end !== s.page_start ? `pages ${s.page_start} to ${s.page_end}` : `page ${s.page_start}`;
  const card = el("article", { className: "card", id: "" });
  Object.assign(card.dataset, { file: s.file, start: s.page_start ?? 0, end: s.page_end ?? s.page_start ?? 0 });
  const text = el("p", { className: "card-text", textContent: s.text });
  const more = el("button", { className: "link-btn", type: "button", textContent: "Show the passage" });
  more.addEventListener("click", () => { const open = card.dataset.open !== "true"; card.dataset.open = open; more.textContent = open ? "Hide the passage" : "Show the passage"; });
  const actions = el("div", { className: "card-actions" }, more);
  if (s.rel_path && s.collection) {
    const open = el("button", { className: "btn btn--quiet btn--small", type: "button", textContent: s.file.toLowerCase().endsWith(".pdf") ? "Open the page" : "Download" });
    open.addEventListener("click", () => openSource(s, s.page_start, s.text));
    actions.prepend(open);
  }
  card.append(
    pages ? el("span", { className: "tab", textContent: pages.replace("pages ", "p. ").replace("page ", "p. ") }) : "",
    el("div", { className: "card-file", textContent: s.file }),
    s.title && s.title !== s.file ? el("div", { className: "card-sub", textContent: s.title }) : "",
    text, actions);
  return card;
}

function parseSSE(buffer, onEvent) {
  let idx;
  while ((idx = buffer.indexOf("\n\n")) >= 0) {
    const block = buffer.slice(0, idx); buffer = buffer.slice(idx + 2);
    let name = "message", data = "";
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) name = line.slice(6).trim();
      else if (line.startsWith("data:")) data += line.slice(5).trim();
    }
    if (data) onEvent(name, JSON.parse(data));
  }
  return buffer;
}

async function ask(question) {
  if (busy) return;
  busy = true; $("send").disabled = true; $("send").setAttribute("aria-busy", "true");
  $("intro")?.remove();
  const scope = document.querySelector('input[name="scope"]:checked').value;
  const turn = el("section", { className: "turn" });
  turn.setAttribute("aria-label", `Question ${++turnCount}`);
  const answer = el("div", { className: "answer", textContent: "Searching the documents", role: "status" });
  answer.dataset.state = "waiting";
  const meta = el("div", { className: "meta" });
  const sourcesBox = el("div", { className: "sources" });
  turn.append(el("h2", { className: "question", textContent: question }), answer, meta, sourcesBox);
  $("thread").append(turn);
  turn.scrollIntoView({ behavior: "smooth", block: "start" });

  let cards = [], text = "";
  try {
    const res = await fetch(`${API}/chat/stream`, { method: "POST", headers: headers({ "Content-Type": "application/json" }),
      body: JSON.stringify({ query: question, top_k: 5, scope }) });
    if (res.status === 401) { showKeyNotice(); throw new Error("API key needed"); }
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText);
    const reader = res.body.getReader(), decoder = new TextDecoder();
    let buffer = "";
    const handle = (name, data) => {
      if (name === "sources") {
        sourcesBox.replaceChildren(el("h3", { className: "sources-h", textContent: data.sources.length ? "Sources" : "No sources found" }));
        const grid = el("div", { className: "cards" });
        cards = data.sources.map(sourceCard);
        grid.append(...cards);
        if (cards.length) sourcesBox.append(grid);
        if (!text) answer.textContent = "Reading the passages and checking the answer";
      } else if (name === "token") {
        text += data.text;
        answer.dataset.state = "";
        renderAnswer(answer, text, cards);
        answer.append(el("span", { className: "cursor", ariaHidden: "true" }));
      } else if (name === "done") {
        answer.querySelector(".cursor")?.remove();
        text = data.text ?? text;                       // the final text carries the checked citations
        renderAnswer(answer, text, cards, data.citations);
        if (!data.refused && data.verified != null) answer.append(proofNote(data));
        if (data.refused) {
          answer.dataset.state = "refused";
          answer.append(el("p", { className: "refusal-note", textContent: data.reason === "outcome" ? "Tender documents are written before the contract is awarded, so they do not say how the tender ended." : data.reason === "model" ? "The model found nothing in the passages below that answers this." : "The best passages were too weak to answer from. Try another wording, or add the document." }));
        }
        const t = data.timings || {};
        meta.append(el("span", { textContent: data.cached ? `From cache, ${Math.round((t.total || 0) * 1000)} ms` : `Answered in ${fmtS(t.total)}` }));
        if (!data.cached && t.search != null) meta.append(el("span", { textContent: `Search ${fmtS(t.search)}, rerank ${fmtS(t.rerank)}` }));
      } else if (name === "error") {
        throw new Error(data.detail);
      }
    };
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer = parseSSE(buffer + decoder.decode(value, { stream: true }), handle);
    }
  } catch (e) {
    answer.dataset.state = "error";
    answer.textContent = `This question could not be answered: ${e.message}`;
  } finally {
    busy = false; $("send").disabled = false; $("send").removeAttribute("aria-busy");
    refreshInfo();
  }
}

/* ---------- start ---------- */
function setup() {
  const params = new URLSearchParams(location.search);
  const scope = params.get("scope");
  if (["library", "uploads", "all"].includes(scope)) $(`scope-${scope}`).checked = true;      // state lives in the URL
  document.querySelectorAll('input[name="scope"]').forEach((r) => r.addEventListener("change", () => {
    const u = new URL(location); u.searchParams.set("scope", r.value); history.replaceState(null, "", u);
  }));
  const side = $("side-details");
  side.open = matchMedia("(min-width: 60rem)").matches;

  const q = $("question");
  const grow = () => { q.style.height = "auto"; q.style.height = `${Math.min(q.scrollHeight, 144)}px`; };
  q.addEventListener("input", grow);
  q.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("composer").requestSubmit(); } });
  $("composer").addEventListener("submit", (e) => {
    e.preventDefault();
    const text = q.value.trim();
    if (!text) return;
    q.value = ""; grow(); ask(text);
  });
  document.querySelectorAll("#examples .chip").forEach((c) => c.addEventListener("click", () => { q.value = c.textContent; grow(); q.focus(); }));

  $("key-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    localStorage.setItem("pageproof.key", $("key-input").value.trim());
    $("key-input").value = "";
    if (await refreshInfo()) loadDocuments();
  });
  $("key-btn").addEventListener("click", () => { $("key-notice").hidden = false; $("key-input").focus(); });
  $("stats").addEventListener("toggle", () => $("stats").open && refreshInfo());

  setupUploads();
  refreshInfo().then((info) => (info ? loadDocuments() : $("docs").replaceChildren()));
  setInterval(() => { if (!document.hidden) refreshInfo(); }, 15000);
}
setup();
