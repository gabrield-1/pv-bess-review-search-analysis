#!/usr/bin/env python3
"""
Screening report: per-round yield, stopping rule, blind sample for the second
screener, Cohen's kappa, and exclusion reasons.

Reads screening_queue.csv (or .xlsx) with the screen1 column filled (include / exclude)
and optionally reason1 for exclusions.

STOPPING RULE (pre-specified before screening):
    for each subtopic, screening stops when the yield (included / screened) across the
    last --window complete rounds combined falls below --threshold.
    Defaults: window of 2 rounds (80 records per subtopic), threshold 0.05.
    If the rule is NOT met (e.g., within a 1000-record queue), the threshold is not
    changed: it is reported as-is, and screening stops at the pre-set cap, reported as
    a protocol deviation with date and reason in Methods.

Workflow:
    1. Screen the queue in order, round by round, filling screen1 (and reason1 on exclude).
    2. python screening_report.py screen_out/screening_queue.csv
       -> prints per-round yield and whether the stopping rule was met per subtopic.
    3. Upon closing stage 1 (rule met, or pre-set cap reached):
       python screening_report.py screen_out/screening_queue.csv --draw-kappa 100 --pilot-ids pilot_ids.csv
       -> writes kappa_sample_blind.csv (without your decisions) for the second screener.
    4. With the returned file:
       python screening_report.py screen_out/screening_queue.csv --second kappa_sample_filled.csv --pilot-ids pilot_ids.csv
       -> computes Cohen's kappa and prints it alongside exclusion reasons.

Kappa is computed only on stage 1 (screen1 vs. screen2 over title and abstract),
excluding pilot records: mark them with a `pilot` column (1/yes) in the queue, or pass
--pilot-ids with a file (one record_id column, or one ID per line). Observed agreement
and prevalence-adjusted bias-adjusted kappa (PABAK = 2 x agreement - 1) are reported
alongside kappa, because under "when in doubt, include" nearly everything is included
and raw kappa drops even when agreement is high.

Dependencies: pip install pandas numpy   (openpyxl only if reading .xlsx)
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

INCLUDE = {"include", "included", "i", "1", "yes", "y", "si", "sí", "incluir", "incluido"}
EXCLUDE = {"exclude", "excluded", "e", "0", "no", "n", "excluir", "excluido"}
# Fixed exclusion codes (must match the criteria document and Methods section)
CODES = {"off-topic", "retracted", "context", "no-validation", "type", "review", "duplicate",
         "language", "no-fulltext", "insufficient-data"}
PILOT_TRUE = {"1", "yes", "y", "true", "si", "sí", "pilot", "piloto"}


def read_any(path):
    if str(path).lower().endswith(".xlsx"):
        return pd.read_excel(path)
    return pd.read_csv(path, low_memory=False, encoding="utf-8-sig")


def decision(x):
    """1 = include, 0 = exclude, None = empty, -1 = unrecognized value."""
    s = "" if pd.isna(x) else str(x).strip().lower()
    if s in ("", "nan"):
        return None
    if s in INCLUDE:
        return 1
    if s in EXCLUDE:
        return 0
    return -1


def read_ids(path):
    """Pilot record IDs: a CSV/XLSX with a record_id column, or one ID per line."""
    try:
        d = read_any(path)
        if "record_id" in d.columns:
            return set(d["record_id"].astype(str).str.strip())
    except Exception:
        pass
    return {l.strip() for l in open(path, encoding="utf-8-sig") if l.strip()}


def cohen_kappa(a, b):
    a, b = np.asarray(a), np.asarray(b)
    po = (a == b).mean()
    pe = sum((a == c).mean() * (b == c).mean() for c in (0, 1))
    return (po - pe) / (1 - pe) if pe < 1 else float("nan"), po


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("queue", help="screening_queue.csv with screen1 filled")
    ap.add_argument("--threshold", type=float, default=0.05, help="minimum window yield")
    ap.add_argument("--window", type=int, default=2, help="consecutive rounds combined in window")
    ap.add_argument("--draw-kappa", type=int, default=0, metavar="N",
                    help="write a blind sample of N screened records for the second screener")
    ap.add_argument("--kappa-seed", type=int, default=42)
    ap.add_argument("--second", default=None,
                    help="file returned by the second screener (columns record_id, screen2, reason2)")
    ap.add_argument("--pilot-ids", default=None,
                    help="pilot record IDs to exclude from the blind sample and kappa")
    ap.add_argument("--out", default=None, help="output directory (default: queue directory)")
    args = ap.parse_args()

    out = Path(args.out) if args.out else Path(args.queue).parent
    q = read_any(args.queue)
    for c in ("record_id", "round", "topic", "screen1"):
        if c not in q.columns:
            sys.exit(f"Missing column '{c}' in {args.queue}.")
    q["d1"] = q["screen1"].map(decision)
    bad = q["d1"] == -1
    if bad.any():
        print(f"Warning: {int(bad.sum())} unrecognized screen1 values (use include/exclude); ignored.")
    scr = q[q["d1"].isin([0, 1])].copy()
    print(f"Screened: {len(scr)} of {len(q)} in queue | included: {int(scr['d1'].sum())}")
    if scr.empty:
        return

    # ---- Pilot records: excluded from the blind sample and Cohen's kappa ----
    pilot_ids = set()
    if "pilot" in q.columns:
        flag = q["pilot"].astype(str).str.strip().str.lower().isin(PILOT_TRUE)
        pilot_ids |= set(q.loc[flag, "record_id"].astype(str))
    if args.pilot_ids:
        pilot_ids |= read_ids(args.pilot_ids)
    scr_np = scr[~scr["record_id"].astype(str).isin(pilot_ids)]
    n_pilot = len(scr) - len(scr_np)          # pilot records that ARE among the screened set
    if n_pilot > 0.2 * len(scr):
        sys.exit(f"Suspicious pilot set: {n_pilot} of {len(scr)} screened records marked as pilot. "
                 "Check pilot_ids.csv or the 'pilot' column.")
    if pilot_ids:
        print(f"Pilot: {n_pilot} screened records set aside "
              f"({len(pilot_ids) - n_pilot} IDs in file are not among screened records); "
              f"{len(scr_np)} remain for kappa.")
    elif args.draw_kappa:
        print("Warning: no pilot set specified (--pilot-ids or 'pilot' column); "
              "the blind sample may include pilot records.")

    # ---- Per-round yield and stopping rule, per subtopic ----
    print(f"\nStopping rule: window of {args.window} rounds, threshold {args.threshold:.2f}")
    topics = sorted(q["topic"].unique())
    all_met = True
    for t in topics:
        qt, st = q[q["topic"] == t], scr[scr["topic"] == t]
        rounds = sorted(qt["round"].unique())
        complete = [r for r in rounds
                    if (st["round"] == r).sum() == (qt["round"] == r).sum() > 0]
        print(f"\n{t}")
        print(f"  {'round':>5}{'screened':>10}{'included':>11}{'yield':>8}{'window':>9}")
        met = None
        for r in rounds:
            sr = st[st["round"] == r]
            if sr.empty:
                continue
            inc, nn = int(sr["d1"].sum()), len(sr)
            win = ""
            if r in complete and sum(1 for x in complete if x <= r) >= args.window:
                last = [x for x in complete if x <= r][-args.window:]
                w = st[st["round"].isin(last)]
                wy = w["d1"].mean()
                win = f"{wy:.3f}"
                if met is None and wy < args.threshold:
                    met = r
            part = "" if r in complete else "  (incomplete round)"
            print(f"  {r:>5}{nn:>10}{inc:>11}{inc / nn:>8.3f}{win:>9}{part}")
        if met is None:
            all_met = False
            print("  -> rule NOT met in this subtopic")
        else:
            print(f"  -> rule met at round {met}")
    print("\nAll subtopics meet the stopping rule." if all_met else
          "\nStopping rule was not met in at least one subtopic (report as protocol deviation if stopping at cap).")

    # ---- Blind sample for the second screener ----
    if args.draw_kappa:
        n = min(args.draw_kappa, len(scr_np))
        sort_col = "order" if "order" in scr_np.columns else "record_id"
        samp = scr_np.sample(n=n, random_state=args.kappa_seed).sort_values(sort_col)
        cols = [c for c in ("record_id", "title", "year", "abstract") if c in samp.columns]
        blind = samp[cols].copy()
        blind["screen2"] = ""
        blind["reason2"] = ""
        blind["note"] = ""
        path = out / "kappa_sample_blind.csv"
        blind.to_csv(path, index=False, encoding="utf-8-sig")
        print(f"\nBlind sample of {n} records (seed {args.kappa_seed}) saved to {path}")

    # ---- Kappa ----
    if args.second:
        s2 = read_any(args.second)
        for c in ("record_id", "screen2"):
            if c not in s2.columns:
                sys.exit(f"Missing column '{c}' in {args.second}.")
        s2["d2"] = s2["screen2"].map(decision)
        m = scr_np[["record_id", "d1"]].merge(s2[["record_id", "d2"]], on="record_id")
        m = m[m["d2"].isin([0, 1])]
        if len(m) < 2:
            print("\nSecond screener has not filled screen2 yet.")
        else:
            k, po = cohen_kappa(m["d1"].astype(int), m["d2"].astype(int))
            tab = pd.crosstab(m["d1"], m["d2"]).reindex(index=[0, 1], columns=[0, 1], fill_value=0)
            pabak = 2 * po - 1
            print(f"\nStage 1, excluding pilot (n = {len(m)})")
            print(f"  Cohen's kappa: {k:.3f}")
            print(f"  Observed agreement: {po:.3f}")
            print(f"  Prevalence-adjusted kappa (PABAK): {pabak:.3f}")
            print(f"  Inclusion rate: screener 1 {m['d1'].mean():.3f}, screener 2 {m['d2'].mean():.3f}")
            print("Rows: screener 1 (0 = exclude, 1 = include); columns: screener 2")
            print(tab.to_string())

    # ---- Exclusion reasons ----
    if "reason1" in q.columns:
        exc = scr[scr["d1"] == 0]
        if len(exc):
            r = (exc["reason1"].fillna("").astype(str).str.strip().str.lower()
                 .replace("", "(no reason)"))
            counts = r.value_counts()
            print(f"\nExclusion reasons (n = {len(exc)}):")
            for code, c in counts.items():
                print(f"  {code:<20}{c:>6}  {100 * c / len(exc):5.1f}%")
            unknown = sorted(set(r) - CODES - {"(no reason)"})
            if unknown:
                print("\nUnrecognized codes (fix them to match the fixed code list):")
                print(", ".join(unknown))


if __name__ == "__main__":
    main()
