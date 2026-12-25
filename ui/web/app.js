"use strict";
/* PageProof web app: talks to the FastAPI server that serves it. No build step, no requests to other sites.
   Views live in the address: #/ (ask all tenders), #/tender/<id>, #/documents (uploads).

   The parts of this file, in order:
     1. small helpers
     2. access key and requests to the server
     3. server state and settings
     4. the document shown beside the answer
     5. how an answer is drawn
     6. asking a question
     7. the three views
     8. start */

/* ========== 1. small helpers ========== */
const API = "/api/v1";

function $(id) {
  return document.getElementById(id);
}

/** Build an element. All text goes in as text, never as HTML: documents and file names are untrusted.
    props: normal element properties, plus `data` (data-* values), `attrs` (attributes) and `on` (event handlers). */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(props)) {
    if (name !== "data" && name !== "attrs" && name !== "on") node[name] = value;
  }
  for (const [name, value] of Object.entries(props.data || {})) node.dataset[name] = value;
  for (const [name, value] of Object.entries(props.attrs || {})) node.setAttribute(name, value);
  for (const [event, handler] of Object.entries(props.on || {})) node.addEventListener(event, handler);
  for (const child of children) {
    if (child !== null && child !== undefined && child !== false) node.append(child);
  }
  return node;
}

function button(text, onclick, className = "link") {
  return el("button", { type: "button", className: className, textContent: text, on: { click: onclick } });
}

const wide = matchMedia("(min-width: 68rem)");      // is there room for the document beside the answer?

/** 4.23 -> "4.2 s", 14.4 -> "14 s" */
function seconds(value) {
  if (value < 10) return `${value.toFixed(1)} s`;
  return `${Math.round(value)} s`;
}

/** "a.pdf, page 2" for a source; only the file name when it has no pages. */
function sourceName(source) {
  if (source.page_start) return `${source.file}, page ${source.page_start}`;
  return source.file;
}

/** The last part of a path: "123/x/a.pdf" -> "a.pdf" */
function fileName(path) {
  return path.split("/").pop();
}

/* ========== 2. access key and requests to the server ========== */
// A link like http://localhost:8000/app/#key=... stores the key and removes it from the address (this part is never sent to the server).
const linkedKey = new URLSearchParams(location.hash.slice(1)).get("key");
if (linkedKey) {
  localStorage.setItem("pageproof.key", linkedKey);
  history.replaceState(null, "", `${location.pathname}#/`);
}

function headers(extra = {}) {
  return { "X-API-Key": localStorage.getItem("pageproof.key") || "", ...extra };
}

/** Send a request. Gives the response when all went well, else throws an Error with a message for the reader. */
async function call(path, options = {}) {
  let response;
  try {
    response = await fetch(API + path, { ...options, headers: headers(options.headers) });
  } catch (error) {
    if (error.name === "AbortError") throw error;       // the reader pressed Stop
    throw new Error("PageProof is not running. Start it and try again.");
  }
  if (response.ok) return response;

  let detail;                                           // the server's explanation, if it sent one
  try {
    detail = (await response.json()).detail;
  } catch {
    detail = undefined;
  }

  if (response.status === 401 || /API_KEY is not set/.test(detail || "")) {
    if (response.status === 401 && localStorage.getItem("pageproof.key")) {
      openSettings("This key was not accepted. Please check it.");
    } else {
      openSettings("Enter the access key to start. The person who runs PageProof has it.");
    }
    throw new Error("An access key is needed.");
  }
  if (response.status === 429) throw new Error("Too many requests at once. Wait a moment and try again.");
  if (typeof detail === "string") throw new Error(detail);
  throw new Error(`The server answered with error ${response.status}.`);
}

/** Like call(), and read the JSON answer. */
async function api(path, options) {
  const response = await call(path, options);
  return response.json();
}

/* ========== 3. server state and settings ========== */
let info = null;

/** The line under the header. An empty text hides it; `bad` colours it as a problem. */
function banner(text, bad = false) {
  $("banner").hidden = !text;
  $("banner").textContent = text || "";
  if (bad) $("banner").dataset.bad = "";
  else delete $("banner").dataset.bad;
}

/** Ask the server how it is, tell the reader if something is wrong. True when questions can be answered. */
async function checkServer() {
  try {
    const response = await fetch("/health");
    const health = await response.json();
    const failed = health.failed_to_load || [];
    const searchModelMissing = failed.includes("embedder") || failed.includes("reranker");

    if (health.status !== "healthy") banner("The document database is not running, so questions cannot be answered right now.", true);
    else if (!health.models_loaded) banner("PageProof is starting. Questions can be answered in about a minute.");
    else if (searchModelMissing) banner("A search model could not be loaded, so answers may be missing or weaker. Restart PageProof.", true);
    else if (!health.points) banner("There is no tender library yet. You can add your own files under My documents.");
    else banner("");
    return health.models_loaded === true;
  } catch {
    banner("PageProof is not running. Start it, this page will reconnect by itself.", true);
    return false;
  }
}

