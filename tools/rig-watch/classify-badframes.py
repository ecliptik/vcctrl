# Runs ON the daemon host: ssh "$VCCTRL_HOST" 'python3 - <since-epoch>' < classify-badframes.py
# Lists the kept bad frames (decode failures) since an epoch with the decoded part's mean brightness and a content
# hash. mean < ~1 is flat black (expected at a game launch ~+19-23 s after a lock, at a game exit, and ~8.5 s after a
# reboot); a repeated hash is the same frame decoded again, not a new event. Report one only if it is not black or not
# at a launch/exit/reboot.
import sys, os, hashlib, glob, time
from PIL import Image, ImageFile, ImageStat
ImageFile.LOAD_TRUNCATED_IMAGES = True
since = float(sys.argv[1]); seen = {}
for f in sorted(glob.glob("/var/lib/vcctrl/badframes/*.jpg")):
    b = os.path.basename(f); ep = float(b.split("_")[1])
    if ep < since: continue
    im = Image.open(f).convert("L"); w, h = im.size; px = im.load(); y = h
    while y > 0 and all(px[x, y-1] == 128 for x in range(0, w, 16)): y -= 1
    m = ImageStat.Stat(im.crop((0, 0, w, max(y, 1)))).mean[0]
    hsh = hashlib.sha256(open(f, "rb").read()).hexdigest()[:12]
    dup = " DUP of " + seen[hsh] if hsh in seen else ""; seen.setdefault(hsh, b)
    print(time.strftime("%H:%M:%SZ", time.gmtime(ep)), b, "rows %d/%d mean %.1f %s%s" % (y, h, m, hsh, dup))
