# Colour versions of the two evidence figures.
# Input:  evidence_classification.csv (key,year,function,validation,check_classification)
# Output: fig_evidence_year.pdf, fig_evidence_validation.pdf (+ PNG previews)
import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import to_rgb

rows = list(csv.DictReader(open("evidence_classification.csv")))
funcs = ["Estimation", "Control", "Detection", "Resilience"]
flabel = {"Estimation": "State estimation", "Control": "Discharge control",
          "Detection": "Fault detection", "Resilience": "Resilience, architecture"}
# Okabe-Ito colours; light hatches keep the stacks readable in grayscale prints
fcol = {"Estimation": "#0072B2", "Control": "#CC79A7", "Detection": "#F0E442", "Resilience": "#999999"}
fhat = {"Estimation": "", "Control": "///", "Detection": "", "Resilience": "xx"}
vals = ["Simulation", "Dataset", "HIL", "Hardware"]
vlabel = {"Simulation": "Simulation", "Dataset": "Dataset or\nlogged data",
          "HIL": "HIL or\nreal-time", "Hardware": "Lab or field\nhardware"}
vcol = {"Simulation": "#D55E00", "Dataset": "#E69F00", "HIL": "#56B4E9", "Hardware": "#009E73"}  # same as the graphical abstract

plt.rcParams.update({"font.size": 9, "font.family": "serif",
                     "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
                     "axes.linewidth": 0.6})

# ---- figure 1: works per year, stacked by function
years = sorted({int(r["year"]) for r in rows})
fig, a = plt.subplots(figsize=(5.2, 3.0))
bottom = np.zeros(len(years))
for f in funcs:
    v = np.array([sum(1 for r in rows if int(r["year"]) == y and r["function"] == f) for y in years])
    a.bar(years, v, bottom=bottom, color=fcol[f], edgecolor="black", linewidth=0.5,
          hatch=fhat[f], label=flabel[f], width=0.7)
    bottom += v
a.set_xticks(years)
a.set_ylabel("Cited technical works")
a.set_xlabel("Publication year (2026 is partial)")
a.legend(frameon=False, fontsize=8, loc="upper left")
a.spines[["top", "right"]].set_visible(False)
fig.savefig("fig_evidence_year.pdf", bbox_inches="tight")
fig.savefig("fig_evidence_year.png", dpi=200, bbox_inches="tight")
plt.close(fig)

# ---- figure 2: function x validation level, cell colour = validation hue, strength = count
M = np.array([[sum(1 for r in rows if r["function"] == f and r["validation"] == v) for v in vals] for f in funcs])
fig, b = plt.subplots(figsize=(5.2, 3.0))
vmax = M.max()
for i in range(len(funcs)):
    for j, v in enumerate(vals):
        alpha = 0.12 + 0.88 * M[i, j] / vmax
        b.add_patch(plt.Rectangle((j - 0.5, i - 0.5), 1, 1, fc=to_rgb(vcol[v]), alpha=alpha, ec="white", lw=1.5))
        strong = M[i, j] > 0.7 * vmax
        b.text(j, i, str(M[i, j]), ha="center", va="center", fontsize=10,
               color="white" if strong else "black", fontweight="bold" if strong else "normal")
b.set_xlim(-0.5, len(vals) - 0.5)
b.set_ylim(len(funcs) - 0.5, -0.5)
b.set_xticks(range(len(vals)))
b.set_xticklabels([vlabel[v] for v in vals], fontsize=8)
b.set_yticks(range(len(funcs)))
b.set_yticklabels([flabel[f] for f in funcs], fontsize=8)
b.tick_params(length=0)
for s in b.spines.values():
    s.set_visible(False)
fig.savefig("fig_evidence_validation.pdf", bbox_inches="tight")
fig.savefig("fig_evidence_validation.png", dpi=200, bbox_inches="tight")
plt.close(fig)
print(M.tolist())

# ---- numbers quoted in Section 2.7, Section 2.8 and the graphical abstract
N = len(rows)
by_f = {f: sum(1 for r in rows if r["function"] == f) for f in funcs}
rec = sum(1 for r in rows if int(r["year"]) >= 2021)
y26 = sum(1 for r in rows if int(r["year"]) == 2026)
ne = [r for r in rows if r["function"] != "Estimation"]
sim_ne = sum(r["validation"] == "Simulation" for r in ne)
hw_ne = sum(r["validation"] == "Hardware" for r in ne)
print("works:", N, by_f)
print(f"2021 or later: {rec} ({round(100*rec/N)}%), 2026: {y26} ({round(100*y26/N)}%)")
print(f"simulation, control: {M[1][0]} of {by_f['Control']}; detection: {M[2][0]} of {by_f['Detection']}")
print(f"hardware, all: {M[:,3].sum()} (estimation {M[0][3]}, control {M[1][3]})")
print(f"without estimation: hardware {hw_ne} of {len(ne)} ({round(100*hw_ne/len(ne))}%), simulation {sim_ne} of {len(ne)} ({round(100*sim_ne/len(ne))}%)")
