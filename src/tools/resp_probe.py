"""Responsiveness probe driver: launches resp_probe_app.py, clicks its buttons with the real mouse, measures three lags.

  boot  = launch command -> probe window visible and its "ready" log line written
  ping  = mouse click on "ping" -> "pong" log line (written after "pong" is repainted in the window)
  close = mouse click on "close" -> app process gone
Each cycle appends one JSON line to <out>/probe.jsonl (with free RAM / commit at the start). A lag over --limit s, or a phase
that never finishes (--phase-timeout), is an ALERT: a system snapshot (top processes by CPU over 2 s and by memory, memory and
disk counters) is written to <out>/alert_<ts>.txt, and in loop mode the driver exits with code 3 so the watcher is notified.
Clicks happen only when the point under the cursor belongs to the probe window (never on another app); the cursor is put back.
Nothing happens (no window, no cursor move) until the user has been idle for --idle s (default 60); a cycle where the user stays active
for --idle-wait s (default 300) is logged as "skipped" (exit 4 in one-shot mode).

Usage: python -I resp_probe.py [--every 600] [--limit 10] [--phase-timeout 120] [--idle 60] [--idle-wait 300] [--out DIR]
  without --every: one cycle; exit 0 = ok, 3 = alert, 2 = could not click (window covered)
"""
import argparse
import ctypes
import ctypes.wintypes as wt
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.join(HERE, "resp_probe_app.py")
TITLE = "SN2 responsiveness probe"
U32 = ctypes.windll.user32
K32 = ctypes.windll.kernel32
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass
U32.WindowFromPoint.argtypes = [wt.POINT]
U32.WindowFromPoint.restype = wt.HWND
U32.GetAncestor.restype = wt.HWND
U32.FindWindowW.restype = wt.HWND


class MEMSTAT(ctypes.Structure):
    _fields_ = [("dwLength", wt.DWORD), ("dwMemoryLoad", wt.DWORD), ("ullTotalPhys", ctypes.c_ulonglong),
                ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]