/** Check again and again: often while the server is starting, rarely once it is ready. */
async function watchServer() {
  const ready = await checkServer();
  let wait = 4000;
  if (document.hidden || ready) wait = 30000;
  setTimeout(watchServer, wait);
}

function openSettings(note) {
  if (note) $("key-note").textContent = note;
  if (!$("settings").open) $("settings").showModal();
  $("key-input").focus();
}

/** The "Technical details" table in the settings. */
async function showTech() {
  try {
    info = await api("/info");
  } catch (error) {
    $("tech").replaceChildren(el("p", { className: "muted", textContent: error.message }));
    return;
  }

  const rows = [
    ["Answer model", info.model || "Switched off"],
    ["Text passages, tenders", info.library.chunks.toLocaleString("en")],
    ["Text passages, my documents", info.uploads.chunks.toLocaleString("en")],
  ];
  const names = { search: "Search", rerank: "Sort by relevance", llm: "Write and check the answer", total: "Whole answer", cached_total: "Repeated question" };
  const latency = info.latency || {};
  for (const [stage, label] of Object.entries(names)) {
    if (!latency[stage]) continue;
    const typical = latency[stage].p50;
    let shownTime = seconds(typical);
    if (typical < 0.1) shownTime = `${Math.round(typical * 1000)} ms`;
    rows.push([`${label}, typical time`, shownTime]);
  }
  rows.push(["Stored answers", String(info.cache?.entries || 0)]);

  const body = el("tbody");
  for (const [label, value] of rows) {
    body.append(el("tr", {}, el("td", { textContent: label }), el("td", { textContent: value })));
  }
  const forget = button("Forget stored answers", async () => {
    await api("/cache/clear", { method: "POST" });
    showTech();
  });
  $("tech").replaceChildren(el("table", {}, body), forget);
}

/* ========== 4. the document beside the answer ========== */
const shown = { doc: null, page: 1, pages: 1, url: "", request: null };

/** Show one page of a PDF as a picture, with `quote` marked in yellow. Other file types are downloaded. */
async function openDocument(doc, page = 1, quote = "", pageEnd = 0) {
  if (!/\.pdf$/i.test(doc.rel_path)) {
    openFile(doc);
    return;
  }
  // 1. Stop a page that is still loading, and remember what is wanted now.
  shown.request?.abort();
  const request = new AbortController();
  shown.request = request;
  if (shown.doc?.rel_path !== doc.rel_path) shown.pages = 0;
  shown.doc = doc;
  shown.page = page || 1;

  // 2. Open the panel.
  if ($("viewer").hidden) {
    shown.opener = document.activeElement;              // where to go back to when it is closed
    $("viewer").hidden = false;
    if (!wide.matches) $("viewer-close").focus();       // on a small screen it covers the page
  }
  $("viewer-file").textContent = fileName(doc.rel_path);
  $("viewer-file").title = doc.rel_path;
  $("viewer-note").textContent = "Loading the page";
  $("page-prev").disabled = true;
  $("page-next").disabled = true;

  // 3. Get the picture and show it.
  try {
    const query = new URLSearchParams({ collection: doc.collection, rel_path: doc.rel_path, page: shown.page });
    if (quote) {
      query.set("quote", quote.slice(0, 2500));
      query.set("page_end", pageEnd || shown.page);
    }
    const response = await call(`/page?${query}`, { signal: request.signal });
    const picture = await response.blob();
    if (request.signal.aborted) return;                 // another page was asked for in the meantime

    URL.revokeObjectURL(shown.url);
    shown.url = URL.createObjectURL(picture);
    shown.page = Number(response.headers.get("X-Page"));
    shown.pages = Number(response.headers.get("X-Pages"));
    const top = response.headers.get("X-Highlight-Top");        // where the yellow mark starts, 0 to 1
    const body = $("viewer-body");
    const image = el("img", { src: shown.url, alt: `Page ${shown.page} of ${$("viewer-file").textContent}` });
    body.replaceChildren(image);
    await image.decode().catch(() => {});

    body.scrollTop = 0;
    if (top) body.scrollTop = Math.max(0, Number(top) * image.clientHeight - body.clientHeight / 3);
    if (quote && top) exactPage(doc.rel_path, quote, shown.page);

    let note = "";
    if (quote && top) note = "The passage is marked in yellow";
    if (quote && !top) note = "The passage could not be marked. It should be on this page.";
    $("viewer-note").textContent = note;
  } catch (error) {
    if (error.name === "AbortError") return;
    $("viewer-note").textContent = "";
    $("viewer-body").replaceChildren(el("p", { textContent: error.message }));
  }

  // 4. The page buttons.
  $("page-count").textContent = "";
  if (shown.pages) $("page-count").textContent = `Page ${shown.page} of ${shown.pages}`;
  $("page-prev").disabled = shown.page <= 1;
  $("page-next").disabled = shown.page >= shown.pages;
}

