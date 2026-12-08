#!/usr/bin/env python3
"""Additional measurements (hash realizations, A3r, per-run placement and OVS runtime) and the measured queue map of the
original campaign.

Input:  data/raw/index/additional_runs.csv, data/raw/additional/<run>/{server,generator}/...
        data/raw/index/interference_runs.csv (original campaign, for the queue map)
Output (results/tables/supplementary/):
  additional_runs.csv          per run and observed tenant: window-aligned delivery, latency loss, p50,
                       packets per NIC receive queue, CPUs with softnet processing/drops
  additional_cells.csv         medians per cell (variant, cfg, port set, load)
  additional_tests.csv         450 kpps: A2 and A4 versus A0 per cell, set and tenant (Mann-Whitney, Holm, Cliff's delta),
                       and A3r versus A4
  additional_runtime.csv       OVS runtime and offload settings recorded with every run (item 35)
  queue_map_original.csv  original campaign: receive queues used and CPUs with softnet drops, per cell

  python3 analysis/11_additional_measurements.py
"""
import csv, gzip, json, os, re, statistics as st, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import RAW, INDEX, TAB
from stats import mann_whitney, cliffs_delta, holm

OUT = os.path.join(TAB, "supplementary")
os.makedirs(OUT, exist_ok=True)
med = lambda xs: st.median(xs) if xs else None


