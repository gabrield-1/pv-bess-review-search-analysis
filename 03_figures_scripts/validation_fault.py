import matplotlib as mpl
import matplotlib.pyplot as plt
from collections import Counter

# 1. Increase base font sizes (9pt - 10pt is the readable standard for papers)
mpl.rcParams.update({
    "font.family": "serif",
    "font.size": 9,
    "axes.labelsize": 9.5,
    "xtick.labelsize": 8.5,
    "ytick.labelsize": 8.5,
    "legend.fontsize": 8.5,
    "hatch.linewidth": 0.6,
    "pdf.fonttype": 42,
})

S = [
    ("91",  "G", "ds",   "nr",  "yes", "no"),
    ("96",  "G", "ds",   "no",  "yes", "no"),
    ("93",  "M", "sim",  "yes", "no",  "no"),
    ("89",  "C", "sim",  "no",  "no",  "no"),
    ("94",  "C", "sim",  "no",  "no",  "no"),
    ("90",  "C", "sim",  "yes", "no",  "no"),
    ("85",  "C", "sim",  "no",  "no",  "no"),
    ("24",  "C", "sim",  "no",  "no",  "no"),
    ("86",  "C", "sim",  "nr",  "no",  "no"),
    ("99",  "G", "sim",  "nr",  "yes", "no"),
    ("100", "G", "sim",  "no",  "yes", "no"),
    ("16",  "C", "rt",   "no",  "no",  "no"),
    ("92",  "C", "rt",   "nr",  "no",  "no"),
    ("15",  "G", "rt",   "no",  "yes", "no"),
    ("95",  "G", "rt",   "nr",  "yes", "no"),
    ("28",  "G", "rt",   "no",  "yes", "yes"),
    ("3",   "M", "phys", "nr",  "no",  "no"),
    ("29",  "C", "phys", "no",  "no",  "yes"),
    ("30",  "C", "phys", "yes", "no",  "yes"),
    ("42",  "C", "phys", "nr",  "no",  "yes"),
]
N = len(S)
assert N == 20

C_MODEL = "#D2D2D2"   # gray!35
C_CLASS = "#BFBFFF"   # blue!25
C_GRAPH = "#0000B2"   # blue!70!black

# 2. Match figsize to the actual \textwidth (~7.0 inches in IEEE/ACM)
# and use constrained_layout=True for clean automatic spacing
fig, (axa, axb) = plt.subplots(
    1, 2, figsize=(7.0, 2.6), 
    gridspec_kw={"width_ratios": [0.55, 0.45]},
    constrained_layout=True
)

# ---------- (a) validation level by family ----------
levels = ["ds", "sim", "rt", "phys"]
xlabels = ["Offline\ndataset", "Offline\nsimulation",
           "Real-time\nsimulation\nor HIL", "Physical\ntest"]
cnt = Counter((s[2], s[1]) for s in S)
series = [
    ("M", "Model-based (no ML)", C_MODEL, None,  "black"),
    ("C", "Classical ML / DL",   C_CLASS, "////", "black"),
    ("G", "Graph-based",         C_GRAPH, None,  "white"),
]
bottom = [0] * len(levels)
for fam, name, color, hatch, txt in series:
    vals = [cnt[(lv, fam)] for lv in levels]
    axa.bar(range(len(levels)), vals, bottom=bottom, width=0.55,
            color=color, edgecolor="black", linewidth=0.5,
            hatch=hatch, label=name)
    for i, v in enumerate(vals):
        if v:
            bbox = dict(fc="white", ec="none", pad=1.0) if hatch else None
            # Inner bar label font size increased to 8.5
            axa.text(i, bottom[i] + v / 2, str(v), ha="center", va="center",
                     fontsize=8.5, fontweight="bold", color=txt, bbox=bbox)
    bottom = [b + v for b, v in zip(bottom, vals)]

axa.set_xticks(range(len(levels)))
axa.set_xticklabels(xlabels)
axa.set_ylim(0, 12)
axa.set_yticks([0, 3, 6, 9, 12])
axa.set_ylabel("Number of studies")
axa.legend(loc="upper right", frameon=False)
axa.spines[["top", "right"]].set_visible(False)
axa.set_xlabel("(a) Highest validation level reached", labelpad=6, fontweight="bold")

# ---------- (b) feature coverage ----------
feats = [("Storage", 3), ("Topology input", 4), ("Embedded hardware", 5)]
bars = [("yes", "Yes", C_GRAPH, None, "white"),
        ("no",  "No",  C_MODEL, None, "black"),
        ("nr",  "n.r.", "white", "....", "black")]
left = [0, 0, 0]
for key, name, color, hatch, txt in bars:
    vals = [Counter(s[idx] for s in S)[key] for _, idx in feats]
    axb.barh(range(3), vals, left=left, height=0.5, color=color,
             edgecolor="black", linewidth=0.5, hatch=hatch, label=name)
    for i, v in enumerate(vals):
        if v:
            bbox = dict(fc="white", ec="none", pad=1.0) if hatch else None
            axb.text(left[i] + v / 2, i, str(v), ha="center", va="center",
                     fontsize=8.5, fontweight="bold", color=txt, bbox=bbox)
    left = [l + v for l, v in zip(left, vals)]

axb.set_yticks(range(3))
axb.set_yticklabels([f for f, _ in feats])
axb.invert_yaxis()
axb.set_xlim(0, N)
axb.set_xticks([0, 5, 10, 15, 20])
axb.set_xlabel(f"Number of studies (of {N})")

# Top legend to avoid colliding with the (b) label below
axb.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=3,
           frameon=False, handletextpad=0.4, columnspacing=1.0)
axb.spines[["top", "right"]].set_visible(False)
axb.text(0.5, -0.35, "(b) Feature coverage", transform=axb.transAxes,
         ha="center", fontsize=9.5, fontweight="bold")

fig.savefig("fig_validation.pdf", bbox_inches="tight")
fig.savefig("fig_validation.png", dpi=300, bbox_inches="tight")