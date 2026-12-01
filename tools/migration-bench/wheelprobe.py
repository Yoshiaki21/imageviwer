#!/usr/bin/env python3
"""Counts image steps per plain wheel notch (no Ctrl), through /dev/uinput.

Usage: BENCH_DIR=<dir> wheelprobe.py <viewer-binary> wayland|x11
"""
import os, shutil, signal, subprocess, sys, time

sys.dont_write_bytecode = True  # keep __pycache__ out of the repository
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drive import (Device, count, wait_for, ABS_X, ABS_Y, BTN_LEFT, BTN_MIDDLE, BTN_RIGHT,
                   EV_ABS, EV_REL, REL_WHEEL, REL_WHEEL_HI_RES)

binary, backend = sys.argv[1], sys.argv[2]
bench = os.environ.get("BENCH_DIR") or sys.exit("set BENCH_DIR")
d = os.path.join(bench, "wheelprobe"); os.makedirs(d, exist_ok=True)
exe = os.path.join(d, "imageviewer"); shutil.copy2(binary, exe)
with open(os.path.join(d, "config.toml"), "w", encoding="utf-8") as f:
    f.write("[logging]\nenabled = true\nverbose = true\n")
log = os.path.join(d, "viewer.log")
ptr = Device("probe-tablet", keys=(BTN_LEFT, BTN_RIGHT, BTN_MIDDLE), rels=(REL_WHEEL, REL_WHEEL_HI_RES), abses=(ABS_X, ABS_Y))
time.sleep(1.5)
ptr.emit((EV_ABS, ABS_X, 16383), (EV_ABS, ABS_Y, 16383))
env = dict(os.environ)
if backend == "x11":
    env.pop("WAYLAND_DISPLAY", None)
before = count(log, "startup to first image")
v = subprocess.Popen([exe, os.path.join(bench, "写真フォルダ", "画像_001.jpg")], env=env)
try:
    wait_for(log, "startup to first image", before, 10)
    time.sleep(1.5)
    for i in range(1, 7):
        s0 = count(log, "step image Forward")
        ptr.emit((EV_REL, REL_WHEEL, -1), (EV_REL, REL_WHEEL_HI_RES, -120))
        time.sleep(0.6)
        print(f"notch {i}: steps +{count(log, 'step image Forward') - s0}")
finally:
    v.send_signal(signal.SIGTERM); v.wait(timeout=10); ptr.close()
