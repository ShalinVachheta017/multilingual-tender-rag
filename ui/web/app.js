"use strict";
/* PageProof web app: talks to the FastAPI server that serves it. No build step, no requests to other sites.
   Views live in the address: #/ (ask all tenders), #/tender/<id>, #/documents (uploads). */
const API = "/api/v1";
const $ = (id) => document.getElementById(id);
/** Build an element. All text goes in as text, never as HTML: documents and file names are untrusted. */
const el = (tag, props = {}, ...kids) => {
  const { data, on, attrs, ...rest } = props;
  const node = Object.assign(document.createElement(tag), rest);
  Object.assign(node.dataset, data);
  for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, v);
  for (const [k, fn] of Object.entries(on || {})) node.addEventListener(k, fn);
  node.append(...kids.filter((k) => k != null && k !== false));
  return node;
};
const button = (text, onclick, className = "link") => el("button", { type: "button", className, textContent: text, on: { click: onclick } });
const wide = matchMedia("(min-width: 68rem)");
const seconds = (s) => `${s < 10 ? s.toFixed(1) : Math.round(s)} s`;

/* ---------- access key and requests ---------- */
// A link like http://localhost:8000/app/#key=... stores the key and removes it from the address (this part is never sent to the server).
const linked = new URLSearchParams(location.hash.slice(1)).get("key");
if (linked) { localStorage.setItem("pageproof.key", linked); history.replaceState(null, "", `${location.pathname}#/`); }
const headers = (extra = {}) => ({ "X-API-Key": localStorage.getItem("pageproof.key") || "", ...extra });

async function call(path, options = {}) {
  let res;
  try { res = await fetch(API + path, { ...options, headers: headers(options.headers) }); }
  catch (e) { if (e.name === "AbortError") throw e; throw new Error("PageProof is not running. Start it and try again."); }
  if (res.ok) return res;
  const detail = (await res.json().catch(() => ({}))).detail;
  if (res.status === 401 || /API_KEY is not set/.test(detail || "")) {
    openSettings(res.status === 401 && localStorage.getItem("pageproof.key") ? "This key was not accepted. Please check it." : "Enter the access key to start. The person who runs PageProof has it.");
    throw new Error("An access key is needed.");
  }
  throw new Error(res.status === 429 ? "Too many requests at once. Wait a moment and try again." : typeof detail === "string" ? detail : `The server answered with error ${res.status}.`);
}
const api = async (path, options) => (await call(path, options)).json();

/* ---------- server state and settings ---------- */
let info = null;
function banner(text, bad = false) {
  $("banner").hidden = !text; $("banner").textContent = text || "";
  if (bad) $("banner").dataset.bad = ""; else delete $("banner").dataset.bad;
}

async function checkServer() {
  try {
    const health = await fetch("/health").then((r) => r.json());
    const missing = (health.failed_to_load || []).filter((m) => m === "embedder" || m === "reranker");
    if (health.status !== "healthy") banner("The document database is not running, so questions cannot be answered right now.", true);
    else if (!health.models_loaded) banner("PageProof is starting. Questions can be answered in about a minute.");
    else if (missing.length) banner("A search model could not be loaded, so answers may be missing or weaker. Restart PageProof.", true);
    else banner(health.points ? "" : "There is no tender library yet. You can add your own files under My documents.");
    return health.models_loaded === true;
  } catch { banner("PageProof is not running. Start it, this page will reconnect by itself.", true); return false; }
}
async function watchServer() {
  const ready = await checkServer();
  setTimeout(watchServer, document.hidden || ready ? 30000 : 4000);
}

function openSettings(note) {
  if (note) $("key-note").textContent = note;
  if (!$("settings").open) $("settings").showModal();
  $("key-input").focus();
}

