#!/usr/bin/env python3
"""
Retrieve candidate records from OSTI.gov using simple AND queries and apply
the full Boolean search string locally over title + abstract.

Rationale: in the OSTI interface, OR behaves like AND, so the full search
string cannot be executed directly in the web search. Each chain is split
into "block1 AND block2" API queries, and the final filter (all blocks plus
NOT terms) is evaluated locally in Python.

Usage:
    python osti_fetch.py --test          # single query, prints JSON keys
    python osti_fetch.py                 # run all chains defined in CHAINS
    python osti_fetch.py --chains 1 6    # run selected chains only
    python osti_fetch.py --max-per-query 2000 --refine
    python osti_fetch.py --refine --keep-soc    # do not strip the SoC acronym from queries

Outputs (--out directory, default ./osti_out):
    osti_raw.csv        unique retrieved records (before local filtering)
    osti_filtered.csv   records matching the full Boolean chain
    osti_query_log.csv  per-query counts for the PRISMA flow diagram
"""
import argparse
import csv
import hashlib
import itertools
import json
import re
import sys
import time
from pathlib import Path

import requests

API_URL = "https://www.osti.gov/api/v1/records"
# Search parameter name: confirm at https://www.osti.gov/api/v1/docs
QUERY_PARAM = "q"
ROWS_PER_PAGE = 100          # if the API rejects 100, lower to 20 (API default)
SLEEP_SECONDS = 0.6          # pause between requests
DEFAULT_MAX = 2000           # maximum records per query
# Acronyms that OSTI expands to other meanings (e.g., SoC): removed from API
# queries, while still accepted by the local filter.
AMBIGUOUS_FOR_QUERY = {"SoC"}
HEADERS = {"Accept": "application/json", "User-Agent": "lit-review-script/1.0"}

# ---------------------------------------------------------------------------
# Chains. Each chain is a list of blocks joined by AND.
# Within a block, terms are joined by OR.
# A term may be a string, or a tuple (all strings in the tuple joined by AND).
# The first two entries of "blocks" generate the OSTI API queries;
# all blocks and "not" are applied in the local filter.
# ---------------------------------------------------------------------------
STORAGE = ["battery", "energy storage", "BESS", "microgrid", "distribution system"]

CHAINS = {
    1: {
        "blocks": [
            ["safe reinforcement learning", "constrained reinforcement learning",
             "constrained Markov decision process", "robust reinforcement learning",
             ("Lagrangian", "reinforcement learning"),
             ("degradation-aware", "reinforcement learning"),
             ("aging-aware", "reinforcement learning"),
             ("reinforcement learning", "model predictive control")],
            STORAGE,
            ["scheduling", "dispatch", "energy management", "voltage control", "load shedding"],
        ],
        "not": [],
    },
    2: {
        "blocks": [
            ["state of charge", "SoC", "battery energy storage", "BESS"],
            ["islanded", "standalone", "stand-alone", "off-grid"],
            ["reinforcement learning", "model predictive control", "SoC balancing",
             "SoC limits", "distributed control", "secondary control", "energy management",
             "frequency regulation", "event-triggered", "consensus", "degradation",
             "resilience", "critical load"],
        ],
        "not": [],
    },
    5: {
        "blocks": [
            ["resilience", "resilient", "hurricane", "extended outage",
             "long-duration outage", "survivability"],
            ["microgrid", "networked microgrids", "distribution system"],
            ["battery energy storage", "energy storage", "BESS"],
            ["critical load", "load shedding", "hardware-in-the-loop", "islanded",
             "islanded mode"],
        ],
        "not": [],
    },
    6: {
        "blocks": [
            ["degradation", "state of health", "aging", "health-aware", "thermal runaway"],
            ["battery energy storage", "BESS", "stationary storage", "microgrid"],
            ["control", "dispatch", "reinforcement learning", "estimation", "fault"],
        ],
        "not": [],
    },
    10: {
        "blocks": [
            ["battery energy storage", "BESS", "state of charge"],
            ["microgrid", "islanded"],
            ["control", "reinforcement learning", "dispatch"],
        ],
        "not": [],
    },
}


