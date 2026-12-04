"""Run Python inside the open Unreal editor via the Python plugin's Remote Execution (localhost only).
Editor side (once): Project Settings > Plugins > Python > "Enable Remote Execution?" = on.
Usage (from the repo root):
  python -I src/modkit/tools/ue_run.py [--wait S] <script.py>        runs the file in the editor
  python -I src/modkit/tools/ue_run.py [--wait S] -c "<statement>"   runs one statement, prints its result
  --wait S: keep retrying for up to S s while the editor is still starting (use it in the step right after launch_editor.sh).
Prints the editor's output (print / unreal.log lines); exit 1 on failure, 2 if no editor answers.
Exit 5 unless a heavy action allows this call (see lock_access; src/tools/heavy_action.sh). There is no bypass.
The client module (remote_execution.py) is Epic's and is loaded from the engine named in local.config (SN2_MODKIT_DIR), not shipped here.
"""
import os
import subprocess
import sys
import time

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))


def load_config():
    cfg = {}
    path = os.path.join(REPO, "local.config")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                cfg[k.strip()] = v.strip().strip('"')
    cfg.update({k: v for k, v in os.environ.items() if k.startswith("SN2_")})
    return cfg


def engine_python_dir(cfg):
    modkit = cfg.get("SN2_MODKIT_DIR")
    if not modkit:
        sys.exit("SN2_MODKIT_DIR not set - copy local.config.example to local.config")
    engine = cfg.get("SN2_ENGINE_DIR", os.path.join(modkit, "UE_5.6_SN2"))
    return os.path.join(engine, "Engine", "Plugins", "Experimental", "PythonScriptPlugin", "Content", "Python")


def read_kv(path):
    try:
        return dict(l.rstrip("\r\n").split("=", 1) for l in open(path, encoding="utf-8") if "=" in l)
    except OSError:
        return {}


def lock_access(cfg):
    """(action_dir or "", None) if this call may use the editor, else ("", reason). The heavy lock is taken only by
    src/tools/heavy_action.sh (owner "action:<id>", <Workspace>/locks/heavy.info, action state in <locks>/actions/<id>/).
    Allowed: a step or an attached command of the holding action (SN2_HEAVY_ACTION = its id); or auto-attach: the holder is an action started by this Claude session (CLAUDE_PID) that is in its wait phase,
    i.e. it keeps an open editor after its steps."""
    locks = cfg.get("SN2_LOCK_DIR") or os.path.join(cfg.get("SN2_WORKSPACE", ""), "locks")
    owner = read_kv(os.path.join(locks, "heavy.info")).get("owner", "")
    adir = os.path.join(locks, "actions", owner[len("action:"):]) if owner.startswith("action:") else ""
    act = cfg.get("SN2_HEAVY_ACTION")
    if act and owner == "action:" + act:
        return adir, None
    if adir:
        info = read_kv(os.path.join(adir, "info"))
        sess, mine = info.get("session_pid", ""), os.environ.get("CLAUDE_PID", "")
        if sess and mine and sess != mine and cfg.get("SN2_ATTACH_ANY") != "1":
            return "", f"the heavy lock is held by action {owner[7:]} of another session (pid {sess})"
        if info.get("phase") != "wait":
            return "", f"action {owner[7:]} holds the lock but is in phase '{info.get('phase')}', not keeping an open editor"
        return adir, None
    return "", f"no heavy action holds the lock (holder: {owner or 'none'})"


def register(adir):
    """Mark this call as activity of the action (its idle timer must not close the editor under a running script)."""
    if not adir:
        return None
    try:
        os.makedirs(os.path.join(adir, "attached"), exist_ok=True)
        f = os.path.join(adir, "attached", str(os.getpid()))
        open(f, "w", encoding="utf-8").write("ue_run.py " + " ".join(sys.argv[1:])[:300] + "\n")
        open(os.path.join(adir, "activity"), "w").close()
        return f
    except OSError:
        return None


def unregister(f, adir):
    if not f:
        return
    try:
        os.remove(f)
    except OSError:
        pass
    try:
        if os.path.isdir(adir):
            open(os.path.join(adir, "activity"), "w").close()
    except OSError:
        pass


