#!/usr/bin/env python3
"""
AP Speed Benchmark — measures per-stage and total response times.

Usage:
    python benchmark.py                 # run all tests (3 rounds)
    python benchmark.py --rounds 5      # run all tests (5 rounds)
    python benchmark.py --url http://host:port  # custom server URL

Requires the backend to be running on the target URL.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time

import requests

DEFAULT_URL = "http://127.0.0.1:8000"

TESTS = [
    {
        "name": "DIRECT — simple math",
        "payload": {"user_input": "What is 3+4?", "session_id": "bench_direct"},
    },
    {
        "name": "DIRECT — general knowledge",
        "payload": {"user_input": "What is the capital of France?", "session_id": "bench_direct2"},
    },
    {
        "name": "MEMORY — recall context",
        "payload": {"user_input": "What do you know about me?", "session_id": "bench_memory"},
    },
    {
        "name": "DIRECT — greeting",
        "payload": {"user_input": "Hi, how are you?", "session_id": "bench_greeting"},
    },
]


def run_one(url: str, payload: dict) -> dict:
    """Send a single request and return timing data."""
    t0 = time.perf_counter()
    try:
        resp = requests.post(
            f"{url}/process",
            json=payload,
            headers={"Content-Type": "application/json"},
            timeout=60,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)

        if resp.status_code != 200:
            return {"error": f"HTTP {resp.status_code}", "total_ms": elapsed_ms}

        data = resp.json()
        timing = data.get("timing_ms", {})
        timing["http_total"] = elapsed_ms
        timing["mode"] = data.get("execution", {}).get("mode_used", "?")
        timing["success"] = data.get("execution", {}).get("success", False)
        return timing
    except requests.exceptions.ConnectionError:
        return {"error": "Connection refused — is the backend running?"}
    except Exception as e:
        return {"error": str(e)}


def print_table(rows: list[dict]) -> None:
    """Print a formatted results table."""
    cols = ["Test", "Mode", "Retrieval", "Decision", "Constraint", "Execution", "Total(BE)", "Total(HTTP)"]
    widths = [35, 10, 12, 12, 12, 12, 12, 14]
    header = "".join(c.ljust(w) for c, w in zip(cols, widths))
    print("\n" + header)
    print("-" * sum(widths))

    for r in rows:
        vals = [
            r.get("name", "")[:34],
            r.get("mode", "?"),
            f"{r.get('retrieval', '-')}",
            f"{r.get('decision', '-')}",
            f"{r.get('constraint', '-')}",
            f"{r.get('execution', '-')}",
            f"{r.get('total', '-')}",
            f"{r.get('http_total', '-')}",
        ]
        print("".join(str(v).ljust(w) for v, w in zip(vals, widths)))


def run_benchmark(url: str, rounds: int) -> None:
    """Run all tests for N rounds and print summary."""
    print(f"AP Speed Benchmark — {url}")
    print(f"Rounds: {rounds}")

    # Warm-up request
    print("\nWarm-up...", end=" ", flush=True)
    warmup = run_one(url, {"user_input": "ping", "session_id": "bench_warmup"})
    if "error" in warmup:
        print(f"FAILED: {warmup['error']}")
        sys.exit(1)
    print(f"OK ({warmup.get('http_total', '?')}ms)")

    all_results: dict[str, list[dict]] = {t["name"]: [] for t in TESTS}

    for r in range(rounds):
        print(f"\n--- Round {r + 1}/{rounds} ---")
        round_rows = []
        for test in TESTS:
            result = run_one(url, test["payload"])
            if "error" in result:
                print(f"  {test['name']}: ERROR — {result['error']}")
                continue
            result["name"] = test["name"]
            all_results[test["name"]].append(result)
            round_rows.append(result)

        print_table(round_rows)

    # Summary: averages across rounds
    print("\n" + "=" * 80)
    print("SUMMARY (averages across all rounds)")
    print("=" * 80)

    summary_rows = []
    for test in TESTS:
        results = all_results[test["name"]]
        if not results:
            continue

        avg = {"name": test["name"], "mode": results[0].get("mode", "?")}
        for key in ("retrieval", "decision", "constraint", "execution", "total", "http_total"):
            vals = [r[key] for r in results if isinstance(r.get(key), (int, float))]
            if vals:
                avg[key] = round(statistics.mean(vals), 1)

        summary_rows.append(avg)

    print_table(summary_rows)

    # Bottleneck analysis
    print("\nBottleneck Analysis:")
    for row in summary_rows:
        total = row.get("total", 0)
        if not total:
            continue
        decision_pct = round(row.get("decision", 0) / total * 100) if total else 0
        execution_pct = round(row.get("execution", 0) / total * 100) if total else 0
        print(f"  {row['name'][:35]}")
        print(f"    Decision: {row.get('decision', '-')}ms ({decision_pct}% of backend)")
        print(f"    Execution: {row.get('execution', '-')}ms ({execution_pct}% of backend)")
        http_overhead = round(row.get("http_total", 0) - total) if total else 0
        print(f"    HTTP overhead: ~{http_overhead}ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AP Speed Benchmark")
    parser.add_argument("--url", default=DEFAULT_URL, help="Backend URL")
    parser.add_argument("--rounds", type=int, default=3, help="Number of rounds")
    args = parser.parse_args()

    run_benchmark(args.url, args.rounds)