function closeDocument() {
  shown.request?.abort();
  shown.doc = null;
  $("viewer").hidden = true;
  $("viewer-body").replaceChildren();
  if (shown.opener?.isConnected && !wide.matches) shown.opener.focus();
  shown.opener = null;
}

/** The original file: a PDF opens in a new tab unless `save` is set, anything else is downloaded. */
async function openFile(doc, page = 1, save = false) {
  let tab = null;
  if (!save && /\.pdf$/i.test(doc.rel_path)) tab = window.open("", "_blank");      // must happen right at the click
  try {
    const query = new URLSearchParams({ collection: doc.collection, rel_path: doc.rel_path });
    const response = await call(`/source?${query}`);
    const url = URL.createObjectURL(await response.blob());
    if (tab) tab.location = `${url}#page=${page}`;
    else el("a", { href: url, download: fileName(doc.rel_path) }).click();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  } catch (error) {
    tab?.close();
    banner(error.message, true);
  }
}

/* ========== 5. how an answer is drawn ========== */
// A source reference in the answer: [file.pdf:p3], [file.pdf:p3-4], [Ausschreibungsdaten 1] or [file.docx]
const CITE = /\s*\[([^\[\]]+?):p(\d+)(?:-(\d+))?\]|\s*\[(Ausschreibungsdaten) \d+\]|\s*\[([^\[\]]+\.(?:docx?|docm|xlsx?|xlsm|x83))\]/gi;

/** The citation behind a reference. Two tenders often hold a file with the same name:
    take the one whose tender id was named last before the link. */
function proofFor(citations, label, textBefore) {
  let best;
  let bestPosition = -2;
  for (const citation of citations) {
    if (citation.label !== label || !citation.rel_path) continue;
    let position = -1;
    if (citation.tender_id) position = textBefore.lastIndexOf(citation.tender_id);
    if (position > bestPosition) {
      best = citation;
      bestPosition = position;
    }
  }
  return best;
}

function pageLabel(from, to) {
  if (to > from) return `Page ${from}–${to}`;
  return `Page ${from}`;
}

/** A passage can run over two pages. The viewer finds the page that really holds the line, so the answer then names that one. */
function exactPage(relPath, quote, page) {
  for (const node of document.querySelectorAll(".cite[data-quote], .proof-place")) {
    if (node.dataset.file !== relPath || node.dataset.quote !== quote) continue;
    if (node.dataset.before) node.textContent = `${node.dataset.before}, page ${page}`;
    else node.textContent = `Page ${page}`;
  }
}

/** The button or label that replaces one reference in the answer text. `match` is one hit of CITE. */
function citeElement(match, citations, textBefore) {
  const [whole, file, page, , tenderData, otherFile] = match;
  if (tenderData) return el("span", { className: "cite", textContent: "Tender notice" });

  const label = whole.trim().slice(1, -1);             // without the brackets
  const citation = proofFor(citations, label, textBefore);
  if (!citation) {
    let text = label;
    if (page) text = `${file}, page ${page}`;
    return el("span", { className: "cite", textContent: text });
  }
  let text = "Open file";
  if (page) text = pageLabel(citation.page_start, citation.page_end);
  return el("button", {
    type: "button", className: "cite", data: { file: citation.rel_path, quote: citation.quote || "" }, textContent: text,
    title: file || otherFile,
    on: { click: () => openDocument(citation, citation.page_start || 1, citation.quote, citation.page_end) },
  });
}

/** The answer as a paragraph: references become buttons, tender numbers become links. */
function answerText(text, citations) {
  const box = el("p", { className: "answer-text" });
  const citedTenders = new Set();
  for (const citation of citations) citedTenders.add(citation.tender_id);

  function addWithLinks(part) {
    const pieces = part.split(/\b(\d{8})\b/);          // every second piece is an 8-digit number
    for (let i = 0; i < pieces.length; i++) {
      const piece = pieces[i];
      const isNumber = i % 2 === 1;
      if (isNumber && (citedTenders.has(piece) || tenders?.some((t) => t.id === piece))) {
        box.append(el("a", { href: `#/tender/${piece}`, textContent: piece }));
      } else {
        box.append(piece);
      }
    }
  }

  let done = 0;                                        // how much of the text is already in the box
  for (const match of text.matchAll(CITE)) {
    addWithLinks(text.slice(done, match.index));
    box.append(" ", citeElement(match, citations, text.slice(0, match.index)));
    done = match.index + match[0].length;
  }
  addWithLinks(text.slice(done));
  return box;
}

