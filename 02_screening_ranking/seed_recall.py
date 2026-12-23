#!/usr/bin/env python3
"""
Recall@k curve of rankings against reference studies.

Reference studies are cited works that do NOT enter the ranking (used solely for
validation). They are matched in the ranking by normalized title; references not
present among unique records are reported separately, as no search retrieved them.

For each ranking (BM25, each embedding variant, each fusion), prints how many
present reference studies appear within the top k positions, the random-baseline
expectation, and the 95% Wilson confidence interval of the observed proportion.

Usage:
    python seed_recall.py --ranks fused_scored.csv --seeds cited_titles_no_claim.txt
    python seed_recall.py --ranks fused_scored.csv --seeds cited_titles_no_claim.txt --out seed_recall.csv

Outputs: console table and, with --out, a CSV (ranking, k, found, expected_random,
prop, wilson_lo, wilson_hi). Read-only: does not modify any ranking.

Dependencies: pip install pandas numpy
"""
import argparse
import math
import re
import sys

import numpy as np
import pandas as pd

KS = (100, 200, 500, 1000, 2000, 5000)


def norm_key(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def wilson(x, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan")
    p = x / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return c - h, c + h


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ranks", default="fused_scored.csv", help="output of fuse_rank.py")
    ap.add_argument("--seeds", required=True, help="one reference title per line")
    ap.add_argument("--ks", nargs="+", type=int, default=list(KS))
    ap.add_argument("--out", default=None, help="output CSV path for the recall curve")
    args = ap.parse_args()

    r = pd.read_csv(args.ranks, low_memory=False)
    for c in ("title", "rank_bm25"):
        if c not in r.columns:
            sys.exit(f"{args.ranks}: missing column '{c}'.")
    cols = [c for c in r.columns if c.startswith("rank_")]
    n = len(r)

    seeds = [t.strip() for t in open(args.seeds, encoding="utf-8") if t.strip()]
    seed_keys = {norm_key(t) for t in seeds}
    key = r["title"].map(norm_key)
    hit = key.isin(seed_keys)
    present = int(key[hit].nunique())
    print(f"Reference studies: {len(seed_keys)} | present in {n} unique records: {present} "
          f"| not retrieved by searches: {len(seed_keys) - present}")
    dup = key[hit][key[hit].duplicated()]
    if len(dup):
        print(f"Warning: {dup.nunique()} reference titles match more than one record; counted once.")
    sub = r.loc[hit].assign(_k=key[hit]).drop_duplicates("_k")

    rows = []
    head = "".join(f"{k:>8}" for k in args.ks)
    print(f"\n{'ranking':<18}{head}")
    for c in cols:
        vals = [int((sub[c] <= k).sum()) for k in args.ks]
        print(f"{c:<18}" + "".join(f"{v:>8}" for v in vals))
        for k, v in zip(args.ks, vals):
            lo, hi = wilson(v, present)
            rows.append(dict(ranking=c, k=k, found=v, expected_random=present * min(k, n) / n,
                             prop=v / present if present else np.nan, wilson_lo=lo, wilson_hi=hi))
    print(f"{'random (expected)':<18}" + "".join(f"{present * min(k, n) / n:>8.1f}" for k in args.ks))

    sort_col = "rank_fused" if "rank_fused" in sub.columns else cols[-1]
    print("\nPresent reference studies, sorted by primary fusion rank:")
    show = sub.sort_values(sort_col)[[sort_col, "rank_bm25", "title"]]
    for _, x in show.iterrows():
        print(f"  {int(x[sort_col]):>6} | BM25 {int(x.rank_bm25):>6} | {x.title[:90]}")

    if args.out:
        pd.DataFrame(rows).to_csv(args.out, index=False)
        print(f"\nWritten to {args.out}")


if __name__ == "__main__":
    main()
