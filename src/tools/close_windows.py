"""Ask processes to exit the way the window's X button does: post WM_CLOSE to every visible top-level window of the given pids.
Usage: python -I src/tools/close_windows.py <pid> [<pid> ...]   prints the number of windows posted per pid.
Used by heavy_action.sh close_owned before any taskkill: a game force-killed before the lobby leaves both crash-watchdog marks
(running.dat + beforelobby.dat) and the next launch blocks on the "might not have exited correctly" dialog (2026-12-04)."""
import ctypes, sys
from ctypes import wintypes as W

u = ctypes.windll.user32
pids = {int(a) for a in sys.argv[1:]}
hits = {p: 0 for p in pids}

@ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
def cb(h, _):
    if u.IsWindowVisible(h):
        pid = W.DWORD(); u.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value in pids:
            u.PostMessageW(h, 0x0010, 0, 0)  # WM_CLOSE
            hits[pid.value] += 1
    return True

u.EnumWindows(cb, 0)
for p, n in hits.items():
    print("pid %d: WM_CLOSE posted to %d window(s)" % (p, n))
sys.exit(0 if any(hits.values()) else 1)   # 1 = no window found: nothing to wait for