/** "Word for word in a.pdf, page 3" */
function place(citation, how) {
  const before = `${how} ${fileName(citation.rel_path)}`;
  if (!citation.page_start) return el("p", { className: "muted proof-place", textContent: before });
  const pages = pageLabel(citation.page_start, citation.page_end).replace("P", "p");
  return el("p", { className: "muted proof-place", data: { file: citation.rel_path, quote: citation.quote, before: before }, textContent: `${before}, ${pages}` });
}

/** The lines under the answer that show where it comes from. */
function proof(data) {
  if (data.reason === "table") {
    return el("p", { className: "muted", textContent: "Read from the tender list and the stored dates by the program, not written by the language model." });
  }
  const box = el("div", { className: "proof" });
  if (!data.verified) {
    let warning = "No exact proof found. Please read the source before you rely on this.";
    if (data.reason === "no_model" || data.reason === "model_down") warning = "Not an answer: the closest lines the search found. Please read the page.";
    box.append(el("p", { className: "proof-none", textContent: warning }));
  }

  let tag = "span";
  let how = "Closest passage in";
  if (data.verified) {
    tag = "mark";
    how = "Word for word in";
  }
  const quoted = data.citations.filter((citation) => citation.quote);
  for (const citation of quoted.slice(0, 3)) {
    const line = citation.quote.replace(/[.\s]{4,}/g, " … ");
    box.append(el("q", { lang: "de" }, el(tag, { textContent: line })));
    if (!citation.rel_path) {
      box.append(el("p", { className: "muted", textContent: "From the tender notice" }));
      continue;
    }
    box.append(place(citation, how));
    let label = "Download file";
    if (/\.pdf$/i.test(citation.rel_path)) label = "Download PDF";
    box.append(button(label, () => openFile(citation, 1, true)));
  }
  return box;
}

/** The folded list of the other passages the search found. */
function otherPlaces(sources) {
  const list = sources.filter((source) => source.rel_path && source.collection);
  if (!list.length) return null;
  const details = el("details", { className: "places" }, el("summary", { textContent: `Related pages (${list.length})` }));
  for (const source of list) {
    const show = button("Show in the document", () => openDocument(source, source.page_start || 1, source.text, source.page_end));
    details.append(el("div", { className: "place" },
      el("strong", { textContent: sourceName(source) }),
      el("p", { lang: "de", textContent: source.text }),
      show));
  }
  return details;
}

/* ========== 6. asking a question ========== */
const threads = new Map();          // one conversation per tender, one for all tenders, one for my documents; kept until the page is closed
let busy = false;

/** The server streams "event: name" / "data: {...}" blocks, separated by an empty line.
    Handle every complete block and give back the unfinished rest. */
function parseEvents(buffer, onEvent) {
  let end = buffer.indexOf("\n\n");
  while (end >= 0) {
    const block = buffer.slice(0, end);
    buffer = buffer.slice(end + 2);
    let name = "message";
    let data = "";
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) name = line.slice(6).trim();
      else if (line.startsWith("data:")) data += line.slice(5).trim();
    }
    if (data) onEvent(name, JSON.parse(data));
    end = buffer.indexOf("\n\n");
  }
  return buffer;
}

/** What is happening, as two steps. The files appear as soon as the search is done, seconds before the answer. */
function progress() {
  const steps = [
    el("li", { textContent: "Search the documents" }),
    el("li", { textContent: "Read the best passages and check the answer" }),
  ];
  const box = el("div", { className: "answer", data: { state: "waiting" }, attrs: { role: "status" } }, el("ol", { className: "steps" }, ...steps));

  function at(current) {                               // mark step number `current` as running
    for (let i = 0; i < steps.length; i++) {
      if (i < current) steps[i].dataset.is = "done";
      else if (i === current) steps[i].dataset.is = "now";
      else steps[i].dataset.is = "next";
    }
  }

  function note(text) {                                // one grey line under the steps
    box.querySelector(".muted")?.remove();
    box.append(el("p", { className: "muted", textContent: text }));
  }

  at(0);
  return { box, at, note };
}

/** After a pause the models are not in memory. Loading starts when the reader clicks into the box, not when the question is sent. */
let woken = 0;
function wake() {
  if (Date.now() - woken < 60000) return;              // at most once a minute
  woken = Date.now();
  call("/wake", { method: "POST" }).catch(() => {});
}

let stop = null;            // ends the running question

/** While a question runs, the Ask buttons become Stop buttons. */
function working(on) {
  busy = on;
  for (const b of document.querySelectorAll(".ideas button, .which button")) b.disabled = on;
  for (const b of document.querySelectorAll(".ask-box .btn")) {
    b.textContent = on ? "Stop" : "Ask";
    b.classList.toggle("btn-quiet", on);
  }
}

