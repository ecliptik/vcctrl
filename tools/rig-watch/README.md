# tools/rig-watch

Read-only watches for supporting a real-hardware round; see
`docs/RIG-OPERATIONS.md` ("Scripts and the round procedure") for how and when to
arm each, and what each one's numbers mean.

- `state-watch.py`, `capture-poller.py`, `classify-badframes.py`: run ON the
  daemon host (pipe over ssh, see the header of each).
- `kern-tee.sh <abs outfile>`, `stick-poll.sh '<since>' [bus-port]`: run on the
  control host; both need `VCCTRL_HOST` (the daemon host's ssh target). No
  script names a host.

Nothing here sends input, takes the lock or touches power or a USB port.