def run_once(rx, cmd, mode, last_try):
    """One connection attempt. Returns an exit code, or None = editor not answering yet (retry)."""
    r = rx.RemoteExecution()
    r.start()
    try:
        t0 = time.time()
        while not r.remote_nodes and time.time() - t0 < 8:
            time.sleep(0.2)
        if not r.remote_nodes:
            if not last_try:
                return None
            print("NO EDITOR FOUND (is the editor open with Remote Execution enabled?)")
            return 2
        node = r.remote_nodes[0]
        try:
            r.open_command_connection(node["node_id"])
        except Exception:  # editor still starting: "Remote party failed to attempt the command socket connection!"
            if not last_try:
                return None
            raise
        print("editor node:", node.get("project_name"), node.get("engine_version"))
        res = r.run_command(cmd, unattended=True, exec_mode=mode)
        for o in res.get("output", []):
            print(f"[{o.get('type')}] {o.get('output')}".rstrip())
        print("result:", res.get("result"), "| success:", res.get("success"))
        return 0 if res.get("success") else 1
    finally:
        r.stop()


def main():
    cfg = load_config()
    args = sys.argv[1:]
    wait = 0.0
    if args[:1] == ["--wait"]:
        wait, args = float(args[1]), args[2:]
    adir, why = lock_access(cfg)
    if why:
        print(f"HEAVY LOCK NOT HELD for this call: {why}. Open the editor in a heavy action, e.g.\n"
              "  bash src/modkit/tools/launch_editor.sh      (detached action; ue_run.py from this session then attaches by itself)\n"
              "  bash src/tools/heavy_action.sh --what editor --timeout <s> -- 'bash src/modkit/tools/launch_editor.sh' "
              "'python -I src/modkit/tools/ue_run.py --wait 1500 <script.py>' ...   (research/process/heavy_lock.md)")
        return 5
    sys.path.insert(0, engine_python_dir(cfg))
    import remote_execution as rx  # noqa: E402  (Epic's client, from the engine)

    if not args:
        sys.exit(__doc__)
    if args[0] == "-c":
        cmd, mode = args[1], rx.MODE_EXEC_STATEMENT
    else:
        cmd, mode = os.path.abspath(args[0]).replace("\\", "/"), rx.MODE_EXEC_FILE
    reg = register(adir)
    t0, rc = time.time(), None
    try:
        deadline = time.time() + wait
        gone = 0
        while True:
            rc = run_once(rx, cmd, mode, last_try=time.time() >= deadline)
            if rc is not None:
                return rc
            # no UnrealEditor.exe twice in a row (after 60 s for the launch to start it) = it crashed or quit: stop waiting
            # (2026-12-04: the 5.6 editor crashed 36 s after start on game build 141370 and --wait kept retrying for 20 min)
            alive = b"UnrealEditor.exe" in subprocess.run(["tasklist", "/FI", "IMAGENAME eq UnrealEditor.exe", "/NH"],
                                                          capture_output=True).stdout
            gone = 0 if alive else gone + 1
            if gone >= 2 and time.time() - t0 > 60:
                print("NO EDITOR PROCESS (UnrealEditor.exe exited or never started): stopped waiting", flush=True)
                return 2
            print("editor not answering yet, retrying (--wait)", flush=True)
            time.sleep(10)
    finally:
        unregister(reg, adir)
        # auto-attached call (not a step / attached command, which heavy_action.sh reports itself): one attach_end line in
        # <locks>/events.log for the responsiveness watcher (src/tools/resp_probe.py --watch)
        aid = os.path.basename(adir) if adir else ""
        if aid and os.environ.get("SN2_HEAVY_ACTION") != aid:
            try:
                what = read_kv(os.path.join(adir, "info")).get("what", "")
                det = ("rc=%s dur=%ds cmd=ue_run.py %s" % (rc, time.time() - t0, " ".join(args)))[:300].replace("\t", " ")
                with open(os.path.join(os.path.dirname(os.path.dirname(adir)), "events.log"), "a", encoding="utf-8") as f:
                    f.write("%d\tattach_end\t%s\t%s\t%s\n" % (time.time(), aid, what, det))
            except OSError:
                pass


if __name__ == "__main__":
    sys.exit(main())
