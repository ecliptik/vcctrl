# Runs ON the daemon host (ssh "$VCCTRL_HOST" 'python3 -u -' < capture-poller.py). Polls the daemon's state.json every
# 2 s and prints one line on a change of video state, frames-moving, respawn count or device presence.
# locked/frozen with frames moving is normal; unavailable/starting/nosignal with a stuck frames counter is a stall.
import json, ssl, time, urllib.request
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
def now(): return time.strftime("%H:%M:%SZ", time.gmtime())
def vs():
    j = json.load(urllib.request.urlopen("https://127.0.0.1:8443/state.json", context=ctx, timeout=5))
    v = j.get("video") or {}
    return v.get("state"), v.get("frames"), v.get("last_frame_age_s"), v.get("ring_frames"), v.get("spawns"), v.get("device_present")
prev = None; pf = None
print(now(), "vidwatch armed", flush=True)
while True:
    try:
        s, f, age, ring, sp, dp = vs()
        moving = (pf is not None and f is not None and f != pf)
        key = (s, moving, sp, dp)
        if key != prev:
            print(now(), "VID state=%s frames_moving=%s frames=%s age=%s ring=%s spawns=%s present=%s" % (s, moving, f, age, ring, sp, dp), flush=True)
            prev = key
        pf = f
    except Exception as e:
        k = ("err", str(e)[:40])
        if k != prev: print(now(), "VID poll failed:", str(e)[:80], flush=True); prev = k
    time.sleep(2)