/** The grey note while the answer is written: which files are being read. */
function readingNote(sources) {
  const places = [...new Set(sources.map(sourceName))];       // a Set removes doubles
  if (!places.length) return "";
  let text = `Reading ${places.slice(0, 3).join("; ")}`;
  if (places.length > 3) text += ` and ${places.length - 3} more`;
  return text;
}

/** Send one question and draw the answer as it arrives.
    `context`: { scope, tender } - a question on a tender page carries that tender's number, so only its documents are searched. */
async function ask(question, context, thread, form) {
  if (busy) return;
  const request = new AbortController();
  stop = request;
  const { box, at, note } = progress();
  const turn = el("section", { className: "turn" }, el("h2", { textContent: question }), box);
  $("view").removeAttribute("data-start");
  thread.append(turn);
  working(true);
  turn.scrollIntoView({ behavior: "smooth", block: "start" });
  const slow = setTimeout(() => note("Still working. After a pause, the models have to be loaded first."), 7000);

  let sources = [];
  let finished = false;
  let query = question;
  if (context.tender && !question.includes(context.tender)) query = `${question} (${context.tender})`;

  function askInTender(tender) {
    ask(question, { ...context, tender }, thread, form);
  }

  // The server sends "sources" first, then "done" with the answer (or "error").
  function onEvent(name, data) {
    if (name === "sources") {
      sources = data.sources;
      at(1);
      const text = readingNote(sources);
      if (text) note(text);
    } else if (name === "error") {
      throw new Error(data.detail);
    } else if (name === "done") {
      finished = true;
      clearTimeout(slow);
      showAnswer(box, data, sources, turn, question, askInTender, context);
    }
  }

  try {
    const response = await call("/chat/stream", {
      method: "POST", signal: request.signal, headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query, top_k: 5, scope: context.scope }),
    });
    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer = parseEvents(buffer + decoder.decode(value, { stream: true }), onEvent);
    }
    if (!finished) throw new Error("The connection was lost before the answer was complete.");
  } catch (error) {
    const stopped = error.name === "AbortError";
    box.dataset.state = stopped ? "stopped" : "error";
    const again = button("Ask again", () => {
      turn.remove();
      ask(question, context, thread, form);
    }, "btn btn-quiet btn-small");
    box.replaceChildren(el("p", { textContent: stopped ? "Stopped." : error.message }), again);
  } finally {
    clearTimeout(slow);
    working(false);
  }
}

/** The title of a tender; its number when no title is known. */
function tenderName(id, sources) {
  const fromList = tenders?.find((t) => t.id === id)?.title;
  const fromSources = sources.find((s) => s.tender_id === id)?.title;
  return fromList || fromSources || id;
}

/** A question to all tenders can land in the wrong one. The reader knows which one is meant: one click asks again inside it. */
function whichTender(sources, askIn, context, question) {
  if (context.tender || context.scope !== "library") return null;
  if (/(?<!\d)\d{8}(?!\d)/.test(question)) return null;       // the question already names its tender
  const allIds = sources.map((s) => s.tender_id).filter(Boolean);
  const ids = [...new Set(allIds)].slice(0, 4);
  if (!ids.length) return null;

  const choices = el("div", { className: "ideas" });
  for (const id of ids) {
    const title = tenderName(id, sources);
    choices.append(el("button", { type: "button", lang: "de", title: title, textContent: title, on: { click: () => askIn(id) } }));
  }
  return el("div", { className: "which" }, el("p", { textContent: "Did you mean one of these tenders? Ask again in:" }), choices);
}

/** Nothing was found: say so, and offer the other tenders and the related pages. */
function showRefusal(box, data, sources, question, askIn, context) {
  let why = "PageProof only answers when it finds the passage. Try other words, ask in German, or look at the related pages.";
  if (data.reason === "outcome") why = "Tender documents are written before the contract is awarded, so they do not say how the tender ended.";
  box.replaceChildren(
    el("p", { className: "answer-text", textContent: "Not found in the documents." }),
    el("p", { className: "muted", textContent: why }),
    whichTender(sources, askIn, context, question) || "",
    otherPlaces(sources) || "");
}

/** How long the answer took, in words. */
function timeText(data) {
  if (data.cached) return "Answered before";
  if (data.timings?.total >= 0.1) return `Answered in ${seconds(data.timings.total)}`;
  return "Answered at once";
}

