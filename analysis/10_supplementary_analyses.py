#!/usr/bin/env python3
"""Dodatne analize: osetljivost imenioca, cenzurisanje p50, latencija A4, model, drift i mapa odbacivanja.

Ulaz: results/processed/{interference,self_load}_runs.csv, rev_model.csv i sirovi
data/raw/<run>/generator/tenantN.json (histogrami kasnjenja).
Izlaz (results/tables/supplementary/):
  denominator_sensitivity.csv  stari (opackets/elapsed_s) i novi (isti prozor) imenilac isporuke
  latency_censoring.csv        broj p50 uzoraka, pokrivenost histograma, P(RTT <= t) prema poslatim probama
  a4_latency_slo.csv           p50 i udeo proba u roku od 1 ms po tenantu i ponavljanju (450 kpps)
  self_load_ratio.csv          p50 samog opterecujuceg toka, A4 prema A0 i A2
  model_sensitivity.csv        odstupanje modela po varijanti za prag od 5, 10 i 15 p.p.
  drift_check.csv              prva prema drugoj polovini ponavljanja unutar bloka (450 kpps)
  drop_cpu_map.csv             na kojim jezgrima nastaju softnet odbacivanja (450 kpps)

  python3 analysis/10_supplementary_analyses.py
"""
import csv, json, math, os, statistics as st, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import PROC, TAB, RAW
from stats import mann_whitney

OUT = os.path.join(TAB, "supplementary")
os.makedirs(OUT, exist_ok=True)
f = lambda x: float(x) if x not in ("", None) else None
R = list(csv.DictReader(open(os.path.join(PROC, "interference_runs.csv"))))
CELL = {("n", "same"): "rps-narrow_queue-same", ("n", "diff"): "rps-narrow_queue-diff",
        ("w", "same"): "rps-wide_queue-same", ("w", "diff"): "rps-wide_queue-diff"}


