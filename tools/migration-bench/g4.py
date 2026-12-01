#!/usr/bin/env python3
"""G4 smoke check driven through /dev/uinput, with screenshots.

Usage: BENCH_DIR=<dir> [G4_X11=1] g4.py <viewer-binary> <label>

Builds g4-<label>/親/{フォルダA,フォルダB,フォルダC} from the benchmark images,
runs the viewer with a verbose config.toml (which also proves the config is
read), drives keys / clicks / wheel / zoom / drag / delete / Ctrl+Q, and
checks the debug log for each step. Screenshots go to g4-<label>/shots.
Aborts as soon as a key press is not seen by the viewer (lost focus).
"""
import os, shutil, signal, subprocess, sys, time

sys.dont_write_bytecode = True  # keep __pycache__ out of the repository
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from drive import (Device, count, wait_for, ABS_MAX, ABS_X, ABS_Y, BTN_LEFT, BTN_MIDDLE, BTN_RIGHT,
                   EV_ABS, EV_KEY, EV_REL, KEY_ENTER, KEY_LEFTCTRL, KEY_RIGHT, REL_WHEEL, REL_WHEEL_HI_RES)

KEY_Q, KEY_R, KEY_F5, KEY_LEFT, KEY_UP, KEY_DOWN, KEY_DELETE = 16, 19, 63, 105, 103, 108, 111
KEY_LEFTMETA = 125

binary, label = sys.argv[1], sys.argv[2]
bench = os.environ.get("BENCH_DIR") or sys.exit("set BENCH_DIR (holds 写真フォルダ; results go there)")
src = os.path.join(bench, "写真フォルダ")
root = os.path.join(bench, f"g4-{label}")
shutil.rmtree(root, ignore_errors=True)
parent = os.path.join(root, "親")
a, b, c = (os.path.join(parent, n) for n in ("フォルダA", "フォルダB", "フォルダC"))
for d, names in ((a, ["画像_001.jpg", "画像_002.png", "画像_004.jxl"]), (b, ["画像_003.png"]), (c, ["画像_005.jpg", "画像_009.jxl"])):
    os.makedirs(d)
    for n in names:
        shutil.copy2(os.path.join(src, n), d)
shots = os.path.join(root, "shots"); os.makedirs(shots)
bindir = os.path.join(root, "bin"); os.makedirs(bindir)
exe = os.path.join(bindir, "imageviewer"); shutil.copy2(binary, exe)
with open(os.path.join(bindir, "config.toml"), "w", encoding="utf-8") as f:
    f.write("[logging]\nenabled = true\nverbose = true\n")
log = os.path.join(bindir, "viewer.log")

results = []
def check(name, ok, note=""):
    results.append((name, ok, note)); print(("OK  " if ok else "NG  ") + name + (f" — {note}" if note else ""), flush=True)
    return ok

kbd = Device("g4-keyboard", keys=(KEY_ENTER, KEY_LEFTCTRL, KEY_RIGHT, KEY_Q, KEY_R, KEY_F5, KEY_LEFT, KEY_UP, KEY_DOWN, KEY_DELETE, KEY_LEFTMETA))
ptr = Device("g4-tablet", keys=(BTN_LEFT, BTN_RIGHT, BTN_MIDDLE), rels=(REL_WHEEL, REL_WHEEL_HI_RES), abses=(ABS_X, ABS_Y))
time.sleep(1.5)

def move(fx, fy):
    ptr.emit((EV_ABS, ABS_X, int(ABS_MAX * fx)), (EV_ABS, ABS_Y, int(ABS_MAX * fy))); time.sleep(0.1)
def key(code, ctrl=False):
    if ctrl: kbd.emit((EV_KEY, KEY_LEFTCTRL, 1))
    kbd.emit((EV_KEY, code, 1)); time.sleep(0.03); kbd.emit((EV_KEY, code, 0))
    if ctrl: kbd.emit((EV_KEY, KEY_LEFTCTRL, 0))