def write(name, rows):
    with open(os.path.join(OUT, name), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(name, len(rows))


def opentext(p):
    return gzip.open(p, "rt") if p.endswith(".gz") else open(p)


def sec(t, name):
    m = re.search(r"### " + re.escape(name) + r"\n(.*?)(?=\n### |\Z)", t, re.S)
    return m.group(1) if m else ""


def delivery(d, t):
    """same-window delivery (as analysis/01_process_runs.py): received by the tier-1 datapath of tenant t
    (A2-A4) or by its service (A0/A1) / sent in the same window (latency-flow series as pacing)"""
    j = json.load(open(f"{d}/generator/tenant{t}.json"))
    xs = [0.0] + [a["t"] for a in j["series"]]
    ys = [0] + [a["tx"] for a in j["series"]]
    end = min(xs[-2], j["elapsed_s"]) - 1.0
    snaps = [json.loads(l) for l in opentext(f"{d}/server/ovs.jsonl.gz")]
    flat = not any((s["instances"].get(f"ovs-{t}") or {}).get("dp") for s in snaps)
    pts = []
    for s in snaps:
        tt = s["ts"] - j["t_start"]
        if not 1.0 <= tt <= end:
            continue
        if flat:
            n = (s.get("svc_rx_pkts") or {}).get(f"svc{t}")
        else:
            dp = (s["instances"].get(f"ovs-{t}") or {}).get("dp")
            n = dp["hit"] + dp["missed"] if dp else None
        if n is not None:
            pts.append((tt, n))
    (ta, na), (tb, nb) = pts[0], pts[-1]
    share = float(np.interp(tb, xs, ys) - np.interp(ta, xs, ys)) / ys[-1]
    total = j["port0"]["opackets"] - (j["lat_tx_pkts"] if flat else 0)
    return (nb - na) / (total * share), j


def placement(d):
    a = opentext(f"{d}/server/extra_pre.txt.gz").read()
    b = opentext(f"{d}/server/extra_post.txt.gz").read()
    rv = lambda x: {int(k): int(v) for k, v in re.findall(r"rvec_(\d+)_rx_pkts:\s*(\d+)", x)}
    ra, rb = rv(a), rv(b)
    rq = {k: rb[k] - ra[k] for k in ra if rb[k] - ra[k] > 1000}
    sn = lambda x: [[int(v, 16) for v in l.split()] for l in sec(x, "/proc/net/softnet_stat").strip().splitlines()]
    sa, sb = sn(a), sn(b)
    drop = {i: y[1] - x[1] for i, (x, y) in enumerate(zip(sa, sb)) if y[1] - x[1] > 0}
    return rq, drop, b


IDX = [r for r in csv.DictReader(open(os.path.join(INDEX, "additional_runs.csv"))) if r["status"] == "ok"]
rows, runtime = [], []
for r in IDX:
    d = os.path.join(RAW, r["run"])
    rq, drop, post = placement(d)
    for t in (2, 3):
        dv, j = delivery(d, t)
        rows.append(dict(run=r["run"], variant=r["variant"], cfg=r["cfg"], set=r["set"], load_pps=r["load_pps"], rep=r["rep"],
                         tenant=t, delivery=round(dv, 4), lat_loss_pct=j["lat_loss_pct"], p50_us=j["lat_us"].get("p50"),
                         rx_queue_pkts=" ".join(f"q{k}:{v}" for k, v in sorted(rq.items())),
                         softnet_drop_cpus=" ".join(f"cpu{k}:{v}" for k, v in sorted(drop.items()))))
    if r["rep"] == "1" and r["load_pps"] == "450000":
        t0 = sec(post, "tier0 ovs")
        lim = lambda x: (re.search(r"limit (\d+)", x) or [None, ""])[1]
        k = dict(re.findall(r"^(generic-receive-offload|generic-segmentation-offload|tcp-segmentation-offload|large-receive-offload):\s*(\S+)",
                            sec(post, "ethtool -k enp5s0np0"), re.M))
        runtime.append(dict(run=r["run"], tier0_flow_limit=lim(t0), tier1_flow_limit=lim(sec(post, "ovs-1")),
                            tier0_other_config=(re.search(r"^\{.*\}$", t0, re.M) or [""])[0],
                            cache_hit_rate=(re.search(r"hit-rate:([\d.]+%)", t0) or [None, ""])[1],
                            gro=k.get("generic-receive-offload"), gso=k.get("generic-segmentation-offload"),
                            tso=k.get("tcp-segmentation-offload"), lro=k.get("large-receive-offload")))
write("additional_runs.csv", rows)
write("additional_runtime.csv", runtime)

cells = []
for key in sorted({(x["variant"], x["cfg"], x["set"], x["load_pps"]) for x in rows}):
    x = [y for y in rows if (y["variant"], y["cfg"], y["set"], y["load_pps"]) == key]
    g = lambda t, m: [y[m] for y in x if y["tenant"] == t and y[m] not in (None, "")]
    cells.append(dict(variant=key[0], cfg=key[1], set=key[2], load_pps=key[3], runs=len(g(2, "delivery")),
                      delivery_t2=round(med(g(2, "delivery")), 4), delivery_t3=round(med(g(3, "delivery")), 4),
                      delivery_worse=round(min(med(g(2, "delivery")), med(g(3, "delivery"))), 4),
                      lat_loss_t2=round(med(g(2, "lat_loss_pct")), 2), lat_loss_t3=round(med(g(3, "lat_loss_pct")), 2),
                      p50_ms_t2=round(med(g(2, "p50_us")) / 1e3, 3) if g(2, "p50_us") else "",
                      p50_ms_t3=round(med(g(3, "p50_us")) / 1e3, 3) if g(3, "p50_us") else "",
                      rx_queues=" | ".join(sorted({re.sub(r":\d+", "", y["rx_queue_pkts"]) for y in x if y["tenant"] == 2})),
                      drop_cpus=" | ".join(sorted({re.sub(r":\d+", "", y["softnet_drop_cpus"]) for y in x if y["tenant"] == 2}))))
write("additional_cells.csv", cells)

tests = []
sel = lambda v, c, s, t: [y["delivery"] for y in rows if (y["variant"], y["cfg"], y["set"], y["load_pps"], y["tenant"]) == (v, c, s, "450000", t)]
for c in ("same", "diff"):
    for s in ("s1", "s2", "s3"):
        for v in ("A2", "A4"):
            for t in (2, 3):
                a, b = sel(v, c, s, t), sel("A0", c, s, t)
                tests.append(dict(comparison=f"{v} vs A0", cfg=c, set=s, tenant=t, median_a=round(med(a), 4), median_b=round(med(b), 4),
                                  p=mann_whitney(a, b), cliffs_delta=round(cliffs_delta(a, b), 3)))
for x, p in zip(tests, holm([x["p"] for x in tests])):
    x["p_holm"] = p
for c in ("same", "diff"):
    for t in (2, 3):
        a, b = sel("A3r", c, "s1", t), sel("A4", c, "s1", t)
        tests.append(dict(comparison="A3r vs A4", cfg=c, set="s1", tenant=t, median_a=round(med(a), 4), median_b=round(med(b), 4),
                          p=mann_whitney(a, b), cliffs_delta=round(cliffs_delta(a, b), 3), p_holm=""))
write("additional_tests.csv", tests)

# measured queue map of the original campaign (nic_rxq_pkts and softnet were recorded in every ovs.jsonl)
ORIG = list(csv.DictReader(open(os.path.join(INDEX, "interference_runs.csv"))))
qm = {}
for r in ORIG:
    if r["status"] != "ok" or r["load_pps"] != "450000":
        continue
    snaps = [json.loads(l) for l in opentext(os.path.join(RAW, r["run"], "server", "ovs.jsonl.gz"))]
    a, b = snaps[2], snaps[-3]
    rq = tuple(sorted(k for k in a["nic_rxq_pkts"] if b["nic_rxq_pkts"][k] - a["nic_rxq_pkts"][k] > 1000))
    dr = tuple(i for i, (x, y) in enumerate(zip(a["softnet"], b["softnet"])) if y[1] - x[1] > 0)
    k = (r["experiment"], r["group"], r["variant_short"])
    qm.setdefault(k, {}).setdefault((rq, dr), 0)
    qm[k][(rq, dr)] += 1
write("queue_map_original.csv", [dict(experiment=k[0], group=k[1], variant=k[2], runs=n, rx_queues=" ".join(q), softnet_drop_cpus=" ".join(f"cpu{c}" for c in d))
                                 for k, v in sorted(qm.items()) for (q, d), n in sorted(v.items())])
