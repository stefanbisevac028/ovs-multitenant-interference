#!/bin/bash
# Dodatna merenja: isto merenje kao run_interference.sh (opterecujuci tenant 1, posmatrani 2 i 3,
# reflektor, PRE/POST/PAUSE, 64 B, BG 20 kpps, LAT 1000 pps), uz tri razlike:
#  - izvorni portovi iz additional_ports.env, skup SET (s1..s3) po konfiguraciji (nove RSS realizacije),
#  - uz svako merenje scripts/extra_snapshot.sh pre i posle (brojaci po redu, prekidi, softirq, OVS runtime),
#  - imena add_*, spisak results/raw/add_runs.csv (stari interference_runs.csv se ne dira); postojeci direktorijum
#    merenja se nikad ne brise, nego se to merenje preskace.
# Pokrece se NA SERVERU:  VARIANT=A2 SET=s1 ./additional_cell.sh same|diff "<intenziteti>" "<ponavljanja>" [trajanje_s]
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
[ "$(hostname)" = "${SRV_HOSTNAME:-server}" ] || { echo "pokrece se samo na serveru"; exit 1; }
KA="-o ServerAliveInterval=10 -o ServerAliveCountMax=3 -o BatchMode=yes"
cd "$HOME"; TG="$KA -i ${SSH_KEY:-$HOME/.ssh/id_ed25519} ${GEN_HOST:-user@generator}"
SD=server-lab/ns-ovs-isolation; TD=traffic-generator/ns-ovs-isolation
CFG=${1:?same|diff}; RATES=${2:?intenziteti}; REPS=${3:?ponavljanja}; DUR=${4:-15}
SET=${SET:?s1|s2|s3}; VARIANT=${VARIANT:?oznaka}; PREFIX=${PREFIX:-add}
BG_PPS=20000; LAT_PPS=1000; FRAME=64; L_FRAME=64; L_PROTO=udp
PRE=2; POST=3; PAUSE=3
source "$HERE/additional_ports.env"
eval "L_SPORT=\$${CFG}_${SET}_L_SPORT T2_BG=\$${CFG}_${SET}_T2_BG T2_LAT=\$${CFG}_${SET}_T2_LAT T3_BG=\$${CFG}_${SET}_T3_BG T3_LAT=\$${CFG}_${SET}_T3_LAT"
BG_MBPS=$(python3 -c "print(round($BG_PPS * $FRAME * 8 / 1e6, 4))")
OBS="2 3"; CSV=$SD/results/raw/${PREFIX}_runs.csv
cleanup() { for n in $OBS; do (cd $SD && sudo scripts/lat_reflect.sh del $n --apply >/dev/null); done; }
trap 'cleanup; exit 1' INT TERM
if [ "$VARIANT" = A2 ]; then (cd $SD && sudo variants/A2_check.sh >/dev/null) || { echo "lab nije u A2, prekidam"; exit 1; }; fi
[ -f $CSV ] || echo 'name,variant,cfg,set,load_pps,rep,start_utc,status,L_SPORT,T2_BG,T2_LAT,T3_BG,T3_LAT' > $CSV
MAC2=$(ssh $TG "cd $TD/scripts && ./run_trex.sh mac 2"); MAC3=$(ssh $TG "cd $TD/scripts && ./run_trex.sh mac 3")
for rep in $REPS; do
  for P in $(printf '%s\n' $RATES | python3 -c "import sys,random;l=sys.stdin.read().split();random.shuffle(l);print(' '.join(l))"); do
    name="${PREFIX}_${VARIANT}_${CFG}_${SET}_p${P}_r${rep}"
    if [ -e "$SD/results/raw/$name" ]; then echo "[$(date +%H:%M:%S)] $name vec postoji, preskacem"; continue; fi
    start=$(date -u +%Y-%m-%dT%H:%M:%SZ)
    echo "[$(date +%H:%M:%S)] $name"
    for n in $OBS; do (cd $SD && sudo scripts/lat_reflect.sh add $n $(eval echo \$MAC$n) --apply >/dev/null) || { echo "reflektor nije dodat"; cleanup; exit 1; }; done
    (cd $SD && (sudo nohup scripts/run_measure.sh $name $((PRE + DUR + POST)) 0.5 1 > logs/$name.log 2>&1 &))
    sleep 1; (cd $SD && sudo scripts/extra_snapshot.sh results/raw/$name pre); sleep $((PRE - 1))
    LOAD=""
    [ "$P" != 0 ] && LOAD="./run_trex.sh flow 1 --pps $P --frame $L_FRAME --proto $L_PROTO --duration $DUR --sport $L_SPORT --label $name > ../results/raw/${name}_t1.json 2> ../logs/${name}_t1.err &"
    ssh $TG "cd $TD/scripts || exit 1; $LOAD
      ./run_trex.sh lat 2 --duration $DUR --lat-pps $LAT_PPS --lat-sport $T2_LAT --bg-mbps $BG_MBPS --bg-frame $FRAME --bg-sport $T2_BG --label $name > ../results/raw/${name}_t2.json 2> ../logs/${name}_t2.err &
      ./run_trex.sh lat 3 --duration $DUR --lat-pps $LAT_PPS --lat-sport $T3_LAT --bg-mbps $BG_MBPS --bg-frame $FRAME --bg-sport $T3_BG --label $name > ../results/raw/${name}_t3.json 2> ../logs/${name}_t3.err &
      wait"
    cleanup
    (cd $SD && sudo scripts/extra_snapshot.sh results/raw/$name post)
    sleep $((POST + 1))
    st=ok
    for t in 2 3; do ssh $TG "test -s $TD/results/raw/${name}_t$t.json" || st="${st}_missing_t$t"; done
    [ "$P" != 0 ] && { ssh $TG "test -s $TD/results/raw/${name}_t1.json" || st="${st}_missing_t1"; }
    test -s $SD/results/raw/$name/cpu.jsonl || st="${st}_missing_server"
    echo "$name,$VARIANT,$CFG,$SET,$P,$rep,$start,$st,$L_SPORT,$T2_BG,$T2_LAT,$T3_BG,$T3_LAT" >> $CSV
    for t in 2 3; do ssh $TG "python3 -c \"import json;d=json.load(open('$TD/results/raw/${name}_t$t.json'));l=d['lat_us'];print('   t$t loss', d['lat_loss_pct'], '% p50', l.get('p50'))\"" 2>/dev/null; done
    echo "   status: $st"
    sleep $PAUSE
  done
done
echo "GOTOVO $(date)"
