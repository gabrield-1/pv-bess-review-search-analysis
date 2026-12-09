# Graphical abstract, colour version. Output: 2656 x 1062 px (same 1328:531 ratio Elsevier asks for).
# The numbers come from evidence_classification.csv, so the figure follows the manuscript.
import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Rectangle

rows = list(csv.DictReader(open("evidence_classification.csv")))
N = len(rows)
cnt = {v: sum(1 for r in rows if r["validation"] == v) for v in ("Simulation", "Dataset", "HIL", "Hardware")}
sim_pct = round(100 * cnt["Simulation"] / N)
hw_pct = round(100 * cnt["Hardware"] / N)

# Okabe-Ito palette (readable with common colour-vision deficiencies)
SIM, DATA, HIL, HW = "#D55E00", "#E69F00", "#56B4E9", "#009E73"
BLUE, DARK = "#0072B2", "#1b1b1b"
TINT = {"ev": "#EAF3FA", "gap": "#FDF1E3", "fw": "#E6F4EF"}

W, H = 6.64, 2.655
fig = plt.figure(figsize=(W, H), dpi=400)
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 100); ax.set_ylim(0, 40); ax.axis("off")
F = "serif"

def panel(x, w, key, title):
    ax.add_patch(FancyBboxPatch((x, 1.2), w, 37.6, boxstyle="round,pad=0.1,rounding_size=1.2",
                                fc=TINT[key], ec="none"))
    ax.text(x + w / 2, 35.4, title, ha="center", fontsize=10.5, fontweight="bold", family=F, color=DARK)

def box(x, y, w, h, txt, fc="white", ec=DARK, fs=7.5, ls="-", color=DARK, bold=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.2,rounding_size=0.8",
                                fc=fc, ec=ec, ls=ls, lw=1.0))
    ax.text(x + w / 2, y + h / 2, txt, ha="center", va="center", fontsize=fs, family=F,
            color=color, fontweight="bold" if bold else "normal")

# ---- panel 1: evidence
panel(1, 25, "ev", "Evidence")
ax.text(13.5, 28.3, str(N), ha="center", fontsize=30, fontweight="bold", family=F, color=BLUE)
ax.text(13.5, 22.4, "technical works\nappraised on six criteria", ha="center", va="center", fontsize=7.5, family=F)
x, bar_w = 3, 21
for key, col in [("Simulation", SIM), ("Dataset", DATA), ("HIL", HIL), ("Hardware", HW)]:
    w = bar_w * cnt[key] / N
    ax.add_patch(Rectangle((x, 14.3), w, 3.4, fc=col, ec="white", lw=0.8)); x += w
ax.text(3, 11.0, f"{sim_pct}% stop at simulation", fontsize=7, family=F, color=SIM, fontweight="bold", va="center")
ax.text(3, 7.4, f"{hw_pct}% reach hardware", fontsize=7, family=F, color=HW, fontweight="bold", va="center")
for i, (lab, col) in enumerate([("Sim.", SIM), ("Data", DATA), ("HIL", HIL), ("HW", HW)]):
    xx = [3, 8.8, 14.6, 19.6][i]
    ax.add_patch(Rectangle((xx, 3.2), 1.3, 1.6, fc=col, ec="none"))
    ax.text(xx + 1.8, 4.0, lab, fontsize=5.8, family=F, va="center")

# ---- panel 2: gap
panel(27, 34, "gap", "Gap")
for y, t in [(24.5, "Topology-aware\nfault detection"), (15.5, "Battery control with\nhard SoC limits"), (6.5, "On-device\nexecution")]:
    box(28.5, y, 17.5, 6.5, t, fc="white", ec="#B35400", fs=7)
ax.text(54, 18.6, "no work\njoins\nthem", ha="center", va="center", fontsize=9, family=F, color="#B35400", fontweight="bold")

# ---- panel 3: way forward
panel(63, 36, "fw", "Way forward")
ax.add_patch(FancyBboxPatch((65, 12.5), 17, 20, boxstyle="round,pad=0.2,rounding_size=1",
                            fc="white", ec=HW, ls="--", lw=1.3))
ax.text(73.5, 30.4, "Edge device, no link", fontsize=7, family=F, ha="center", style="italic", color="#00664b")
box(66.5, 21.6, 14, 5.2, "Detector", fc="#D8ECF8", ec=BLUE, fs=7.5)
box(66.5, 14.0, 14, 5.2, "Controller", fc="#D8ECF8", ec=BLUE, fs=7.5)
ax.annotate("", xy=(73.5, 19.4), xytext=(73.5, 21.6), arrowprops=dict(arrowstyle="->", lw=1.1, color=DARK))
box(86, 17, 12, 9, "Islanded\nPV-BESS\nmicrogrid", fc="#D9D9D9", ec=DARK, fs=7.5)
ax.annotate("", xy=(86, 23.2), xytext=(82.4, 24.2), arrowprops=dict(arrowstyle="<-", lw=1.1, color=DARK))
ax.annotate("", xy=(82.4, 16.8), xytext=(86, 19.6), arrowprops=dict(arrowstyle="<-", lw=1.1, color=DARK))
ax.text(81, 6.2, "Four tests to close the gaps", fontsize=8, family=F, ha="center", fontweight="bold", color="#00664b")

fig.savefig("graphical_abstract.png", dpi=400)
fig.savefig("graphical_abstract.pdf")
print(f"N={N}, simulation {sim_pct}%, hardware {hw_pct}%")
