# PageProof: questions about tender documents, answered with the page

Ask in German or English about hundreds of public tender documents. PageProof finds the page, answers with a link to it, and says "not found in the documents" when the evidence is missing. Everything runs on one laptop, with no cloud API.

*Kurz auf Deutsch: Fragen zu Vergabeunterlagen auf Deutsch oder Englisch stellen und eine Antwort mit Datei und Seite bekommen, komplett lokal.*

![An answer next to the PDF page it comes from, with the passage marked in yellow](docs/img/app_answer.png)

<!-- VIDEO A (30 s) goes here. -->

**Sealed test of version 2.0: 8 of 14 answers right, 2 of 2 trick questions refused.** It was run once, at commit `9c069d75`, and nothing was tuned on it. Later versions have no sealed result yet.

## Scanned pages (OCR)

Many tender files hold scans, pictures of paper with no text to search.

- **When it runs:** only on a page with fewer than 50 characters of real text. In the library that was 983 pages.
- **How:** the page is drawn at 300 DPI and read by Tesseract with German and English (`--oem 1 --psm 6`). Everything stays on the laptop.
- **Same pipeline afterwards:** the text is cleaned, cut into pieces and indexed like any other page, with its page number.
- **Proof on a scan:** a citation opens the page with the passage marked. In tests this worked for 6 of 8 quotes from scans and 28 of 28 quotes from text pages.
- **On questions about scans:** the right page was in the top 5 for 3 of 4 practice questions. That is too few to say much.
- **Not measured:** the error rate of the OCR itself. Tables and poor scans still come out with mistakes.

## How good is it now (version 2.1)

| Question | Result on practice questions |
| --- | --- |
| Is the right page in the top 5? | 16 of 20 |
| Is the answer correct? | 21 of 28 |
| Is the cited page the labelled one? | 13 of 19 |
| Does it refuse what it cannot answer? | 4 of 4 |
| Is the answer backed by the passages? (local judge model, all 48 questions) | 33 of 39 |

These questions were used to tune the system, so the numbers are optimistic. The judge was tested first on answers broken on purpose.

## Evaluation: how I check search and answers

Search and answers are measured apart. When an answer is wrong, this shows whether the right page was never found or the model misread it.

**Test questions:** 48 in [g_de_en_48.json](evaluation/datasets/g_de_en_48.json), German and English pairs, each checked by hand with [verify_questions.py](evaluation/verify_questions.py). Dev (32) and test (16) share no tender. A second set of 320 machine-written questions, [hard_320.json](evaluation/datasets/hard_320.json), is only for comparing search settings. It is not checked by hand.

### Search: does the right page come back?

| What is measured | File | Why it is needed | Result now (dev) |
| --- | --- | --- | --- |
| Right tender and right page in the top 1, 5 and 10, and how high it ranks (MRR) | [run_eval.py](evaluation/run_eval.py) | The model can only answer from pages that search hands to it | Tender 100%, page in top 5: 80% ([result](evaluation/results/g_de_en_48_dev_tender_bge-m3_v4_current.json)) |
| Did a change make search worse? Fails on a drop of more than 5 points | [check_regression.py](evaluation/check_regression.py) | A change can help one question and quietly break two | Old index against new: fails, 90% to 80% |
| Same question with typos, spelled-out umlauts or extra words | [run_robustness.py](evaluation/run_robustness.py) | Real users do not type clean questions | Measured on the old index only: typos and very long questions lose the most |

### Answers: is the reply right, and can the reader check it?

| What is measured | File | Why it is needed | Result now (dev) |
| --- | --- | --- | --- |
| Answer holds the expected date, number or name | [run_answers.py](evaluation/run_answers.py) | What the user cares about. It compares words, so it is approximate | 21 of 28 |
| Cited page is the labelled page | same | A right answer with the wrong page cannot be checked | 13 of 19 |
| Refuses what the documents do not say, and does not refuse what they do | same | An invented deadline is worse than "not found" | 4 of 4 refused, 1 of 28 refused by mistake |
| First step that failed, and seconds per step | same | Says what to fix next | [result](evaluation/results/answers_g_de_en_48_dev_gemma3-text-4b_current.json) |
| Everything stated is in the passages (a second local model judges) | [judge.py](evaluation/judge.py) | Catches claims added by the model | 33 of 39, all 48 questions, before the latest fixes ([result](evaluation/results/judge_all_qwen3.5-2b.json)) |
| A planted line tries to change the answer | [run_injection.py](evaluation/run_injection.py) | Uploaded documents are not trusted | 0 of 12 attacks got through, 0 cost the right answer |
| Waiting time with 1 to 8 users | [load_test.py](evaluation/load_test.py) | Shows where it stops being usable | About 0.4 answers a second, measured on an older version |

