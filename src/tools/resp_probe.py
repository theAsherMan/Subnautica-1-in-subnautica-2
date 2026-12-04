"""Responsiveness probe driver: launches resp_probe_app.py, clicks its buttons with the real mouse, measures three lags.

  boot  = launch command -> probe window visible and its "ready" log line written
  ping  = mouse click on "ping" -> "pong" log line (written after "pong" is repainted in the window)
  close = mouse click on "close" -> app process gone
Every run (also a skipped one) appends one JSON line to <out>/probe.jsonl: the three lags, what triggered it, the heavy-lock holder,
free RAM / commit and the top processes by memory. That file is what an investigator (Fable) reads. A lag over --limit s, or a phase
that never finishes (--phase-timeout), or a memory load of --ram-alert % (95) or more (checked even on a skipped run), is an ALERT: a fuller snapshot (top processes by CPU over 2 s and by memory, memory and disk
counters, heavy-lock status) goes to <out>/alert_<ts>.txt and the driver exits with code 3 so the agent that started it is notified.
Clicks happen only when the point under the cursor belongs to the probe window (never on another app); the cursor is put back and the
focus is handed back to the window that had it. Nothing happens (no window, no cursor move) until the user has been idle for --idle s
(default 60); a run where the user stays active for --idle-wait s (default 300) is logged as "skipped".

When it runs (--watch, user rule 2026-12-04):
  - after every finished piece of heavy work: each step of a heavy action, the end of the hold on what the steps started (game /
    editor exited or closed) and each command attached to an action (heavy_action.sh attach, auto-attached ue_run.py). heavy_action.sh /
    ue_run.py write these to <locks>/events.log. Events that arrive within --grace s (or while a run waits for the user to be idle)
    share one run, which lists them all;
  - when the heavy lock is released (its own run, unless it arrives while another run is still pending);
  - every --every s (600) of lock-free time: the timer starts at the first run after the lock was let go, and taking the lock stops it.

Usage: python -I resp_probe.py --watch [--every 600] [--grace 5] [--limit 10] [--phase-timeout 120] [--idle 60] [--idle-wait 300] [--out DIR]
       python -I resp_probe.py            one run; exit 0 = ok, 3 = alert, 2 = could not click (window covered), 4 = skipped (user active)
  --watch exits only on an alert (3).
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
    prev = U32.GetForegroundWindow() or 0
    t0 = time.time()
    proc = subprocess.Popen([sys.executable, "-I", APP, log, str(prev)], creationflags=0x08000000)  # CREATE_NO_WINDOW (no console)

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
        if prev:
            rec["focus_restored"] = (U32.GetForegroundWindow() or 0) == prev


U32.GetForegroundWindow.restype = wt.HWND
K32.OpenProcess.restype = wt.HANDLE


def pid_alive(pid):
    try:
        h = K32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    except (ValueError, TypeError):
        return False
    if not h:
        return False
    code = wt.DWORD()
    ok = K32.GetExitCodeProcess(h, ctypes.byref(code))
    K32.CloseHandle(h)
    return bool(ok) and code.value == 259  # STILL_ACTIVE


def lock_holder(locks):
    """The heavy-lock holder ({owner, what, note, since}) or None. heavy_lock.sh deletes heavy.info on every release; a holder whose
    owner process is gone (killed action, the next acquirer would take over) counts as free."""
    try:
        kv = dict(l.rstrip("\r\n").split("=", 1) for l in open(os.path.join(locks, "heavy.info"), encoding="utf-8") if "=" in l)
    except OSError:
        return None
    if not kv.get("owner"):
        return None
    if kv.get("owner_pid") and not pid_alive(kv["owner_pid"]):
        return None
    return {k: kv.get(k, "") for k in ("owner", "what", "note", "since")}


def top_mem(n=8):
    """Top processes by working set, from tasklist (fast enough for every run)."""
    try:
        out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, timeout=30,
                             creationflags=0x08000000).stdout
    except Exception as e:
        return ["tasklist failed: %r" % (e,)]
    rows = []
    for line in out.splitlines():
        p = [c.strip('"') for c in line.split('","')]
        if len(p) >= 5:
            try:
                rows.append((int(p[4].replace(",", "").replace(".", "").split()[0]) // 1024, p[0], p[1]))
            except ValueError:
                pass
    rows.sort(reverse=True)
    return ["%s pid %s %d MB" % (name, pid, mb) for mb, name, pid in rows[:n]]


def read_new_events(path, off):
    """New lines of <locks>/events.log since byte offset off -> (list of trigger dicts, new offset)."""
    try:
        with open(path, "rb") as f:
            f.seek(off)
            data = f.read()
    except OSError:
        return [], off
    end = data.rfind(b"\n") + 1  # only whole lines
    out = []
    for line in data[:end].decode("utf-8", "replace").splitlines():
        p = line.split("\t")
        if len(p) >= 2:
            try:
                t = float(p[0])
            except ValueError:
                continue
            out.append({"t": t, "event": p[1], "id": p[2] if len(p) > 2 else "", "what": p[3] if len(p) > 3 else "",
                        "detail": p[4] if len(p) > 4 else ""})
    return out, off + end


def run_one(a, triggers):
    """One probe run (waits for the user to be idle first). Appends its record to probe.jsonl. Returns (rec, exit code)."""
    os.makedirs(a.out, exist_ok=True)
    w = wait_idle(a)
    base = {"triggers": triggers, "lock": lock_holder(a.locks)}
    if w is None:
        rec = {"ts": time.strftime("%Y%m%d_%H%M%S"), "limit_s": a.limit, **mem(), "skipped": "user active for %d s" % a.idle_wait,
               "alert": False, **base, "top_mem": top_mem()}
        code, log = 4, None
    else:
        rec, log = cycle(a)
        rec["idle_wait_s"], rec["idle_s"] = w
        rec.update(base)
        rec["top_mem"] = top_mem()
        slow = [k for k in ("boot_s", "ping_s", "close_s") if rec.get(k) is not None and rec[k] > a.limit]
        rec["alert"] = bool(slow) or (rec["error"] is not None and "covered" not in rec["error"])
        code = 3 if rec["alert"] else (2 if rec["error"] else 0)
    # memory pressure alerts on its own, also on a skipped run (2026-12-04: an investigator's uaa.exe took 21.8 GB with the lock
    # free and the PC thrashed; the run was only logged as "skipped" because the user was active)
    if rec.get("mem_load_pct", 0) >= a.ram_alert:
        rec["alert"], rec["ram_alert"], code = True, "memory load %d%% >= %d%%" % (rec["mem_load_pct"], a.ram_alert), 3
    with open(os.path.join(a.out, "probe.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    tag = {0: "ok    ", 2: "COVER ", 3: "ALERT ", 4: "skip  "}[code]
    print(time.strftime("%H:%M:%S ") + tag + json.dumps(rec), flush=True)
    if code == 3:
        slow = [k for k in ("boot_s", "ping_s", "close_s") if rec.get(k) is not None and rec[k] > a.limit]
        p = os.path.join(a.out, "alert_%s.txt" % rec["ts"])
        snapshot(p, ("over %.0f s: %s" % (a.limit, ",".join(slow))) if slow else (rec.get("error") or rec.get("ram_alert")), rec)
        print("ALERT snapshot " + p + " app log " + str(log) + " | all runs: " + os.path.join(a.out, "probe.jsonl"), flush=True)
    return rec, code


def watch(a):
    evp = os.path.join(a.locks, "events.log")
    off = os.path.getsize(evp) if os.path.isfile(evp) else 0  # only events from now on
    held = lock_holder(a.locks)
    pending = [] if held else [{"t": time.time(), "event": "watch_start"}]
    used = bool(held)          # lock held at some point since the last run -> the 10-min timer is stopped
    last_run = time.time()     # end of the last run = start of the 10-min timer (the watch_start run resets it)
    print(time.strftime("%H:%M:%S ") + "watching %s (lock %s)" % (evp, held["owner"] if held else "free"), flush=True)
    while True:
        new, off = read_new_events(evp, off)
        pending += new
        h = lock_holder(a.locks)
        if h:
            used = True
        if held and not h:
            pending.append({"t": time.time(), "event": "release", "id": held["owner"], "what": held["what"], "detail": held["note"]})
        held = h
        now = time.time()
        trig = None
        if pending and now - min(p["t"] for p in pending) >= a.grace:
            trig, pending = pending, []
        elif not h and not used and now - last_run >= a.every:
            trig = [{"t": now, "event": "periodic", "detail": "%d s since the last run, lock free" % (now - last_run)}]
        if trig:
            rec, code = run_one(a, trig)
            last_run = time.time()
            used = lock_holder(a.locks) is not None
            if code == 3:
                sys.exit(3)
            continue
        time.sleep(2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--watch", action="store_true", help="run after heavy work and every --every s of lock-free time; exit 3 on an alert")
    ap.add_argument("--every", type=float, default=600.0, help="--watch: one run per this many s of lock-free time")
    ap.add_argument("--grace", type=float, default=5.0, help="--watch: events within this many s share one run")
    ap.add_argument("--limit", type=float, default=10.0)
    ap.add_argument("--phase-timeout", type=float, default=120.0)
    ap.add_argument("--out", default=None)
    ap.add_argument("--idle", type=float, default=60.0, help="only click after this many s without user keyboard / mouse input")
    ap.add_argument("--ram-alert", type=int, default=95, help="memory load %% at which a run alerts even without a slow click (also when skipped)")
    ap.add_argument("--idle-wait", type=float, default=300.0, help="give up on a cycle (logged as skipped) if the user stays active this long")
    a = ap.parse_args()
    cfg = {}
    cfgp = os.path.join(HERE, "..", "..", "local.config")
    if os.path.isfile(cfgp):
        for line in open(cfgp, encoding="utf-8"):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"')
    ws = os.environ.get("SN2_WORKSPACE") or cfg.get("SN2_WORKSPACE") or HERE
    a.locks = os.environ.get("SN2_LOCK_DIR") or cfg.get("SN2_LOCK_DIR") or os.path.join(ws, "locks")
    if not a.out:
        a.out = os.path.join(ws, "reports", "responsiveness")
    if a.watch:
        watch(a)
    rec, code = run_one(a, [{"t": time.time(), "event": "manual"}])
    sys.exit(code)


if __name__ == "__main__":
    main()
