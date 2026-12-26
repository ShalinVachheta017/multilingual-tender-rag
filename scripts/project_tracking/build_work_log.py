"""Build the repository work log from Git.

The only source of commit history is Git. The system-baseline snapshot is
deliberately dated and points back to NEXT_STEPS.md so it cannot be mistaken
for a live health check.
"""

from __future__ import annotations

import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


DAILY_NOTES = {
    "2026-12-26": "Reviewed bugs, robustness, scalability and design, then fixed: a failed re-upload deleted the good copy; dates before a time were reported as not found; citations in library-wide answers could not be opened; unfinished uploads are removed at start; limits on waiting uploads, pages and unpacked size; failed OCR is reported; a full answer queue says busy at once and cached or table answers skip it; keyword index written safely and reloaded when it changes; lines that give the model orders never reach the prompt. Dev answers unchanged (75% correct, 68% right page cited); page@5 stays 80% (removing duplicate passages did not help). Added an Evaluation section to the README and updated its results table. Measured model routing and semantic caching and built neither: the small models answered nothing the 4B model missed, and questions about another deadline looked more alike than the same question in English. Another review of the whole repository then fixed: uploaded passages listed twice when a question named two tenders; the road filter could not match words such as Bundesstraße or Kreisstraße; keyword search skipped uploads when a question held a tender number; a failed upload left the embedder on the graphics card; the answer check counted a same-named file of another tender as the right page, and --model did not change the translation model. Added plain-English reading guides and comments to across.py, facts.py and guard.py; the logic is unchanged.",
    "2025-08-07": "Created the first RAG repository shape, configuration, GPU batch embedding, requirements, and a Milvus-ready pipeline.",
    "2025-08-12": "Replaced Milvus with Qdrant and added the first Qdrant pipeline, Compose setup, tests, and privacy ignores.",
    "2025-08-13": "Added a Qdrant RAG API and Streamlit UI, then merged the migration work.",
    "2025-08-21": "Consolidated a Qdrant-only core with reranking and structured answers, followed by dependency and README updates.",
    "2025-08-31": "Applied an error-fixing pass to the early retrieval application.",
    "2025-09-05": "Worked on Tesseract OCR and document-loading support; the commit message records that errors remained.",
    "2025-09-13": "Reorganized the repository, replaced environment setup, and added libraries for the next pipeline iteration.",
    "2025-09-14": "Added the query and search path, packaging configuration, and ingest/embed/search scripts.",
    "2025-09-16": "Extended OCR, logging, multilingual embedding, and fallback chatbot UI behavior.",
    "2025-09-26": "Diagnosed retrieval errors, then recorded successful Qdrant embedding with Jina 1024; retrieval sanity checks were still pending.",
    "2025-10-04": "Added a system diagram to explain the RAG flow.",
    "2025-10-05": "Expanded production-oriented documentation, README guidance, and Mermaid/diagram assets.",
    "2025-10-14": "Attempted hybrid retrieval, added BM25/evaluation strategy work, and removed duplicate or unused UI artifacts.",
    "2025-10-31": "Reorganized code into production-style src, API, scripts, docs, and evaluation areas.",
    "2025-11-02": "Added FastAPI, BM25, manual evaluation, caching explanations, and embedding-cache work before UI testing.",
    "2026-05-11": "Reformatted the README for clearer structure without changing the application pipeline.",
    "2026-11-04": "Defined Tender RAG 2.0, audited the corpus and defects, added staged plans, then removed dead code and simplified entry points, retrieval, configuration, and logging.",
    "2026-11-10": "Rebuilt the environment on Python 3.12 after Windows Smart App Control blocked unsigned binaries, matched Qdrant server and client (1.20), and fixed the Jina v3 loading errors (sentence-transformers 5.x cache_dir clash, missing einops).",
    "2026-12-25": "Without Ollama, English questions are translated by a small model and the closest four lines are shown. Wrote 320 harder search questions (by gemma3:4b, not checked by hand) and compared Jina v3, Qwen3-0.6B, BGE-M3 and Snowflake Arctic L v2. The first Arctic result was unfair because only its index held cleaned text; after rebuilding BGE-M3 from cleaned text the full search is a tie (right page first 43% against 41%, in the top 5 65% against 65%), so BGE-M3 stays. Details in docs/EMBEDDING_MODELS.md. Tried four smaller answer models: none beat gemma3:4b. Then a review of the whole repository from five sides (answer code, evaluation, API and web app, newcomer, clean-up) and the fixes: one question at a time on the models, small translation and closest lines when Ollama is down, no answers from another tender, exact page numbers (new index _v4), failed uploads removed, no contact data in API replies, unused files deleted. Found why answers took 10 to 30 s: Ollama also loaded the picture part of gemma3, which overfilled the 8 GB card; the text-only copy answers in about 2 s. Repeated BGE-M3 against Arctic with the answer model: 21 of 28 each on the practice questions, 11 and 10 of 14 on the old test, so BGE-M3 stays. Corrective and agentic RAG looked at and not built. Later the same day: less graphics memory (questions embedded on the processor, half of the reranker in main memory, all models unloaded after 5 minutes without a question; about 5.2 GB in total while answering, nothing from PageProof when idle; still 21 of 28 and 4 of 4, about 0.3 s slower per question). Keyword scores from a word table: 1.4 ms instead of 130 ms, same results. Measured and dropped: an automatic second search in the likely tenders (85 of 160 before and after), asking again after a refusal (3 of 10 new answers right), reranking 20 instead of 40, removing the tender number from the search text (120 and 118 of 160). Built instead: the app offers the likely tenders when nothing is found. New web app layout with list, chat and PDF page in one window. Answers were slower that day (7 to 10 s from the model), with the old code too: the laptop ran in its Silent power plan.",
    "2026-12-24": "32 dev questions checked by hand; scorer, answer language and the 'database down looks like not found' bug fixed; gemma3:4b made the default. Clean-up of old code and documents. On the branch feature/checked-citations: file and page in a citation are written by code, a click opens the PDF with the passage marked, deadlines are read at indexing and answered by code, comparisons search each tender separately, qa.py split into retrieval, llm, citations and facts, a second model call checks the quote, planted links are removed. Dev result: 18 of 28 right (12 before); after the scorer accepted other correct wordings for two question pairs, 21 of 28 (15 before), 4 of 4 trick questions refused, 1 wrongly refused, 4.5 s per answer (3.2 s before). All 6 extra right answers are deadline questions; the model itself still gets 13 of 20. Cleaning empty lines and dots out of the passages was tried and dropped: no gain, weaker refusals. Checked the 16 test questions by hand and ran the sealed test once: 8 of 14 right, 2 of 2 trick questions refused, 2 wrongly refused, right page in the top 5 for 90%; deadlines by code 4 of 4, the model 4 of 10.",
    "2026-12-06": "Reviewed the whole repository and set the RAG 2.0 plan: four tasks plus a reliability pack (reproducible result files, failure-stage log, abstention test, citation check, CI gate, latency), found that the evaluation skips the reranker and that the candidate pool equals the final count, and found that only PDFs are indexed (GAEB, Word and Excel files are not). Plan and two-video outline are in NEXT_STEPS.md. Then built most of it: candidate pool fixed (search 100, rerank, then cut); one shared answer() for API, UI and evaluation, with a refusal gate on the reranker score and whole-chunk context packing (the UI had never answered from search hits because it compared an RRF score with 0.35); run_eval.py can measure the real pipeline with settings, git commit and latency in every result; new run_answers.py (answer match, citation check, abstention, failure stage, latency per stage), make_results.py (RESULTS.md and a numbers sheet) and check_regression.py; Word, Excel and GAEB .x83 readers (11,561 new chunks) and copy_collection.py for a _v2 index; BM25 character n-grams option for German compounds; no default API key, per-client rate limit, /health checks Qdrant; GitHub Actions CI (ruff + unit tests); README rewritten; v1 evaluation report archived; two Video A drafts rendered locally (not in Git). Renamed the project PageProof, with a horizontal 30 s video in the README. Moved everything from Streamlit to FastAPI: web app in ui/web (upload of PDF, Word, Excel and GAEB, streamed answers with source cards, scope selector, speed panel), uploads index, answer cache, request queue, API key and rate limit; measured load (about 0.4 answers per second on the shared 8 GB GPU, p95 about 24 s at 8 users), prompt-cache effect (small) and robustness (typos and very long questions hurt most). Audited the chunk text and found the only cleaning was strip(): 27% of chunks had words split at the line end, 27% dot or underscore leaders, 14% page-number lines, 3% symbol-font glyphs. Added clean_text (joins split words, fixes ligatures and odd spaces, drops control characters, leaders and page lines; 9% fewer characters, split words 8,597 to 1,249) applied when chunks are embedded, so OCR does not run again; the cleaned index is not built yet and needs the verified questions to measure. Query embedder now loads in half precision (about 1.1 GB instead of 2.2 GB of GPU memory). Gentle GPU mode for indexing: half-precision embedder, batch 16, token cap 768, no cache flush per call, a 1 s rest per 64 chunks (640 real chunks: peak GPU memory 2.9 GB to 1.4 GB, average utilisation 61% to 51% at the same speed; without the rest 48 chunks/s at 89%). Repo check found and fixed: the reranker blend added the raw search score, which for a keyword-only hit is a BM25 score above 10, so keyword hits drowned the reranker (now a rank-based score: dev page recall@5 65% to 75%, MRR 0.38 to 0.46, German no longer hurt; scope 'all' also stopped refusing questions about uploaded files); Qdrant Docker healthcheck could never pass (no curl in the image); localhost replaced by 127.0.0.1 in the Qdrant and Ollama fallback URLs; Word, Excel and GAEB text was not cleaned; deprecated fitz import and autocast removed; live-server scripts that ran at import and needed a default API key moved out of tests/ to scripts/manual_checks; a flaky cache test on the 15 ms Windows clock fixed. README now shows the 30-second video inline as a GIF (GitHub does not play a repo MP4 inside a README), with the MP4 linked for sound.",
    "2026-11-11": "Started the corpus from zero (one folder per tender, safe unzip, tender metadata finally attached), made BGE-M3 the default embedder, added parallel read/OCR workers, a saved-chunk file so OCR runs once, three full collections (BGE-M3, Qwen3-0.6B, Jina v3, 32,370 points each after fixing a bug that overwrote 4.7% of chunks), resumable GPU indexing, and a 48-question German/English evaluation set with a retrieval check. Made main the only branch (old lines kept as tags), and wrote the next steps, the README plan and the Advanced RAG 2.0 backlog into NEXT_STEPS.md.",
}


