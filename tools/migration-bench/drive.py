#!/usr/bin/env python3
"""G5 driver: launches the perf-log viewer and drives it through /dev/uinput.

Usage: BENCH_DIR=<dir> [BENCH_START=画像_001.jpg] [BENCH_INTERVAL=1.0] drive.py <viewer-binary> <label> [runs]

Per run: start on BENCH_START (default 画像_001.jpg), press → 10 times
BENCH_INTERVAL seconds apart (default 1.0) (aborts if the
first press does not switch the image, i.e. the viewer lacks focus), go
fullscreen (Enter), Ctrl+wheel up 5 notches, drag ~3 s, Ctrl+wheel down back
to fit, then kill the viewer. Prints the medians at the end.
"""
import fcntl, math, os, shutil, signal, statistics, struct, subprocess, sys, time

EV_SYN, EV_KEY, EV_REL, EV_ABS = 0, 1, 2, 3
KEY_ENTER, KEY_LEFTCTRL, KEY_RIGHT = 28, 29, 106
BTN_LEFT, BTN_RIGHT, BTN_MIDDLE = 0x110, 0x111, 0x112
REL_WHEEL, REL_WHEEL_HI_RES = 8, 11
ABS_X, ABS_Y = 0, 1
ABS_MAX = 32767
UI_DEV_CREATE, UI_DEV_DESTROY = 0x5501, 0x5502
UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_RELBIT, UI_SET_ABSBIT = 0x40045564, 0x40045565, 0x40045566, 0x40045567


class Device:
    def __init__(self, name, keys=(), rels=(), abses=()):
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        for ev, bits, req in ((EV_KEY, keys, UI_SET_KEYBIT), (EV_REL, rels, UI_SET_RELBIT), (EV_ABS, abses, UI_SET_ABSBIT)):
            if bits:
                fcntl.ioctl(self.fd, UI_SET_EVBIT, ev)
                for bit in bits:
                    fcntl.ioctl(self.fd, req, bit)
        absmax = [0] * 64
        for a in abses:
            absmax[a] = ABS_MAX
        dev = struct.pack("80sHHHHI", name.encode(), 0x03, 0x1234, 0x5678, 1, 0)
        dev += struct.pack("64i", *absmax) + struct.pack("64i", *([0] * 64)) * 3
        os.write(self.fd, dev)
        fcntl.ioctl(self.fd, UI_DEV_CREATE)

    def emit(self, *events):
        for ev_type, code, value in events:
            os.write(self.fd, struct.pack("llHHi", 0, 0, ev_type, code, value))
        os.write(self.fd, struct.pack("llHHi", 0, 0, EV_SYN, 0, 0))

    def close(self):
        fcntl.ioctl(self.fd, UI_DEV_DESTROY)
        os.close(self.fd)


def count(log, needle):
    try:
        with open(log, encoding="utf-8") as f:
            return sum(needle in line for line in f)
    except FileNotFoundError:
        return 0


def wait_for(log, needle, before, timeout):
    end = time.time() + timeout
    while time.time() < end:
        if count(log, needle) > before:
            return True
        time.sleep(0.05)
    return False


