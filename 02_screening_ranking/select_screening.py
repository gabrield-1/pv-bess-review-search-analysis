#!/usr/bin/env python3
"""
Stratified screening queue built on BM25 + embedding rank fusion.

For each of the 5 subtopics (Q1a, Q1b, Q2, Q3, Q4), fuses via RRF the BM25 ranking
of its query (column bm25_<T> from pool_scored.csv, written by screening.py) with the
embedding ranking of the corresponding criterion (column z_<Q> from embed_scored.csv).
Then builds a round-robin queue: each round takes the next --block records from each
subtopic without repeating records across subtopics.

With --block 40, round 1 has 5 x 40 = 200 records (the top 200 of Figure 2). The queue
is NESTED: round 1 is always the prefix of the 2-, 5-, or 25-round queue, so nothing
extra needs to be run to obtain top 200 as well as top 1000 or top 5000. --rounds only
controls how far the queue is generated, not how much is screened; that is governed by
the stopping rule (screening_report.py).

Like the other scripts, this only ranks: it neither includes nor excludes any record.
Parameters (k = 60, equal weights) match fuse_rank.py and are not tuned on seed papers.

Mapping from BM25 query -> embedding criterion (editable below, TOPICS):
    T3_discharge_control        -> Q1a_discharge
    T2_battery_state            -> Q1b_state_estimation
    T4_fault_detection          -> Q2_faults
    T5_edge_deployment          -> Q3_computation
    T1_architecture_resilience  -> Q4_resilience

Usage:
    python select_screening.py --bm25 pool_scored.csv --embed embed_out_v4/embed_scored.csv \\
        --merged merged_out/merged_unique.csv --rounds 5 --cited cited_titles_no_claim.txt

Outputs (--out directory):
    screening_queue.csv   full queue with title, abstract, and blank screening columns
    queue_meta.json       parameters, topic mapping, and input file hashes

Dependencies: pip install pandas numpy
"""
import argparse
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

# Order matters: a record falling into two subtopics is assigned to the first one that takes it.
TOPICS = {
    "T3_discharge_control": "Q1a_discharge",
    "T2_battery_state": "Q1b_state_estimation",
    "T4_fault_detection": "Q2_faults",
    "T5_edge_deployment": "Q3_computation",
    "T1_architecture_resilience": "Q4_resilience",
}


def norm_key(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def label(sub):
    return sub.split("_")[0]          # Q1a, Q1b, Q2, Q3, Q4


def to_rank(score):
    """Rank 1..n by descending score; ties broken by record_id (same as fuse_rank.py)."""
    d = pd.DataFrame({"s": score.values, "id": score.index.astype(str)}, index=score.index)
    order = d.sort_values(["s", "id"], ascending=[False, True], kind="mergesort").index
    return pd.Series(np.arange(1, len(order) + 1), index=order).reindex(score.index)


def file_hash(path):
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:12]