def mem():
    m = MEMSTAT()
    m.dwLength = ctypes.sizeof(m)
    K32.GlobalMemoryStatusEx(ctypes.byref(m))
    mb = 1024 * 1024
    return {"free_ram_mb": m.ullAvailPhys // mb, "commit_used_mb": (m.ullTotalPageFile - m.ullAvailPageFile) // mb,
            "commit_limit_mb": m.ullTotalPageFile // mb, "mem_load_pct": m.dwMemoryLoad}


def read_events(path):
    ev = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                p = line.split(None, 2)
                if len(p) >= 2:
                    ev.setdefault(p[1], (float(p[0]), p[2].strip() if len(p) > 2 else ""))
    except FileNotFoundError:
        pass
    return ev


def wait_for(cond, timeout, step=0.02):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = cond()
        if r:
            return r
        time.sleep(step)
    return None


def glide(x0, y0, x1, y1, secs=0.35, steps=25):
    """Move the real cursor visibly from (x0, y0) to (x1, y1)."""
    for i in range(1, steps + 1):
        f = i / steps
        U32.SetCursorPos(int(round(x0 + (x1 - x0) * f)), int(round(y0 + (y1 - y0) * f)))
        time.sleep(secs / steps)


def click(x, y, hwnd):
    """Real left click at (x, y): the cursor glides there, the button events go into the OS input stream (mouse_event, the
    same path as a physical mouse: Windows hit-tests and queues them to the window under the cursor), then it glides back.
    Clicks only if the window under that point is the probe window. Returns the time of the button release (lag start) or None."""
    old = wt.POINT()
    U32.GetCursorPos(ctypes.byref(old))
    under = U32.WindowFromPoint(wt.POINT(x, y))
    if not under or U32.GetAncestor(under, 2) != hwnd:  # GA_ROOT
        return None
    glide(old.x, old.y, x, y)
    time.sleep(0.15)
    U32.mouse_event(0x0002, 0, 0, 0, 0)  # left down
    time.sleep(0.06)
    U32.mouse_event(0x0004, 0, 0, 0, 0)  # left up: Tk fires the button command here
    t = time.time()
    return t, old


def snapshot(path, reason, rec):
    ps = r"""
$ErrorActionPreference='SilentlyContinue'
'== top CPU over 2 s (% of one core)'
$a = Get-Process | Select-Object Id,ProcessName,CPU; Start-Sleep -Seconds 2; $b = Get-Process | Select-Object Id,ProcessName,CPU,WorkingSet64,PrivateMemorySize64
$b | ForEach-Object { $p=$_; $o=$a | Where-Object Id -eq $p.Id; [pscustomobject]@{Name=$p.ProcessName;Id=$p.Id;CpuPct=[math]::Round((($p.CPU-$o.CPU)/2)*100,0);WS_MB=[math]::Round($p.WorkingSet64/1MB);Priv_MB=[math]::Round($p.PrivateMemorySize64/1MB)} } | Sort-Object CpuPct -Descending | Select-Object -First 15 | Format-Table -AutoSize | Out-String -Width 200
'== top private memory'
$b | Sort-Object PrivateMemorySize64 -Descending | Select-Object -First 12 ProcessName,Id,@{n='Priv_MB';e={[math]::Round($_.PrivateMemorySize64/1MB)}},@{n='WS_MB';e={[math]::Round($_.WorkingSet64/1MB)}} | Format-Table -AutoSize | Out-String -Width 200
'== counters (2 samples, 1 s)'
(Get-Counter -Counter '\Processor(_Total)\% Processor Time','\Memory\Available MBytes','\Memory\Pages Input/sec','\Memory\Page Reads/sec','\PhysicalDisk(*)\% Idle Time','\PhysicalDisk(*)\Avg. Disk Queue Length' -SampleInterval 1 -MaxSamples 2).CounterSamples | Select-Object Path,@{n='Value';e={[math]::Round($_.CookedValue,1)}} | Format-Table -AutoSize | Out-String -Width 200
"""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=120).stdout
    except Exception as e:
        out = "snapshot failed: %r" % (e,)
    try:  # which heavy job (game, editor, cook, SN1, extractor) held the lock
        gb = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Git", "bin", "bash.exe")  # plain "bash" may be WSL's
        out += "\n== heavy lock\n" + subprocess.run([gb if os.path.isfile(gb) else "bash", os.path.join(HERE, "heavy_action.sh"), "status"],
                                                   capture_output=True, text=True, timeout=60).stdout
    except Exception as e:
        out += "\nheavy status failed: %r\n" % (e,)
    with open(path, "w", encoding="utf-8") as f:
        f.write("ALERT %s\n%s\n\n%s\n" % (reason, json.dumps(rec), out))


