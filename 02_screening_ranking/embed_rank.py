#!/usr/bin/env python3
"""
Embedding-based ranking of unique records (scoping review, IEEE Access).

Compares title + abstract of each record against the eligibility criteria and
the four review questions (Q1 to Q4), written as full sentences. Does not use
the keywords from search strings S1 to S10, so the ranking complements BM25.

Like screening.py, this script only ranks records. It does not include or
exclude any record: eligibility criteria are output as score columns rather than
filters, and there is no publication-year cutoff.

Usage:
    python embed_rank.py merged_out/merged_unique.csv
    python embed_rank.py merged_out/merged_unique.csv --cited cited_titles.txt
    python embed_rank.py merged_out/merged_unique.csv --out embed_out_v2 --cache-dir embed_out
        (v2 criteria over the same record embeddings, without recomputing them)
    python embed_rank.py merged_out/merged_unique.csv --out embed_out_v3 --cache-dir embed_out --group-standardize
        (v3: v2 plus per-group standardization; v2 remains reproducible without this flag)
    python embed_rank.py merged_out/merged_unique.csv --out embed_out_v4 --cache-dir embed_out --combine best_rank
        (v4: best rank across the four questions; criteria within each question alternate)
    python embed_rank.py merged_out/merged_unique.csv --model allenai/specter2_base --device cuda

Outputs (--out directory):
    embed_scored.csv   all records with per-criterion scores, final score, and rank_embed
    top_embed.csv      top candidates per question, filled up by final score
    embed_meta.json    model, version, parameters, and run timestamp (for the appendix)
    emb_*.npy          embedding cache; reused if the input text does not change

Dependencies: pip install sentence-transformers pandas numpy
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

# ---------------------------------------------------------------------------
# Criteria. Full sentences, not keyword lists.
# Q1 to Q4 are the questions from Section II-B; E1 to E3 follow the eligibility
# criteria from Section II-C. If you change the text in the manuscript, update it here.
# ---------------------------------------------------------------------------
QUESTIONS = {
    "Q1a_discharge": (
        "How the discharge of a battery in an islanded microgrid adapts to changing "
        "conditions and to battery health, through state of charge limits, "
        "degradation-aware control, model predictive control, or constrained and safe "
        "reinforcement learning."),
    "Q1b_state_estimation": (
        "How the state of charge, state of health and remaining useful life of a battery "
        "are estimated, and how thermal runaway and battery faults are anticipated, with "
        "equivalent-circuit, electrochemical, Kalman filter or data-driven models."),
    "Q2_faults": (
        "How quickly and how reliably faults are detected in inverter-based microgrids "
        "when the network topology changes, using machine learning or graph neural "
        "networks."),
    "Q3_computation": (
        "Where the computation for microgrid control and protection runs: embedded and "
        "edge hardware, microcontrollers, inference latency and memory, quantization, "
        "sparse or conditional computation, and operation without a network link."),
    "Q4_resilience": (
        "How the resilience of microgrids with energy storage is measured under single "
        "extreme events and under chronic or long-duration outages, including the "
        "supply of critical loads."),
}

# In the manuscript, Q1a and Q1b form a single question (Q1). They are scored separately
# and grouped by maximum to preserve a dedicated ranking for state estimation.
GROUPS = {
    "Q1": ["Q1a_discharge", "Q1b_state_estimation"],
    "Q2": ["Q2_faults"],
    "Q3": ["Q3_computation"],
    "Q4": ["Q4_resilience"],
}

ELIGIBILITY = {
    "E1_context": (
        "A study of microgrids, battery energy storage systems, islanded or "
        "inverter-based power systems, or distribution feeders whose methods transfer "
        "to them."),
    "E2_topic": (
        "Work on battery state estimation and control, fault detection and protection, "
        "on-device inference, or resilience assessment of power systems."),
    "E3_validation": (
        "Results validated by simulation, real-time or hardware-in-the-loop testing, "
        "laboratory experiments, or field data."),
}


def norm_key(text):
    return re.sub(r"[^a-z0-9]", "", str(text).lower())


def clean(x):
    return "" if pd.isna(x) else str(x).strip()


# ---------------------------------------------------------------------------
def load_records(path):
    df = pd.read_csv(path, low_memory=False)
    for col in ("record_id", "title"):
        if col not in df.columns:
            sys.exit(f"Missing column '{col}'. This script expects the output of merge_dedup.py.")
    for col in ("abstract", "keywords", "year", "sources"):
        if col not in df.columns:
            df[col] = ""
    df["title"] = df["title"].map(clean)
    df["abstract"] = df["abstract"].map(clean)
    df["keywords"] = df["keywords"].map(clean)
    df = df[df["title"] != ""].reset_index(drop=True)
    # Title, abstract, and author keywords. If abstract is empty, title alone remains.
    df["_text"] = (df["title"] + ". " + df["abstract"] + " " + df["keywords"]).str.strip()
    df["f_abstract"] = df["abstract"].str.len() > 200
    return df


def text_hash(texts, model_name, max_len):
    h = hashlib.sha1(f"{model_name}|{max_len}".encode("utf-8"))
    for t in texts:
        h.update(t.encode("utf-8", errors="ignore"))
        h.update(b"\x00")
    return h.hexdigest()[:12]


def embed(model, texts, batch_size):
    return model.encode(texts, batch_size=batch_size, normalize_embeddings=True,
                        show_progress_bar=True, convert_to_numpy=True).astype(np.float32)


def zscore(col):
    sd = col.std(ddof=0)
    return (col - col.mean()) / (sd if sd > 0 else 1.0)


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="?", default="merged_out/merged_unique.csv")
    ap.add_argument("--model", default="sentence-transformers/all-mpnet-base-v2",
                    help="any sentence-transformers model; for scientific text "
                         "you can try sentence-transformers/allenai-specter")
    ap.add_argument("--device", default=None, help="cpu, cuda, or mps (default: automatic)")
    ap.add_argument("--batch-size", type=int, default=64)
    ap.add_argument("--max-len", type=int, default=256, help="maximum tokens per record")
    ap.add_argument("--query-prefix", default="",
                    help="prefix for criteria strings if required by the model (e.g., BGE)")
    ap.add_argument("--per-topic", type=int, default=40, help="candidates per question")
    ap.add_argument("--elig-weight", type=float, default=0.5,
                    help="weight of the eligibility score in the final score")
    ap.add_argument("--cited", default=None, help="file with one cited title per line (diagnostic)")
    ap.add_argument("--group-standardize", action="store_true",
                    help="re-standardize each question score (Q1 to Q4) before taking the "
                         "maximum across questions; corrects the advantage of Q1 having "
                         "two criteria (v3)")
    ap.add_argument("--combine", choices=["max_z", "best_rank"], default="max_z",
                    help="how questions are combined into the final ranking: max_z (v1 to v3, "
                         "max z-score) or best_rank (v4, best rank across Q1 to Q4 with "
                         "per-question criteria alternating; prevents a long-tailed question "
                         "from dominating the top of the ranking)")
    ap.add_argument("--rrf-k", type=float, default=60.0, help="constant for best_rank combination")
    ap.add_argument("--out", default="embed_out")
    ap.add_argument("--cache-dir", default=None,
                    help="directory for the embedding cache (default: --out); allows reusing "
                         "record embeddings when only criteria change")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    df = load_records(args.csv)
    n = len(df)
    print(f"Records to rank: {n} ({int(df['f_abstract'].sum())} with abstract > 200 chars)")

    try:
        import sentence_transformers
        from sentence_transformers import SentenceTransformer
    except ImportError:
        sys.exit("Missing sentence-transformers: pip install sentence-transformers")

    texts = df["_text"].tolist()
    tag = text_hash(texts, args.model, args.max_len)
    slug = re.sub(r"[^A-Za-z0-9]+", "_", args.model).strip("_")
    cache = Path(args.cache_dir or out) / f"emb_{slug}_{tag}.npy"

    model = SentenceTransformer(args.model, device=args.device)
    model.max_seq_length = args.max_len

    if cache.exists():
        E = np.load(cache)
        print(f"Embeddings loaded from cache: {cache.name}")
    else:
        E = embed(model, texts, args.batch_size)
        np.save(cache, E)
        print(f"Embeddings saved to {cache.name}")

    # Criteria
    crit = {**QUESTIONS, **ELIGIBILITY}
    C = embed(model, [args.query_prefix + t for t in crit.values()], batch_size=len(crit))
    sims = E @ C.T                                     # cosine similarity, as embeddings are normalized
    S = pd.DataFrame(sims, columns=list(crit), index=df.index)

    # Cosine scores for different criteria have different scales: convert to z-scores so
    # they can be compared on a common scale.
    Z = S.apply(zscore)
    qcols, ecols = list(QUESTIONS), list(ELIGIBILITY)
    sub2group = {sub: g for g, subs in GROUPS.items() for sub in subs}
    Zg = pd.DataFrame({g: Z[subs].max(axis=1) for g, subs in GROUPS.items()})
    if args.group_standardize:
        # Give each question equal weight whether it has one or two criteria: re-standardize
        # the group maximum before comparing across questions.
        Zg = Zg.apply(zscore)
        df["score_topic"] = Zg.max(axis=1)
        df["best_topic"] = Zg.idxmax(axis=1)
        df["best_sub"] = ""
        for g, subs in GROUPS.items():
            m = df["best_topic"] == g
            df.loc[m, "best_sub"] = Z.loc[m, subs].idxmax(axis=1)
    else:
        df["score_topic"] = Z[qcols].max(axis=1)
        df["best_sub"] = Z[qcols].idxmax(axis=1)
        df["best_topic"] = df["best_sub"].map(sub2group)
    df["score_elig"] = Z[ecols].mean(axis=1)
    df["score_embed"] = df["score_topic"] + args.elig_weight * df["score_elig"]
    if args.combine == "best_rank":
        # v4: combine ranks rather than scores. Within each question, its criteria (Q1a and
        # Q1b in Q1) alternate: each ranks records by its own score (plus eligibility weight)
        # and each record takes its best rank. Then each record takes its best rank across Q1-Q4.
        # No criterion masks another due to a longer score tail, and all four questions
        # contribute equally at the top of the ranking. Sum of reciprocal ranks breaks ties.
        elig = args.elig_weight * df["score_elig"]
        k = args.rrf_k
        Rg = pd.DataFrame(index=df.index)
        sub_rec = {}
        for g, subs in GROUPS.items():
            rec_s = pd.DataFrame({sub: 1.0 / (k + (Z[sub] + elig).rank(ascending=False, method="first"))
                                  for sub in subs})
            sub_rec[g] = rec_s
            gscore = rec_s.max(axis=1) + 1e-6 * rec_s.sum(axis=1)
            Rg[g] = gscore.rank(ascending=False, method="first")
        rec = 1.0 / (k + Rg)
        df["score_embed"] = rec.max(axis=1) + 1e-6 * rec.sum(axis=1)
        df["best_topic"] = rec.idxmax(axis=1)
        df["best_sub"] = ""
        for g in GROUPS:
            m = df["best_topic"] == g
            df.loc[m, "best_sub"] = sub_rec[g].loc[m].idxmax(axis=1)
        Zg = -Rg      # higher is better: so rankG and selection use the rank within each question
    df["rank_embed"] = df["score_embed"].rank(ascending=False, method="first").astype(int)
    for c in crit:
        df[f"z_{c}"] = Z[c].round(4)
        df[f"cos_{c}"] = S[c].round(4)
    for q in qcols:
        df[f"rank_{q}"] = Z[q].rank(ascending=False, method="first").astype(int)
    for g in GROUPS:
        df[f"rankG_{g}"] = Zg[g].rank(ascending=False, method="first").astype(int)

    # Selection: top candidates per manuscript question (Q1 to Q4); then fill remaining slots
    chosen = []
    for g in GROUPS:
        taken = 0
        for i in Zg[g].sort_values(ascending=False, kind="mergesort").index:
            if i in chosen:
                continue
            chosen.append(i)
            taken += 1
            if taken == args.per_topic:
                break
    target = len(GROUPS) * args.per_topic
    rest = df.drop(index=chosen).sort_values("score_embed", ascending=False, kind="mergesort")
    chosen += list(rest.index[:max(0, target - len(chosen))])
    top = df.loc[chosen[:target]]

    keep = (["record_id", "title", "year", "sources", "f_abstract", "rank_embed",
             "score_embed", "score_topic", "score_elig", "best_topic", "best_sub"]
            + [f"z_{c}" for c in crit] + [f"cos_{c}" for c in crit]
            + [f"rank_{q}" for q in qcols] + [f"rankG_{g}" for g in GROUPS])
    df.sort_values("rank_embed")[keep].to_csv(out / "embed_scored.csv", index=False)
    top[keep].to_csv(out / "top_embed.csv", index=False)

    meta = {
        "run_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "input_csv": str(args.csv),
        "n_records": int(n),
        "model": args.model,
        "sentence_transformers": sentence_transformers.__version__,
        "max_seq_length": args.max_len,
        "query_prefix": args.query_prefix,
        "elig_weight": args.elig_weight,
        "per_topic": args.per_topic,
        "text_hash": tag,
        "criteria": crit,
        "criteria_groups": GROUPS,
        "group_standardize": bool(args.group_standardize),
        "combine": args.combine,
        "rrf_k": args.rrf_k,
        "criteria_version": "v2: Q1 split into Q1a and Q1b, Q3 expanded with quantization and conditional computation",
    }
    (out / "embed_meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False),
                                         encoding="utf-8")

    # Summary
    print(f"\nSelected candidates: {len(top)}")
    print("Best question among selected:", top["best_topic"].value_counts().to_dict())
    print("Best question across full pool:", df["best_topic"].value_counts().to_dict())

    # Minimal diagnostic (full recall curve is in seed_recall.py)
    if args.cited:
        cited = {norm_key(t) for t in open(args.cited, encoding="utf-8") if t.strip()}
        keys = df["title"].map(norm_key)
        in_db = int(keys.isin(cited).sum())
        print(f"\nCited titles: {len(cited)} | in database: {in_db}")
        ordered = df.sort_values("rank_embed")
        okeys = ordered["title"].map(norm_key)
        for k in (100, 200, 500, 1000, 2000, 5000):
            print(f"  within top {k:>5}: {int(okeys.head(k).isin(cited).sum())}")


if __name__ == "__main__":
    main()
