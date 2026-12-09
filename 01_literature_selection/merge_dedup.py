#!/usr/bin/env python3
"""
Merge and deduplicate search results from IEEE Xplore, Compendex, and OSTI.gov.

Usage:
    python merge_dedup.py
    python merge_dedup.py --ieee ieee_unificado_raw.csv \\
                          --compendex compendex_unificado_raw.csv \\
                          --osti osti_out/osti_filtered.csv --out merged_out
    python merge_dedup.py --fuzzy                      # enable stage 3 (requires rapidfuzz)
    python merge_dedup.py --exclude-osti-types Software Dataset Book

Deduplication, in order:
    1. Normalized DOI (same DOI = same work).
    2. Normalized title (without accents, punctuation, or the "preprint" suffix),
       with publication years at most 1 year apart and titles >= 25 characters.
    3. Optional (--fuzzy): highly similar titles (>= 95) with year +/- 1.

Outputs (--out directory):
    merged_unique.csv    one record per work, with the list of databases where it appeared
    duplicates_log.csv   each removed record, with the kept record and matching rule
    prisma_counts.csv    counts for the PRISMA flow diagram
"""
import argparse
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

PRIORITY = {"IEEE Xplore": 0, "Compendex": 1, "OSTI.gov": 2}
COLS = ["source", "source_id", "title", "authors", "year", "venue", "doc_type",
        "doi", "abstract", "keywords", "source_file"]


# ------------------------------------------------------------------- utilities
def clean(x):
    return "" if pd.isna(x) else str(x).strip()


def norm_doi(x):
    x = clean(x).lower()
    x = re.sub(r"^https?://(dx\.)?doi\.org/", "", x)
    return x if x.startswith("10.") else ""