async function showTech() {
  try { info = await api("/info"); } catch (e) { $("tech").replaceChildren(el("p", { className: "muted", textContent: e.message })); return; }
  const l = info.latency || {}, names = { search: "Search", rerank: "Sort by relevance", llm: "Write and check the answer", total: "Whole answer", cached_total: "Repeated question" };
  const cell = (tag, text) => el(tag, { textContent: text });
  const rows = [["Answer model", info.model || "Switched off"], ["Text passages, tenders", info.library.chunks.toLocaleString("en")], ["Text passages, my documents", info.uploads.chunks.toLocaleString("en")],
    ...Object.keys(names).filter((k) => l[k]).map((k) => [`${names[k]}, typical time`, l[k].p50 < 0.1 ? `${Math.round(l[k].p50 * 1000)} ms` : seconds(l[k].p50)]),
    ["Stored answers", String(info.cache?.entries || 0)]];
  $("tech").replaceChildren(el("table", {}, el("tbody", {}, ...rows.map(([a, b]) => el("tr", {}, cell("td", a), cell("td", b))))),
    button("Forget stored answers", async () => { await api("/cache/clear", { method: "POST" }); showTech(); }));
}

/* ---------- the document beside the answer ---------- */
const shown = { doc: null, page: 1, pages: 1, url: "", request: null };

async function openDocument(doc, page = 1, quote = "", pageEnd = 0) {
  if (!/\.pdf$/i.test(doc.rel_path)) { openFile(doc); return; }
  shown.request?.abort();
  const request = shown.request = new AbortController();
  if (shown.doc?.rel_path !== doc.rel_path) shown.pages = 0;
  shown.doc = doc; shown.page = page || 1;
  if ($("viewer").hidden) { shown.opener = document.activeElement; $("viewer").hidden = false; if (!wide.matches) $("viewer-close").focus(); }   // on a small screen it covers the page
  $("viewer-file").textContent = doc.rel_path.split("/").pop(); $("viewer-file").title = doc.rel_path;
  $("viewer-note").textContent = "Loading the page";
  $("page-prev").disabled = $("page-next").disabled = true;
  try {
    const query = new URLSearchParams({ collection: doc.collection, rel_path: doc.rel_path, page: shown.page });
    if (quote) { query.set("quote", quote.slice(0, 2500)); query.set("page_end", pageEnd || shown.page); }
    const res = await call(`/page?${query}`, { signal: request.signal });
    const blob = await res.blob();
    if (request.signal.aborted) return;
    URL.revokeObjectURL(shown.url);
    shown.url = URL.createObjectURL(blob);
    shown.page = Number(res.headers.get("X-Page")); shown.pages = Number(res.headers.get("X-Pages"));
    const top = res.headers.get("X-Highlight-Top"), body = $("viewer-body");
    const img = el("img", { src: shown.url, alt: `Page ${shown.page} of ${$("viewer-file").textContent}` });
    body.replaceChildren(img);
    await img.decode().catch(() => {});
    body.scrollTop = top ? Math.max(0, Number(top) * img.clientHeight - body.clientHeight / 3) : 0;
    if (quote && top) exactPage(doc.rel_path, quote, shown.page);
    $("viewer-note").textContent = !quote ? "" : top ? "The passage is marked in yellow" : "The passage could not be marked. It should be on this page.";
  } catch (e) {
    if (e.name === "AbortError") return;
    $("viewer-note").textContent = "";
    $("viewer-body").replaceChildren(el("p", { textContent: e.message }));
  }
  $("page-count").textContent = shown.pages ? `Page ${shown.page} of ${shown.pages}` : "";
  $("page-prev").disabled = shown.page <= 1; $("page-next").disabled = shown.page >= shown.pages;
}
function closeDocument() {
  shown.request?.abort(); shown.doc = null; $("viewer").hidden = true; $("viewer-body").replaceChildren();
  if (shown.opener?.isConnected && !wide.matches) shown.opener.focus();
  shown.opener = null;
}
/** The original file: a PDF opens in a new tab, anything else is downloaded. */
async function openFile(doc, page = 1) {
  const pdf = /\.pdf$/i.test(doc.rel_path), tab = pdf ? window.open("", "_blank") : null;
  try {
    const url = URL.createObjectURL(await (await call(`/source?${new URLSearchParams({ collection: doc.collection, rel_path: doc.rel_path })}`)).blob());
    if (tab) tab.location = `${url}#page=${page}`; else el("a", { href: url, download: doc.rel_path.split("/").pop() }).click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  } catch (e) { tab?.close(); banner(e.message, true); }
}

