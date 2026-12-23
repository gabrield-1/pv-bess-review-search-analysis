# data/

Outputs of the search, ranking, screening, and evidence-mapping pipeline (scripts are in `../01_literature_selection/`, `../02_screening_ranking/`, and `../03_figures_scripts/`). Abstracts are omitted from all CSV files for copyright reasons; titles, DOIs, and `record_id` values allow full provenance and retrieval.

| Folder | File | Content |
| --- | --- | --- |
| `01_search/` | `search_strings.md` | Boolean search strings `S1–S11` |
| | `merged_unique.csv` | 28,764 unique records after deduplication (no abstracts) |
| | `duplicates_log.csv` | 13,802 removed duplicates (`12,655` by DOI, `1,147` by title) and the retained record |
| | `prisma_counts.csv` | PRISMA counts of loaded (`42,566`), duplicate (`13,802`), and unique (`28,764`) records |
| `02_ranking_screening/` | `fused_scored.csv` | Ranks of all 28,764 records across `rank_bm25`, `rank_v1`–`rank_v4`, `rank_fused_v1`–`rank_fused_v4`, and `rank_fused` |
| | `seed_recall.csv` | Recall@*k* (`k = 100..5000`) and 95% Wilson intervals across rankings (`found` / `expected_random` stored as `encontradas` / `esperadas_azar` from the original run) |
| | `cited_titles_no_claim.txt` | 57 reference-study titles used for top-*k* recall validation |
| | `screening_log.csv` | Decisions for the 1,000 screened records (`screen1`, `reason1`, `note1`, `final_decision`, `final_reason`, `final_source`) |
| | `pilot_ids.csv` | 57 pilot `record_id` values excluded from Cohen's kappa |
| | `offtopic_key.csv` | 145 audit records (`95` `offtopic_excluded`, `50` `decoy_include`) |
| `03_evidence/` | `cited_origin.csv` | Provenance of the 107 cited works (`75` `in_database` with `record_id`, `32` `other_methods`) |

## Usage Notes

- `../02_screening_ranking/seed_recall.py` and `../02_screening_ranking/screening_report.py` can be run directly against `02_ranking_screening/` files (`fused_scored.csv`, `cited_titles_no_claim.txt`, `screening_log.csv`, `pilot_ids.csv`).
- Re-running `screening.py` or `embed_rank.py` on `01_search/merged_unique.csv` directly will score title + keywords only (since abstracts are stripped); reproducing the exact BM25 and embedding rankings requires re-exporting IEEE Xplore and Compendex records with abstracts.
- Archived CSVs in `01_search/` and `02_ranking_screening/` preserve the exact outputs of the study run (so `prisma_counts.csv`, `duplicates_log.csv`, and `seed_recall.csv` retain their original Spanish labels/column names, while newly generated runs of `merge_dedup.py` and `seed_recall.py` emit English labels).
