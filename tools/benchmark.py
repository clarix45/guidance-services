#!/usr/bin/env python3
"""Reproducible lookup benchmark for the technical documentation.

Loads the 500-record sample dataset, then measures three lookup strategies at
several sizes using ``time.process_time`` (CPU time, immune to other processes).

    python tools/benchmark.py

Prints a Markdown table that can be pasted into the documentation.
"""
from __future__ import annotations

import csv
import json
import random
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from dsa_core import HashTable, binary_search_index, merge_sort  # noqa: E402

DATA = ROOT / "data" / "sample_requests_500.csv"
SIZES = (500, 1000, 2000)
PROBES = 5000
ROUNDS = 5


def load_records() -> list[dict]:
    with DATA.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def expand(base: list[dict], size: int) -> list[dict]:
    """Repeat the dataset until it reaches ``size`` with unique references."""
    out: list[dict] = []
    index = 0
    while len(out) < size:
        source = base[index % len(base)]
        record = dict(source)
        record["reference"] = f"{source['reference']}-{index // len(base)}"
        out.append(record)
        index += 1
    return out


def time_probes(fn, keys) -> float:
    start = time.process_time()
    for key in keys:
        fn(key)
    return (time.process_time() - start) / len(keys) * 1e6


def main() -> None:
    base = load_records()
    print(f"dataset: {DATA.name} ({len(base)} records)")
    print()
    print("| n | hash (µs) | binary (µs) | linear (µs) | speedup |")
    print("|---|---|---|---|---|")

    payload = []
    for size in SIZES:
        records = expand(base, size)
        rng = random.Random(7)
        keys = [record["reference"] for record in records]
        probes = [rng.choice(keys) for _ in range(PROBES)]

        table = HashTable(initial_capacity=max(64, size * 2))
        for record in records:
            table.insert(record["reference"], record)

        ordered = merge_sort(records, key_func=lambda record: record["reference"])
        sorted_keys = [record["reference"] for record in ordered]

        def linear(key):
            for record in records:
                if record["reference"] == key:
                    return record
            return None

        hash_runs, bin_runs, lin_runs = [], [], []
        for _ in range(ROUNDS):
            hash_runs.append(time_probes(table.get, probes))
            bin_runs.append(time_probes(lambda key: binary_search_index(sorted_keys, key), probes))
            lin_runs.append(time_probes(linear, probes))

        hash_us = statistics.median(hash_runs)
        bin_us = statistics.median(bin_runs)
        lin_us = statistics.median(lin_runs)
        speedup = lin_us / hash_us
        print(f"| {size} | {hash_us:.2f} | {bin_us:.2f} | {lin_us:.2f} | {speedup:.1f}× |")
        payload.append(
            {
                "n": size,
                "hash_us": round(hash_us, 2),
                "binary_us": round(bin_us, 2),
                "linear_us": round(lin_us, 2),
                "speedup": round(speedup, 1),
                "probes": PROBES,
                "rounds": ROUNDS,
                "statistic": "median",
            }
        )

    out = ROOT / "data" / "benchmark_results.json"
    out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print()
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
