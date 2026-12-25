# Choosing the embedding model: Jina v3, BGE-M3, Arctic

The embedding model turns text into numbers, so a question can find a passage with the same meaning. PageProof needs one that works for German documents and both German and English questions, and fits on an 8 GB laptop GPU.

**Decision (25 December 2026): BGE-M3 stays the default.** Snowflake Arctic Embed L v2 is just as good in the full search, but not measurably better, so switching is not worth it.

## The story

| When | Model | Why |
| --- | --- | --- |
| September 2025 | Jina v3 | The first model that worked across German and English in this project |
| 11 November 2026 | **BGE-M3 (default today)** | Loads without running code from the internet, and its licence (MIT) allows commercial use. Jina v3 is non-commercial |
| 24 and 25 December 2026 | Arctic Embed L v2 (tested) | Free licence (Apache 2.0), same vector size, and it looked better on 20 hand-checked questions |

## Result on 320 hard questions

How often the right page is found. "Full search" is what a user gets: meaning, keywords, translation of English questions, and reranking. Ollama was off, and so were the stored deadlines.

| Model | Text in the index | Meaning only: 1st place | Meaning only: top 5 | Full search: 1st place | Full search: top 5 |
| --- | --- | ---: | ---: | ---: | ---: |
| Jina v3 (see limits) | original | 21.9% | 45.9% | 35.9% | 61.6% |
| Qwen3-Embedding-0.6B | original | 28.7% | 54.1% | not run | not run |
| BGE-M3 (default) | original | 28.1% | 52.5% | 38.8% | 65.6% |
| BGE-M3 | cleaned | 29.4% | 53.1% | 41.2% | 65.3% |
| Arctic Embed L v2 | cleaned | 27.8% | 56.2% | 43.1% | 65.0% |

Compare models only when the index text is the same. "Cleaned" means that split words are joined and dot leaders and page-number lines are removed.

## Is the difference real?

Each pair below was tested on the same questions. "Wins" counts the questions that only one of the two models got right. A p-value above 0.05 means the gap can be chance.

| Full search | Place | Wins | p |
| --- | --- | --- | ---: |
| Arctic against BGE-M3, both cleaned | 1st | 9 to 3 | 0.15 |
| Arctic against BGE-M3, both cleaned | top 5 | 8 to 9 | 1.00 |
| BGE-M3 against Jina v3, both original | 1st | 17 to 8 | 0.11 |
| BGE-M3 against Jina v3, both original | top 5 | 22 to 9 | 0.03 |
| BGE-M3 cleaned against original | 1st | 10 to 2 | 0.04 |

## What I learned

- **The first Arctic test was unfair.** Arctic seemed to win by 4 points, but its index held cleaned text and the BGE-M3 index did not. After I rebuilt BGE-M3 from the cleaned text, the gap fell to 2 points, which can be chance.
- **Cleaning the text helped about as much as a new model.** It moved more right pages to first place, but found no more pages in the top 5.
- **The reranker hides most of the difference between models.** It reads the candidates again and decides the final order.

## Limits

- The questions were written by gemma3:4b and not checked by hand. They are 80 facts, each asked in German and English, with and without the tender number. The four versions are related, so the p-values are somewhat optimistic.
- They are good for comparing models, not for saying how good the product is. For that, see the sealed test in [RESULTS.md](RESULTS.md).
- Jina v3 was run the way this project used it: with text prefixes, and without the model's own retrieval mode. Set up properly, it may do better.
- The app still uses the index with the original text. The cleaned one needs its deadlines extracted and a check on the hand-checked questions before it can become the default.

## Run it again

```bash
python evaluation/generate_hard_questions.py                     # only to write new questions
python scripts/data_processing/build_collections.py arctic-l-v2  # about 10 minutes on an RTX 4060 laptop

export RAGBOT_USE_LLM=false RAGBOT_USE_FACTS=false
export RAGBOT_QDRANT_COLLECTION=tender_arctic-l-v2_v1
export RAGBOT_EMBED_MODEL=Snowflake/snowflake-arctic-embed-l-v2.0 RAGBOT_EMBED_QUERY_PREFIX="query: "
python evaluation/run_eval.py --dataset evaluation/datasets/hard_320.json --dense      # meaning only
python evaluation/run_eval.py --dataset evaluation/datasets/hard_320.json --pipeline   # full search
```

Settings, commit and the rank for every question are saved in `evaluation/results/hard_320_dev_*.json`.