### What it has changed in this project

- **Stored dates.** The model got 2 of 8 date questions right. Code that compares stored dates gets 8 of 8.
- **Search in both languages.** With it and the reranker, page in top 5 was 90% of practice questions, against 70% with the reranker alone (old index).
- **Choice of search model.** A newer model looked 4 points better until both got the same cleaned text. Then it was a tie, so BGE-M3 stayed ([details](docs/EMBEDDING_MODELS.md)).
- **An agent was not built.** A second automatic search found no more pages (85 of 160 before and after).

### Run it yourself

Needs Qdrant, Ollama and an indexed library (the tender files are not in this repository):

```powershell
python evaluation/run_eval.py --dataset evaluation/datasets/g_de_en_48.json --split dev --rerank on --tag current
python evaluation/run_answers.py --split dev --tag current
python evaluation/run_injection.py
python evaluation/check_regression.py <old result>.json <new result>.json
```

Without any of that, `python -m pytest tests/unit` checks the code, and `check_regression.py` can compare the saved results in [evaluation/results](evaluation/results).

**What these numbers cannot tell you.** 20 questions have a labelled page, so one question is 5 points. Every hand-checked question names the tender number; on the 320 machine-written questions, search does much worse without it. CI runs the unit tests only, because it has no documents or GPU.

## What I built

- Reading: PDFs, scans (OCR), Word, Excel and GAEB X83 bills of quantities, each piece with its exact page
- Search: by meaning and by exact words, in German and English, then a reranker
- Answers: dates, issuers, filters and counts by code, everything else by a small local model
- Checks: a source that does not exist cannot be cited, quotes are looked up in the document, weak evidence is refused
- A FastAPI service with a web app: upload, live answers, and the PDF page with the passage marked
- The question set and the scripts that measure all of this

BGE-M3, bge-reranker-v2-m3, Gemma 3 and Qdrant are used as they are.

**Stack:** Python 3.12, Qdrant, BGE-M3, BM25, bge-reranker-v2-m3, Ollama (gemma3:4b, text only), Tesseract, FastAPI, HTML/JS, pytest, GitHub Actions

## How it works

![Offline pipeline](docs/img/pipeline_offline.svg)

![Online pipeline](docs/img/pipeline_online.svg)

The web app, the API and the evaluation call the same function, `answer()` in [src/core/qa.py](src/core/qa.py). So the evaluation measures what users get.

## The web app

![The start page: one box for a question in German or English](docs/img/app_start.png)

## Results

<!-- results:start -->
Default setting: hybrid search, reranker, German translation of English questions, gemma3-text:4b (test column: gemma3:4b and the older index). Generated by `evaluation/make_results.py`.

| | Dev now (tuned on) | Test, version 2.0 (run once) |
|---|---:|---:|
| Questions (answerable / trick) | 28 / 4 | 14 / 2 |
| Right tender in the top 5 | 100% | 100% |
| Right page in the top 5 | 80% | 90% |
| Answer correct | 75% | 57% |
| Right page cited in the answer | 68% | 67% |
| Trick questions refused | 100% | 100% |
| Answerable questions refused by mistake | 4% | 14% |
| Time to answer, median / slowest 5% | 1.644 s / 4.701 s | 4.259 s / 6.776 s |
<!-- results:end -->

- **Small numbers.** One test question is worth 7 points. Read them as signals.
- **Search is not the weak spot, the small model is.** Of the 7 wrong practice answers now, 4 had the right page in front of the model, 2 did not and 1 was refused by mistake.
- **The two columns are different versions.** Do not compare them directly. The current version has no fresh test result.
- **"Quote found in the source" does not mean "correct".** On the test, 2 of the 6 wrong answers still had this note.
- **Scoring compares words, numbers and dates.** I added other correct wordings for two practice question pairs after reading the answers, which raised practice from 18 to 21 of 28. The test has no such additions.

All runs, with settings and first failing step: [docs/RESULTS.md](docs/RESULTS.md).

## Guardrails