/* ---------- asking ---------- */
const threads = new Map();          // one conversation per tender, one for all tenders, one for my documents; kept until the page is closed
let busy = false;
const CITE = /\s*\[([^\[\]]+?):p(\d+)(?:-(\d+))?\]|\s*\[(Ausschreibungsdaten) \d+\]|\s*\[([^\[\]]+\.(?:docx?|docm|xlsx?|xlsm|x83))\]/gi;

// Two tenders often hold a file with the same name: take the one whose tender id was named last before the link.
function proofFor(citations, label, before) {
  const named = (c) => (c.tender_id ? before.lastIndexOf(c.tender_id) : -1);
  return citations.filter((c) => c.label === label && c.rel_path).sort((a, b) => named(b) - named(a))[0];
}

const pageLabel = (from, to) => (to > from ? `Page ${from}–${to}` : `Page ${from}`);
/** A passage can run over two pages. The viewer finds the page that really holds the line, so the answer then names that one. */
function exactPage(relPath, quote, page) {
  document.querySelectorAll(".cite[data-quote], .proof-place").forEach((n) => { if (n.dataset.file === relPath && n.dataset.quote === quote) n.textContent = n.dataset.before ? `${n.dataset.before}, page ${page}` : `Page ${page}`; });
}

function answerText(text, citations) {
  const box = el("p", { className: "answer-text" });
  const isTender = new Set(citations.map((c) => c.tender_id)), known = (id) => isTender.has(id) || tenders?.some((t) => t.id === id);
  const withLinks = (part) => part.split(/\b(\d{8})\b/).map((s, i) => (i % 2 && known(s) ? el("a", { href: `#/tender/${s}`, textContent: s }) : s));
  let last = 0;
  for (const m of text.matchAll(CITE)) {
    box.append(...withLinks(text.slice(last, m.index)), " ");
    const label = m[0].trim().slice(1, -1), c = proofFor(citations, label, text.slice(0, m.index));
    if (m[4]) box.append(el("span", { className: "cite", textContent: "Tender notice" }));
    else if (c) box.append(el("button", { type: "button", className: "cite", data: { file: c.rel_path, quote: c.quote || "" }, textContent: m[2] ? pageLabel(c.page_start, c.page_end) : "Open file", title: m[1] || m[5], on: { click: () => openDocument(c, c.page_start || 1, c.quote, c.page_end) } }));
    else box.append(el("span", { className: "cite", textContent: m[2] ? `${m[1]}, page ${m[2]}` : label }));
    last = m.index + m[0].length;
  }
  box.append(...withLinks(text.slice(last)));
  return box;
}

function place(c, how) {
  const before = `${how} ${c.rel_path.split("/").pop()}`;
  return el("p", { className: "muted proof-place", data: c.page_start ? { file: c.rel_path, quote: c.quote, before } : {}, textContent: c.page_start ? `${before}, ${pageLabel(c.page_start, c.page_end).replace("P", "p")}` : before });
}

function proof(data) {
  if (data.reason === "table") return el("p", { className: "muted", textContent: "Read from the tender list and the stored dates by the program, not written by the language model." });
  const box = el("div", { className: "proof" });
  const quoted = data.citations.filter((c) => c.quote);
  if (!data.verified) box.append(el("p", { className: "proof-none", textContent: ["no_model", "model_down"].includes(data.reason) ? "Not an answer: the closest lines the search found. Please read the page." : "No exact proof found. Please read the source before you rely on this." }));
  for (const c of quoted.slice(0, 3)) {
    box.append(el("q", { lang: "de" }, el(data.verified ? "mark" : "span", { textContent: c.quote.replace(/[.\s]{4,}/g, " … ") })),
      c.rel_path ? place(c, data.verified ? "Word for word in" : "Closest passage in") : el("p", { className: "muted", textContent: "From the tender notice" }));
  }
  return box;
}

