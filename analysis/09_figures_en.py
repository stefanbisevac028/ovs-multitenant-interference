#!/usr/bin/env python3
"""English figures 3-6 for the journal version (reviewer items 12-17), grayscale-safe.
Same data as 08_paper_figures.py. Output: results/figures/en/fig{3,4,5,6}_*.{pdf,png} (PNG at 600 dpi).
Figures 1-2 (block diagrams) are drawn from paper/figures_en/*.tex.

  python3 analysis/09_figures_en.py
"""
import csv, json, os, statistics as st, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mt
from matplotlib.patches import Patch
from matplotlib.lines import Line2D
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import PROC, FIG

OUT = os.path.join(FIG, "en")
os.makedirs(OUT, exist_ok=True)
INTF = list(csv.DictReader(open(os.path.join(PROC, "interference_runs.csv"))))
BUDGET = list(csv.DictReader(open(os.path.join(PROC, "cpu_budget_runs.csv"))))
MOD = {r["var"]: r for r in csv.DictReader(open(os.path.join(PROC, "rev_model.csv")))}
RHO = json.load(open(os.path.join(PROC, "rev_interferencija.json")))
V = ["A0", "A1", "A2", "A3", "A4"]
# grayscale-safe styles: distinct markers, line styles, gray levels and hatches per variant
STY = {"A0": dict(c="0.00", m="o", ls="-", h=""), "A1": dict(c="0.35", m="s", ls="--", h="..."),
       "A2": dict(c="0.55", m="^", ls="-.", h="///"), "A3": dict(c="0.25", m="D", ls=":", h="xxx"),
       "A4": dict(c="0.70", m="v", ls=(0, (5, 1)), h="\\\\\\")}
plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False,
                     "font.family": "DejaVu Sans", "hatch.linewidth": 0.6})
PCT = mt.PercentFormatter(1.0, decimals=0)


def f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def med(xs):
    xs = [x for x in xs if x is not None]
    return st.median(xs) if xs else None


def intf(var, cfg, P, t, m):
    return med([f(r[m]) for r in INTF if r["variant"] == var and r["cfg"] == cfg and r["load_pps"] == P and r["tenant"] == t])


def worst(var, cfg, P="450000"):
    d = [x for x in (intf(var, cfg, P, t, "obs_deliv") for t in ("2", "3")) if x is not None]
    return min(d) if d else np.nan


def save(fig, name):
    fig.savefig(os.path.join(OUT, name + ".pdf"))
    fig.savefig(os.path.join(OUT, name + ".png"), dpi=600)
    plt.close(fig)
    print(name)


# --- Figure 3: delivery heat map, single-hue monotonic scale capped at 100 % ---
CELLS = [("n", "same", "Narrow RPS, same queue\n(shared core)"), ("n", "diff", "Narrow RPS, different queues\n(separate cores)"),
         ("w", "same", "Wide RPS, same queue"), ("w", "diff", "Wide RPS, different queues")]
M = np.array([[min(1.0, worst(v + r, c)) for v in V] for r, c, _ in CELLS])
fig, ax = plt.subplots(figsize=(6.2, 2.5))
im = ax.imshow(M, cmap="Greys_r", vmin=0.3, vmax=1.0, aspect="auto")
for i in range(M.shape[0]):
    for j in range(M.shape[1]):
        ax.text(j, i, f"{M[i, j] * 100:.0f}%", ha="center", va="center", fontsize=9, fontweight="bold",
                color="black" if M[i, j] > 0.62 else "white")
ax.set_xticks(range(len(V)))
ax.set_xticklabels(["A0\nflat", "A1\nbridge/tenant", "A2\nhierarchy", "A3\n+cpuset", "A4\n+RPS/tenant"])
ax.set_yticks(range(len(CELLS)))
ax.set_yticklabels([c[2] for c in CELLS], fontsize=7)
ax.tick_params(length=0)
ax.set_xticks(np.arange(-0.5, len(V), 1), minor=True)
ax.set_yticks(np.arange(-0.5, len(CELLS), 1), minor=True)
ax.grid(which="minor", color="0.4", lw=0.6)
ax.tick_params(which="minor", length=0)
cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
cb.set_label("estimated delivery", fontsize=7)
cb.ax.yaxis.set_major_formatter(PCT)
fig.tight_layout()
save(fig, "fig3_delivery_heatmap")

# --- Figure 4: shared core, delivery and p50 vs tier0 load ---
LOADS = ("0", "50000", "100000", "150000", "200000", "300000", "450000")
fig, axs = plt.subplots(1, 2, figsize=(6.8, 2.7))
for v in ("A0", "A2", "A4"):
    s = STY[v]
    xs, d, p, cens = [], [], [], []
    for P in LOADS:
        core = intf(v + "n", "same", P, "2", "tier0_pps")
        if core is None:
            continue
        xs.append(core / 1e3)
        d.append(worst(v + "n", "same", P))
        p.append(max(intf(v + "n", "same", P, t, "p50") for t in ("2", "3")) / 1e3)
        cens.append(v in ("A2", "A3") and P in ("300000", "450000"))
    kw = dict(color=s["c"], marker=s["m"], ls=s["ls"], ms=4, lw=1.4, label=v)
    axs[0].plot(xs, d, **kw)
    axs[1].plot(xs, p, **kw)
    for x, y, c in zip(xs, p, cens):
        if c:
            axs[1].plot([x], [y], marker=s["m"], ms=7, mfc="white", mec=s["c"], ls="none")
            axs[1].annotate("", xy=(x, y * 1.9), xytext=(x, y * 1.05), arrowprops=dict(arrowstyle="->", color=s["c"], lw=0.8))
