#!/bin/bash
# Dodatna merenja: kernel 6.8.0-142, bpf-2.0.6.124, profil kao u radu.
# Pokrece se NA SERVERU (nohup setsid). Uzak RPS kartice (0000) za sve; lab se na kraju vraca u A2.
#  - realizacije hesa: skupovi portova s1..s3 (additional_ports.env), konfiguracije same i diff, varijante A0, A2, A4
#              (redosled varijanti nasumican po skupu), intenziteti 0 i 450 kpps, 10 ponavljanja;
#  - isti CPU budzet: A3r = A3 + RPS na uplink0 sa ZAJEDNICKOM maskom svih jezgara tenanata (4-6,12-14 = 7070),
#              tj. isti skup jezgara kao A4, ali bez raspodele po tenantu; skup s1, same i diff, 0 i 450 kpps;
#  - uz svako merenje: extra_snapshot.sh uz svako merenje (u additional_cell.sh).
#   ./run_additional.sh [ponavljanja] [trajanje_s]          (smoke: SMOKE=1 ./run_additional.sh "1" 10)
set -u
HERE="$(cd "$(dirname "$0")" && pwd)"
[ "$(hostname)" = "${SRV_HOSTNAME:-server}" ] || { echo "pokrece se samo na serveru"; exit 1; }
cd "$HOME"; SD=server-lab/ns-ovs-isolation
REPS=${1:-"$(seq -s ' ' 1 10)"}; DUR=${2:-15}; RATES="0 450000"
SETS="s1 s2 s3"; [ "${SMOKE:-0}" = 1 ] && SETS="s1"
restore() { (cd $SD && sudo variants/restore_A2.sh --all --apply); }
check()   { (cd $SD && sudo variants/A2_check.sh); }
nic()     { (cd $SD && sudo scripts/nic_rps.sh $1 --apply); }
finish()  { restore; nic narrow; check; }
trap 'echo "prekid"; finish; exit 1' INT TERM
setupv() {
  local ok=0
  case $1 in
    A0)  (cd $SD && sudo variants/A0_flat.sh setup --apply) || ok=1 ;;
    A4)  (cd $SD && sudo variants/A4_rps.sh setup --apply) || ok=1 ;;
    A3r) (cd $SD && sudo variants/A4_rps.sh setup --apply) || ok=1
         for n in 1 2 3; do
           sudo ip netns exec ovs-$n sh -c 'for f in /sys/class/net/uplink0/queues/rx-*/rps_cpus; do echo 7070 > $f; done' || ok=1
           echo "  ovs-$n uplink0 rps: $(sudo ip netns exec ovs-$n cat /sys/class/net/uplink0/queues/rx-0/rps_cpus)"
         done ;;
    A2)  true ;;
  esac
  [ $ok = 0 ] || { echo "setup $1 nije uspeo"; finish; exit 1; }
  if [ "$1" != A2 ]; then sleep 5; fi
}
backv() {
  if [ "$1" != A2 ]; then restore || { echo "teardown $1 nije uspeo"; finish; exit 1; }; fi
  check || { echo "lab nije u A2, prekidam"; finish; exit 1; }
}
check || { echo "lab nije u A2 na pocetku"; exit 1; }
nic narrow || exit 1
echo "kernel $(uname -r), firmware $(sudo ethtool -i enp5s0np0 | sed -n 's/^firmware-version: //p'), start $(date)"
for S in $SETS; do
  for V in $(printf '%s\n' A0 A2 A4 | python3 -c "import sys,random;l=sys.stdin.read().split();random.shuffle(l);print(' '.join(l))"); do
    echo "================ $V $S $(date) ================"
    setupv $V
    VARIANT=$V SET=$S "$HERE/additional_cell.sh" same "$RATES" "$REPS" $DUR
    VARIANT=$V SET=$S "$HERE/additional_cell.sh" diff "$RATES" "$REPS" $DUR
    backv $V
  done
done
echo "================ A3r s1 $(date) ================"
setupv A3r
VARIANT=A3r SET=s1 "$HERE/additional_cell.sh" same "$RATES" "$REPS" $DUR
VARIANT=A3r SET=s1 "$HERE/additional_cell.sh" diff "$RATES" "$REPS" $DUR
backv A3r
nic narrow; check
echo "SVE GOTOVO $(date)"