function otherPlaces(sources) {
  const list = sources.filter((s) => s.rel_path && s.collection);
  if (!list.length) return null;
  return el("details", { className: "places" }, el("summary", { textContent: `Passages that were read (${list.length})` }),
    ...list.map((s) => el("div", { className: "place" }, el("strong", { textContent: `${s.file}${s.page_start ? `, page ${s.page_start}` : ""}` }),
      el("p", { lang: "de", textContent: s.text }), button("Show in the document", () => openDocument(s, s.page_start || 1, s.text, s.page_end)))));
}

function parseEvents(buffer, onEvent) {
  let end;
  while ((end = buffer.indexOf("\n\n")) >= 0) {
    const block = buffer.slice(0, end); buffer = buffer.slice(end + 2);
    let name = "message", data = "";
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) name = line.slice(6).trim();
      else if (line.startsWith("data:")) data += line.slice(5).trim();
    }
    if (data) onEvent(name, JSON.parse(data));
  }
  return buffer;
}

/** What is happening, as two steps. The files appear as soon as the search is done, seconds before the answer. */
function progress() {
  const steps = ["Search the documents", "Read the best passages and check the answer"].map((t) => el("li", { textContent: t }));
  const box = el("div", { className: "answer", data: { state: "waiting" }, attrs: { role: "status" } }, el("ol", { className: "steps" }, ...steps));
  const at = (n) => steps.forEach((s, i) => { s.dataset.is = i < n ? "done" : i === n ? "now" : "next"; });
  at(0);
  return { box, at, note: (text) => { box.querySelector(".muted")?.remove(); box.append(el("p", { className: "muted", textContent: text })); } };
}

/** After a pause the models are not in memory. Loading starts when the reader clicks into the box, not when the question is sent. */
let woken = 0;
function wake() {
  if (Date.now() - woken < 60000) return;
  woken = Date.now();
  call("/wake", { method: "POST" }).catch(() => {});
}

let stop = null;            // ends the running question
const working = (on) => {
  busy = on;
  document.querySelectorAll(".ideas button, .which button").forEach((b) => { b.disabled = on; });
  document.querySelectorAll(".ask-box .btn").forEach((b) => { b.textContent = on ? "Stop" : "Ask"; b.classList.toggle("btn-quiet", on); });
};

/** `context`: { scope, tender } - a question on a tender page carries that tender's number, so only its documents are searched. */
async function ask(question, context, thread, form) {
  if (busy) return;
  const request = stop = new AbortController(), { box, at, note } = progress();
  const turn = el("section", { className: "turn" }, el("h2", { textContent: question }), box);
  $("view").removeAttribute("data-start");
  thread.append(turn);
  working(true);
  turn.scrollIntoView({ behavior: "smooth", block: "start" });
  const slow = setTimeout(() => note("Still working. After a pause, the models have to be loaded first."), 7000);
  let sources = [], finished = false;
  const query = context.tender && !question.includes(context.tender) ? `${question} (${context.tender})` : question;
  try {
    const res = await call("/chat/stream", { method: "POST", signal: request.signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify({ query, top_k: 5, scope: context.scope }) });
    const onEvent = (name, data) => {
      if (name === "sources") {
        sources = data.sources; at(1);
        const places = [...new Set(sources.map((s) => `${s.file}${s.page_start ? `, page ${s.page_start}` : ""}`))];
        if (places.length) note(`Reading ${places.slice(0, 3).join("; ")}${places.length > 3 ? ` and ${places.length - 3} more` : ""}`);
      } else if (name === "error") throw new Error(data.detail);
      else if (name === "done") { finished = true; clearTimeout(slow); showAnswer(box, data, sources, turn, question, (tender) => ask(question, { ...context, tender }, thread, form), context); }
    };
    const reader = res.body.getReader(), decoder = new TextDecoder();
    for (let buffer = ""; ;) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer = parseEvents(buffer + decoder.decode(value, { stream: true }), onEvent);
    }
    if (!finished) throw new Error("The connection was lost before the answer was complete.");
  } catch (e) {
    box.dataset.state = e.name === "AbortError" ? "stopped" : "error";
    box.replaceChildren(el("p", { textContent: e.name === "AbortError" ? "Stopped." : e.message }), button("Ask again", () => { turn.remove(); ask(question, context, thread, form); }, "btn btn-quiet btn-small"));
  } finally {
    clearTimeout(slow); working(false);
  }
}