# ---------------------------------------------------------------------------
# Query generation
# ---------------------------------------------------------------------------
def quote(term):
    return f'"{term}"' if " " in term else term


def term_to_query(term):
    if isinstance(term, tuple):
        return " AND ".join(quote(t) for t in term)
    return quote(term)


def build_queries(chain, drop_ambiguous=True):
    """Yield lists of formatted query parts; joined with AND."""
    def keep(t):
        return not (drop_ambiguous and isinstance(t, str) and t in AMBIGUOUS_FOR_QUERY)
    b1 = [t for t in chain["blocks"][0] if keep(t)]
    b2 = [t for t in chain["blocks"][1] if keep(t)]
    for t1, t2 in itertools.product(b1, b2):
        yield [term_to_query(t1), term_to_query(t2)]


def refinements(chain, parts, level):
    """Child queries: append each term from block `level` (if present)."""
    if level >= len(chain["blocks"]):
        return []
    return [parts + [term_to_query(t)] for t in chain["blocks"][level]]


# ---------------------------------------------------------------------------
# Local filter (full Boolean string)
# ---------------------------------------------------------------------------
def norm(text):
    text = (text or "").lower().replace("-", " ")
    return re.sub(r"\s+", " ", text)


def _pattern(term):
    t = re.escape(norm(term)).replace(r"\ ", r"\s+")
    return re.compile(r"(?<![a-z0-9])" + t + r"(?:s|es)?(?![a-z0-9])")


_PATTERN_CACHE = {}


def has_term(text, term):
    if isinstance(term, tuple):
        return all(has_term(text, t) for t in term)
    if term not in _PATTERN_CACHE:
        _PATTERN_CACHE[term] = _pattern(term)
    return bool(_PATTERN_CACHE[term].search(text))


def matches_chain(text, chain):
    text = norm(text)
    for block in chain["blocks"]:
        if not any(has_term(text, t) for t in block):
            return False
    return not any(has_term(text, t) for t in chain.get("not", []))


# ---------------------------------------------------------------------------
# API
# ---------------------------------------------------------------------------
def get_json(params, retries=3):
    for attempt in range(retries):
        try:
            r = requests.get(API_URL, params=params, headers=HEADERS, timeout=60)
            if r.status_code == 429:
                time.sleep(5 * (attempt + 1))
                continue
            r.raise_for_status()
            total = int(r.headers.get("X-Total-Count", "0") or 0)
            data = r.json()
            if isinstance(data, dict):            # in case the response is wrapped
                data = data.get("records", [])
            return data, total
        except (requests.RequestException, ValueError) as exc:
            if attempt == retries - 1:
                print(f"  ! query failed: {exc}", file=sys.stderr)
                return [], 0
            time.sleep(3 * (attempt + 1))
    return [], 0


CACHE_DIR = None


def fetch_query(query, max_records):
    cache_file = None
    if CACHE_DIR is not None:
        key = hashlib.md5(f"{query}|{max_records}".encode("utf-8")).hexdigest()
        cache_file = CACHE_DIR / f"{key}.json"
        if cache_file.exists():
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            return cached["records"], cached["total"]
    records, total, page = [], 0, 1
    while len(records) < max_records:
        data, total_hdr = get_json({QUERY_PARAM: query, "rows": ROWS_PER_PAGE, "page": page})
        total = total_hdr or total
        if not data:
            break
        records.extend(data)
        if total and len(records) >= total:
            break
        page += 1
        time.sleep(SLEEP_SECONDS)
    records = records[:max_records]
    if cache_file is not None and (records or total == 0):
        cache_file.write_text(json.dumps({"records": records, "total": total}),
                              encoding="utf-8")
    return records, total


def first_year(date_str):
    m = re.search(r"(19|20)\d{2}", date_str or "")
    return m.group(0) if m else ""