def norm_title(t):
    t = unicodedata.normalize("NFKD", clean(t).lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    t = re.sub(r"[:\-\u2013]?\s*\(?preprint\)?\s*$", "", t)
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def clean_authors(a):
    a = re.sub(r"\s*\([^)]*\)", "", clean(a))      # strip "(1, 2)" from Compendex
    return re.sub(r"\s+", " ", a).strip()


def to_year(x):
    m = re.search(r"(19|20)\d{2}", clean(x))
    return int(m.group(0)) if m else None


def join_nonempty(*parts, sep="; "):
    return sep.join(p for p in (clean(x) for x in parts) if p)


# --------------------------------------------------------------------- loading
def read_csv(path):
    try:
        return pd.read_csv(path, low_memory=False, encoding="utf-8")
    except UnicodeDecodeError:
        return pd.read_csv(path, low_memory=False, encoding="latin-1")


def load_ieee(path):
    d = read_csv(path)
    out = pd.DataFrame({
        "source": "IEEE Xplore",
        "source_id": [f"ieee-{i}" for i in range(len(d))],
        "title": d["Document Title"].map(clean),
        "authors": d["Authors"].map(clean_authors),
        "year": d["Publication Year"].map(to_year),
        "venue": d["Publication Title"].map(clean),
        "doc_type": d["Document Identifier"].map(clean),
        "doi": d["DOI"].map(norm_doi),
        "abstract": d["Abstract"].map(clean),
        "keywords": [join_nonempty(a, b) for a, b in zip(d["Author Keywords"], d["IEEE Terms"])],
        "source_file": d["source_file"].map(clean) if "source_file" in d else "",
    })
    return out[COLS]


def load_compendex(path):
    d = read_csv(path)
    out = pd.DataFrame({
        "source": "Compendex",
        "source_id": d["Accession number"].map(clean),
        "title": d["Title"].map(clean),
        "authors": d["Author"].map(clean_authors),
        "year": d["Publication year"].map(to_year),
        "venue": d["Source"].map(clean),
        "doc_type": d["Document type"].map(clean),
        "doi": d["DOI"].map(norm_doi),
        "abstract": d["Abstract"].map(clean),
        "keywords": [join_nonempty(a, b) for a, b in
                     zip(d["Controlled/Subject terms"], d["Uncontrolled terms"])],
        "source_file": d["source_file"].map(clean) if "source_file" in d else "",
    })
    return out[COLS]


def load_osti(path, exclude_types):
    d = read_csv(path)
    if exclude_types:
        d = d[~d["type"].isin(exclude_types)]
    out = pd.DataFrame({
        "source": "OSTI.gov",
        "source_id": d["osti_id"].map(clean),
        "title": d["title"].map(clean),
        "authors": d["authors"].map(clean_authors),
        "year": d["year"].map(to_year),
        "venue": d["venue"].map(clean),
        "doc_type": d["type"].map(clean),
        "doi": d["doi"].map(norm_doi),
        "abstract": d["abstract"].map(clean),
        "keywords": "",
        "source_file": "osti_filtered.csv",
    })
    return out[COLS]


# --------------------------------------------------------------- deduplication
class UnionFind:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[max(ra, rb)] = min(ra, rb)


def years_compatible(y1, y2):
    return y1 is None or y2 is None or abs(y1 - y2) <= 1 or pd.isna(y1) or pd.isna(y2)


def build_groups(df, fuzzy):
    uf = UnionFind(len(df))
    years = df["year"].tolist()

    # 1) DOI
    by_doi = defaultdict(list)
    for i, doi in enumerate(df["doi"]):
        if doi:
            by_doi[doi].append(i)
    for idxs in by_doi.values():
        for j in idxs[1:]:
            uf.union(idxs[0], j)

    # 2) normalized title
    keys = [norm_title(t) for t in df["title"]]
    by_title = defaultdict(list)
    for i, k in enumerate(keys):
        if len(k) >= 25:
            by_title[k].append(i)
    for idxs in by_title.values():
        idxs = sorted(idxs, key=lambda i: (years[i] is None or pd.isna(years[i]),
                                           0 if (years[i] is None or pd.isna(years[i])) else years[i]))
        for a, b in zip(idxs, idxs[1:]):
            if years_compatible(years[a], years[b]):
                uf.union(a, b)

    # 3) fuzzy (optional)
    if fuzzy:
        from rapidfuzz import fuzz
        blocks = defaultdict(list)
        for i, k in enumerate(keys):
            if len(k) >= 25:
                blocks[" ".join(k.split()[:3])].append(i)
        for idxs in blocks.values():
            for a_pos, a in enumerate(idxs):
                for b in idxs[a_pos + 1:]:
                    if uf.find(a) != uf.find(b) and years_compatible(years[a], years[b]) \
                            and fuzz.ratio(keys[a], keys[b]) >= 95:
                        uf.union(a, b)
    return [uf.find(i) for i in range(len(df))], keys


def pick_representative(members, df):
    """Prefer a record with an abstract; on ties, pick the highest-priority database."""
    return min(members, key=lambda i: (df.at[i, "abstract"] == "",
                                       PRIORITY[df.at[i, "source"]], i))


def merge_group(members, df):
    members = sorted(members, key=lambda i: PRIORITY[df.at[i, "source"]])
    rep = pick_representative(members, df)
    row = df.loc[rep].to_dict()
    for col in ["title", "authors", "year", "venue", "doc_type", "doi", "abstract", "keywords"]:
        if row[col] in ("", None) or (col == "year" and pd.isna(row[col])):
            for m in members:
                v = df.at[m, col]
                if v not in ("", None) and not (col == "year" and pd.isna(v)):
                    row[col] = v
                    break
    srcs = []
    for m in members:
        s = df.at[m, "source"]
        if s not in srcs:
            srcs.append(s)
    row["sources"] = "; ".join(srcs)
    row["n_sources"] = len(srcs)
    row["n_records_merged"] = len(members)
    row["source_ids"] = " | ".join(f"{df.at[m, 'source']}:{df.at[m, 'source_id']}" for m in members)
    return row, rep


def reason_for(idx, rep, members, df, keys):
    d = df.at[idx, "doi"]
    if d and any(df.at[m, "doi"] == d for m in members if m != idx):
        return "doi"
    if any(keys[m] == keys[idx] for m in members if m != idx):
        return "title"
    return "fuzzy"


# ---------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ieee", default="ieee_unificado_raw.csv")
    ap.add_argument("--compendex", default="compendex_unificado_raw.csv")
    ap.add_argument("--osti", default="osti_out/osti_filtered.csv")
    ap.add_argument("--out", default="merged_out")
    ap.add_argument("--fuzzy", action="store_true")
    ap.add_argument("--exclude-osti-types", nargs="*", default=[])
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    frames = [load_ieee(args.ieee), load_compendex(args.compendex),
              load_osti(args.osti, args.exclude_osti_types)]
    loaded = {f["source"].iloc[0]: len(f) for f in frames if len(f)}
    df = pd.concat(frames, ignore_index=True)
    df = df[df["title"] != ""].reset_index(drop=True)

    roots, keys = build_groups(df, args.fuzzy)
    groups = defaultdict(list)
    for i, r in enumerate(roots):
        groups[r].append(i)

    merged, dup_rows, reasons = [], [], Counter()
    within = Counter()          # duplicates within the same database
    for members in groups.values():
        row, rep = merge_group(members, df)
        merged.append(row)
        for src, n in Counter(df.at[m, "source"] for m in members).items():
            within[src] += n - 1
        for m in members:
            if m == rep:
                continue
            why = reason_for(m, rep, members, df, keys)
            reasons[why] += 1
            dup_rows.append({"removed_source": df.at[m, "source"],
                             "removed_id": df.at[m, "source_id"],
                             "removed_title": df.at[m, "title"],
                             "kept_source": df.at[rep, "source"],
                             "kept_id": df.at[rep, "source_id"],
                             "reason": why})

    cols = ["title", "authors", "year", "venue", "doc_type", "doi", "abstract", "keywords",
            "sources", "n_sources", "n_records_merged", "source_ids"]
    res = pd.DataFrame(merged)[cols]
    res.insert(0, "record_id", [f"R{i:05d}" for i in range(1, len(res) + 1)])
    res.to_csv(out / "merged_unique.csv", index=False, encoding="utf-8")
    pd.DataFrame(dup_rows).to_csv(out / "duplicates_log.csv", index=False, encoding="utf-8")

    overlap = Counter(res["sources"])
    prisma = [("records loaded (total)", len(df))]
    prisma += [(f"  loaded from {s}", n) for s, n in loaded.items()]
    prisma += [("duplicates removed (total)", len(df) - len(res))]
    prisma += [(f"  within {s} (overlapping queries)", within[s]) for s in loaded]
    prisma += [("  across distinct databases", len(df) - len(res) - sum(within.values()))]
    prisma += [("duplicates by rule:", 0)]
    prisma += [(f"  by {k}", reasons.get(k, 0)) for k in ("doi", "title", "fuzzy")]
    prisma += [("unique records", len(res))]
    prisma += [(f"  only in {k}" if ";" not in k else f"  in {k}", v)
               for k, v in sorted(overlap.items(), key=lambda kv: -kv[1])]
    pd.DataFrame(prisma, columns=["concept", "n"]).to_csv(out / "prisma_counts.csv", index=False)
    for k, v in prisma:
        print(f"{k:<45}{v:>8}")


if __name__ == "__main__":
    main()
