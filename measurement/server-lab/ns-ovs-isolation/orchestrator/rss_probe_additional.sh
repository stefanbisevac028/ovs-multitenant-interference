#!/bin/bash
# Dodatna merenja: mapa RSS redova za TRENUTNI boot (RSS kljuc kartice se bira slucajno pri svakom boot-u).
# Pokrece se NA SERVERU. Po tacki kratak tok 20 kpps 2 s (trexN -> svcN), red = najveci prirast rvec_N_rx_pkts.
#   ./rss_probe_additional.sh [izlaz.csv]
set -u
cd "$HOME"; SD=server-lab/ns-ovs-isolation; TD=traffic-generator/ns-ovs-isolation
TG="-o BatchMode=yes -i ${SSH_KEY:-$HOME/.ssh/id_ed25519} ${GEN_HOST:-user@generator}"
OUT=${1:-$SD/results/raw/rss_map_add_$(date +%Y%m%d).csv}
rxq() { sudo ethtool -S enp5s0np0 | grep -E 'rvec_[0-3]_rx_pkts' | awk '{print $2}' | tr '\n' ' '; }
(cd $SD && sudo variants/A2_check.sh >/dev/null) || { echo "lab nije u A2"; exit 1; }
echo "# rss key: $(sudo ethtool -x enp5s0np0 | sed -n '/RSS hash key/{n;p}') boot: $(uptime -s)" > "$OUT"
echo "tenant,src_ip,dst_ip,sport,dport,queue,d_q0,d_q1,d_q2,d_q3" >> "$OUT"
for n in 1 2 3; do for dp in 5001 7; do for sp in $(seq 1025 1040); do
  read -r -a a <<< "$(rxq)"
  ssh $TG "cd $TD/scripts && ./run_trex.sh flow $n --pps 20000 --frame 64 --duration 2 --sport $sp --dport $dp --label rss_probe_add" >/dev/null 2>&1
  read -r -a b <<< "$(rxq)"
  best=0; bd=-1; ds=""
  for q in 0 1 2 3; do d=$(( b[q] - a[q] )); ds="$ds,$d"; [ "$d" -gt "$bd" ] && { bd=$d; best=$q; }; done
  echo "$n,10.10.10.1$n,10.10.10.10$n,$sp,$dp,$best$ds" | tee -a "$OUT"
done; done; done
echo "GOTOVO $(date) -> $OUT"
