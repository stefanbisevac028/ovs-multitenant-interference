#!/usr/bin/env python3
"""Compute the service-point delivery (matched-window service receive counter) and the
tier-1 datapath ratio per run and observed tenant from the repository at commit c80a2f79.

The estimator is the same as in analysis/01_process_runs.py (matched_delivery), but for
the service-point ratio the service receive counter (svc_rx_pkts) is used for ALL variants
(in 01_process_runs.py the service counter is used only for A0/A1, and the tier-1 datapath
counter for A2-A4).

Usage (from the repository root):  python3 analysis/12_service_point.py . results/tables/supplementary

Outputs:
  service_point_delivery.csv            main campaign, per run x tenant
  additional_service_point_delivery.csv additional campaign (399 processed runs), per run x tenant
"""
import csv, gzip, json, os, sys
import numpy as np

LAT_PPS = 1000.0


def opentext(p):
    return gzip.open(p, "rt") if p.endswith(".gz") else open(p)


def svc_matched(run_dir, t):
    jp = os.path.join(run_dir, "generator", f"tenant{t}.json")
    op = os.path.join(run_dir, "server", "ovs.jsonl.gz")
    if not os.path.exists(jp) or not os.path.exists(op):
        return None
    j = json.load(open(jp))
    if not j.get("port0") or not j.get("lat_tx_pkts"):
        return None
    xs = [0.0] + [a["t"] for a in j.get("series", [])]
    ys = [0] + [a["tx"] for a in j.get("series", [])]
    if len(xs) < 5 or any(b < a for a, b in zip(ys, ys[1:])):
        return None
    end = min(xs[-2], j["elapsed_s"]) - 1.0
    pts = []
    with opentext(op) as f:
        for line in f:
            q = json.loads(line)
            t_ = q["ts"] - j["t_start"]
            if not 1.0 <= t_ <= end:
                continue
            n = (q.get("svc_rx_pkts") or {}).get(f"svc{t}")
            if n is not None:
                pts.append((t_, n))
    if len(pts) < 5:
        return None
    (ta, na), (tb, nb) = pts[0], pts[-1]
    share = float(np.interp(tb, xs, ys) - np.interp(ta, xs, ys)) / ys[-1]
    total = j["port0"]["opackets"] - j["lat_tx_pkts"]  # probes are reflected before the service
    return round((nb - na) / (total * share), 6) if share > 0 else None


def main():
    repo, outdir = sys.argv[1], sys.argv[2]
    os.makedirs(outdir, exist_ok=True)
    raw = os.path.join(repo, "data", "raw")

    # main campaign
    proc = {(r["run"], r["tenant"]): r for r in csv.DictReader(
        open(os.path.join(repo, "results", "processed", "interference_runs.csv")))}
    rows = []
    for r in csv.DictReader(open(os.path.join(raw, "index", "interference_runs.csv"))):
        if r["status"] != "ok":
            continue
        d = os.path.join(raw, r["run"])
        for t in (2, 3):
            p = proc.get((r["run"], str(t)), {})
            rows.append(dict(run=r["run"], variant=r["variant"], cfg=r["cfg"], load_pps=r["load_pps"],
                             rep=r["rep"], tenant=t, service_point_delivery=svc_matched(d, t),
                             tier1_datapath_ratio=p.get("obs_deliv_dp", ""),
                             mixed_delivery_original_metric=p.get("obs_deliv", ""),
                             p50_us=p.get("p50", ""), lat_loss_pct=p.get("lat_loss_pct", "")))
    with open(os.path.join(outdir, "service_point_delivery.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print("service_point_delivery.csv", len(rows))

    # additional campaign (mixed-metric delivery taken from the published supplementary table)
    addm = {(r["run"], r["tenant"]): r for r in csv.DictReader(open(os.path.join(
        repo, "results", "tables", "supplementary", "additional_runs.csv")))}
    rows = []
    for r in csv.DictReader(open(os.path.join(raw, "index", "additional_runs.csv"))):
        if r["status"] != "ok":
            continue
        d = os.path.join(raw, r["run"])
        for t in (2, 3):
            p = addm.get((r["run"], str(t)), {})
            rows.append(dict(run=r["run"], variant=r["variant"], cfg=r["cfg"], set=r["set"],
                             load_pps=r["load_pps"], rep=r["rep"], tenant=t,
                             service_point_delivery=svc_matched(d, t),
                             mixed_delivery=p.get("delivery", ""), lat_loss_pct=p.get("lat_loss_pct", ""),
                             p50_us=p.get("p50_us", "")))
    with open(os.path.join(outdir, "additional_service_point_delivery.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print("additional_service_point_delivery.csv", len(rows))


if __name__ == "__main__":
    main()
