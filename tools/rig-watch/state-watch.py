# Runs ON the daemon host (pipe it over ssh: ssh "$VCCTRL_HOST" 'python3 -u -' < state-watch.py).
# Prints one timestamped line per change of the daemon's state (decode_errs, stick/camera presence, respawns,
# usb_recover cycles, power, lock owner) and of the USB4VC mouse counters; a counter SNAP at every lock change.
# Read-only. Re-arm every 30 min (Monitor limit).
import json, ssl, time, urllib.request
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
def now(): return time.strftime("%H:%M:%SZ", time.gmtime())
def st():
    j = json.load(urllib.request.urlopen("https://127.0.0.1:8443/state.json", context=ctx, timeout=5))
    v, a, c, p = j.get("video") or {}, j.get("audio") or {}, j.get("camera") or {}, j.get("power") or {}
    ur = v.get("usb_recover") or {}
    return {"decode_errs": v.get("decode_errs"), "present": v.get("device_present"),
            "vspawns": v.get("spawns"), "vfast": v.get("fast_failures"),
            "cycles": ur.get("cycles_total"), "gave_up": ur.get("gave_up"),
            "power_on": p.get("on"), "audio_present": a.get("device_present"),
            "audio_spawns": a.get("spawns"), "cam_present": c.get("device_present"),
            "cam_fast": c.get("fast_failures"), "lock": (j.get("lock") or {}).get("owner")}
LOSS = ("ev_buf_full", "ev_discarded", "pkt_partial", "pkt_timeout", "pkt_inhibit", "host_fe", "edge_merged")
RES = ("pkt_resumed", "inhibit_retry", "partial_waits", "superseded", "abandon_budget", "max_wait_ms")
def ms():
    j = json.load(open("/run/usb4vc/mouse_stats.json"))
    c = j.get("counters") or {}; r = j.get("resume") or {}
    out = {k: c.get(k) for k in LOSS}
    out.update({"R." + k: r.get(k) for k in RES})
    out["_t"] = j.get("t"); out["_ev_in"] = c.get("ev_in"); out["_pkt_ok"] = c.get("pkt_ok")
    return out
def snap(m): return {k: v for k, v in m.items() if not k.startswith("_")} | {"ev_in": m["_ev_in"], "pkt_ok": m["_pkt_ok"]}
prev_s, prev_m = None, None
print(now(), "armed", flush=True)
while True:
    try:
        s = st()
        if prev_s is None: print(now(), "STATE base", s, flush=True)
        else:
            d = {k: (prev_s[k], s[k]) for k in s if s[k] != prev_s[k]}
            if d:
                print(now(), "STATE", d, flush=True)
                if "lock" in d:
                    try: print(now(), "SNAP at lock change", snap(ms()), flush=True)
                    except Exception as ex: print(now(), "SNAP failed", ex, flush=True)
        prev_s = s
    except Exception as ex:
        print(now(), "STATE read failed", type(ex).__name__, ex, flush=True); time.sleep(25)
    try:
        m = ms()
        if prev_m is None: print(now(), "MOUSE base", snap(m), flush=True)
        else:
            d = {k: (prev_m[k], m[k]) for k in m if not k.startswith("_") and m[k] != prev_m[k]}
            if d: print(now(), "MOUSE", d, "poll", time.strftime("%H:%M:%S", time.gmtime(m["_t"])) + ("%.2f" % (m["_t"] % 1))[1:] + "Z", flush=True)
        prev_m = m
    except Exception as ex:
        print(now(), "MOUSE read failed", type(ex).__name__, ex, flush=True); time.sleep(25)
    time.sleep(2)