def write(name, rows):
    with open(os.path.join(OUT, name), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(name, len(rows))


def med(xs):
    xs = [x for x in xs if x is not None]
    return round(st.median(xs), 4) if xs else None


def groups(rows, keys):
    g = {}
    for r in rows:
        g.setdefault(tuple(r[k] for k in keys), []).append(r)
    return g


# --- 1. imenilac: stari = paketi / (opackets/elapsed_s), novi = isti prozor ---
rows = []
for (v, c, p, t), rr in sorted(groups(R, ["variant", "cfg", "load_pps", "tenant"]).items()):
    old = [f(r["obs_deliv_dp"]) if f(r["obs_deliv_dp"]) is not None else f(r["obs_deliv_svc"]) for r in rr]
    new = [f(r["obs_deliv"]) for r in rr]
    rows.append(dict(variant=v, cfg=c, load_pps=p, tenant=t, n=len(rr), old_elapsed_median=med(old),
                     old_min=min(x for x in old if x is not None), old_max=max(x for x in old if x is not None),
                     aligned_median=med(new), aligned_min=min(new), aligned_max=max(new)))
write("denominator_sensitivity.csv", rows)


# --- 6. cenzurisani p50 i P(RTT <= t) prema poslatim probama ---
def bucket_upper(k):
    return 10.0 if k <= 0 else k + 10 ** math.floor(math.log10(k))


def gen(run, t):
    return json.load(open(os.path.join(RAW, run, "generator", f"tenant{t}.json")))


TH = (1000, 10000, 100000, 900000)
rows = []
for (v, c, p, t), rr in sorted(groups(R, ["variant", "cfg", "load_pps", "tenant"]).items()):
    cov, pr = [], {x: [] for x in TH}
    for r in rr:
        j = gen(r["run"], t)
        h = {float(k): int(n) for k, n in j.get("histogram_us", {}).items()}
        tx, rx = j.get("lat_tx_pkts") or 0, j.get("lat_rx_pkts") or 0
        if rx:
            cov.append(sum(h.values()) / rx)
        if tx:
            for x in TH:
                pr[x].append(sum(n for k, n in h.items() if bucket_upper(k) <= x) / tx)
    rows.append(dict(variant=v, cfg=c, load_pps=p, tenant=t, runs=len(rr),
                     runs_with_p50=sum(1 for r in rr if f(r["p50"]) is not None),
                     p50_median_us=med([f(r["p50"]) for r in rr]),
                     hist_coverage_median=med(cov), hist_coverage_min=round(min(cov), 4) if cov else None,
                     **{f"P_rtt_le_{x // 1000}ms": med(pr[x]) for x in TH},
                     lat_loss_pct_median=med([f(r["lat_loss_pct"]) for r in rr])))
write("latency_censoring.csv", rows)

# --- 5. A4 (i ostale) pod interferencijom: p50 i SLO po tenantu i ponavljanju ---
rows = [dict(variant=r["variant"], cfg=r["cfg"], tenant=r["tenant"], rep=r["rep"], p50_us=r["p50"],
             share_within_1ms=r["slo_1ms"], lat_loss_pct=r["lat_loss_pct"])
        for r in sorted(R, key=lambda r: (r["variant"], r["cfg"], r["tenant"], int(r["rep"])))
        if r["load_pps"] == "450000" and r["variant"][:2] in ("A0", "A2", "A4") and len(r["variant"]) == 3]
write("a4_latency_slo.csv", rows)

S = list(csv.DictReader(open(os.path.join(PROC, "self_load_runs.csv"))))
rows = []
for p in sorted({r["load_pps"] for r in S}, key=int):
    m = {v: med([f(r["p50"]) for r in S if r["variant"] == v + "n" and r["load_pps"] == p]) for v in ("A0", "A2", "A4")}
    tx = med([f(r["tx_pps"]) for r in S if r["load_pps"] == p])
    rows.append(dict(target_pps=p, achieved_tx_pps_median=tx, A0_p50_us=m["A0"], A2_p50_us=m["A2"], A4_p50_us=m["A4"],
                     A4_over_A0=round(m["A4"] / m["A0"], 2), A4_over_A2=round(m["A4"] / m["A2"], 2)))
write("self_load_ratio.csv", rows)

# --- 8. model: osetljivost tacke pocetka pada na prag ---
LOADS = ["0", "50000", "100000", "150000", "200000", "300000", "450000"]
MODEL = {r["var"]: r for r in csv.DictReader(open(os.path.join(PROC, "rev_model.csv")))}
rows = []
for th in (0.05, 0.10, 0.15):
    devs = {}
    for v in ("A0", "A1", "A2", "A3"):
        pts = []
        for p in LOADS:
            rr = [r for r in R if r["variant"] == v + "n" and r["cfg"] == "same" and r["load_pps"] == p]
            pts.append(dict(core=med([f(r["tier0_pps"]) for r in rr if r["tenant"] == "2"]),
                            d2=med([f(r["obs_deliv"]) for r in rr if r["tenant"] == "2"]),
                            d3=med([f(r["obs_deliv"]) for r in rr if r["tenant"] == "3"])))
        b2, b3 = pts[0]["d2"], pts[0]["d3"]
        ok = [q["core"] for q in pts[1:] if q["d2"] >= b2 - th and q["d3"] >= b3 - th]
        bad = [q["core"] for q in pts[1:] if not (q["d2"] >= b2 - th and q["d3"] >= b3 - th)]
        lo, hi = max(ok) / 1e3, min(bad) / 1e3
        pm = (float(MODEL[v]["pred_lo"]) + float(MODEL[v]["pred_hi"])) / 2
        dev = 100 * (pm - (lo + hi) / 2) / ((lo + hi) / 2)
        devs[v] = dev
        rows.append(dict(threshold_pp=int(th * 100), variant=v, onset_lo_kpps=round(lo, 1), onset_hi_kpps=round(hi, 1),
                         predicted_mid_kpps=round(pm, 1), deviation_pct=round(dev, 2), independent=v != "A3"))
    rows.append(dict(threshold_pp=int(th * 100), variant="MAE all", onset_lo_kpps="", onset_hi_kpps="", predicted_mid_kpps="",
                     deviation_pct=round(st.mean(abs(x) for x in devs.values()), 2), independent=""))
    rows.append(dict(threshold_pp=int(th * 100), variant="MAE without A3", onset_lo_kpps="", onset_hi_kpps="", predicted_mid_kpps="",
                     deviation_pct=round(st.mean(abs(devs[v]) for v in ("A0", "A1", "A2")), 2), independent=""))
write("model_sensitivity.csv", rows)

# --- 4. drift unutar bloka: ponavljanja 1-5 prema 6-10 (450 kpps) ---
rows = []
for (v, c, t), rr in sorted(groups([r for r in R if r["load_pps"] == "450000"], ["variant", "cfg", "tenant"]).items()):
    a = [f(r["obs_deliv"]) for r in rr if int(r["rep"]) <= 5]
    b = [f(r["obs_deliv"]) for r in rr if int(r["rep"]) > 5]
    rows.append(dict(variant=v, cfg=c, tenant=t, first_half_median=med(a), second_half_median=med(b),
                     diff_pp=round(100 * (med(b) - med(a)), 2), mann_whitney_p=round(mann_whitney(a, b), 4)))
write("drift_check.csv", rows)

# --- 4. gde nastaju odbacivanja (softnet po jezgru), 450 kpps ---
rows = []
for (v, c), rr in sorted(groups([r for r in R if r["load_pps"] == "450000" and r["tenant"] == "2"], ["variant", "cfg"]).items()):
    tot = {}
    for r in rr:
        for cpu, x in json.loads(r["softnet_drop_by_cpu"] or "{}").items():
            tot[cpu] = tot.get(cpu, 0) + (x or 0) / len(rr)
    top = sorted(((k, x) for k, x in tot.items() if x > 1), key=lambda kv: -kv[1])
    rows.append(dict(variant=v, cfg=c, softnet_drop_pps_mean=round(sum(tot.values()), 1),
                     cpus_with_drops=" ".join(f"cpu{k}:{x:.0f}" for k, x in top) or "none"))
write("drop_cpu_map.csv", rows)