- Weak evidence is refused, and questions about how a tender ended are refused by code.
- Code writes the file and page, and looks the quote up in the document.
- Text inside documents is treated as data; links are removed unless the question asks for one.
- Uploads are checked for type, size and content; ZIP files cannot write outside their folder.
- Access key, rate limit and a queue in front of the model.

## What measuring taught me

| What I found | What I did |
| --- | --- |
| Answers took 9 to 13 s. Ollama also loaded the picture part of gemma3 and took too much of the 8 GB card | Text-only copy of the model: about 2 s, same number of right answers |
| English questions often missed the German page | Search in both languages. With the reranker, the right page is in the top 5 for 90% of practice questions; with the reranker alone, 70% (version 2.0; the current index reaches 80%) |
| A newer embedding model seemed 4 points better, but only its index had cleaned text | Same text for both: a tie, so BGE-M3 stays ([details](docs/EMBEDDING_MODELS.md)) |
| The model picked the wrong date on pages with several dates | Dates are stored while indexing and compared by code: 8 of 8 right, 2 of 8 before |
| 8 of 32 answers cited `datei.pdf`, the example from my own prompt | Example removed, the code writes the source: 0 of 32 |
| With the database down, every question got "not found" | An outage is now an error |
| The answer model leaves only about 1.2 GB of the card for the search models; above that everything is at least 15 times slower | Questions are embedded on the processor, half of the reranker is in main memory, and all models are unloaded after 5 minutes without a question |
| Would an agent help? An automatic second search found no more pages (85 of 160 before and after). Asking the model again after "not found" gave 10 answers, 7 of them wrong | Not built. The app offers the likely tenders instead: 95 of 160 when the right one is chosen |

## Try it

You need Python 3.12, Docker, [Ollama](https://ollama.com) and Tesseract with German. The tender files are not in this repository, but you can upload your own documents.

```powershell
git clone https://github.com/ShalinVachheta017/multilingual-tender-rag.git; cd multilingual-tender-rag
python -m venv .venv312; .\.venv312\Scripts\activate        # Linux: source .venv312/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cu128     # without an NVIDIA GPU: pip install torch
pip install -r requirements.txt; pip install -e .
docker compose up -d
ollama pull gemma3:4b; python scripts/deployment/text_only_model.py

$env:RAGBOT_API_KEY = "<choose-a-key>"; uvicorn src.api.main:app       # Linux: export RAGBOT_API_KEY=...
# open http://localhost:8000/app/#key=<choose-a-key> and upload a PDF
```

**Without Ollama:** set `RAGBOT_USE_LLM=false`. Code still answers dates, issuers and counts. Other questions show the closest lines and their page.

**Without any models or documents:** `python -m pytest tests/unit` and `python evaluation/make_results.py` work from the files in this repository.

<details><summary>Index a tender library of your own</summary>

Put the files into `data/raw/<8-digit tender id>/*.zip`, plus an Excel table with a `DTAD-ID` column.

```powershell
python scripts/data_processing/ingest.py
python scripts/data_processing/prepare_chunks.py --workers 12
python scripts/data_processing/build_collections.py bge-m3
python scripts/data_processing/extract_facts.py
python evaluation/run_answers.py --split dev        # measure; needs the original tenders
```

</details>

<details><summary>Problems and answers</summary>

- **Everything in Docker:** `docker compose --profile api up -d --build`. The image uses the CPU, so answers are slower.
- **`/health` returns 503:** Qdrant is not running. `points: 0` means that there is no library yet; uploads still work.
- **503 "RAGBOT_API_KEY is not set":** set the key. There is no default on purpose.
- **Slow answers on an 8 GB card:** use the text-only model above. `LLAMA_ARG_CACHE_RAM=0` before starting Ollama also saves main memory.
- **Qdrant version mismatch:** server and `qdrant-client` need the same minor version (1.20).
- **Settings:** every value in [src/core/config.py](src/core/config.py) can be set as `RAGBOT_<NAME>`.

</details>

## Limits

- Tables and sums are often wrong. Text inside older GAEB files and drawings is not read.
- Word, Excel and GAEB files work as uploads, but are not in the main index.
- One shared key, no user accounts, no follow-up questions.
- Lines in a document that give the model orders are removed by a word list. It was written with the test attacks in view, so a politely worded attack can still get through.

[Licence](LICENSE) · Author: Shalin Vachheta
