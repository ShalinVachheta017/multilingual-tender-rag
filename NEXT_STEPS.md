# PageProof 2.0: what is done and what is left

Last verified: 24 December 2026. The older, longer plan is in [docs/archive/NEXT_STEPS_until_2026-12-06.md](docs/archive/NEXT_STEPS_until_2026-12-06.md).
A box is ticked only when the work was run and checked, not when the code merely exists.

## Gate 0 - Safe data and a runnable system

One folder per tender, one compatible set of services, tests that run anywhere.

- [x] Python 3.12 environment; Qdrant server and client on the same version
- [x] Safe unzip: no `../` escapes, limits on nesting and file size, one folder per tender
- [x] Index of 105 tenders (32,370 passages) with BGE-M3, plus the matching keyword index
- [x] Offline tests need no Qdrant, Ollama or model; CI runs them on GitHub
- [x] Database outage is an error, not "not found in the documents" (24 Dec)

## Gate 1 - Question set

48 questions: 24 German/English pairs, 32 for tuning (dev) and 16 kept sealed (test).

- [x] 48 questions written, with tender, file, page and expected answer
- [x] 32 dev questions checked by hand
- [x] 16 test questions (8 pairs) checked by hand (24 Dec)

## Gate 2 - Search

Find the right page, and prove each part helps.

- [x] Hybrid search (meaning + exact words), 100 candidates, reranker, one shared pipeline
- [x] Tender id on every passage; questions naming a tender stay inside it
- [x] Word, Excel and GAEB readers, compared against PDF only
- [x] Reranker and German translation measured on and off
- [x] Question language detected correctly when the title is German (24 Dec)

## Gate 3 - Answers

Correct, cited, or an honest refusal.

- [x] Two answer models compared; gemma3:4b chosen
- [x] Citation check, refusal test on trick questions, first failing stage of every miss
- [x] Answers come in the language of the question (24 Dec)
- [x] No invented file names in citations: 8 of 32 before, 0 of 32 after (24 Dec)
- [x] File and page in a citation are written by code, not by the model; facts from the tender table have their own label (24 Dec, branch)
- [x] Deadline questions answered by code from dates stored at indexing: 8 of 8 dev questions right, with the right page (24 Dec, branch)
- [x] Trick questions refused 4 of 4 with the new answer format; the label now says only "Quote found in the source" (24 Dec, branch)
- [x] Full run on the 32 dev questions: 21 of 28 right, 15 before the change, both with the final scorer (24 Dec)
- [x] `feature/checked-citations` merged into main, on this computer (24 Dec)
- [x] Scorer accepts right answers in either language and format (24 Dec)

## Gate 4 - App and serving

Something a person can open and use.

- [x] FastAPI service and web app: upload, streamed answers, source pages
- [x] API key, rate limit, request queue, answer cache
- [x] Load test with 1 to 8 users; time per stage (p50 and p95)
- [x] Docker image for the API; database starts without an API key (24 Dec)
- [ ] CLAUDE: citation opens the PDF with the passage marked (works in tests on 28 of 28 text quotes and 6 of 8 scan quotes; not yet tried in the browser)
- [x] 30-second video on the README

## Gate 5 - Finish version 2.0

The last stretch before job applications.

- [x] Sealed test run once on a clean commit: 8 of 14 right, 2 of 2 trick questions refused (24 Dec)
- [ ] CLAUDE: remove "Streamlit" from the 30-second video
- [ ] CLAUDE: make the 60 to 90 second technical video from the measured numbers
- [ ] YOU: watch and approve both videos
- [ ] BOTH: final README check
- [ ] YOU: approve the push to GitHub
- [ ] BOTH: rename the GitHub repository and update its description
- [ ] CLAUDE: tag v2.0

### Gate 5 exit condition

GitHub shows the verified results of the sealed test, both videos, the new name and the tag v2.0.

## Immediate next action

Try the highlighting in the app (http://localhost:8000/app/), then read the README once from top to bottom.

## After version 2.0 (not needed for the tag)

- Version 2.1: a stronger answer model, then new sealed questions. The 16 test questions are used up and may not serve as a test again
- Confirm a second, hash-checked copy of `data/raw`: it is the only copy of the tenders
- Exact page ranking, questions that add up several pages
- User accounts with access per tender, HTTPS, secret storage
- Tracing (Phoenix or Langfuse), metrics and alerts; evaluation gate inside CI
- Qdrant snapshots, alias switching and rollback; timeouts and a sources-only mode when the model is down
- OCR error rate, table extraction, embedder comparison on the full question set
