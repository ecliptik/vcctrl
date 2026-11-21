#!/bin/bash
# kern-tee.sh <outfile> [lead-lines]   (control host; needs VCCTRL_HOST = the daemon host's ssh target)
# Streams the daemon host's kernel journal to <outfile> from before a round's relay-on until you stop it:
#   ### TEE-START <UTC>, ### STICK-PORT <bus-port>, the journal lines (`journalctl -k -f --utc -o short-iso-precise`,
#   host name replaced by `daemon-host`), and `### ALIVE <UTC>` every 30 s. A reader treats >90 s of silence as
#   "no record". The heartbeat comes from the same remote shell as the follow and stops if the follow or the ssh
#   dies, but it proves the follow process is alive, NOT that no line was missed (a follow once dropped a stick
#   disconnect that the journal count showed). So pull a journal slice after power-off and diff the two: the
#   slice is the authority, the tee is the backstop against the volatile journal being evicted.
# Refuses to start if <outfile> exists (a stale tee would read as live). Stop it with TERM (a task kill): the
# remote follow is started under the argv0 `rig-tee-journal` and killed by that name on exit, because a plain
# ssh drop left a root `journalctl -f` running on the daemon host in testing.
out=${1:?usage: kern-tee.sh <outfile> [lead-lines]}; lead=${2:-0}
host=${VCCTRL_HOST:?set VCCTRL_HOST to the daemon host ssh target}
[ -e "$out" ] && { echo "refusing: $out already exists (a stale tee would read as live)" >&2; exit 2; }
cleanup() { ssh -o ConnectTimeout=8 "$host" 'sudo pkill -f "^rig-tee-journal"' >/dev/null 2>&1; }
trap 'cleanup; exit 0' TERM INT HUP
port=$(ssh -o ConnectTimeout=8 "$host" 'v=$(readlink -f /dev/v4l/by-id/usb-MACROSILICON_ff02-video-index0) || exit 3; n=$(basename "$v"); d=$(readlink -f /sys/class/video4linux/$n/device); basename "$(dirname "$d")"') || port=UNRESOLVED
{
  echo "### TEE-START $(date -u '+%F %T') UTC"
  echo "### STICK-PORT ${port}"
  ssh -o ServerAliveInterval=10 -o ServerAliveCountMax=3 "$host" "bash -c '
    ( exec -a rig-tee-journal sudo journalctl -k -f -n $lead --utc -o short-iso-precise --no-pager 2>&1 ) & jp=\$!
    while kill -0 \$jp 2>/dev/null; do sleep 30; echo \"### ALIVE \$(date -u \"+%F %T\") UTC\"; done'" 2>&1 \
  | sed -u "s/ ${host} kernel:/ daemon-host kernel:/"
  echo "### TEE-END $(date -u '+%F %T') UTC"
} >> "$out"
cleanup
