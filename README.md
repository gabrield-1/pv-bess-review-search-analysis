# pv-bess-review-search-analysis

Search, screening, ranking, and analysis scripts supporting the critical review **"Battery Control and Fault Detection in Islanded PV-BESS Microgrids"** ([GitHub repository](https://github.com/gabrield-1/pv-bess-review-search-analysis)), covering literature retrieval, multi-database deduplication, hybrid BM25 + semantic-embedding ranking, stratified screening management, and figure generation.

<p align="center">
  <img src="01_literature_selection/screening_algorithm.svg" alt="Screening algorithm" width="440" />
</p>

*Screening algorithm: records from three databases are merged and deduplicated, ranked with BM25 and with embeddings against the review questions, and fused into a final ranking. Basic top-k recall checks against reference studies (which do not enter the ranking) are supported via `--cited`, and manual screening covers the stratified queue (200 records per topic, 1,000 in total).*

## Repository Structure

```text
pv-bess-review-search-analysis/
├── 01_literature_selection/
│   ├── osti_fetch.py               # OSTI.gov API retrieval + local full-Boolean filter
│   ├── merge_dedup.py              # Merge & 3-stage deduplication (IEEE Xplore, Compendex, OSTI.gov)
│   ├── screening.py                # Exploratory BM25 keyword ranking per review topic
│   ├── SCREENING_PROTOCOL.md       # Frozen eligibility & screening protocol (v1.1)
│   └── screening_algorithm.svg     # Screening pipeline diagram shown above
├── 02_screening_ranking/
│   ├── embed_rank.py               # Sentence-transformer ranking against Q1-Q4 & E1-E3
│   ├── fuse_rank.py                # RRF fusion across BM25 and embedding variants
│   ├── seed_recall.py              # Recall@k validation with 95% Wilson intervals
│   ├── select_screening.py         # Per-topic RRF fusion & nested round-robin screening queue
│   └── screening_report.py         # Stopping rule, blind sample export, Cohen's kappa & PABAK
├── 03_figures_scripts/
│   ├── evidence_classification.csv # Classified cited works (74 records)
│   ├── make_evidence_figs.py       # Evidence year & function-by-validation figures
│   ├── graphical_abstract.py       # Color graphical abstract (2656 x 1062 px)
│   └── validation_fault.py         # Fault-detection validation & feature-coverage figure
├── data/
│   ├── README.md                   # Inventory and schema notes for archived outputs
│   ├── 01_search/                  # Search strings S1-S11, merged_unique.csv, duplicates_log.csv, prisma_counts.csv
│   ├── 02_ranking_screening/       # fused_scored.csv, seed_recall.csv, screening_log.csv, pilot_ids.csv, etc.
│   └── 03_evidence/                # cited_origin.csv (107 cited works provenance)
├── CITATION.cff                    # Citation metadata
├── .zenodo.json                    # Zenodo deposit metadata
├── .gitignore
├── LICENSE                         # MIT License
├── requirements.txt
└── README.md
```

## Search Protocol and Model Configuration

- Database searches were run between August and October 2026, with final exports and API checks on 17–20 November 2026 (IEEE Xplore and Compendex through manual CSV export, OSTI.gov through its API). Of 21,100 unique OSTI records retrieved, 110 matched the full Boolean chains locally. Search strings, fields searched, and database coverage are reported in the manuscript.

- **OSTI.gov Boolean workaround**: Because the OSTI web interface treats `OR` as `AND`, `01_literature_selection/osti_fetch.py` decomposes each search chain (`CHAINS` IDs `1, 2, 5, 6, 10`) into `block1 AND block2` API queries (stripping ambiguous acronyms such as `SoC` from API calls while keeping them in local matching) and evaluates the full Boolean expression over title and abstract in Python.
- **Embedding model**: `02_screening_ranking/embed_rank.py` defaults to `sentence-transformers/all-mpnet-base-v2` (`max_seq_length = 256`, L2-normalized cosine similarity standardized via z-scores, eligibility weight `0.5`, `--combine best_rank` with `rrf_k = 60.0`, and `40` candidates per topic).

## Installation

Python 3.9+ is recommended. Install dependencies with:

```bash
pip install -r requirements.txt
```

Optional packages:
- `rapidfuzz`: required only if running `merge_dedup.py --fuzzy` (stage 3 fuzzy title matching).
- `openpyxl`: required only if reading `.xlsx` files in `screening_report.py`.

## Workflow and Usage

### 1. Literature Selection (`01_literature_selection/`)

1. **Fetch OSTI.gov records**:
   ```bash
   python 01_literature_selection/osti_fetch.py --test
   python 01_literature_selection/osti_fetch.py --max-per-query 2000 --refine --out osti_out
   ```
   Outputs: `osti_out/osti_raw.csv`, `osti_out/osti_filtered.csv`, `osti_out/osti_query_log.csv`.

2. **Merge and deduplicate** exports from IEEE Xplore, Compendex, and OSTI.gov:
   ```bash
   python 01_literature_selection/merge_dedup.py \
       --ieee ieee_unificado_raw.csv \
       --compendex compendex_unificado_raw.csv \
       --osti osti_out/osti_filtered.csv \
       --out merged_out
   ```
   Add `--fuzzy` to enable stage 3 fuzzy title matching (`>= 95` similarity within `+/- 1` year).
   Outputs: `merged_out/merged_unique.csv`, `merged_out/duplicates_log.csv`, `merged_out/prisma_counts.csv`.

3. **Exploratory BM25 ranking** across five review topics (`T1_architecture_resilience` to `T5_edge_deployment`):
   ```bash
   python 01_literature_selection/screening.py merged_out/merged_unique.csv [cited_titles.txt]
   ```
   Outputs (written to the current working directory): `pool_scored.csv`, `top_200.csv`.

### 2. Screening and Ranking (`02_screening_ranking/`)

4. **Semantic embedding ranking** against manuscript questions (`Q1a`, `Q1b`, `Q2`, `Q3`, `Q4`) and eligibility criteria (`E1`–`E3`):
   ```bash
   python 02_screening_ranking/embed_rank.py merged_out/merged_unique.csv \
       --out embed_out_v4 --combine best_rank
   ```
   Outputs: `embed_out_v4/embed_scored.csv`, `embed_out_v4/top_embed.csv`, `embed_out_v4/embed_meta.json`, and cached `emb_*.npy` embeddings.

5. **Fuse BM25 + embedding rankings and evaluate recall@k** across reference studies:
   ```bash
   python 02_screening_ranking/fuse_rank.py \
       --bm25 pool_scored.csv \
       --embed v4=embed_out_v4/embed_scored.csv \
       --cited data/02_ranking_screening/cited_titles_no_claim.txt \
       --out fuse_out

   python 02_screening_ranking/seed_recall.py \
       --ranks data/02_ranking_screening/fused_scored.csv \
       --seeds data/02_ranking_screening/cited_titles_no_claim.txt \
       --out seed_recall.csv
   ```
   Outputs: `fuse_out/fused_scored.csv`, `fuse_out/top_fused.csv`, `fuse_out/fuse_meta.json`, and `seed_recall.csv`.

6. **Build stratified screening queue** via per-topic Reciprocal Rank Fusion (`k = 60`, equal weights) across the five subtopics:
   ```bash
   python 02_screening_ranking/select_screening.py \
       --bm25 pool_scored.csv \
       --embed embed_out_v4/embed_scored.csv \
       --merged merged_out/merged_unique.csv \
       --rounds 5 --block 40 --out screen_out
   ```
   Outputs: `screen_out/screening_queue.csv`, `screen_out/queue_meta.json`.

7. **Track screening yield, stopping rule, and inter-rater agreement** (following the frozen eligibility rules and fixed exclusion codes in [Screening Protocol v1.1](01_literature_selection/SCREENING_PROTOCOL.md)):
   ```bash
   # Check per-round yield and stopping rule (2-round window, 0.05 threshold)
   python 02_screening_ranking/screening_report.py data/02_ranking_screening/screening_log.csv

   # Export a blind sample (excluding pilot records) for the second screener
   python 02_screening_ranking/screening_report.py data/02_ranking_screening/screening_log.csv \
       --draw-kappa 100 --pilot-ids data/02_ranking_screening/pilot_ids.csv

   # Compute Cohen's kappa, observed agreement, PABAK, and exclusion-reason counts
   python 02_screening_ranking/screening_report.py screen_out/screening_queue.csv \
       --second kappa_sample_filled.csv --pilot-ids data/02_ranking_screening/pilot_ids.csv
   ```

### 3. Manuscript Figures (`03_figures_scripts/`)

Run from inside `03_figures_scripts/` (where `evidence_classification.csv` is located):

```bash
cd 03_figures_scripts
python make_evidence_figs.py
python graphical_abstract.py
python validation_fault.py
```

Outputs: `fig_evidence_year.{pdf,png}`, `fig_evidence_validation.{pdf,png}`, `graphical_abstract.{pdf,png}`, and `fig_validation.{pdf,png}`.

## Data Availability

See [`data/README.md`](data/README.md) for the full inventory and schema notes.

- **Included in this repository:**
  - [`data/01_search/`](data/01_search/): Boolean search strings `S1–S11` (`search_strings.md`), 28,764 deduplicated records without abstracts (`merged_unique.csv`), 13,802 removed duplicates (`duplicates_log.csv`), and PRISMA counts (`prisma_counts.csv`).
  - [`data/02_ranking_screening/`](data/02_ranking_screening/): global rankings (`fused_scored.csv`), recall@*k* validation (`seed_recall.csv`), 57 reference-study titles (`cited_titles_no_claim.txt`), 1,000-record screening log (`screening_log.csv`), 57 pilot IDs (`pilot_ids.csv`), and 145 off-topic/decoy audit keys (`offtopic_key.csv`).
  - [`data/03_evidence/cited_origin.csv`](data/03_evidence/cited_origin.csv): provenance of the 107 cited works (`75` from database searches, `32` from other methods).
  - [`03_figures_scripts/evidence_classification.csv`](03_figures_scripts/evidence_classification.csv) and the inline array `S` (20 fault-detection studies) in [`03_figures_scripts/validation_fault.py`](03_figures_scripts/validation_fault.py).
- **Not redistributed / generated locally:**
  - Raw bibliographic CSV exports (`ieee_unificado_raw.csv`, `compendex_unificado_raw.csv`) and record abstracts are omitted due to database copyright and licensing restrictions. Re-running `screening.py` or `embed_rank.py` with abstracts requires re-exporting those queries from IEEE Xplore and Compendex and fetching OSTI.gov records via `osti_fetch.py`.
  - Intermediate working directories (`osti_out/`, `merged_out/`, `embed_out*/`, `screen_out/`, `pool_scored.csv`, `top_200.csv`, `*.npy`) are excluded from version control via `.gitignore`.

## Pre-Release Checklist for Zenodo

Before creating a GitHub release or uploading to Zenodo:
1. Once the manuscript DOI is assigned, add `"related_identifiers"` (with `"relation": "isSupplementTo"`) to `.zenodo.json`, and add a `preferred-citation` or `identifiers` block to `CITATION.cff` (note: when both files are present, Zenodo reads `.zenodo.json`, so keep titles and creators synchronized).
2. Confirm that `01_literature_selection/screening_algorithm.svg` and all updated directories are committed and pushed to `main`.
3. Tag a release (e.g., `v1.0.0`) in [gabrield-1/pv-bess-review-search-analysis](https://github.com/gabrield-1/pv-bess-review-search-analysis) with Zenodo GitHub integration enabled, or upload the archive directly on Zenodo.

## License

This code is released under the MIT License; see [LICENSE](LICENSE).