/** A question to all tenders can land in the wrong one. The reader knows which one is meant: one click asks again inside it. */
function whichTender(sources, askIn, context) {
  if (context.tender || context.scope !== "library") return null;
  const ids = [...new Set(sources.map((s) => s.tender_id).filter(Boolean))].slice(0, 4);
  if (!ids.length) return null;
  const name = (id) => tenders?.find((t) => t.id === id)?.title || sources.find((s) => s.tender_id === id)?.title || id;
  return el("div", { className: "which" }, el("p", { textContent: "Did you mean one of these tenders? Ask again in:" }), el("div", { className: "ideas" }, ...ids.map((id) => el("button", { type: "button", lang: "de", title: name(id), textContent: name(id), on: { click: () => askIn(id) } }))));
}

function showAnswer(box, data, sources, turn, question, askIn, context) {
  const citations = data.citations || [];
  box.dataset.state = data.refused ? "refused" : "done";
  if (data.refused) {
    box.replaceChildren(el("p", { className: "answer-text", textContent: "Not found in the documents." }),
      el("p", { className: "muted", textContent: data.reason === "outcome" ? "Tender documents are written before the contract is awarded, so they do not say how the tender ended."
        : "PageProof only answers when it finds the passage. Try other words, ask in German, or look at the passages it read." }), whichTender(sources, askIn, context) || "", otherPlaces(sources) || "");
    return;
  }
  const copy = button("Copy answer", async () => {
    await navigator.clipboard.writeText(`${question}\n${data.text}`); copy.textContent = "Copied"; setTimeout(() => { copy.textContent = "Copy answer"; }, 1500);
  });
  box.replaceChildren(answerText(data.text, citations), proof({ ...data, citations }),
    el("div", { className: "answer-actions" }, copy, el("span", { className: "muted", textContent: data.cached ? "Answered before" : data.timings?.total >= 0.1 ? `Answered in ${seconds(data.timings.total)}` : "Answered at once" })),
    whichTender(sources, askIn, context) || "", otherPlaces(sources) || "");
  if (context.tender && turn.parentNode === threads.get("all")) turn.querySelector("h2").after(el("p", { className: "muted", lang: "de", textContent: tenders?.find((t) => t.id === context.tender)?.title || context.tender }));
  const first = citations.find((c) => c.rel_path && c.quote);
  if (first && data.reason !== "table" && wide.matches && turn.isConnected) openDocument(first, first.page_start || 1, first.quote, first.page_end);     // the proof appears beside the answer
  requestAnimationFrame(() => turn.scrollIntoView({ block: "start" }));       // opening the document narrows the text and moves it
}

function askArea(key, context, placeholder, ideas) {
  if (!threads.has(key)) threads.set(key, el("div", { className: "thread" }));
  const thread = threads.get(key);
  const field = el("textarea", { rows: 1, maxLength: 900, placeholder, attrs: { "aria-label": "Your question" } });
  const grow = () => { field.style.height = "auto"; field.style.height = `${Math.min(field.scrollHeight, 144)}px`; };
  const form = el("form", { className: "ask", on: { submit: (e) => {
    e.preventDefault();
    const text = field.value.trim();
    if (busy) { stop.abort(); return; }
    if (!text) return;
    field.value = ""; grow(); ask(text, context, thread, form);
  } } }, el("div", { className: "ask-box" }, field, el("button", { className: "btn", type: "submit", textContent: busy ? "Stop" : "Ask" })),
    el("p", { className: "muted", textContent: "German or English. Answers can be wrong: check the marked passage." }));
  field.addEventListener("input", grow);
  field.addEventListener("focus", wake);
  field.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!busy) form.requestSubmit(); } });
  const suggestions = el("div", { className: "ideas", attrs: { "aria-label": "Suggested questions" } }, ...ideas.map((q) => button(q, () => ask(q, context, thread, form), "")));
  return [thread, suggestions, form];
}

/* ---------- views ---------- */
let tenders = null;
const finder = { text: "", kind: "", sort: "submission" };
const day = (value) => (value ? value.split(".").reverse().join("") : "");
const plain = (s) => s.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "");

