#!/usr/bin/env python3
"""Dodatna merenja: iz mape RSS redova (rss_map_add_*.csv) bira 3 skupa izvornih portova po konfiguraciji.
same: svih pet tokova (opterecujuci t1/5001, t2 bg/5001, t2 lat/7, t3 bg/5001, t3 lat/7) u istom redu;
      tri skupa u tri razlicita reda (razlicite realizacije: drugi red, drugo jezgro prekida).
diff: opterecujuci u redu u kome nije nijedan tok posmatranih; tri skupa sa razlicitim redom opterecujuceg.
Portovi originalne kampanje (e1_ports.env) se izbegavaju, da bi skupovi bili nove realizacije.
Izlaz: orchestrator/additional_ports.env
  python3 orchestrator/pick_ports_additional.py results/raw/rss_map_add_YYYYMMDD.csv
"""
import csv, sys, itertools, random
rows = [r for r in csv.DictReader(l for l in open(sys.argv[1]) if not l.startswith("#"))]
q = {(int(r["tenant"]), int(r["dport"]), int(r["sport"])): int(r["queue"]) for r in rows}
OLD = {"same": (1025, 1028, 1032, 1025, 1029), "diff": (1027, 1025, 1027, 1028, 1026)}
ports = range(1025, 1041)
def flows(s):  # (L, T2_BG, T2_LAT, T3_BG, T3_LAT) -> redovi
    L, b2, l2, b3, l3 = s
    return q[(1, 5001, L)], q[(2, 5001, b2)], q[(2, 7, l2)], q[(3, 5001, b3)], q[(3, 7, l3)]
random.seed(20261208)
same, diff = {}, {}
cands = list(itertools.product(ports, repeat=5))
random.shuffle(cands)
for s in cands:
    if s in OLD.values():
        continue
    fq = flows(s)
    if len(set(fq)) == 1 and fq[0] not in same:
        same[fq[0]] = s
    obs = set(fq[1:])
    if fq[0] not in obs and fq[0] not in diff and len(obs) >= 2:
        diff[fq[0]] = s
    if len(same) >= 3 and len(diff) >= 3:
        break
qs_same = sorted(same)[:3]; qs_diff = sorted(diff)[:3]
out = ["# Dodatna merenja: skupovi portova iz %s (L T2_BG T2_LAT T3_BG T3_LAT)" % sys.argv[1]]
for i, qq in enumerate(qs_same, 1):
    L, b2, l2, b3, l3 = same[qq]
    out.append(f"same_s{i}_L_SPORT={L}; same_s{i}_T2_BG={b2}; same_s{i}_T2_LAT={l2}; same_s{i}_T3_BG={b3}; same_s{i}_T3_LAT={l3}  # svi u redu {qq}")
for i, qq in enumerate(qs_diff, 1):
    L, b2, l2, b3, l3 = diff[qq]
    out.append(f"diff_s{i}_L_SPORT={L}; diff_s{i}_T2_BG={b2}; diff_s{i}_T2_LAT={l2}; diff_s{i}_T3_BG={b3}; diff_s{i}_T3_LAT={l3}  # opterecujuci u redu {qq}, posmatrani u {sorted(set(flows(diff[qq])[1:]))}")
open("orchestrator/additional_ports.env", "w").write("\n".join(out) + "\n")
print("\n".join(out))
