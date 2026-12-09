"""
Exploratory keyword ranking of the merged, deduplicated records (IEEE Access review).

The ranking only sets the order of reading. It does not include or exclude any
record: every unique record is scored, and the eligibility checks (microgrid or
storage context, validation evidence, abstract present) are written to the output as
flags and are not used as filters. There is no publication-year limit, as in the
eligibility criteria of the manuscript.

One query per review topic is built from the search strings S1 to S10. The list of
cited references is used only for a final diagnostic, never to tune anything.

Usage: python screening.py merged_out/merged_unique.csv [cited_titles.txt]
"""
import re
import sys

import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from sklearn.feature_extraction.text import CountVectorizer

CSV = sys.argv[1] if len(sys.argv) > 1 else 'merged_out/merged_unique.csv'
CITED = sys.argv[2] if len(sys.argv) > 2 else None
PER_QUERY = 40           # 5 topics x 40 = 200 candidates

# ---------- 1. Load ----------
df = pd.read_csv(CSV, low_memory=False)
N_FILE = len(df)

def join(*names):
    cols = [n for n in names if n in df.columns]
    return df[cols].fillna('').astype(str).agg(' '.join, axis=1).str.lower()

df['_title'] = join('Document Title', 'title')
df['_body'] = join('Abstract', 'abstract', 'Author Keywords', 'keywords', 'subjects', 'IEEE Terms')
norm = lambda s: re.sub(r'[^a-z0-9]', '', s)
df['_key'] = df['_title'].map(norm)
df = df[df['_key'] != ''].copy()

# The merged file is already deduplicated (DOI, then title with year check).
# A second pass with a cruder title key would change the count, so it only runs
# on raw files that do not come from merge_dedup.py.
if 'record_id' not in df.columns:
    df = df.drop_duplicates('_key')
df = df.reset_index(drop=True)
N_UNIQUE = len(df)

# ---------- 2. Year (never imputed, never used as a filter) ----------
if 'year' in df.columns:
    df['year'] = pd.to_numeric(df['year'], errors='coerce')
else:
    yr = pd.to_numeric(df['Publication Year'], errors='coerce') if 'Publication Year' in df.columns \
        else pd.Series(np.nan, index=df.index)
    for c in ('coverDate', 'publicationDate'):
        if c in df.columns:
            yr = yr.fillna(df[c].astype(str).str.extract(r'((?:19|20)\d{2})')[0].astype(float))
    df['year'] = yr

# ---------- 3. Flags from the eligibility criteria (reported, not applied) ----------
def has(rx, series):
    return series.str.contains(rx, regex=True)

text = df['_title'] + ' ' + df['_body']
df['f_context'] = has(r'\b(?:micro-?grids?|bess|battery energy storage|energy storage|islanded|'
                      r'distribution (?:system|network)s?|power systems?|batter(?:y|ies))\b', text)
df['f_validation'] = has(r'\b(?:simulat\w*|hardware-in-the-loop|hil|experiment\w*|test-?beds?|prototype|'
                         r'real-time|case stud\w*|field data|laborator\w*)\b', text)
df['f_abstract'] = df['_body'].str.len() > 200
pool = df.copy()          # every unique record is ranked

# ---------- 4. One query per review topic ----------
# The topics follow the three questions of the introduction (battery discharge,
# fault detection, where computation runs) plus the islanded/resilience context and
# battery state. Every term comes from strings S1 to S10 of Appendix A.
QUERIES = {
    'T1_architecture_resilience': 'microgrid networked microgrids islanded standalone off-grid resilience resilient '
                                  'hurricane extended outage long-duration outage survivability critical load '
                                  'load shedding hardware-in-the-loop battery energy storage',
    'T2_battery_state': 'state of charge SoC state of health degradation aging health-aware thermal runaway '
                        'battery energy storage BESS stationary storage estimation',
    'T3_discharge_control': 'safe constrained robust reinforcement learning constrained Markov decision process '
                            'Lagrangian degradation-aware aging-aware model predictive control SoC balancing '
                            'SoC limits distributed control secondary control energy management frequency '
                            'regulation event-triggered consensus dispatch scheduling voltage control',
    'T4_fault_detection': 'inverter-based inverter-interfaced inverter-dominated grid-forming fault protection '
                          'fault current detection diagnosis location graph neural network graph convolutional '
                          'graph attention GNN network topology identification detection reconfiguration '
                          'machine learning neural network',
    'T5_edge_deployment': 'edge computing edge AI edge device on-device microcontroller FPGA Jetson Raspberry Pi '
                          'TinyML embedded inference latency real-time quantization resource-constrained '
                          'protective relay battery management system',
}

