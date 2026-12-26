"""Load test: how fast is the API for one user, and what happens with several at once?

    python evaluation/load_test.py --key <RAGBOT_API_KEY> --users 1 2 4 8 --per-user 4
    python evaluation/load_test.py --key <key> --cache-pass          # also: the same questions again, served from the cache

The server must be running (uvicorn src.api.main:app). Each virtual user asks questions from the question set, one after
the other, through the streaming endpoint with the cache OFF (so every answer is computed). For every level it reports
requests per second, the median / p95 / p99 of the first words (what a user waits for) and of the whole answer,
and the share of requests answered 503 "busy". Written to evaluation/results/load_<tag>.json with the server's settings.
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

import requests

HERE = Path(__file__).parent


def pct(values: list[float], q: float) -> float:
    """q = 0.5: the middle value; q = 0.95: only 5% are slower."""
    if not values:
        return 0.0
    ordered = sorted(values)
    return round(ordered[min(int(q * len(ordered)), len(ordered) - 1)], 3)


def ask(base: str, key: str, question: str, use_cache: bool) -> dict:
    t0 = time.perf_counter()
    first = None
    status = 200
    try:
        with requests.post(f"{base}/api/v1/chat/stream", headers={"X-API-Key": key}, stream=True, timeout=600,
                           json={"query": question, "top_k": 5, "scope": "library", "use_cache": use_cache}) as r:
            status = r.status_code
            error_seen = False
            for line in r.iter_lines(decode_unicode=True):
                if line.startswith("event: token") and first is None:
                    first = time.perf_counter() - t0
                if line.startswith("event: error"):
                    error_seen = True
                elif error_seen and line.startswith("data:"):
                    status = 503 if "busy" in line else 500
                    error_seen = False
    except requests.RequestException:
        status = 0
    return {"status": status, "first": first, "total": time.perf_counter() - t0}


def run_level(base: str, key: str, questions: list[str], users: int, per_user: int, use_cache: bool) -> dict:
    """`users` people ask at the same time, each `per_user` questions one after the other."""
    results: list[dict] = []
    lock = threading.Lock()

    def user(n: int) -> None:
        for i in range(per_user):
            res = ask(base, key, questions[(n * per_user + i) % len(questions)], use_cache)
            with lock:
                results.append(res)

    started = time.perf_counter()
    threads = []
    for n in range(users):
        threads.append(threading.Thread(target=user, args=(n,)))
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    wall = time.perf_counter() - started
    return level_numbers(users, results, wall)


def level_numbers(users: int, results: list[dict], wall: float) -> dict:
    ok, busy, errors = [], 0, 0
    for r in results:
        if r["status"] == 200:
            ok.append(r)
        elif r["status"] == 503:
            busy += 1
        else:
            errors += 1
    firsts, totals = [], []
    for r in ok:
        if r["first"] is not None:
            firsts.append(r["first"])
        totals.append(r["total"])
    mean = 0
    if totals:
        mean = round(statistics.mean(totals), 3)
    return {"users": users, "requests": len(results), "ok": len(ok), "busy_503": busy,
            "errors": errors, "seconds": round(wall, 1),
            "requests_per_s": round(len(ok) / wall, 3),
            "first_words_s": {"p50": pct(firsts, 0.5), "p95": pct(firsts, 0.95), "p99": pct(firsts, 0.99)},
            "answer_s": {"p50": pct(totals, 0.5), "p95": pct(totals, 0.95), "p99": pct(totals, 0.99), "mean": mean}}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    # 127.0.0.1, not "localhost": on Windows the IPv6 attempt adds a fixed ~2 s to every new connection
    p.add_argument("--base", default="http://127.0.0.1:8000")
    p.add_argument("--key", required=True)
    p.add_argument("--dataset", default=str(HERE / "datasets" / "g_de_en_48.json"))
    p.add_argument("--users", type=int, nargs="+", default=[1, 2, 4, 8])
    p.add_argument("--per-user", type=int, default=4)
    p.add_argument("--cache-pass", action="store_true", help="after the levels, ask the same questions again with the cache on")
    p.add_argument("--tag", default="")
    args = p.parse_args()

    qs = [q["question"] for q in json.loads(Path(args.dataset).read_text(encoding="utf-8"))["questions"]
          if q["answerable"] and q.get("split", "dev") == "dev" and not q.get("dropped")]
    info = requests.get(f"{args.base}/api/v1/info", headers={"X-API-Key": args.key}, timeout=30).json()
    print(f"server: model {info['model']}, max {info['max_concurrent_answers']} answers at once | {len(qs)} questions to draw from")
    ask(args.base, args.key, qs[0], False)   # warm-up, not counted

    levels = []
    print(f"{'users':>5} {'requests':>9} {'req/s':>7} {'first words p50/p95/p99':>26} {'answer p50/p95/p99':>24} {'busy':>5} {'err':>4}")
    for users in args.users:
        r = run_level(args.base, args.key, qs, users, args.per_user, use_cache=False)
        levels.append(r)
        f, a = r["first_words_s"], r["answer_s"]
        print(f"{users:5} {r['requests']:9} {r['requests_per_s']:7.2f} {f['p50']:8.2f}/{f['p95']:.2f}/{f['p99']:.2f} {a['p50']:10.2f}/{a['p95']:.2f}/{a['p99']:.2f} {r['busy_503']:5} {r['errors']:4}")
    cache = None
    if args.cache_pass:
        run_level(args.base, args.key, qs[:8], 1, 8, use_cache=True)            # fills the cache
        cache = run_level(args.base, args.key, qs[:8], 4, 2, use_cache=True)     # 16 repeats from 4 users
        print(f"cached repeats: {cache['requests']} requests, answer p50 {cache['answer_s']['p50']} s, p95 {cache['answer_s']['p95']} s, {cache['requests_per_s']} req/s")

    commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=HERE.parent).stdout.strip()
    out = HERE / "results" / f"load{'_' + args.tag if args.tag else ''}.json"
    out.write_text(json.dumps({"settings": {"model": info["model"], "embedder": info["embedder"], "reranker": info["reranker"],
                                            "max_concurrent_answers": info["max_concurrent_answers"], "per_user": args.per_user,
                                            "commit": commit, "machine_note": "one laptop, 8 GB GPU shared by embedder, reranker and Ollama"},
                               "levels": levels, "cached": cache}, indent=2), encoding="utf-8")
    print(f"written: {out}")


if __name__ == "__main__":
    sys.exit(main())