def main():
    binary, label = sys.argv[1], sys.argv[2]
    runs = int(sys.argv[3]) if len(sys.argv) > 3 else 3
    bench = os.environ.get("BENCH_DIR") or sys.exit("set BENCH_DIR (holds 写真フォルダ; results go there)")
    folder = os.path.join(bench, "写真フォルダ")
    start_file = os.environ.get("BENCH_START", "画像_001.jpg")
    interval = float(os.environ.get("BENCH_INTERVAL", "1.0"))
    out = os.path.join(bench, f"bin-{label}")
    os.makedirs(out, exist_ok=True)
    exe = os.path.join(out, "imageviewer")
    shutil.copy2(binary, exe)
    log = os.path.join(out, "viewer.log")
    first_line = sum(1 for _ in open(log, encoding="utf-8")) if os.path.exists(log) else 0

    kbd = Device("bench-keyboard", keys=(KEY_ENTER, KEY_LEFTCTRL, KEY_RIGHT))
    ptr = Device("bench-tablet", keys=(BTN_LEFT, BTN_RIGHT, BTN_MIDDLE), rels=(REL_WHEEL, REL_WHEEL_HI_RES), abses=(ABS_X, ABS_Y))
    time.sleep(1.5)  # let the compositor pick the devices up
    cx = cy = ABS_MAX // 2

    def key(code):
        kbd.emit((EV_KEY, code, 1)); time.sleep(0.03); kbd.emit((EV_KEY, code, 0))

    def wheel(notches):
        step = 1 if notches > 0 else -1
        for _ in range(abs(notches)):
            ptr.emit((EV_REL, REL_WHEEL, step), (EV_REL, REL_WHEEL_HI_RES, 120 * step))
            time.sleep(0.12)

    ok = True
    try:
        for run in range(1, runs + 1):
            ptr.emit((EV_ABS, ABS_X, cx), (EV_ABS, ABS_Y, cy))
            before = count(log, "startup to first image")
            viewer = subprocess.Popen([exe, os.path.join(folder, start_file)])
            try:
                if not wait_for(log, "startup to first image", before, 10):
                    print("viewer did not paint; aborting"); ok = False; break
                time.sleep(1.5)
                switches = count(log, "image switch")
                key(KEY_RIGHT)
                if not wait_for(log, "image switch", switches, 3):
                    print("first → did not switch the image (no focus?); aborting"); ok = False; break
                for _ in range(9):
                    time.sleep(interval)
                    key(KEY_RIGHT)
                time.sleep(max(interval, 1.0))
                key(KEY_ENTER)  # fullscreen, so the screen centre is on the image
                time.sleep(1.5)
                ptr.emit((EV_ABS, ABS_X, cx), (EV_ABS, ABS_Y, cy))
                time.sleep(0.3)
                zooms = count(log, "zoom/pan frames")
                kbd.emit((EV_KEY, KEY_LEFTCTRL, 1)); wheel(5); kbd.emit((EV_KEY, KEY_LEFTCTRL, 0))
                time.sleep(0.3)
                ptr.emit((EV_KEY, BTN_LEFT, 1))
                start = time.time()
                while time.time() - start < 3.0:
                    t = time.time() - start
                    ptr.emit((EV_ABS, ABS_X, int(cx + 3000 * math.sin(t * 2.1))), (EV_ABS, ABS_Y, int(cy + 3000 * math.sin(t * 1.3))))
                    time.sleep(0.008)
                ptr.emit((EV_KEY, BTN_LEFT, 0))
                time.sleep(0.3)
                kbd.emit((EV_KEY, KEY_LEFTCTRL, 1)); wheel(-8); kbd.emit((EV_KEY, KEY_LEFTCTRL, 0))
                if not wait_for(log, "zoom/pan frames", zooms, 3):
                    print(f"run {run}: no zoom/pan summary logged")
                time.sleep(0.5)
            finally:
                viewer.send_signal(signal.SIGTERM)
                viewer.wait(timeout=10)
                time.sleep(1.0)
    finally:
        kbd.close(); ptr.close()

    lines = open(log, encoding="utf-8").read().splitlines()[first_line:]
    def num(line, prefix):
        return float(line.split(prefix)[1].split()[0])
    startup = [num(l, "painted: ") for l in lines if "startup to first image" in l]
    per_run, current = [], []
    for l in lines:
        if "startup to first image" in l and current:
            per_run.append(current); current = []
        if "image switch" in l:
            current.append(num(l, "image switch: "))
    if current:
        per_run.append(current)
    zoom = [(num(l, "avg "), num(l, "max ")) for l in lines if "zoom/pan frames" in l]
    for l in lines:
        if "perf" in l:
            print(l.split(" - ", 1)[1])
    print("---")
    print("startup runs:", startup, "median", statistics.median(startup) if startup else None)
    run_medians = [statistics.median(r) for r in per_run]
    print("switch per-run medians:", run_medians, "median", statistics.median(run_medians) if run_medians else None)
    run_maxes = [max(r) for r in per_run]
    print("switch per-run max:", run_maxes, "median", statistics.median(run_maxes) if run_maxes else None)
    print("switches shown per run:", [len(r) for r in per_run])
    if zoom:
        print("zoom avg:", [z[0] for z in zoom], "median", statistics.median(z[0] for z in zoom))
        print("zoom max:", [z[1] for z in zoom], "median", statistics.median(z[1] for z in zoom))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