def click(button=BTN_LEFT):
    ptr.emit((EV_KEY, button, 1)); time.sleep(0.03); ptr.emit((EV_KEY, button, 0))
def wheel(n, ctrl=False):
    if ctrl: kbd.emit((EV_KEY, KEY_LEFTCTRL, 1))
    s = 1 if n > 0 else -1
    for _ in range(abs(n)):
        ptr.emit((EV_REL, REL_WHEEL, s), (EV_REL, REL_WHEEL_HI_RES, 120 * s)); time.sleep(0.12)
    if ctrl: kbd.emit((EV_KEY, KEY_LEFTCTRL, 0))
def shot(name):
    subprocess.run(["spectacle", "-b", "-n", "-f", "-o", os.path.join(shots, name + ".png")], timeout=20,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def expect(needle, action, timeout=3.0):
    before = count(log, needle); action(); return wait_for(log, needle, before, timeout)

viewer = None
try:
    move(0.5, 0.5)
    env = dict(os.environ)
    if os.environ.get("G4_X11") == "1":
        env.pop("WAYLAND_DISPLAY", None)  # GPUI then uses its X11 backend (XWayland)
    viewer = subprocess.Popen([exe, os.path.join(a, "画像_001.jpg")], env=env)
    if not check("起動・JPEG の表示（日本語パス）", wait_for(log, "startup to first image", 0, 10)):
        raise SystemExit
    check("config.toml の読み込み（verbose=true で debug ログが出る）", count(log, "[DEBUG]") > 0)
    time.sleep(1.5); shot("01_jpeg")
    if not check("→ キー（PNG へ）", expect("showing " + os.path.join(a, "画像_002.png"), lambda: key(KEY_RIGHT)), "失敗ならフォーカス無しとして中断"):
        raise SystemExit
    time.sleep(0.8); shot("02_png")
    check("→ キー（JPEG XL へ）", expect("showing " + os.path.join(a, "画像_004.jxl"), lambda: key(KEY_RIGHT)))
    time.sleep(0.8); shot("03_jxl")
    check("← キー", expect("step image Backward", lambda: key(KEY_LEFT)))
    time.sleep(0.5)
    check("Enter でフルスクリーン", expect("toggling fullscreen", lambda: key(KEY_ENTER)))
    time.sleep(1.5); shot("04_fullscreen")
    move(0.75, 0.75); check("左クリック 右下（次へ）", expect("click in BottomRight", click))
    time.sleep(0.3)
    move(0.25, 0.75); check("左クリック 左下（前へ）", expect("click in BottomLeft", click))
    time.sleep(0.3)
    move(0.5, 0.5); check("ホイール下（次へ）", expect("step image Forward", lambda: wheel(-1)))
    time.sleep(0.8)
    zooms = count(log, "zoom/pan frames")
    wheel(5, ctrl=True); time.sleep(0.5); shot("05_zoomed")
    ptr.emit((EV_KEY, BTN_LEFT, 1))
    for i in range(60):
        move(0.5 - i * 0.003, 0.5 - i * 0.002)
    ptr.emit((EV_KEY, BTN_LEFT, 0)); time.sleep(0.3); shot("06_panned")
    check("ドラッグ後にクリック扱いされない", count(log, "click in") == 2)
    wheel(-8, ctrl=True)
    check("Ctrl+ホイールの拡大縮小・ドラッグでのパン（フィットに戻ると集計が出る）", wait_for(log, "zoom/pan frames", zooms, 3))
    time.sleep(0.5)
    def dbl():
        click(); time.sleep(0.08); click()
    check("ダブルクリックでフルスクリーン解除", expect("toggling fullscreen (double click)", dbl))
    time.sleep(1.5); shot("07_windowed")
    check("↓ キー（次のフォルダ）", expect("step folder Forward", lambda: key(KEY_DOWN)) and count(log, "no further folder") == 0)
    time.sleep(0.5)
    check("↓ キー（さらに次のフォルダ）", expect("step folder Forward", lambda: key(KEY_DOWN)) and count(log, "no further folder") == 0)
    time.sleep(0.5)
    check("↓ キー（次のフォルダが無いお知らせ）", expect("no further folder", lambda: key(KEY_DOWN)))
    time.sleep(0.3); shot("08_no_next_folder")
    check("↑ キー（前のフォルダ）", expect("step folder Backward", lambda: key(KEY_UP)))
    time.sleep(0.5)
    key(KEY_DOWN); time.sleep(0.8)
    check("R キー（ランダム）", expect("random image", lambda: key(KEY_R)))
    time.sleep(0.5)
    check("F5（一覧の読み直し）", expect("refreshing", lambda: key(KEY_F5)))
    time.sleep(0.5)
    shown_before = [f for f in os.listdir(c)]
    check("Delete でゴミ箱へ", expect("moved ", lambda: key(KEY_DELETE)))
    time.sleep(0.5)
    deleted = sorted(set(shown_before) - set(os.listdir(c)))
    check("削除したファイルがフォルダから消えている", len(deleted) == 1, ",".join(deleted))
    time.sleep(0.5)
    # Window resize with KWin's default Meta + right-drag (from the
    # bottom-right part of the window, so that corner follows the pointer).
    move(0.6, 0.6)
    kbd.emit((EV_KEY, KEY_LEFTMETA, 1)); time.sleep(0.1)
    ptr.emit((EV_KEY, BTN_RIGHT, 1))
    for i in range(1, 41):
        move(0.6 + i * 0.003, 0.6 + i * 0.002)
    ptr.emit((EV_KEY, BTN_RIGHT, 0)); time.sleep(0.1)
    kbd.emit((EV_KEY, KEY_LEFTMETA, 0))
    time.sleep(1.5); shot("09_resized")
    key(KEY_Q, ctrl=True)
    try:
        code = viewer.wait(timeout=10)
        check("Ctrl+Q で正常終了（終了コード 0）", code == 0, f"exit={code}")
    except subprocess.TimeoutExpired:
        check("Ctrl+Q で正常終了", False, "10 秒で終わらない")
    cfg = open(os.path.join(bindir, "config.toml"), encoding="utf-8").read()
    check("終了時に config.toml へ位置を保存", "[last_opened]" in cfg and "フォルダC" in cfg)
    # KWin resizes from the edge or corner nearest the pointer, which depends on
    # where it placed the window, so either dimension may be the one that changes.
    check("ウィンドウのリサイズ（保存された大きさが既定の 1024x768 から変わる）",
          "width = 1024" not in cfg or "height = 768" not in cfg,
          [l for l in cfg.splitlines() if l.startswith(("width", "height"))].__str__())
finally:
    if viewer and viewer.poll() is None:
        viewer.send_signal(signal.SIGTERM); viewer.wait(timeout=10)
    kbd.close(); ptr.close()
    # Take back what the Delete test put in the trash (only files from this run's tree).
    for trash in ("/tmp/.Trash-1000", os.path.expanduser("~/.local/share/Trash")):
        info_dir = os.path.join(trash, "info")
        if not os.path.isdir(info_dir):
            continue
        for info in os.listdir(info_dir):
            text = open(os.path.join(info_dir, info), encoding="utf-8", errors="replace").read()
            if f"/g4-{label}/" in text:
                os.remove(os.path.join(info_dir, info))
                target = os.path.join(trash, "files", info[: -len(".trashinfo")])
                if os.path.exists(target):
                    os.remove(target)

errors = [l.rstrip() for l in open(log, encoding="utf-8") if "[ERROR]" in l or "[WARN" in l]
print("--- ERROR/WARN lines:"); print("\n".join(errors) or "(none)")
ng = [r for r in results if not r[1]]
print(f"--- {len(results) - len(ng)}/{len(results)} OK")