/** Draw the finished answer into `box`. */
function showAnswer(box, data, sources, turn, question, askIn, context) {
  const citations = data.citations || [];
  box.dataset.state = data.refused ? "refused" : "done";
  if (data.refused) {
    showRefusal(box, data, sources, question, askIn, context);
    return;
  }

  const copy = button("Copy answer", async () => {
    await navigator.clipboard.writeText(`${question}\n${data.text}`);
    copy.textContent = "Copied";
    setTimeout(() => { copy.textContent = "Copy answer"; }, 1500);
  });
  box.replaceChildren(
    answerText(data.text, citations),
    proof({ ...data, citations }),
    el("div", { className: "answer-actions" }, copy, el("span", { className: "muted", textContent: timeText(data) })),
    whichTender(sources, askIn, context, question) || "",
    otherPlaces(sources) || "");

  // Asked again inside a tender from the start page: say which tender under the question.
  if (context.tender && turn.parentNode === threads.get("all")) {
    const title = tenders?.find((t) => t.id === context.tender)?.title || context.tender;
    turn.querySelector("h2").after(el("p", { className: "muted", lang: "de", textContent: title }));
  }
  // On a wide screen the proof appears beside the answer.
  const first = citations.find((c) => c.rel_path && c.quote);
  if (first && data.reason !== "table" && wide.matches && turn.isConnected) openDocument(first, first.page_start || 1, first.quote, first.page_end);
  requestAnimationFrame(() => turn.scrollIntoView({ block: "start" }));       // opening the document narrows the text and moves it
}

/** The conversation, the suggested questions and the input box. `key` chooses the conversation. */
function askArea(key, context, placeholder, ideas) {
  if (!threads.has(key)) threads.set(key, el("div", { className: "thread" }));
  const thread = threads.get(key);
  const field = el("textarea", { rows: 1, maxLength: 900, placeholder, attrs: { "aria-label": "Your question" } });

  function grow() {                                    // the box gets taller with the text
    field.style.height = "auto";
    field.style.height = `${Math.min(field.scrollHeight, 144)}px`;
  }

  function submit(event) {
    event.preventDefault();
    const text = field.value.trim();
    if (busy) {
      stop.abort();                                    // the button says "Stop"
      return;
    }
    if (!text) return;
    field.value = "";
    grow();
    ask(text, context, thread, form);
  }

  const askButton = el("button", { className: "btn", type: "submit", textContent: busy ? "Stop" : "Ask" });
  const form = el("form", { className: "ask", on: { submit: submit } },
    el("div", { className: "ask-box" }, field, askButton),
    el("p", { className: "muted", textContent: "English or German. Please verify important details on the marked page." }));

  field.addEventListener("input", grow);
  field.addEventListener("focus", wake);
  field.addEventListener("keydown", (event) => {       // Enter sends, Shift+Enter is a new line
    if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
    event.preventDefault();
    if (!busy) form.requestSubmit();
  });

  const suggestions = el("div", { className: "ideas", attrs: { "aria-label": "Suggested questions" } });
  for (const idea of ideas) suggestions.append(button(idea, () => ask(idea, context, thread, form), ""));
  return [thread, suggestions, form];
}

/* ========== 7. the three views ========== */
let tenders = null;         // names and numbers of all tenders, loaded at the start

