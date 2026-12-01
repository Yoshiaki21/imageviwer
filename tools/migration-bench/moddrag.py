#!/usr/bin/env python3
"""Usage: BENCH_DIR=<dir> moddrag.py <viewer-binary> <label> wayland|x11

Zoom in, drag with Ctrl held (release the button before Ctrl), then a plain
click: it must count as a click (the drag ended on MouseUp), not keep panning."""
import os, shutil, signal, subprocess, sys, time
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drive import *
KEY_LEFTSHIFT = 42
binary, label, backend = sys.argv[1], sys.argv[2], sys.argv[3]
bench = os.environ.get("BENCH_DIR") or sys.exit("set BENCH_DIR")
d = os.path.join(bench, f"moddrag-{label}-{backend}"); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
exe = os.path.join(d, "imageviewer"); shutil.copy2(binary, exe)
open(os.path.join(d, "config.toml"), "w").write("[logging]\nenabled = true\nverbose = true\n")
log = os.path.join(d, "viewer.log")
kbd = Device("md-kbd", keys=(KEY_ENTER, KEY_LEFTCTRL, KEY_RIGHT, KEY_LEFTSHIFT))
ptr = Device("md-tablet", keys=(BTN_LEFT, BTN_RIGHT, BTN_MIDDLE), rels=(REL_WHEEL, REL_WHEEL_HI_RES), abses=(ABS_X, ABS_Y))
time.sleep(1.5)
def move(fx, fy): ptr.emit((EV_ABS, ABS_X, int(ABS_MAX*fx)), (EV_ABS, ABS_Y, int(ABS_MAX*fy))); time.sleep(0.01)
move(0.5, 0.5)
env = dict(os.environ)
if backend == "x11": env.pop("WAYLAND_DISPLAY", None)
v = subprocess.Popen([exe, os.path.join(bench, "写真フォルダ", "画像_001.jpg")], env=env)
results = []
try:
    wait_for(log, "startup to first image", 0, 10); time.sleep(1.5)
    s = count(log, "step image")
    kbd.emit((EV_KEY, KEY_RIGHT, 1)); time.sleep(0.03); kbd.emit((EV_KEY, KEY_RIGHT, 0))
    if not wait_for(log, "step image", s, 3): print("no focus; abort"); raise SystemExit(1)
    time.sleep(0.5)
    kbd.emit((EV_KEY, KEY_ENTER, 1)); time.sleep(0.03); kbd.emit((EV_KEY, KEY_ENTER, 0)); time.sleep(1.5)
    move(0.5, 0.5)
    for mod, name in ((KEY_LEFTCTRL, "Ctrl"), (KEY_LEFTSHIFT, "Shift")):
        # zoom in
        kbd.emit((EV_KEY, KEY_LEFTCTRL, 1))
        for _ in range(5): ptr.emit((EV_REL, REL_WHEEL, 1), (EV_REL, REL_WHEEL_HI_RES, 120)); time.sleep(0.12)
        kbd.emit((EV_KEY, KEY_LEFTCTRL, 0)); time.sleep(0.3)
        # modifier drag; button released while the modifier is still down
        kbd.emit((EV_KEY, mod, 1)); time.sleep(0.05)
        ptr.emit((EV_KEY, BTN_LEFT, 1))
        for i in range(40): move(0.5 - i*0.002, 0.5 - i*0.002)
        ptr.emit((EV_KEY, BTN_LEFT, 0)); time.sleep(0.05)
        kbd.emit((EV_KEY, mod, 0)); time.sleep(0.3)
        # pointer moves without a button: must not pan; then a still click must be a click
        for i in range(20): move(0.75 + i*0.001, 0.75)
        c = count(log, "click in")
        ptr.emit((EV_KEY, BTN_LEFT, 1)); time.sleep(0.03); ptr.emit((EV_KEY, BTN_LEFT, 0))
        ok = wait_for(log, "click in", c, 2)
        results.append((name, ok)); print(f"{name}+drag then click counted as click: {ok}")
        time.sleep(0.8)
        # back to fit for the next round
        move(0.5, 0.5)
        kbd.emit((EV_KEY, KEY_LEFTCTRL, 1))
        for _ in range(10): ptr.emit((EV_REL, REL_WHEEL, -1), (EV_REL, REL_WHEEL_HI_RES, -120)); time.sleep(0.1)
        kbd.emit((EV_KEY, KEY_LEFTCTRL, 0)); time.sleep(0.5)
finally:
    v.send_signal(signal.SIGTERM); v.wait(timeout=10); kbd.close(); ptr.close()