class LASTINPUT(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


def idle_s():
    """Seconds since the last keyboard / mouse input on this session (GetLastInputInfo)."""
    li = LASTINPUT()
    li.cbSize = ctypes.sizeof(li)
    U32.GetLastInputInfo(ctypes.byref(li))
    return ((K32.GetTickCount() - li.dwTime) & 0xFFFFFFFF) / 1000.0


def wait_idle(a):
    """Never take the mouse while someone uses the PC (e.g. steering a game character: the click would steal focus from the game,
    the glide could jerk the camera, and a raw-input game would see the injected click too). Waits until the user has been idle for
    --idle s, checking every 5 s, for at most --idle-wait s. Returns (waited s, idle s) or None if the user stayed active."""
    t0 = time.time()
    while True:
        i = idle_s()
        if i >= a.idle:
            return round(time.time() - t0, 1), round(i, 1)
        if time.time() - t0 >= a.idle_wait:
            return None
        time.sleep(5)


def cycle(a):
    os.makedirs(a.out, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    log = os.path.join(a.out, "app_%s.log" % ts)
    rec = {"ts": ts, "limit_s": a.limit, **mem(), "boot_s": None, "ping_s": None, "close_s": None, "error": None}
    hwnd = home = None
    t0 = time.time()
    proc = subprocess.Popen([sys.executable, "-I", APP, log], creationflags=0x08000000)  # CREATE_NO_WINDOW (no console)

    def visible():
        h = U32.FindWindowW(None, TITLE)
        return h if h and U32.IsWindowVisible(h) and "ready" in read_events(log) else None

    try:
        hwnd = wait_for(visible, a.phase_timeout)
        if not hwnd:
            rec["error"] = "window not up within %d s" % a.phase_timeout
            return rec, log
        rec["boot_s"] = round(time.time() - t0, 3)
        rd = read_events(log)["ready"][1]
        pos = dict(kv.split("=") for kv in rd.split())
        px, py = map(int, pos["ping"].split(","))
        cx, cy = map(int, pos["close"].split(","))
        wait_for(lambda: False, 0.3)  # let the first paint settle before clicking
        r = click(px, py, hwnd)
        if r is None:
            rec["error"] = "ping button covered by another window: not clicked"
            return rec, log
        tc, home = r
        got = wait_for(lambda: "pong" in read_events(log), a.phase_timeout)
        if not got:
            rec["error"] = "no pong within %d s" % a.phase_timeout
            return rec, log
        rec["ping_s"] = round(time.time() - tc, 3)
        ev = read_events(log)
        rec["ping_app_s"] = round(ev["pong"][0] - tc, 3)  # app-side: button release -> pong painted and logged
        rec["ping_press"] = ev.get("press_ping", (0, None))[1]  # screen point of the press event Windows delivered to the app
        wait_for(lambda: False, 0.4)  # leave "pong" on screen a moment
        r = click(cx, cy, hwnd)
        if r is None:
            rec["error"] = "close button covered by another window: not clicked"
            return rec, log
        tq = r[0]
        try:
            proc.wait(timeout=a.phase_timeout)
            rec["close_s"] = round(time.time() - tq, 3)
        except subprocess.TimeoutExpired:
            rec["error"] = "app still running %d s after close click" % a.phase_timeout
        rec["close_press"] = read_events(log).get("press_close", (0, None))[1]
        return rec, log
    finally:
        if proc.poll() is None:
            proc.kill()
        if home is not None:
            cur = wt.POINT()
            U32.GetCursorPos(ctypes.byref(cur))
            glide(cur.x, cur.y, home.x, home.y)  # put the cursor back where it was


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=float, default=0, help="loop: one cycle every N s, exit 3 on the first alert")
    ap.add_argument("--limit", type=float, default=10.0)
    ap.add_argument("--phase-timeout", type=float, default=120.0)
    ap.add_argument("--out", default=None)
    ap.add_argument("--idle", type=float, default=60.0, help="only click after this many s without user keyboard / mouse input")
    ap.add_argument("--idle-wait", type=float, default=300.0, help="give up on a cycle (logged as skipped) if the user stays active this long")
    a = ap.parse_args()
    if not a.out:
        ws = None
        cfgp = os.path.join(HERE, "..", "..", "local.config")
        if os.path.isfile(cfgp):
            for line in open(cfgp, encoding="utf-8"):
                if line.strip().startswith("SN2_WORKSPACE="):
                    ws = line.split("=", 1)[1].strip().strip('"')
        a.out = os.path.join(ws or HERE, "reports", "responsiveness")
    while True:
        w = wait_idle(a)
        if w is None:
            rec = {"ts": time.strftime("%Y%m%d_%H%M%S"), "limit_s": a.limit, **mem(), "skipped": "user active for %d s" % a.idle_wait,
                   "alert": False}
            os.makedirs(a.out, exist_ok=True)
            with open(os.path.join(a.out, "probe.jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(rec) + "\n")
            print("skip  " + json.dumps(rec), flush=True)
            if not a.every:
                sys.exit(4)
            time.sleep(a.every)
            continue
        rec, log = cycle(a)
        rec["idle_wait_s"], rec["idle_s"] = w
        slow = [k for k in ("boot_s", "ping_s", "close_s") if rec.get(k) is not None and rec[k] > a.limit]
        alert = bool(slow) or (rec["error"] is not None and "covered" not in rec["error"])
        rec["alert"] = alert
        with open(os.path.join(a.out, "probe.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        print(("ALERT " if alert else "ok    ") + json.dumps(rec), flush=True)
        if alert:
            p = os.path.join(a.out, "alert_%s.txt" % rec["ts"])
            snapshot(p, ("over %.0f s: %s" % (a.limit, ",".join(slow))) if slow else rec["error"], rec)
            print("ALERT snapshot " + p + " app log " + log, flush=True)
            sys.exit(3)
        if not a.every:
            sys.exit(2 if rec["error"] else 0)
        time.sleep(a.every)


if __name__ == "__main__":
    main()