def read_indexed(path):
    d = pd.read_csv(path, low_memory=False)
    if "record_id" not in d.columns:
        sys.exit(f"{path}: missing column 'record_id'.")
    if d["record_id"].duplicated().any():
        sys.exit(f"{path}: duplicate record_id values found.")
    return d.set_index("record_id")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bm25", default="pool_scored.csv", help="output of screening.py (with per-topic columns)")
    ap.add_argument("--embed", default="embed_out_v4/embed_scored.csv", help="output of embed_rank.py")
    ap.add_argument("--merged", default="merged_out/merged_unique.csv", help="for title and abstract")
    ap.add_argument("--k", type=float, default=60.0, help="RRF constant")
    ap.add_argument("--block", type=int, default=40, help="records per subtopic in each round")
    ap.add_argument("--rounds", type=int, default=5, help="rounds to generate (5 x 200 = 1000)")
    ap.add_argument("--cited", default=None, help="file with one cited title per line (diagnostic)")
    ap.add_argument("--out", default="screen_out")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    bm = read_indexed(args.bm25)
    em = read_indexed(args.embed)
    for t in TOPICS:
        if f"bm25_{t}" not in bm.columns:
            sys.exit(f"{args.bm25}: missing 'bm25_{t}'. Re-run screening.py to generate it.")
    emb_col = {}
    for sub in TOPICS.values():
        for pref in ("z_", "cos_"):
            if f"{pref}{sub}" in em.columns:
                emb_col[sub] = f"{pref}{sub}"
                break
        else:
            sys.exit(f"{args.embed}: neither z_{sub} nor cos_{sub} column found.")
    if set(bm.index) != set(em.index):
        sys.exit("pool_scored.csv and embed_scored.csv do not have the same record_id values "
                 "(they do not come from the same merged_unique.csv).")

    ids = sorted(bm.index)
    n = len(ids)

    # RRF per subtopic
    pos = {}
    for t, sub in TOPICS.items():
        r_b = to_rank(bm.loc[ids, f"bm25_{t}"].astype(float).fillna(-np.inf))
        r_e = to_rank(em.loc[ids, emb_col[sub]].astype(float).fillna(-np.inf))
        fused = 1.0 / (args.k + r_b) + 1.0 / (args.k + r_e)
        pos[t] = to_rank(fused)

    queues = {t: pos[t].sort_values().index.tolist() for t in TOPICS}
    ptr = {t: 0 for t in TOPICS}
    seen, rows = set(), []
    for rnd in range(1, args.rounds + 1):
        for t, sub in TOPICS.items():
            taken = 0
            while taken < args.block and ptr[t] < n:
                rid = queues[t][ptr[t]]
                ptr[t] += 1
                if rid in seen:
                    continue
                seen.add(rid)
                taken += 1
                rows.append({"round": rnd, "topic": label(sub), "record_id": rid,
                             "pos_in_topic": ptr[t]})

    q = pd.DataFrame(rows)
    q.insert(0, "order", np.arange(1, len(q) + 1))
    for t, sub in TOPICS.items():
        q[f"pos_{label(sub)}"] = pos[t].reindex(q["record_id"]).values

    merged = read_indexed(args.merged)
    cols = [c for c in ("title", "year", "sources", "doi", "abstract") if c in merged.columns]
    q = q.join(merged[cols], on="record_id")
    q["screen1"] = ""
    q["reason1"] = ""
    q.to_csv(out / "screening_queue.csv", index=False, encoding="utf-8-sig")

    meta = {
        "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "inputs": {"bm25": [args.bm25, file_hash(args.bm25)],
                   "embed": [args.embed, file_hash(args.embed)],
                   "merged": [args.merged, file_hash(args.merged)]},
        "topics_bm25_to_embedding": TOPICS,
        "embedding_columns": emb_col,
        "method": "reciprocal rank fusion per subtopic, round-robin queue without repeats",
        "k": args.k, "weights": "1:1", "block": args.block, "rounds": args.rounds,
        "tie_break": "record_id ascending", "n_records": n, "n_queue": int(len(q)),
    }
    (out / "queue_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False),
                                         encoding="utf-8")

    print(f"Records: {n} | queue: {len(q)} ({args.rounds} rounds x {len(TOPICS)} subtopics x {args.block})")
    print("By subtopic in queue:", q["topic"].value_counts().sort_index().to_dict())
    print(f"Written to {out}/screening_queue.csv")

    if args.cited:
        cited = {norm_key(t) for t in open(args.cited, encoding="utf-8") if t.strip()}
        hit = merged["title"].map(norm_key).isin(cited)
        seeds = set(merged.index[hit])
        print(f"\nCited titles: {len(cited)} | in database: {len(seeds)}")
        print(f"{'queue (top N)':<18}{'seeds':>10}")
        for r in range(1, args.rounds + 1):
            size = r * len(TOPICS) * args.block
            got = int(q.head(size)["record_id"].isin(seeds).sum())
            print(f"{size:<18}{got:>10}")


if __name__ == "__main__":
    main()
