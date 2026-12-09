# pv-bess-review-search-analysis

Search, screening, ranking, and analysis scripts supporting the scoping review **"Battery Control and Fault Detection in Islanded PV-BESS Microgrids"** ([GitHub repository](https://github.com/gabrield-1/pv-bess-review-search-analysis)), covering literature retrieval, multi-database deduplication, hybrid BM25 + semantic-embedding ranking, stratified screening management, and figure generation.

<p align="center">
  <img src="01_literature_selection/screening_algorithm.svg" alt="Screening algorithm" width="440" />
</p>

*Screening algorithm: records from three databases are merged and deduplicated, ranked with BM25 and with embeddings against the review questions, and fused into a final ranking. Basic top-k recall checks against reference studies (which do not enter the ranking) are supported via `--cited`, while full recall-curve plotting used an auxiliary script not included in this repository; manual screening covers the stratified queue (200 records per topic, 1,000 in total).*

## Repository Structure

```text
pv-bess-review-search-analysis/
├── 01_literature_selection/
│   ├── osti_fetch.py               # OSTI.gov API retrieval + local full-Boolean filter
│   ├── merge_dedup.py              # Merge & 3-stage deduplication (IEEE Xplore, Compendex, OSTI.gov)
│   ├── screening.py                # Exploratory BM25 keyword ranking per review topic
│   └── screening_algorithm.svg     # Screening pipeline diagram shown above
├── 02_screening_ranking/
│   ├── embed_rank.py               # Sentence-transformer ranking against Q1-Q4 & E1-E3
│   ├── select_screening.py         # Per-topic RRF fusion & nested round-robin screening queue
│   └── screening_report.py         # Stopping rule, blind sample export, Cohen's kappa & PABAK
├── 03_figures_scripts/
│   ├── evidence_classification.csv # Classified cited works (74 records)
│   ├── make_evidence_figs.py       # Evidence year & function-by-validation figures
│   ├── graphical_abstract.py       # Color graphical abstract (2656 x 1062 px)
│   └── validation_fault.py         # Fault-detection validation & feature-coverage figure
├── CITATION.cff                    # Citation metadata
├── .zenodo.json                    # Zenodo deposit metadata
├── .gitignore
├── LICENSE                         # MIT License
├── requirements.txt
└── README.md
```

## Information Sources and Search Protocol

Database searches were conducted between August and October 2026, with final export and API checks completed on 17–20 November 2026:

| Source | Main coverage | Fields searched | Last searched | Notes |
| --- | --- | --- | --- | --- |
| IEEE Xplore | IEEE, IET, and partner publications in electrical engineering | Document title, abstract, author keywords | 17–20 Nov 2026 | Date of manual CSV export files; `merge_dedup.py` combines `Author Keywords` and `IEEE Terms`. |
| Compendex | Engineering literature from journals, conferences, and other publishers | Title, abstract, controlled and uncontrolled terms (`KY`) | 17–20 Nov 2026 | Manual CSV exports; `merge_dedup.py` combines `Controlled/Subject terms` and `Uncontrolled terms`. |
| OSTI.gov | Technical reports and papers of U.S. Department of Energy laboratories | Default query (`q`), filtered locally by title and abstract | 20 Nov 2026 | 110 of 21,100 unique API records matched the full Boolean chains locally. |
| Other methods | Reports/websites (UN, World Bank, NREL, local Haiti/Puerto Rico sources), theses, citation tracking | Manual search | 20 Nov 2026 | Identified outside automated database exports. |

### Database Query Notes and Model Configuration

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

5. **Build stratified screening queue** via Reciprocal Rank Fusion (`k = 60`, equal weights) across the five subtopics:
   ```bash
   python 02_screening_ranking/select_screening.py \
       --bm25 pool_scored.csv \
       --embed embed_out_v4/embed_scored.csv \
       --merged merged_out/merged_unique.csv \
       --rounds 5 --block 40 --out screen_out
   ```
   Outputs: `screen_out/screening_queue.csv`, `screen_out/queue_meta.json`.

6. **Track screening yield, stopping rule, and inter-rater agreement**:
   ```bash
   # Check per-round yield and stopping rule (2-round window, 0.05 threshold)
   python 02_screening_ranking/screening_report.py screen_out/screening_queue.csv

   # Export a blind sample (excluding pilot records) for the second screener
   python 02_screening_ranking/screening_report.py screen_out/screening_queue.csv \
       --draw-kappa 100 --pilot-ids pilot_ids.csv

   # Compute Cohen's kappa, observed agreement, PABAK, and exclusion-reason counts
   python 02_screening_ranking/screening_report.py screen_out/screening_queue.csv \
       --second kappa_sample_filled.csv --pilot-ids pilot_ids.csv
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

## Data Availability and Notes

- Raw bibliographic exports (`ieee_unificado_raw.csv`, `compendex_unificado_raw.csv`), optional lists of reference studies (`cited_titles.txt`), and pilot ID lists (`pilot_ids.csv`) are not included in this repository and should be placed in the working directory (or passed via CLI flags) when reproducing stages 1–2.
- `03_figures_scripts/evidence_classification.csv` is included so the evidence and graphical-abstract figures can be reproduced directly.
- Comments in `embed_rank.py` and `select_screening.py` mention auxiliary validation scripts (`seed_recall.py`, `fuse_rank.py`) that are not included in this repository; basic top-*k* recall counts against reference studies are still available directly via `screening.py`, `embed_rank.py --cited`, and `select_screening.py --cited`.

## Pre-Release Checklist for Zenodo

Before creating a GitHub release or uploading to Zenodo:
1. Once the manuscript DOI is assigned, add `"related_identifiers"` (with `"relation": "isSupplementTo"`) to `.zenodo.json`, and add a `preferred-citation` or `identifiers` block to `CITATION.cff` (note: when both files are present, Zenodo reads `.zenodo.json`, so keep titles and creators synchronized).
2. Confirm that `01_literature_selection/screening_algorithm.svg` and all updated directories are committed and pushed to `main`.
3. Tag a release (e.g., `v1.0.0`) in [gabrield-1/pv-bess-review-search-analysis](https://github.com/gabrield-1/pv-bess-review-search-analysis) with Zenodo GitHub integration enabled, or upload the archive directly on Zenodo.

## License

This code is released under the MIT License; see [LICENSE](LICENSE).
