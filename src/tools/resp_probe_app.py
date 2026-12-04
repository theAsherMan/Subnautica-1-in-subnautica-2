"""Responsiveness probe GUI (driven by resp_probe.py with real mouse clicks).

Window titled TITLE with two buttons:
  Ping  -> logs "ping", renders "pong" in the window (forced repaint), then logs "pong"
  Close -> logs "close", gives the focus back to the window that had it before (argv[2], optional hwnd), then the process exits
Every log line: "<unix time, 3 decimals> <event> [details]". After the window is first drawn it logs
"ready" with the screen-pixel centres of both buttons (the process is DPI aware, so they match the cursor).
Usage: python -I resp_probe_app.py <log file> [<hwnd to refocus on close>]
"""
import ctypes
import sys
import time
import tkinter as tk

TITLE = "SN2 responsiveness probe"


def main():
    log_path = sys.argv[1]
    prev = int(sys.argv[2]) if len(sys.argv) > 2 else 0  # foreground window before the probe (restored on close)
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor aware: Tk coordinates = physical pixels
    except Exception:
        pass
    logf = open(log_path, "a", buffering=1, encoding="utf-8")

    def log(ev, extra=""):
        logf.write("%.3f %s%s\n" % (time.time(), ev, (" " + extra) if extra else ""))
        logf.flush()

    log("start")
    root = tk.Tk()
    root.title(TITLE)
    root.geometry("360x200+200+200")
    root.attributes("-topmost", True)
    label = tk.Label(root, text="", font=("Segoe UI", 28, "bold"), width=8)
    label.pack(pady=12)
    ping = tk.Button(root, text="ping", font=("Segoe UI", 14), width=10)
    ping.pack(pady=4)
    close = tk.Button(root, text="close", font=("Segoe UI", 14), width=10)
    close.pack(pady=4)

    def on_ping():
        log("ping")
        label.config(text="pong")
        root.update_idletasks()  # repaint now, before the pong log line
        log("pong")

    def on_close():
        log("close")
        if prev:  # give focus back to the window the user / a running game had (this app is the foreground process now, so it may)
            ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(prev))
        logf.close()
        root.destroy()

    ping.config(command=on_ping)
    close.config(command=on_close)
    # evidence that the click came through Windows' input stream: the press event and the screen point it hit
    ping.bind("<ButtonPress-1>", lambda e: log("press_ping", "%d,%d" % (e.x_root, e.y_root)), add="+")
    close.bind("<ButtonPress-1>", lambda e: log("press_close", "%d,%d" % (e.x_root, e.y_root)), add="+")

    def centre(w):
        return "%d,%d" % (w.winfo_rootx() + w.winfo_width() // 2, w.winfo_rooty() + w.winfo_height() // 2)

    def ready():
        root.update_idletasks()
        if not (ping.winfo_ismapped() and close.winfo_ismapped() and ping.winfo_width() > 1 and close.winfo_rooty() > 0):
            root.after(10, ready)  # not laid out on screen yet
            return
        log("ready", "ping=%s close=%s" % (centre(ping), centre(close)))

    root.after(0, ready)
    root.mainloop()


if __name__ == "__main__":
    main()