def to_row(rec):
    authors = rec.get("authors") or []
    if isinstance(authors, list):
        authors = "; ".join(str(a) for a in authors)
    osti_id = str(rec.get("osti_id", ""))
    return {
        "source": "OSTI.gov",
        "osti_id": osti_id,
        "title": rec.get("title", "") or "",
        "abstract": rec.get("description", "") or rec.get("abstract", "") or "",
        "authors": authors,
        "year": first_year(rec.get("publication_date", "")),
        "doi": (rec.get("doi", "") or "").lower().strip(),
        "venue": rec.get("journal_name", "") or rec.get("publisher", "") or "",
        "type": rec.get("product_type", "") or "",
        "url": f"https://www.osti.gov/biblio/{osti_id}" if osti_id else "",
    }


def write_csv(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------------------
def main():
    global CACHE_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument("--chains", nargs="*", type=int, default=sorted(CHAINS))
    ap.add_argument("--max-per-query", type=int, default=DEFAULT_MAX)
    ap.add_argument("--refine", action="store_true",
                    help="if a query exceeds the cap, repeat it by adding each term from the next block")
    ap.add_argument("--keep-soc", action="store_true",
                    help="do not strip the SoC acronym from API queries")
    ap.add_argument("--out", default="osti_out")
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    CACHE_DIR = out / "cache"
    CACHE_DIR.mkdir(exist_ok=True)

    if args.test:
        q = '"safe reinforcement learning" AND microgrid'
        data, total = fetch_query(q, 5)
        print(f"Query: {q}\nTotal reported by API: {total} (expected: ~23)")
        if data:
            print("First record keys:", sorted(data[0].keys()))
            print("First title:", data[0].get("title"))
        else:
            print("No data: check QUERY_PARAM, the rows limit, or the network connection.")
        return

    unique = {}       # key (doi or osti_id) -> row
    log = []
    cap = args.max_per_query

    def run(cid, chain, parts, level):
        """Execute a query; if capped and --refine is set, split it recursively."""
        q = " AND ".join(parts)
        recs, total = fetch_query(q, cap)
        capped = total > len(recs)
        kids = refinements(chain, parts, level) if (capped and args.refine) else []
        print(f"  [{cid}] {'  ' * (level - 2)}{q}  ->  {len(recs)} of {total}"
              f"{'  (refining)' if kids else ('  (CAPPED)' if capped else '')}")
        log.append({"chain": cid, "query": q, "depth": level - 2, "total_reported": total,
                    "retrieved": len(recs), "capped": int(capped), "refined": int(bool(kids))})
        for rec in recs:
            row = to_row(rec)
            key = row["doi"] or f"osti:{row['osti_id']}"
            if key not in unique:
                row["chains_found"] = str(cid)
                row["matched_chains"] = ""
                unique[key] = row
            else:
                seen = unique[key]["chains_found"].split(",")
                if str(cid) not in seen:
                    unique[key]["chains_found"] += f",{cid}"
        for kid in kids:
            run(cid, chain, kid, level + 1)

    for cid in args.chains:
        chain = CHAINS[cid]
        base = list(build_queries(chain, drop_ambiguous=not args.keep_soc))
        print(f"Chain {cid}: {len(base)} base queries")
        for parts in base:
            run(cid, chain, parts, 2)

    # local filter using the full Boolean chain
    for row in unique.values():
        text = f"{row['title']} {row['abstract']}"
        row["matched_chains"] = ",".join(
            str(cid) for cid in args.chains if matches_chain(text, CHAINS[cid]))

    raw = list(unique.values())
    filtered = [r for r in raw if r["matched_chains"]]
    fields = ["source", "osti_id", "title", "abstract", "authors", "year", "doi",
              "venue", "type", "url", "chains_found", "matched_chains"]
    write_csv(out / "osti_raw.csv", raw, fields)
    write_csv(out / "osti_filtered.csv", filtered, fields)
    write_csv(out / "osti_query_log.csv", log,
              ["chain", "query", "depth", "total_reported", "retrieved", "capped", "refined"])

    leaf_capped = sum(r["capped"] and not r["refined"] for r in log)
    print(f"\nQueries executed: {len(log)}")
    print(f"Unique records retrieved: {len(raw)}")
    print(f"Records matching full chain: {len(filtered)}")
    print(f"Queries still capped (no further refinement possible): {leaf_capped}")


if __name__ == "__main__":
    main()