STAGES = [
    {
        "key": "foundation",
        "name": "Foundation",
        "label": "RAG 0.1",
        "start": "2025-08-07",
        "end": "2025-08-07",
        "summary": "Repository, configuration, embedding, and Milvus pipeline.",
    },
    {
        "key": "vector",
        "name": "Vector retrieval",
        "label": "RAG 1.0",
        "start": "2025-08-12",
        "end": "2025-09-26",
        "summary": "Qdrant, API, Streamlit, OCR, multilingual embeddings, and retrieval debugging.",
    },
    {
        "key": "hybrid",
        "name": "Hybrid and evaluation",
        "label": "RAG 1.x",
        "start": "2025-10-04",
        "end": "2025-11-02",
        "summary": "Diagrams, hybrid/BM25, FastAPI, evaluation, caching, and production-style layout.",
    },
    {
        "key": "bridge",
        "name": "Documentation bridge",
        "label": "Maintenance",
        "start": "2026-05-11",
        "end": "2026-05-11",
        "summary": "README structure and readability updates.",
    },
    {
        "key": "tender2",
        "name": "PageProof 2.0",
        "label": "Current",
        "start": "2026-11-04",
        "end": "9999-12-31",
        "summary": "Project definition, corpus evidence, staged plan, simplification refactor, and the from-zero rebuild (per-tender corpus, BGE-M3, mini evaluation).",
    },
]


