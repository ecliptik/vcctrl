#!/usr/bin/env python3
"""A vcctrl CLI for test_mcp_agent.py: answers a few verbs, touches nothing.

FAKE_LOG gets one JSON argv per call. FAKE_NOPIC=<state>: no picture, with that
capture state. FAKE_LOCKED: the lock is somebody else's. FAKE_WIDE: a 1920x1080
frame, black with a white lower right quarter, in place of FAKE_FRAME.
"""
import json
import os
import shutil
import sys

argv = sys.argv[1:]
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps(argv) + "\n")


def frame(path):
    if os.environ.get("FAKE_WIDE") and argv[0] == "shot":
        from PIL import Image
        im = Image.new("RGB", (1920, 1080))
        im.paste((255, 255, 255), (960, 540, 1920, 1080))
        im.save(path, "JPEG", quality=95)
    else:
        shutil.copy(os.environ["FAKE_FRAME"], path)


out, rc = {"ok": True}, 0
if argv[:2] == ["lock", "acquire"]:
    out["owner"] = argv[argv.index("--as") + 1]
    if os.environ.get("FAKE_LOCKED"):
        out, rc = {"ok": False, "error": "input locked by 'operator'"}, 1
elif argv[0] == "shot" and os.environ.get("FAKE_NOPIC"):
    # The real client writes this answer. A made-up one hid that it kept
    # `state` to itself (2026-12-24).
    from importlib.machinery import SourceFileLoader
    from importlib.util import module_from_spec, spec_from_loader
    loader = SourceFileLoader("client", os.path.join(
        os.path.dirname(os.path.abspath(__file__)),
        os.pardir, "bin", "vcctrl-client"))
    client = module_from_spec(spec_from_loader("client", loader))
    sys.dont_write_bytecode = True
    loader.exec_module(client)
    sys.exit(client.write_frame(
        {"ok": True, "picture": False, "state": os.environ["FAKE_NOPIC"],
         "reason": "no new frame while waiting"},
        argv[argv.index("--out") + 1]))
elif "--out" in argv:
    frame(argv[argv.index("--out") + 1])
    out.update(picture=True, state="live", settled=True)
print(json.dumps(out))
sys.exit(rc)