function markCurrent() {
  const name = location.hash.split("/")[1] || "ask";
  for (const link of document.querySelectorAll("a[data-nav]")) {
    if (link.dataset.nav === name) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

/** One of the three dates at the top of a tender page. */
function factBox(tender, field, label) {
  const date = tender.dates[field];
  const box = el("div", { className: "fact" }, el("dt", { textContent: label }));
  if (!date) {
    box.append(el("dd", { textContent: "Not found automatically", data: { none: "" } }));
    return box;
  }
  box.append(el("dd", { textContent: date.value }));

  const show = button("Show in the document", () => openDocument({ ...date, collection: tender.collection }, date.page_start || 1, date.quote, date.page_end));
  const more = el("dd", { attrs: { style: "font-size:inherit;font-weight:400" } }, show);
  if (date.others.length) more.append(el("p", { className: "muted", textContent: `Other documents say ${date.others.join(", ")}` }));
  box.append(more);
  return box;
}

/** The folded list of all files of a tender. */
function fileList(tender) {
  const names = tender.files.map((f) => f.name);
  const list = el("ul");
  for (const file of tender.files) {
    const open = el("button", { type: "button", on: { click: () => openDocument({ ...file, collection: tender.collection }) } }, file.name);
    const nameTwice = names.indexOf(file.name) !== names.lastIndexOf(file.name);
    if (nameTwice) {
      const folder = file.rel_path.split("/").slice(-2, -1)[0];
      open.append(el("small", { textContent: folder }));
    }
    list.append(el("li", {}, open));
  }
  return el("details", { className: "files" }, el("summary", { textContent: `Files (${tender.files.length})` }), list);
}

async function tenderView(view, id) {
  const tender = await api(`/tenders/${encodeURIComponent(id)}`);
  document.title = `${tender.title} | PageProof`;
  const about = [tender.issuer, tender.place, tender.procedure, `Nr. ${tender.id}`].filter(Boolean).join(" · ");
  const facts = el("dl", { className: "facts" },
    factBox(tender, "submission", "Submit by"),
    factBox(tender, "opening", "Bids opened"),
    factBox(tender, "binding", "Bid valid until"));
  const ideas = ["Which documents must be submitted with the bid?", "What work has to be done?", "When does the work start and end?", "Is there a penalty for delay?"];
  view.append(
    el("h1", { lang: "de", textContent: tender.title }),
    el("p", { className: "about", lang: "de", textContent: about }),
    facts,
    fileList(tender),
    ...askArea(tender.id, { scope: "library", tender: tender.id }, "Ask about this tender", ideas));
}

async function askView(view) {
  const ideas = ["Which tenders are in Leipzig?", "How many tenders are there for roofing work?", "Welche Ausschreibungen haben eine Angebotsfrist im Mai 2023?"];
  view.append(
    el("h1", { textContent: "Find your tender details" }),
    el("p", { className: "about", textContent: "Search deadlines, requirements and quantities in English or German. Every answer shows its source page. For a single tender, include its number." }),
    ...askArea("all", { scope: "library" }, "Search all tenders", ideas));
  if (!threads.get("all").children.length) view.dataset.start = "";        // nothing asked yet: the box sits in the middle
}

const jobs = el("ul", { className: "docs", attrs: { "aria-live": "polite" }, hidden: true });    // uploads in progress; kept when the view changes
let refreshDocuments = () => {};

/** One uploaded document in the list, with its Delete button (two clicks). */
function documentItem(doc, reload) {
  const remove = button("Delete", async () => {
    if (!remove.dataset.sure) {                        // first click: ask
      remove.dataset.sure = "1";
      remove.textContent = "Really delete?";
      setTimeout(() => {
        delete remove.dataset.sure;
        remove.textContent = "Delete";
      }, 4000);
      return;
    }
    try {
      await api(`/documents/${encodeURIComponent(doc.id)}`, { method: "DELETE" });
      closeDocument();
    } catch (error) {
      banner(error.message, true);
    }
    reload();
  });
  const pages = doc.pages === 1 ? "1 page" : `${doc.pages} pages`;
  return el("li", {}, el("div", {}, el("strong", { textContent: doc.name }), el("p", { className: "muted", textContent: pages })), remove);
}

/** The area where files are dropped or chosen. */
function dropArea() {
  const input = el("input", { type: "file", multiple: true, className: "sr", id: "file-input", accept: ".pdf,.docx,.xlsx,.xlsm,.x83" });
  input.addEventListener("change", () => {
    for (const file of [...input.files]) upload(file);
    input.value = "";
  });

  const drop = el("div", { className: "drop" },
    input,
    el("strong", { textContent: "Drop files here" }),
    el("label", { className: "btn", htmlFor: "file-input", textContent: "Choose files" }),
    el("p", { className: "muted", textContent: "PDF, Word, Excel or GAEB X83. Scanned pages are read too, which takes a little longer." }));
  drop.addEventListener("dragover", (event) => {
    event.preventDefault();
    drop.dataset.over = "";
  });
  drop.addEventListener("dragleave", () => { delete drop.dataset.over; });
  drop.addEventListener("drop", (event) => {
    event.preventDefault();
    delete drop.dataset.over;
    for (const file of [...event.dataTransfer.files]) upload(file);
  });
  return drop;
}

async function documentsView(view) {
  const list = el("ul", { className: "docs" });
  const area = askArea("uploads", { scope: "uploads" }, "Ask about your documents", []);
  const heading = el("h2", { textContent: "Ask about your documents" });

  async function load() {
    const { documents } = await api("/documents");
    const any = documents.length > 0;
    list.hidden = !any;
    for (const node of [heading, ...area]) node.hidden = !any;     // nothing to ask about yet
    list.replaceChildren(...documents.map((doc) => documentItem(doc, load)));
  }

  refreshDocuments = load;
  view.append(
    el("h1", { textContent: "My documents" }),
    el("p", { className: "about", textContent: "Add your own files and ask about them. They stay on this computer." }),
    dropArea(), jobs, list, heading, ...area);
  await load();
}

function sleep(milliseconds) {
  return new Promise((resolve) => setTimeout(resolve, milliseconds));
}

/** Send one file to the server and show its progress until it is ready. */
function upload(file) {
  const bar = el("progress", { max: 1, value: 0, attrs: { "aria-label": `Progress of ${file.name}` } });
  const stage = el("p", { className: "muted", textContent: "Uploading" });
  const item = el("li", {}, el("div", {}, el("strong", { textContent: file.name }), bar, stage));
  jobs.append(item);
  jobs.hidden = false;

  function close() {
    item.remove();
    jobs.hidden = !jobs.children.length;
  }

  function fail(text, lead = "Not added: ") {
    bar.remove();
    stage.textContent = `${lead}${text}`;
    item.append(button("Dismiss", close));
  }

  /** Ask how far the server is, until the job is ready or failed. */
  async function follow(jobId) {
    let missed = 0;
    while (true) {
      await sleep(1200 * Math.max(1, jobs.children.length) * (missed + 1));     // many files: ask less often, the server limits requests
      let job;
      try {
        job = await api(`/documents/jobs/${jobId}`);
        missed = 0;
      } catch (error) {
        if (error.message !== "Unknown upload.") {
          missed += 1;
          if (missed < 6) continue;                    // try again a few times
        }
        fail(error.message);
        return;
      }
      bar.value = Math.max(0.2, job.progress);
      stage.textContent = job.stage;
      if (job.status === "failed") {
        fail(job.error || "it could not be read.");
        return;
      }
      if (job.status === "ready") {
        if (job.warning) {
          fail(job.warning, "");             // the text stays on screen: the document is incomplete, or was already there
          if (jobs.isConnected) refreshDocuments();
          return;
        }
        close();
        if (jobs.isConnected) refreshDocuments();
        return;
      }
    }
  }

  const xhr = new XMLHttpRequest();         // fetch cannot report upload progress
  xhr.open("POST", `${API}/documents?filename=${encodeURIComponent(file.name)}`);
  for (const [name, value] of Object.entries(headers({ "Content-Type": "application/octet-stream" }))) xhr.setRequestHeader(name, value);
  xhr.upload.onprogress = (event) => {
    if (event.lengthComputable) bar.value = 0.2 * (event.loaded / event.total);    // sending is the first 20%
  };
  xhr.onerror = () => fail("PageProof is not running.");
  xhr.onload = () => {
    let body = {};
    try {
      body = JSON.parse(xhr.responseText);
    } catch { /* not JSON */ }
    if (xhr.status === 202) follow(body.id);
    else if (xhr.status === 401) fail("an access key is needed.");
    else fail(body.detail || `error ${xhr.status}`);
  };
  xhr.send(file);
}

let drawing = 0;            // counts the views drawn, to know whether this one is still wanted

/** Draw the view that the address asks for. */
async function route() {
  const [, name = "", id = ""] = location.hash.split("/");
  drawing += 1;
  const mine = drawing;
  closeDocument();
  document.title = "PageProof";
  markCurrent();
  const page = el("div");                    // drawn off screen, then swapped in, so a slow answer never lands on another view
  try {
    if (name === "tender") await tenderView(page, id);
    else if (name === "documents") await documentsView(page);
    else await askView(page);
  } catch (error) {
    page.append(el("div", { className: "list empty" }, el("p", { textContent: error.message }), button("Try again", route, "btn btn-quiet btn-small")));
  }
  if (mine !== drawing) return;              // the reader has moved on
  $("view").toggleAttribute("data-start", "start" in page.dataset);
  $("view").replaceChildren(...page.childNodes);
  scrollTo(0, 0);
}

/* ========== 8. start ========== */
function start() {
  route();
  // The tender names and numbers make the numbers in an answer into links. Without them the answer still shows.
  api("/tenders").then((result) => { tenders = result.tenders; }).catch(() => {});
}

$("settings-btn").addEventListener("click", () => openSettings());
$("settings").querySelector(".tech").addEventListener("toggle", (event) => {
  if (event.target.open) showTech();
});
$("key-form").addEventListener("submit", (event) => {
  event.preventDefault();
  localStorage.setItem("pageproof.key", $("key-input").value.trim());
  $("key-input").value = "";
  $("settings").close();
  start();
});
$("viewer-close").addEventListener("click", closeDocument);
$("viewer-open").addEventListener("click", () => openFile(shown.doc, shown.page));
$("viewer-save").addEventListener("click", () => openFile(shown.doc, 1, true));
$("page-prev").addEventListener("click", () => openDocument(shown.doc, shown.page - 1));
$("page-next").addEventListener("click", () => openDocument(shown.doc, shown.page + 1));
$("page-zoom").addEventListener("click", () => {
  const on = $("viewer-body").classList.toggle("zoomed");
  $("page-zoom").textContent = on ? "Zoom out" : "Zoom in";
});
addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !$("viewer").hidden && !$("settings").open) closeDocument();
});
document.querySelector(".skip").addEventListener("click", (event) => {     // "#view" would be read as an address
  event.preventDefault();
  $("view").focus();
});
addEventListener("hashchange", route);
start();
watchServer();
