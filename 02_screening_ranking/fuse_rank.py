#!/usr/bin/env python3
"""
Rank fusion (BM25 and embeddings) via reciprocal rank fusion (RRF).

Reads the BM25 ranking from screening.py (pool_scored.csv) and one or more
rankings from embed_rank.py (embed_scored.csv), and writes a fused ranking for
each embedding version. Like the upstream ranking scripts, it only orders
records and neither includes nor excludes any record.

RRF: score(d) = sum over rankings of  weight / (k + rank of d in that ranking).
Uses ranks rather than raw scores, so BM25 and cosine similarities do not need
rescaling. Defaults (k = 60, equal weights) are taken from the literature and
are NOT tuned on reference studies. With --cited, prints a sensitivity table
over k to verify stability.

Usage:
    python fuse_rank.py --bm25 pool_scored.csv --embed v1=embed_out/embed_scored.csv v2=embed_out_v2/embed_scored.csv
    python fuse_rank.py --bm25 pool_scored.csv --embed v2=embed_out_v2/embed_scored.csv --cited cited_titles_no_claim.txt

Outputs (--out directory):
    fused_scored.csv   all records with rank in each input ranking and each fusion
    top_fused.csv      top --top records of the primary fusion
    fuse_meta.json     inputs, parameters, and run timestamp (for the appendix)

Dependencies: pip install pandas numpy
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

KS = (100, 200, 500, 1000, 2000, 5000)


def norm_key(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def to_rank(score):
    """Rank 1..n by descending score; ties broken by record_id (stable across file order)."""
    d = pd.DataFrame({"s": score.values, "id": score.index.astype(str)}, index=score.index)
    order = d.sort_values(["s", "id"], ascending=[False, True], kind="mergesort").index
    return pd.Series(np.arange(1, len(order) + 1), index=order).reindex(score.index)


def load(path, score_col, need_meta):
    d = pd.read_csv(path, low_memory=False)
    for col in ("record_id", score_col):
        if col not in d.columns:
            sys.exit(f"{path}: missing column '{col}'.")
    if d["record_id"].duplicated().any():
        sys.exit(f"{path}: duplicate record_id values found.")
    d = d.set_index("record_id")
    meta = d[[c for c in ("title", "year", "sources") if c in d.columns]] if need_meta else None
    return d[score_col].astype(float), meta


def rrf(r_a, r_b, k, w_a, w_b):
    return w_a / (k + r_a) + w_b / (k + r_b)


def recall_table(ranks, cols, cited, n):
    keys = ranks["title"].map(norm_key)
    hit = keys.isin(cited)
    print(f"\nCited titles: {len(cited)} | in database: {int(hit.sum())}")
    if not hit.any():
        return
    head = "".join(f"{k:>7}" for k in KS)
    print(f"{'ranking':<22}{head}")
    for c in cols:
        row = "".join(f"{int((ranks.loc[hit, c] <= k).sum()):>7}" for k in KS)
        print(f"{c:<22}{row}")
    print(f"{'(random, expected)':<22}" + "".join(f"{hit.sum() * min(k, n) / n:>7.1f}" for k in KS))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bm25", default="pool_scored.csv", help="output of screening.py")
    ap.add_argument("--embed", nargs="+", required=True,
                    help="one or more LABEL=file entries, e.g., v2=embed_out_v2/embed_scored.csv")
    ap.add_argument("--k", type=float, default=60.0, help="RRF constant")
    ap.add_argument("--w-bm25", type=float, default=1.0)
    ap.add_argument("--w-embed", type=float, default=1.0)
    ap.add_argument("--primary", default=None, help="label for primary fusion (default: last)")
    ap.add_argument("--top", type=int, default=5000, help="number of records in top_fused.csv")
    ap.add_argument("--cited", default=None, help="file with one cited title per line (diagnostic)")
    ap.add_argument("--out", default="fuse_out")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    embeds = {}
    for item in args.embed:
        if "=" not in item:
            sys.exit(f"--embed expects LABEL=file, got: {item}")
        label, path = item.split("=", 1)
        embeds[label] = path
    primary = args.primary or list(embeds)[-1]
    if primary not in embeds:
        sys.exit(f"--primary '{primary}' is not among labels {list(embeds)}")

    # Load each score series and convert to ranks
    bm_score, meta = load(args.bm25, "score", need_meta=True)
    series = {"rank_bm25": bm_score}
    for label, path in embeds.items():
        s, m = load(path, "score_embed", need_meta=meta is None or meta.empty)
        series[f"rank_{label}"] = s
        if (meta is None or meta.empty) and m is not None:
            meta = m

    ids = sorted(set().union(*[set(s.index) for s in series.values()]))
    n = len(ids)
    ranks = pd.DataFrame(index=pd.Index(ids, name="record_id"))
    for name, s in series.items():
        missing = n - len(s)
        if missing:
            print(f"Warning: {name} is missing {missing} records; placed at the end of that ranking.")
        full = s.reindex(ranks.index)
        r = to_rank(full.fillna(-np.inf))
        ranks[name] = r
    print(f"Records: {n}  |  rankings: {', '.join(series)}")

    # Fusion for each embedding version
    for label in embeds:
        f = rrf(ranks["rank_bm25"], ranks[f"rank_{label}"], args.k, args.w_bm25, args.w_embed)
        ranks[f"rank_fused_{label}"] = to_rank(f)
    ranks["rank_fused"] = ranks[f"rank_fused_{primary}"]

    ranks = ranks.join(meta, how="left")
    front = [c for c in ("title", "year", "sources") if c in ranks.columns]
    rank_cols = [c for c in ranks.columns if c.startswith("rank")]
    ranks = ranks[front + rank_cols].sort_values("rank_fused")
    ranks.reset_index().to_csv(out / "fused_scored.csv", index=False)
    ranks.head(args.top).reset_index().to_csv(out / "top_fused.csv", index=False)

    meta_json = {
        "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "bm25_file": args.bm25,
        "embed_files": embeds,
        "primary": primary,
        "method": "reciprocal rank fusion",
        "k": args.k,
        "w_bm25": args.w_bm25,
        "w_embed": args.w_embed,
        "n_records": int(n),
        "tie_break": "record_id ascending",
    }
    (out / "fuse_meta.json").write_text(json.dumps(meta_json, indent=2), encoding="utf-8")
    print(f"Primary fusion: {primary}. Written to {out}/")

    # Minimal diagnostic (full recall curve is in seed_recall.py)
    if args.cited:
        cited = {norm_key(t) for t in open(args.cited, encoding="utf-8") if t.strip()}
        cols = ["rank_bm25"] + [f"rank_{l}" for l in embeds] + [f"rank_fused_{l}" for l in embeds]
        recall_table(ranks, cols, cited, n)

        print("\nSensitivity of primary fusion to k (reference studies in top N):")
        print(f"{'RRF k':<22}" + "".join(f"{kk:>7}" for kk in KS))
        keys = ranks["title"].map(norm_key)
        hit = keys.isin(cited)
        for kk in (10, 60, 200):
            f = rrf(ranks["rank_bm25"], ranks[f"rank_{primary}"], kk, args.w_bm25, args.w_embed)
            r = to_rank(f)
            print(f"{kk:<22}" + "".join(f"{int((r[hit] <= k2).sum()):>7}" for k2 in KS))


if __name__ == "__main__":
    main()
