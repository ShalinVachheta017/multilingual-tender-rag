# PageProof 2.0: what is done and what is left

Last verified: 24 December 2026.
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
- [x] Citation opens the PDF with the passage marked: 28 of 28 text quotes and 6 of 8 scan quotes in tests, and tried in the browser (24 Dec)
- [ ] 30-second video on the README (the file was never in the repository)

## Gate 5 - Finish version 2.0

The last stretch before job applications.

- [x] Sealed test run once on a clean commit: 8 of 14 right, 2 of 2 trick questions refused (24 Dec)
- [ ] Remove "Streamlit" from the 30-second video
- [ ] Make the 60 to 90 second technical video from the measured numbers
- [ ] Watch and approve both videos
- [x] README checked against the measured results (24 Dec)
- [x] Push to GitHub approved (24 Dec)
- [x] GitHub description updated (24 Dec)
- [ ] Rename the GitHub repository (optional)
- [x] Tag v2.0 (24 Dec)

### Gate 5 exit condition

GitHub shows the verified results of the sealed test, both videos, the new name and the tag v2.0.

## Immediate next action

Make the two videos, then rename the GitHub repository (optional).

## After version 2.0 (not needed for the tag)

- Version 2.1: a stronger answer model, then new sealed questions. The 16 test questions are used up and may not serve as a test again
- Confirm a second, hash-checked copy of `data/raw`: it is the only copy of the tenders
- Exact page ranking, questions that add up several pages
- User accounts with access per tender, HTTPS, secret storage
- Tracing (Phoenix or Langfuse), metrics and alerts; evaluation gate inside CI
- Qdrant snapshots, alias switching and rollback; timeouts
- OCR error rate, table extraction

## Version 2.1 - built (24 and 25 Dec 2026)

On branch `feature/v2.1-facts-and-context`. No sealed test has been run on it: the sealed result (8 of 14) belongs to v2.0.

- [x] New web page: tender list, tender page with key dates, proof beside the answer
- [x] Filters and counts across tenders, issuer, title, place and procedure answered by code
- [x] Questions about how a tender ended are refused by code
- [x] Keyword search inside the named tender; English questions reranked in German
- [x] Same number of passages in the app and the evaluation; time limit for the model
- [x] Practice questions: 21 of 28 right (as v2.0), 4 of 4 trick questions refused

Review of the whole repository on 25 December 2026 (code, evaluation, API and web app, newcomer's view, clean-up):

- [x] Two questions at once no longer break the reranker; answers made during an outage are not kept
- [x] A question about an unknown tender is not answered from other tenders; bidder-question dates and the like are not answered with the stored deadline
- [x] Exact page numbers for every passage; new index `_v4`
- [x] With Ollama down, the app translates with the small model and shows the closest lines
- [x] Slow answers explained and fixed: gemma3 without its picture part, from 9 to 13 s down to about 2 s
- [x] Embedding models compared again: BGE-M3 stays, Arctic ties ([details](docs/EMBEDDING_MODELS.md))
- [x] Corrective and agentic RAG measured, not built:
  - in 11 of 13 wrong answers the page was already found, so a second search cannot help there
  - an automatic second search inside the likely tenders: right page in the top 5 for 85 of 160 questions, before and after
  - asking the model again after "not found", one passage at a time: 10 refusals turned into answers, only 3 of them right
- [x] When a question names no tender and nothing is found, the app offers the likely tenders to choose from: 95 of 160 instead of 85 when the right one is chosen
- [x] Less graphics memory: about 5.2 GB in total while answering, nothing from PageProof after 5 minutes without a question ([details](docs/EMBEDDING_MODELS.md))
- [x] New web app layout: chat and PDF page in one window, no tender list, a download button for each cited PDF, dark mode, phone, a Stop button
- [x] Multi-query (3 rewrites per question) measured, not built: right page in the top 5 for 134 of 197 questions, 137 without it (top 10: 153 and 148)

Known limits, to pick up later in this order:

- [ ] New sealed questions, some without a tender id, with every page that holds the answer
- [ ] Tables and sums (q11), Word/Excel/GAEB files and 50 inner zip files not in the live index
- [ ] A planted line can still make the model say "not found" (1 of 12 attacks); none could change an answer
- [ ] Load test and robustness test again with the current code; no follow-up questions; one shared key
