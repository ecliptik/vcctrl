#!/bin/bash
# stick-poll.sh <since-local-time> [bus-port-regex]   (control host; needs VCCTRL_HOST)
# Every 10 s, counts the daemon host's USB disconnect / new-device / enumerate / "Cannot enable" kernel lines since
# <since-local-time> (journalctl --since takes LOCAL time unless the string ends in "UTC") and prints the count and
# the last lines on a CHANGE, or a line if ssh fails. The first line it prints (count N) proves it can fire.
# Polls the journal instead of following it: a `journalctl -f` follow over ssh once missed a stick drop silently.
# Optional bus-port regex narrows to the stick's port (e.g. '1-2'); default is every port (camera lines too).
since=${1:?usage: stick-poll.sh '<since local time>' [bus-port-regex]}; port=${2:-[0-9]+-[0-9]+}
host=${VCCTRL_HOST:?set VCCTRL_HOST to the daemon host ssh target}
prev=-1
while true; do
  out=$(ssh -o ConnectTimeout=8 "$host" "sudo journalctl -k --since \"$since\" --no-pager | grep -E \"usb $port: (USB disconnect|New USB device found)|usb usb[0-9]+-port|enumerate|Cannot enable\"" 2>&1); rc=$?
  n=$(printf '%s\n' "$out" | grep -c "usb ")
  if [ "$rc" -gt 1 ]; then echo "$(date -u +%T)Z POLL ssh failed rc=$rc"
  elif [ "$n" != "$prev" ]; then echo "$(date -u +%T)Z USB lines since $since now $n:"; printf '%s\n' "$out" | tail -4 | cut -c1-110; prev=$n; fi
  sleep 10
done