/** The list on the left. It stays while the questions change, so the next tender is always one click away. */
async function drawSide() {
  tenders ??= (await api("/tenders")).tenders;
  const count = (kind) => tenders.filter((t) => !kind || t.kind === kind).length;
  const status = el("p", { className: "muted", attrs: { role: "status" } });
  const draw = () => {
    const words = plain(finder.text).split(/\s+/).filter(Boolean);
    const found = tenders.filter((t) => (!finder.kind || t.kind === finder.kind) && words.every((w) => plain(`${t.title} ${t.issuer} ${t.place} ${t.id}`).includes(w)));
    if (finder.sort === "title") found.sort((a, b) => a.title.localeCompare(b.title, "de"));
    else found.sort((a, b) => (day(a.dates[finder.sort]?.value) || "9").localeCompare(day(b.dates[finder.sort]?.value) || "9"));
    status.textContent = found.length ? `${found.length} ${found.length === 1 ? "tender" : "tenders"}` : "No tender matches. Try fewer words.";
    const date = finder.sort === "binding" ? ["binding", "Valid until"] : ["submission", "Submit by"];
    $("tenders").replaceChildren(...found.map((t) => el("li", {}, el("a", { href: `#/tender/${t.id}`, data: { tender: t.id } },
      el("span", { className: "tender-title", lang: "de", textContent: t.title }), el("span", { className: "tender-sub", lang: "de", textContent: t.place || t.issuer }),
      t.dates[date[0]] ? el("span", { className: "tender-sub", textContent: `${date[1]} ${t.dates[date[0]].value}` }) : null))));
    markCurrent();
  };
  const choice = (label, key, options) => el("select", { attrs: { "aria-label": label }, on: { change: (e) => { finder[key] = e.target.value; draw(); } } },
    ...options.map(([value, text]) => el("option", { value, textContent: text, selected: finder[key] === value })));
  $("finder").replaceChildren(
    el("input", { type: "search", value: finder.text, placeholder: "Find a tender", attrs: { "aria-label": "Find a tender by title, place, issuer or number" }, on: { input: (e) => { finder.text = e.target.value; draw(); } } }),
    el("div", { className: "row" }, choice("Kind of tender", "kind", [["", "All kinds"], ["construction", "Construction"], ["services", "Services"], ["supplies", "Supplies"]].map(([v, t]) => [v, `${t} (${count(v)})`])),
      choice("Sort by", "sort", [["submission", "By deadline"], ["binding", "By bid validity"], ["title", "By title"]])), status);
  draw();
}
function markCurrent() {
  const [, name = "", id = ""] = location.hash.split("/");
  document.querySelectorAll(".side a[data-nav], .side a[data-tender]").forEach((a) => {
    if (a.dataset.tender ? name === "tender" && a.dataset.tender === id : a.dataset.nav === (name || "ask")) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  document.querySelector(".tenders [aria-current]")?.scrollIntoView({ block: "nearest" });
}
function showSide(open) {
  document.body.toggleAttribute("data-side", open); $("scrim").hidden = !open; $("side-open").setAttribute("aria-expanded", String(open));
  if (open) $("side").querySelector("input, a").focus();
}

async function tenderView(view, id) {
  const t = await api(`/tenders/${encodeURIComponent(id)}`);
  document.title = `${t.title} | PageProof`;
  const fact = (field, label) => {
    const d = t.dates[field];
    return el("div", { className: "fact" }, el("dt", { textContent: label }), el("dd", { textContent: d ? d.value : "Not found automatically", data: d ? {} : { none: "" } }),
      d ? el("dd", { attrs: { style: "font-size:inherit;font-weight:400" } }, button("Show in the document", () => openDocument({ ...d, collection: t.collection }, d.page_start || 1, d.quote, d.page_end)),
        d.others.length ? el("p", { className: "muted", textContent: `Other documents say ${d.others.join(", ")}` }) : null) : null);
  };
  const names = t.files.map((f) => f.name);
  const files = el("details", { className: "files" }, el("summary", { textContent: `Files (${t.files.length})` }),
    el("ul", {}, ...t.files.map((f) => el("li", {}, el("button", { type: "button", on: { click: () => openDocument({ ...f, collection: t.collection }) } }, f.name,
      names.indexOf(f.name) !== names.lastIndexOf(f.name) ? el("small", { textContent: f.rel_path.split("/").slice(-2, -1)[0] }) : null)))));
  view.append(el("h1", { lang: "de", textContent: t.title }),
    el("p", { className: "about", lang: "de", textContent: [t.issuer, t.place, t.procedure, `Nr. ${t.id}`].filter(Boolean).join(" · ") }),
    el("dl", { className: "facts" }, fact("submission", "Submit by"), fact("opening", "Bids opened"), fact("binding", "Bid valid until")), files,
    ...askArea(t.id, { scope: "library", tender: t.id }, "Ask about this tender",
      ["Which documents must be submitted with the bid?", "What work has to be done?", "When does the work start and end?", "Is there a penalty for delay?"]));
}

async function askView(view) {
  view.append(el("h1", { textContent: "What do you want to know?" }), el("p", { className: "about", textContent: "Ask in German or English. PageProof shows the page that proves the answer. For one tender, choose it from the list first." }),
    ...askArea("all", { scope: "library" }, "Ask about all tenders", ["Which tenders are in Leipzig?", "How many tenders are there for roofing work?", "Welche Ausschreibungen haben eine Angebotsfrist im Mai 2023?"]));
  if (!threads.get("all").children.length) view.dataset.start = "";
}

const jobs = el("ul", { className: "docs", attrs: { "aria-live": "polite" }, hidden: true });    // uploads in progress; kept when the view changes
let refreshDocuments = () => {};

async function documentsView(view) {
  const list = el("ul", { className: "docs" });
  const area = askArea("uploads", { scope: "uploads" }, "Ask about your documents", []), h2 = el("h2", { textContent: "Ask about your documents" });
  const load = async () => {
    const { documents } = await api("/documents");
    const any = documents.length > 0;
    list.hidden = !any; [h2, ...area].forEach((n) => { n.hidden = !any; });
    list.replaceChildren(...documents.map((d) => {
      const remove = button("Delete", async () => {
        if (!remove.dataset.sure) { remove.dataset.sure = "1"; remove.textContent = "Really delete?"; setTimeout(() => { delete remove.dataset.sure; remove.textContent = "Delete"; }, 4000); return; }
        try { await api(`/documents/${encodeURIComponent(d.id)}`, { method: "DELETE" }); closeDocument(); } catch (e) { banner(e.message, true); }
        load();
      });
      return el("li", {}, el("div", {}, el("strong", { textContent: d.name }), el("p", { className: "muted", textContent: d.pages === 1 ? "1 page" : `${d.pages} pages` })), remove);
    }));
  };
  const input = el("input", { type: "file", multiple: true, className: "sr", id: "file-input", accept: ".pdf,.docx,.xlsx,.xlsm,.x83", on: { change: () => { [...input.files].forEach(send); input.value = ""; } } });
  const send = (file) => upload(file);
  refreshDocuments = load;
  const drop = el("div", { className: "drop", on: {
    dragover: (e) => { e.preventDefault(); drop.dataset.over = ""; }, dragleave: () => { delete drop.dataset.over; },
    drop: (e) => { e.preventDefault(); delete drop.dataset.over; [...e.dataTransfer.files].forEach(send); } } },
    input, el("strong", { textContent: "Drop files here" }), el("label", { className: "btn", htmlFor: "file-input", textContent: "Choose files" }),
    el("p", { className: "muted", textContent: "PDF, Word, Excel or GAEB X83. Scanned pages are read too, which takes a little longer." }));
  view.append(el("h1", { textContent: "My documents" }), el("p", { className: "about", textContent: "Add your own files and ask about them. They stay on this computer." }), drop, jobs, list, h2, ...area);
  await load();
}

function upload(file) {
  const bar = el("progress", { max: 1, value: 0, attrs: { "aria-label": `Progress of ${file.name}` } }), stage = el("p", { className: "muted", textContent: "Uploading" });
  const item = el("li", {}, el("div", {}, el("strong", { textContent: file.name }), bar, stage));
  jobs.append(item); jobs.hidden = false;
  const close = () => { item.remove(); jobs.hidden = !jobs.children.length; };
  const fail = (text) => { bar.remove(); stage.textContent = `Not added: ${text}`; item.append(button("Dismiss", close)); };
  const xhr = new XMLHttpRequest();         // fetch cannot report upload progress
  xhr.open("POST", `${API}/documents?filename=${encodeURIComponent(file.name)}`);
  for (const [k, v] of Object.entries(headers({ "Content-Type": "application/octet-stream" }))) xhr.setRequestHeader(k, v);
  xhr.upload.onprogress = (e) => { if (e.lengthComputable) bar.value = 0.2 * (e.loaded / e.total); };
  xhr.onerror = () => fail("PageProof is not running.");
  xhr.onload = async () => {
    let body = {};
    try { body = JSON.parse(xhr.responseText); } catch { /* not JSON */ }
    if (xhr.status !== 202) { fail(xhr.status === 401 ? "an access key is needed." : body.detail || `error ${xhr.status}`); return; }
    for (let missed = 0; ;) {
      await new Promise((r) => setTimeout(r, 1200 * Math.max(1, jobs.children.length) * (missed + 1)));   // many files: ask less often, the server limits requests
      let job;
      try { job = await api(`/documents/jobs/${body.id}`); missed = 0; }
      catch (e) { if (e.message !== "Unknown upload." && ++missed < 6) continue; fail(e.message); return; }
      bar.value = Math.max(0.2, job.progress); stage.textContent = job.stage;
      if (job.status === "failed") { fail(job.error || "it could not be read."); return; }
      if (job.status === "ready") { close(); if (jobs.isConnected) refreshDocuments(); return; }
    }
  };
  xhr.send(file);
}

let drawing = 0;
async function route() {
  const [, name = "", id = ""] = location.hash.split("/");
  const mine = ++drawing;
  closeDocument();
  document.title = "PageProof";
  markCurrent(); showSide(false);
  const page = el("div");                    // drawn off screen, then swapped in, so a slow answer never lands on another view
  try {
    if (name === "tender") await tenderView(page, id);
    else if (name === "documents") await documentsView(page);
    else await askView(page);
  } catch (e) {
    page.append(el("div", { className: "list empty" }, el("p", { textContent: e.message }), button("Try again", route, "btn btn-quiet btn-small")));
  }
  if (mine !== drawing) return;
  $("view").toggleAttribute("data-start", "start" in page.dataset);
  $("view").replaceChildren(...page.childNodes);
  scrollTo(0, 0);
}

/* ---------- start ---------- */
$("settings-btn").addEventListener("click", () => openSettings());
$("settings").querySelector(".tech").addEventListener("toggle", (e) => { if (e.target.open) showTech(); });
$("key-form").addEventListener("submit", (e) => {
  e.preventDefault();
  localStorage.setItem("pageproof.key", $("key-input").value.trim()); $("key-input").value = "";
  $("settings").close(); start();
});
$("viewer-close").addEventListener("click", closeDocument);
$("viewer-open").addEventListener("click", () => openFile(shown.doc, shown.page));
$("page-prev").addEventListener("click", () => openDocument(shown.doc, shown.page - 1));
$("page-zoom").addEventListener("click", () => {
  const on = $("viewer-body").classList.toggle("zoomed");
  $("page-zoom").textContent = on ? "Zoom out" : "Zoom in";
});
$("page-next").addEventListener("click", () => openDocument(shown.doc, shown.page + 1));
addEventListener("keydown", (e) => { if (e.key === "Escape" && "side" in document.body.dataset) showSide(false);
  else if (e.key === "Escape" && !$("viewer").hidden && !$("settings").open) closeDocument(); });
document.querySelector(".skip").addEventListener("click", (e) => { e.preventDefault(); $("view").focus(); });    // "#view" would be read as an address
$("side-open").addEventListener("click", () => showSide(true));
$("scrim").addEventListener("click", () => showSide(false));
addEventListener("hashchange", route);
const start = () => { route(); drawSide().catch((e) => $("finder").replaceChildren(el("p", { className: "muted", textContent: e.message }), button("Try again", start))); };
start();
watchServer();