# BM25 with the title counted three times (a title match weighs more than an abstract match)
docs = (pool['_title'] + ' ') * 3 + pool['_body']
cv = CountVectorizer(stop_words='english', ngram_range=(1, 1), min_df=2, token_pattern=r'(?u)\b[a-z][a-z-]+\b')
X = cv.fit_transform(docs).tocsc().astype(float)
n_docs = X.shape[0]
dl = np.asarray(X.sum(axis=1)).ravel()
avgdl = dl.mean()
df_t = np.asarray((X > 0).sum(axis=0)).ravel()
idf = np.log(1 + (n_docs - df_t + 0.5) / (df_t + 0.5))
k1, b = 1.5, 0.75
Xc = X.tocoo()
denom = Xc.data + k1 * (1 - b + b * dl[Xc.row] / avgdl)
tf = Xc.data * (k1 + 1) / denom
W = coo_matrix((tf * idf[Xc.col], (Xc.row, Xc.col)), shape=X.shape).tocsr()
vocab = cv.vocabulary_

def bm25(query):
    terms = [t for t in cv.build_analyzer()(query) if t in vocab]
    cols = sorted({vocab[t] for t in terms})
    return np.asarray(W[:, cols].sum(axis=1)).ravel()

S = pd.DataFrame({q: bm25(t) for q, t in QUERIES.items()}, index=pool.index)
S_norm = S / S.max()                       # comparable scale across queries
pool['best_query'] = S_norm.idxmax(axis=1)
pool['score'] = S_norm.max(axis=1)
# Per-topic BM25 scores, saved so select_screening.py can fuse them with the embedding
# rank of the matching question. Only adds columns: 'score' and the ranking are unchanged.
for q in QUERIES:
    pool[f'bm25_{q}'] = S_norm[q]

# ---------- 5. Selection: top 40 per review topic, then fill ----------
chosen = []
for q in QUERIES:
    taken = 0
    for i in S[q].sort_values(ascending=False, kind='mergesort').index:
        if i in chosen:
            continue
        chosen.append(i)
        taken += 1
        if taken == PER_QUERY:
            break
rest = pool.drop(index=chosen).sort_values(['score', 'year'], ascending=[False, False])
chosen += list(rest.index[:max(0, len(QUERIES) * PER_QUERY - len(chosen))])
top = pool.loc[chosen[:len(QUERIES) * PER_QUERY]].copy()

# ---------- 6. Report ----------
print(f"Rows in file:                {N_FILE}")
print(f"Unique records ranked:       {N_UNIQUE}")
print(f"  with microgrid/storage context: {int(pool['f_context'].sum())}")
print(f"  with validation evidence:       {int(pool['f_validation'].sum())}")
print(f"  with abstract (>200 chars):     {int(pool['f_abstract'].sum())}")
print(f"Selected for reading order:  {len(top)}")
print("Year of selected:", top['year'].value_counts(dropna=False).sort_index().to_dict())
print("Scores: min %.3f, max %.3f, ties at cut: %d" % (
    top['score'].min(), top['score'].max(), int((pool['score'] == top['score'].min()).sum()) - 1))
if 'sources' in top.columns:
    print("Sources of selected:", top['sources'].value_counts().to_dict())

pool.drop(columns=['_title', '_body']).to_csv('pool_scored.csv', index=False)
top.drop(columns=['_title', '_body']).to_csv('top_200.csv', index=False)

# ---------- 7. Diagnostic only: where do the cited references fall? ----------
if CITED:
    cited = {norm(t.strip().lower()) for t in open(CITED, encoding='utf-8') if t.strip()}
    in_db = df['_key'].isin(cited).sum()
    in_top = top['_key'].isin(cited).sum()
    print(f"Cited titles: {len(cited)} | in database: {in_db} | in top {len(top)}: {in_top}")
