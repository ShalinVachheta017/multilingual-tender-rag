# Evaluation

Search and answers are measured separately. Headline numbers are in the [README](../README.md#evaluation), every run with its settings in [RESULTS.md](RESULTS.md).

## Questions

- [48 hand-checked questions](../evaluation/datasets/g_de_en_48.json), German and English pairs, checked with [verify_questions.py](../evaluation/verify_questions.py). 32 for practice (dev), 16 for testing, with no tender in both.
- [320 machine-written questions](../evaluation/datasets/hard_320.json), only for comparing search settings. Not checked by hand.

## Search

| Check | Now (practice questions) | Script |
|---|---|---|
| Right page in the top 5 | 16 of 20 ([result](../evaluation/results/g_de_en_48_dev_tender_bge-m3_v4_current.json)) | [run_eval.py](../evaluation/run_eval.py) |
| Did a change make search worse? | Fails on a drop of more than 5 points | [check_regression.py](../evaluation/check_regression.py) |
| Typos, spelled-out umlauts, extra words | Typos and very long questions hurt (older index) | [run_robustness.py](../evaluation/run_robustness.py) |

<p align="center"><img src="img/eval_search_steps.svg" alt="Right page in the top 5 on the older index rises from 65% to 90% with translation and reranker" width="720"></p>

The chart is from the older index. The current index reaches 80% with both steps, and why it is lower is still open.

## Answers

| Check | Now (practice questions) | Script |
|---|---|---|
| Date, number or name is right | 21 of 28 ([result](../evaluation/results/answers_g_de_en_48_dev_gemma3-text-4b_current.json)) | [run_answers.py](../evaluation/run_answers.py) |
| Cited page is the labelled one | 13 of 19 | same |
| "Not found" at the right time | 4 of 4 trick questions refused, 1 of 28 refused by mistake | same |
| Every claim is in the passages (a second local model judges) | 33 of 39, all 48 questions, before the latest fixes ([result](../evaluation/results/judge_all_qwen3.5-2b.json)) | [judge.py](../evaluation/judge.py) |
| A planted line cannot change the answer | 0 of 12 attacks worked | [run_injection.py](../evaluation/run_injection.py) |
| 8 users at once | No errors, first words after about 20 s (older version) | [load_test.py](../evaluation/load_test.py) |

## What these numbers cannot tell you

- The practice questions were used to tune the system. Extra correct wordings for two question pairs raised answers from 18 to 21 of 28.
- One test question is worth 7 points, and the current version has no fresh test run.
- Every hand-checked question names the tender number. On the machine-written set, search does much worse without it.
- Word matching scores answers only approximately.
- CI runs the unit tests only, because it has no documents or GPU.
