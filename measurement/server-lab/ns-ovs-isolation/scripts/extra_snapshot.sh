#!/bin/bash
# Snimak stanja uz svako dodatno merenje (raspored po redovima i jezgrima, OVS runtime), samo cita.
#   sudo scripts/extra_snapshot.sh <dir_merenja> <pre|post>
# Pise <dir>/extra_<tag>.txt: brojaci po redu kartice (ethtool -S), RSS kljuc i tabela (ethtool -x),
# offload (ethtool -k), prekidi, softirq i softnet po CPU-u, RPS maske, cpuset i OVS runtime
# (dpif/show, upcall/show, other_config) za tier0 i tier1 instance.
D=${1:?dir}; T=${2:?pre|post}; IF=enp5s0np0; O="$D/extra_$T.txt"
sec() { echo; echo "### $1"; }
{
  echo "utc $(date -u +%Y-%m-%dT%H:%M:%S.%NZ) kernel $(uname -r)"
  sec "ethtool -S $IF"; ethtool -S $IF
  sec "ethtool -x $IF"; ethtool -x $IF
  sec "ethtool -k $IF"; ethtool -k $IF
  sec "ethtool -c/-g/-l $IF"; ethtool -c $IF; ethtool -g $IF; ethtool -l $IF
  sec "/proc/interrupts (nfp)"; head -1 /proc/interrupts; grep -E "enp5s0np0|nfp" /proc/interrupts
  sec "/proc/softirqs"; cat /proc/softirqs
  sec "/proc/net/softnet_stat"; cat /proc/net/softnet_stat
  sec "nic rps_cpus"; for q in /sys/class/net/$IF/queues/rx-*/rps_cpus; do echo "$q $(cat $q)"; done
  sec "netdev_max_backlog"; sysctl -n net.core.netdev_max_backlog
  sec "tier0 ovs"; ovs-appctl dpif/show 2>&1; ovs-appctl upcall/show 2>&1; ovs-vsctl get Open_vSwitch . other_config 2>&1; ovs-appctl dpctl/show 2>&1
  for n in 1 2 3; do
    c=ovs-$n
    sec "$c"
    if [ "$(docker inspect -f '{{.State.Running}}' $c 2>/dev/null)" = true ]; then
      echo "cpuset $(docker inspect -f '{{.HostConfig.CpusetCpus}}' $c)"
      ip netns exec $c sh -c 'for q in /sys/class/net/uplink0/queues/rx-*/rps_cpus; do echo "$q $(cat $q)"; done' 2>&1
      docker exec $c ovs-appctl dpif/show 2>&1; docker exec $c ovs-appctl upcall/show 2>&1
      docker exec $c ovs-vsctl get Open_vSwitch . other_config 2>&1
    else echo "ne radi (varijanta A0/A1)"; fi
  done
} > "$O" 2>&1
chown --reference="$D" "$O" 2>/dev/null; true
