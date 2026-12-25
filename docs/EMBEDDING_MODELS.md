# Choosing the models: search and answers

The embedding model turns text into numbers, so a question can find a passage with the same meaning. PageProof needs one that works for German documents and both German and English questions, and fits on an 8 GB laptop GPU next to the reranker and the answer model.

**Decision (25 December 2026): BGE-M3 stays.** Snowflake Arctic Embed L v2 is just as good, but not measurably better, with or without the answer model.

## The story

| When | Model | Why |
| --- | --- | --- |
| September 2025 | Jina v3 | The first model that worked across German and English in this project |
| 11 November 2026 | **BGE-M3 (used today)** | Loads without running code from the internet, and its licence (MIT) allows commercial use. Jina v3 is non-commercial |
| 24 and 25 December 2026 | Arctic Embed L v2 (tested) | Free licence (Apache 2.0), same vector size, and it looked better in a first small check (20 questions, not saved) |

## Final comparison: same text, same code

"Full search" is what a user gets: meaning, keywords, translation of English questions, and reranking.

| | BGE-M3 | Arctic |
| --- | ---: | ---: |
| 320 hard questions, meaning only: right page first / in the top 5 | 25.0% / 52.2% | 30.3% / 54.4% |
| 320 hard questions, full search: right page first / in the top 5 | 40.0% / 65.3% | 41.2% / 64.4% |
| 28 practice questions with the answer model: right answers | 21 | 21 |
| 14 questions of the old sealed test (already used, no longer a test): right answers | 11 | 10 |

The 320 questions are 80 facts, each asked in four ways, so I count per fact. In the full search Arctic wins 10 facts and BGE-M3 7 for first place (p = 0.63), and 9 to 9 for the top 5 (p = 1.0). Arctic is a little better on meaning alone (19 to 9 for first place, p = 0.09), but the reranker decides the final order and evens it out.

## The first round

Before the final index, five models were compared on the 320 questions. "Cleaned" means that split words are joined and dot leaders and page-number lines are removed.

| Model | Text in the index | Meaning only: first | Meaning only: top 5 | Full search: first | Full search: top 5 |
| --- | --- | ---: | ---: | ---: | ---: |
| Jina v3 (see limits) | original | 21.9% | 45.9% | 35.9% | 61.6% |
| Qwen3-Embedding-0.6B | original | 28.7% | 54.1% | not run | not run |
| BGE-M3 | original | 28.1% | 52.5% | 38.8% | 65.6% |
| BGE-M3 | cleaned | 29.4% | 53.1% | 41.2% | 65.3% |
| Arctic Embed L v2 | cleaned | 27.8% | 56.2% | 43.1% | 65.0% |

BGE-M3 against Jina v3 in the full search: 16 facts to 7 for the top 5 (p = 0.09). That is likely, but not proven.

## The answer model

| Model (28 practice questions, BGE-M3) | Right answers | Refused by mistake |
| --- | ---: | ---: |
| gemma3:4b, text only (used today) | 21 | 1 |
| granite4:1b-h | 19 | 1 |
| qwen3.5:2b | 19 | 3 |

All three refused the 4 trick questions, and all three took between 2 and 3 seconds for a typical question. Code answers part of the 28 questions, so the gap between the models is larger than it looks.

**The 4B model was never too big for the GPU.** Ollama also loaded its picture part, about 0.9 GB that PageProof does not use. Together with the search models that was too much for the 8 GB card, Windows moved memory in and out, and a typical answer took 9 to 13 s. Without the picture part it takes 2 to 3 s when the laptop runs at full power, with the same number of right answers. [text_only_model.py](../scripts/deployment/text_only_model.py) makes that copy.

**The search models have less room than the free memory suggests.** The answer model reserves about 3.4 GB, and Windows with other open programs about 2 GB. In my tests the search models could then use only about 1.2 GB before everything became 15 to 300 times slower. So the question is now embedded on the processor (46 ms instead of 17 ms), and only half of the reranker stays on the card (its word table is in main memory, with the same scores). The card holds about 5.2 GB in total while answering. After 5 minutes without a question all models are unloaded, and only the memory of Windows and other programs is left. `RAGBOT_EMBED_ON_GPU` and `RAGBOT_GPU_IDLE_MINUTES` change this.

## What I learned

- **The first Arctic test was unfair.** Arctic seemed to win by 4 points, but its index held cleaned text and the BGE-M3 index did not. With the same text the gap is about 1 point.
- **A small gain can be chance.** Cleaned text first looked 2 points better. In the final index that gain was gone. I still use it, because the page numbers in the new index are exact: 440 of 440 sampled passages start on the page their label says, 384 of 431 before.
- **Measure where the time goes before buying a smaller model.** The slow part was memory, not the model.

## Limits

- The 320 questions were written by gemma3:4b and not checked by hand. They are good for comparing models, not for saying how good the product is. For that, see the sealed test of version 2.0 in [RESULTS.md](RESULTS.md).
- Jina v3 was run the way this project used it: with text prefixes, and without the model's own retrieval mode. Set up properly, it may do better.
- The practice and old test sets are small: one question more or less means nothing.

## Run it again

```bash
python scripts/data_processing/build_collections.py bge-m3 arctic-l-v2     # about 9 minutes per model on an RTX 4060 laptop
python scripts/data_processing/extract_facts.py                            # deadlines for BGE-M3
python scripts/data_processing/extract_facts.py --collection tender_arctic-l-v2_v4

# for Arctic, set these three first; without them BGE-M3 is measured
export RAGBOT_QDRANT_COLLECTION=tender_arctic-l-v2_v4
export RAGBOT_EMBED_MODEL=Snowflake/snowflake-arctic-embed-l-v2.0 RAGBOT_EMBED_QUERY_PREFIX="query: "

export RAGBOT_USE_LLM=false RAGBOT_USE_FACTS=false                         # search on its own
python evaluation/run_eval.py --dataset evaluation/datasets/hard_320.json --dense --tag dense
python evaluation/run_eval.py --dataset evaluation/datasets/hard_320.json --pipeline --tag pipeline
unset RAGBOT_USE_LLM RAGBOT_USE_FACTS                                      # with the answer model
python evaluation/run_answers.py --split dev
```

Settings, commit and the rank for every question are saved in `evaluation/results/`.