@dataclass
class FileChange:
    status: str
    paths: list[str]


@dataclass
class Commit:
    full_hash: str
    short_hash: str
    day: str
    subject: str
    refs: str
    parents: str
    changes: list[FileChange]


def git(*args: str, check: bool = True) -> str:
    result = subprocess.run(
        ["git", "-C", str(ROOT), *args],
        check=check,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.stdout.strip("\n")


def parse_commits() -> list[Commit]:
    history_refs = git(
        "for-each-ref",
        "--format=%(refname)",
        "refs/heads",
        "refs/remotes/origin",
        "refs/tags",
    ).splitlines()
    if not history_refs:
        return []

    raw = git(
        "log",
        "--reverse",
        "--date=short",
        "--find-renames",
        "--pretty=format:%x1e%H%x1f%h%x1f%ad%x1f%s%x1f%D%x1f%P",
        "--name-status",
        *history_refs,
    )
    commits: list[Commit] = []
    seen: set[str] = set()
    for block in raw.split("\x1e"):
        block = block.strip()
        if not block:
            continue
        lines = block.splitlines()
        fields = lines[0].split("\x1f")
        if len(fields) != 6 or fields[0] in seen:
            continue
        seen.add(fields[0])
        changes: list[FileChange] = []
        for line in lines[1:]:
            parts = line.split("\t")
            if len(parts) >= 2:
                changes.append(FileChange(parts[0], parts[1:]))
        commits.append(
            Commit(
                full_hash=fields[0],
                short_hash=fields[1],
                day=fields[2],
                subject=fields[3],
                refs=fields[4],
                parents=fields[5],
                changes=changes,
            )
        )
    return commits


def stage_for(day: str) -> dict[str, str]:
    for stage in STAGES:
        if stage["start"] <= day <= stage["end"]:
            return stage
    return STAGES[-1]


def change_kind(status: str) -> str:
    return {
        "A": "Added",
        "M": "Modified",
        "D": "Deleted",
        "R": "Renamed",
        "C": "Copied",
        "T": "Type changed",
        "U": "Unmerged",
        "X": "Unknown",
        "B": "Pairing broken",
    }.get(status[:1], status)


def change_counts(changes: list[FileChange]) -> Counter[str]:
    counts: Counter[str] = Counter()
    for change in changes:
        counts[change_kind(change.status)] += 1
    return counts


def changed_areas(changes: list[FileChange]) -> list[str]:
    areas: set[str] = set()
    for change in changes:
        for path in change.paths:
            areas.add(path.split("/", 1)[0])
    return sorted(areas, key=str.casefold)


def ref_snapshot() -> list[str]:
    output = git(
        "for-each-ref",
        "--format=%(refname:short) -> %(objectname:short)",
        "refs/heads",
        "refs/remotes/origin",
        "refs/tags",
    )
    return _non_empty_lines(output)


def _non_empty_lines(text: str) -> list[str]:
    lines = []
    for line in text.splitlines():
        if line:
            lines.append(line)
    return lines


def working_tree() -> list[str]:
    output = git("status", "--short", "--untracked-files=normal")
    return _non_empty_lines(output)


def stage_counts(commits: list[Commit]) -> Counter[str]:
    counts: Counter[str] = Counter()
    for commit in commits:
        counts[stage_for(commit.day)["key"]] += 1
    return counts


def format_commit_changes(commit: Commit) -> list[str]:
    if not commit.changes:
        if len(commit.parents.split()) > 1:
            return ["- Merge commit; Git reports no direct file list for this merge in the default history view."]
        return ["- No file-status rows were reported for this commit."]

    groups: dict[str, list[str]] = defaultdict(list)
    for change in commit.changes:
        kind = change_kind(change.status)
        if kind in {"Renamed", "Copied"} and len(change.paths) >= 2:
            rendered = f"`{change.paths[0]}` -> `{change.paths[1]}`"
        else:
            quoted = []
            for path in change.paths:
                quoted.append(f"`{path}`")
            rendered = " / ".join(quoted)
        groups[kind].append(rendered)

    lines: list[str] = []
    order = ["Added", "Modified", "Deleted", "Renamed", "Copied", "Type changed", "Unmerged", "Unknown", "Pairing broken"]
    for kind in order:
        paths = groups.get(kind, [])
        if not paths:
            continue
        lines.append(f"- {kind} ({len(paths)}):")
        for path in paths:
            lines.append(f"  - {path}")
    return lines


def build_work_log(commits: list[Commit], tree: list[str]) -> str:
    """The whole WORK_LOG.md as one text."""
    by_day: dict[str, list[Commit]] = defaultdict(list)
    for commit in commits:
        by_day[commit.day].append(commit)

    lines = header_lines(commits, by_day, tree)
    add_era_overview(lines, commits)
    lines.extend(
        [
            "",
            "## Daily history",
            "",
            "Every unique commit appears once below. File operations come directly from Git name-status output.",
            "",
        ]
    )
    for day in sorted(by_day):
        add_day(lines, day, by_day[day])
    lines.extend(
        [
            "## Rebuild",
            "",
            "From the repository root:",
            "",
            "```powershell",
            ".\\.venv\\Scripts\\python.exe scripts\\project_tracking\\build_work_log.py",
            "```",
            "",
            "This rewrites this log from Git.",
            "",
        ]
    )
    return "\n".join(lines)


def header_lines(commits: list[Commit], by_day: dict, tree: list[str]) -> list[str]:
    branch = git("branch", "--show-current") or "detached HEAD"
    head = git("rev-parse", "--short", "HEAD")
    origin = git("remote", "get-url", "origin", check=False) or "No origin remote configured"
    refs = ref_snapshot()
    lines = [
        "# Repository Work Log",
        "",
        f"Generated on {date.today().isoformat()} from the complete local Git object graph after refreshing `origin`.",
        "",
        "> Scope: unique commits reachable from local branches, tags, and local `origin/*` tracking refs. Git tracks files, not empty folders, so folder changes are inferred from file paths. Era names are working labels inferred from the commits, not release tags.",
        "",
        "## Current checkpoint",
        "",
        f"- Branch: `{branch}`",
        f"- HEAD: `{head}`",
        f"- Origin: `{origin}`",
        f"- Unique commits: **{len(commits)}**",
        f"- Active commit dates: **{len(by_day)}**",
        f"- Latest commit date in the graph: `{max(by_day)}`",
        "- Product checkpoint: **version 2.1, built and reviewed**. See `NEXT_STEPS.md`.",
        "",
        "### Refs included",
        "",
    ]
    for ref in refs:
        lines.append(f"- `{ref}`")
    lines.extend(["", "### Working tree when regenerated", ""])
    for item in tree:
        lines.append(f"- `{item}`")
    if not tree:
        lines.append("- Clean")
    return lines


def add_era_overview(lines: list[str], commits: list[Commit]) -> None:
    counts = stage_counts(commits)
    lines.extend(
        [
            "",
            "## Era overview",
            "",
            "| Working era | Date range | Commits | What the repository reached |",
            "| --- | --- | ---: | --- |",
        ]
    )
    for stage in STAGES:
        end = stage["end"]
        if end == "9999-12-31":
            end = "current"
        lines.append(
            f"| {stage['label']}: {stage['name']} | {stage['start']} to {end} | {counts[stage['key']]} | {stage['summary']} |"
        )


def add_day(lines: list[str], day: str, day_commits: list[Commit]) -> None:
    all_changes = []
    for commit in day_commits:
        all_changes.extend(commit.changes)
    counts = change_counts(all_changes)
    stage = stage_for(day)
    summary = DAILY_NOTES.get(day, "Recorded repository work; see the commit and file details below.")

    parts = []
    for kind in ["Added", "Modified", "Deleted", "Renamed", "Copied"]:
        if counts[kind]:
            parts.append(f"{kind.lower()} {counts[kind]}")
    change_summary = ", ".join(parts) or "no direct file-status rows"

    quoted_areas = []
    for area in changed_areas(all_changes):
        quoted_areas.append(f"`{area}`")
    areas = ", ".join(quoted_areas) or "merge metadata only"

    lines.extend(
        [
            f"### {day}",
            "",
            f"**{stage['label']}: {stage['name']}.** {summary}",
            "",
            f"- Commits: **{len(day_commits)}**",
            f"- File events: {change_summary}",
            f"- Areas touched: {areas}",
            "",
        ]
    )
    for commit in day_commits:
        lines.extend(
            [
                f"#### `{commit.short_hash}` {commit.subject}",
                "",
                f"- Full hash: `{commit.full_hash}`",
            ]
        )
        if commit.refs:
            lines.append(f"- Refs: `{commit.refs}`")
        lines.extend(format_commit_changes(commit))
        lines.append("")


def main() -> None:
    commits = parse_commits()
    if not commits:
        raise SystemExit("No commits were found in the repository.")
    for _ in range(2):      # the second pass lists WORK_LOG.md itself as changed
        (ROOT / "WORK_LOG.md").write_text(build_work_log(commits, working_tree()), encoding="utf-8", newline="\n")
    days = set()
    for commit in commits:
        days.add(commit.day)
    print(f"Wrote {ROOT / 'WORK_LOG.md'}: {len(commits)} commits, {len(days)} dates")


if __name__ == "__main__":
    main()