for v in ("A0", "A2"):
    lo, hi = float(MOD[v]["knee_lo"]), float(MOD[v]["knee_hi"])
    axs[0].axvspan(lo, hi, color="0.85", zorder=0)
    axs[0].text((lo + hi) / 2, 0.40, f"onset {v}", ha="center", fontsize=6.5, rotation=90)
axs[0].set_ylim(0.3, 1.05)
axs[0].yaxis.set_major_formatter(PCT)
axs[0].set_xlabel("load recorded at tier0 [kpps]")
axs[0].set_ylabel("estimated delivery\n(worse observed tenant)")
axs[0].legend(fontsize=7, loc="lower left", frameon=False)
axs[1].set_yscale("log")
axs[1].set_ylim(0.1, 3000)
axs[1].axhline(1.0, color="0.5", lw=0.6, ls="--")
axs[1].text(0.02, 1.15, "1 ms", transform=axs[1].get_yaxis_transform(), fontsize=6.5, color="0.3", va="bottom")
axs[1].set_xlabel("load recorded at tier0 [kpps]")
axs[1].set_ylabel("p50 RTT [ms]")
axs[1].legend(handles=[Line2D([], [], marker="^", mfc="white", mec="0.55", ls="none", label="A2: lower bound\n(histogram limit)")],
              fontsize=6.5, loc="lower right", frameon=False)
fig.tight_layout()
save(fig, "fig4_shared_core")

# --- Figure 5: frame sizes and TCP RST at the 450 kpps target ---
COND = [("", "UDP\n64 B"), ("_f512", "UDP\n512 B"), ("_f1400", "UDP\n1400 B"), ("_tcp", "TCP RST\n64 B")]
fig, ax = plt.subplots(figsize=(3.6, 2.7))
w = 0.26
for k, v in enumerate(("A0", "A2", "A4")):
    s = STY[v]
    ys = [min(1.0, worst(f"{v}n{c}", "same")) for c, _ in COND]
    bars = ax.bar([i + (k - 1) * w for i in range(len(COND))], ys, w, color="white" if s["h"] else s["c"],
                  edgecolor="black", hatch=s["h"], lw=0.6, label=v)
    for b, y in zip(bars, ys):
        ax.text(b.get_x() + b.get_width() / 2, y + 0.015, f"{y * 100:.0f}", ha="center", fontsize=5.5)
ax.set_xticks(range(len(COND)))
ax.set_xticklabels([c[1] for c in COND], fontsize=7)
ax.set_ylabel("estimated delivery\nat 450 kpps (target)")
ax.set_ylim(0, 1.12)
ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
ax.yaxis.set_major_formatter(PCT)
ax.legend(fontsize=7, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.16), frameon=False)
fig.tight_layout()
save(fig, "fig5_frames_tcp")

# --- Figure 6: rho law (left) and per-packet cost (right) ---
fig, axs = plt.subplots(1, 2, figsize=(6.8, 2.6))
for v in ("A0", "A1", "A2", "A3"):
    s = STY[v]
    pts = [(r["rho"], r["meas"]) for r in RHO["rows"] if r["var"] == v]
    axs[0].scatter([q[0] for q in pts], [q[1] for q in pts], s=20, marker=s["m"],
                   facecolors=s["c"] if v in ("A0", "A2") else "white", edgecolors=s["c"] if v in ("A0", "A2") else "black",
                   lw=0.8, label=v, zorder=3)
xs = np.linspace(0.2, 1.6, 200)
axs[0].plot(xs, np.minimum(1, 1 / xs), color="black", lw=1, label="min(1, 1/ρ)")
axs[0].axvline(1, color="0.5", lw=0.7, ls="--", label="ρ = 1")
axs[0].set_xlabel("load ratio ρ = Σλ / λmax")
axs[0].set_ylabel("normalized delivery")
axs[0].yaxis.set_major_formatter(PCT)
axs[0].legend(fontsize=6.3, loc="lower left", frameon=False, ncol=2)
vals = {}
for v in ("A0", "A2"):
    rr = [r for r in BUDGET if r["variant"] == v + "n"]
    vals[v] = (med([f(r["us_per_pkt"]) for r in rr]),
               med([f(r["softirq_cores"]) * 1e6 / f(r["tier0_pps"]) for r in rr if f(r["softirq_cores"]) and f(r["tier0_pps"])]))
for k, v in enumerate(("A0", "A2")):
    e, sq = vals[v]
    axs[1].bar(k - 0.19, e, 0.36, color="white", hatch="///", edgecolor="black", lw=0.6)
    axs[1].bar(k + 0.19, sq, 0.36, color="0.45", edgecolor="black", lw=0.6)
for idx, off in ((0, -0.19), (1, 0.19)):
    a0, a2 = vals["A0"][idx], vals["A2"][idx]
    axs[1].text(1 + off, a2 + 0.15, f"+{(a2 / a0 - 1) * 100:.0f}%", ha="center", fontsize=7)
axs[1].set_xticks(range(2))
axs[1].set_xticklabels(["A0 flat", "A2 hierarchy"])
axs[1].set_ylabel("µs per packet (median)")
axs[1].set_ylim(0, max(vals["A2"]) * 1.45)
axs[1].legend(handles=[Patch(facecolor="white", hatch="///", edgecolor="black", label="eBPF: time inside OVS"),
                       Patch(facecolor="0.45", edgecolor="black", label="softirq: total time")],
              fontsize=6.5, loc="upper left", frameon=False)
fig.tight_layout()
save(fig, "fig6_rho_cost")
