#!/usr/bin/env python
"""Condenser: a background agent that condenses / splits oversized research/ notes.

Lint lines are split in two (user, 2026-11-30). Everything but size (broken links, README listing, OPEN tags, control
characters, image size) is the editing agent's: the PostToolUse hook (research_lint_hook.py) lints after each of its edits and
returns those lines to it at once. Size lines (SIZE_RE: note / `##` section over the limit, OVERSIZE label) are the condenser's:
the hook also notes each edited note (`queue`: one entry per note, listing its editors). A note is ready when every editor's
turn has ended (Stop / SubagentStop hook -> mark_ready; an editor that edits again counts as active again) or its last edit
is QUIET_S old. Then the runner runs the lint once and, if it reports size lines for the ready notes, one headless
`claude -p --agent condenser` over them with those lines (model / effort from the frontmatter of
.claude/agents/condenser.md); with nothing to fix it only logs SKIP. Inside that session env SN2_CONDENSER=1 is set, so the same hook reports lint errors and
warnings back to the condenser instead of queueing another run.
While a run is active (active.json, runner alive), the PreToolUse hook holds every other agent's Write/Edit under research/
until it ends (wait_while_active): the edit waits, it is never refused. Condenser runs have priority over held edits: an edit
is released only when no run is active and no ready note is queued (busy()), so queued runs go one after another first. The
runner writes active.json before it takes a batch out of the queue, so no edit slips in between two runs.

Its final message (a report of what moved where) is delivered to every agent whose edit queued one of the notes: the runner
writes it to inbox/<session>/<ts>__<agent|main>.md, and the hook hands it over as additionalContext on that agent's next tool
call (or the main agent's next prompt); a subagent that stops before delivery has its reports re-addressed to its main agent.

Commands (python -I src/tools/condenser.py <cmd>):
  queue <path>...   note research/ notes as edited (path relative to research/) and start the runner if none runs
  all               note every note the lint reports a size line for, then start the runner
  run               the runner loop (started detached by `queue`; only one runs at a time, across sessions)
  status            queue, runner, active run, last log lines
  linecheck <note> <file>...   lines of the committed note (git HEAD) found in none of the files (paths relative to
                    research/; the condenser's "nothing lost" check)
State in <Workspace>/condenser/: queue.json ({note: {queued, last_edit, editors: {"<session>|<agent>": {session, agent, done}}}}),
state.json (size of each note after its last run; size lines for a note not grown by REQUEUE_GROWTH since are dropped), runner.lock, active.json (the run in progress), condenser.log, runs/<timestamp>/ (prompt.md, stream.jsonl, stderr.txt, result.json),
inbox/<session>/ (reports not yet delivered), delivered/<session>/.
A note is not re-queued while it is no more than REQUEUE_GROWTH bytes bigger than after its last run, so a note the
condenser could not fix (e.g. OVERSIZE-labelled) does not start a run on every edit.
The procedure the agent follows lives only in .claude/agents/condenser.md.
"""
import ctypes
import glob
import json
import os
import re
import subprocess
import sys
import time

sys.dont_write_bytecode = True
TOOLS = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(TOOLS))
RESEARCH = os.path.join(REPO, "research")
AGENT_FILE = os.path.join(REPO, ".claude", "agents", "condenser.md")
QUIET_S = 30             # a queued note untouched this long is ready (or earlier, when its writer's turn ends)
HOLD_MAX_S = 45 * 60     # longest a writer's edit is held while a run is active (> RUN_TIMEOUT_S)
RUN_TIMEOUT_S = 40 * 60  # hard timeout of one agent run
STALL_S = 10 * 60        # no output from the agent this long = stalled, killed
REQUEUE_GROWTH = 1024
# lint lines that are size issues (image size warnings are not)
SIZE_RE = re.compile(r'^(?:WARN|ERROR)\s+(\S+?\.md): (?:\d+ bytes|section "|under \d+ bytes now)')
ALLOWED_OUTSIDE = ("research/", "CLAUDE.md", ".claude/CLAUDE.md", ".claude/agents/", ".claude/skills/", "README.md",
                   "samples/README.md")


def load_config():
    try:
        with open(os.path.join(REPO, "local.config"), encoding="utf-8") as f:
            for line in f:
                m = re.match(r'^\s*([A-Z0-9_]+)\s*=\s*"?([^"\r\n]*)"?\s*$', line)
                if m:
                    os.environ.setdefault(m.group(1), m.group(2))
    except OSError:
        pass


load_config()
STATE_DIR = os.path.join(os.environ.get("SN2_WORKSPACE") or os.path.join(REPO, ".condenser"), "condenser")


def p(*a):
    return os.path.join(STATE_DIR, *a)


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def log(msg):
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(p("condenser.log"), "a", encoding="utf-8", newline="\n") as f:
        f.write("%s %s\n" % (now(), msg))


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, obj):
    tmp = path + ".tmp%d" % os.getpid()
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=1)
    os.replace(tmp, path)


class FileLock:
    """short mutex for queue.json / state.json read-modify-write (several sessions' hooks may run at once)"""

    def __init__(self, name):
        self.path = p(name)

    def __enter__(self):
        os.makedirs(STATE_DIR, exist_ok=True)
        t0 = time.time()
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self.path) > 30:  # stale (holder died mid-write)
                        os.remove(self.path)
                        continue
                except OSError:
                    pass
                if time.time() - t0 > 20:
                    raise TimeoutError("condenser: could not lock " + self.path)
                time.sleep(0.05)

    def __exit__(self, *a):
        try:
            os.remove(self.path)
        except OSError:
            pass


def pid_alive(pid):
    if not pid:
        return False
    if os.name == "nt":
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def note_size(rel):
    try:
        with open(os.path.join(RESEARCH, rel), "rb") as f:
            b = f.read()
        return len(b) - b.count(b"\r\n")
    except OSError:
        return None


def lint_lines():
    """all ERROR / WARN lines of one lint run"""
    r = subprocess.run([sys.executable, "-I", os.path.join(TOOLS, "research_lint.py")], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return [l for l in r.stdout.splitlines() if l.startswith(("ERROR ", "WARN "))]


def is_size_line(line):
    """size lines are the condenser's; every other lint line goes to the editing agent at once (hook)"""
    return bool(SIZE_RE.match(line))


def issues_for(rel, lines, state):
    """this note's size lines, only if it grew since its last run (other lint lines are the editing agent's)"""
    last = state.get(rel, {}).get("size")
    size = note_size(rel)
    out = []
    for l in lines:
        m = SIZE_RE.match(l)
        if not m or m.group(1) != rel:
            continue
        if last is not None and size is not None and size <= last + REQUEUE_GROWTH:
            continue
        out.append(l)
    return out


# ---------- queue ----------
def editor_key(session, agent):
    return "%s|%s" % (session, agent or "main")


def queue(rels, by=None, start=True):
    """note edited notes; `by` = {session, agent} of the editor (gets the report). An editor that edits again counts as
    active again. Returns the notes newly noted."""
    added = []
    with FileLock("queue.lock"):
        q = read_json(p("queue.json"), {})
        for rel in rels:
            rel = rel.replace(chr(92), "/")
            if rel not in q:
                q[rel] = {"queued": now(), "last_edit": 0, "editors": {}}
                added.append(rel)
            e = q[rel]
            e["last_edit"] = time.time()
            if by and by.get("session"):
                e["editors"][editor_key(by["session"], by.get("agent"))] = {
                    "session": by["session"], "agent": by.get("agent"), "done": False}
        write_json(p("queue.json"), q)
    if added:
        log("NOTED %s" % ", ".join(added))
    if start:
        spawn_runner()
    return added


def mark_ready(session, agent=None):
    """this editor's turn ended (agent None = main agent). A note is ready once all its editors are done."""
    if not session or not os.path.exists(p("queue.json")):
        return
    k = editor_key(session, agent)
    with FileLock("queue.lock"):
        q = read_json(p("queue.json"), {})
        hit = [r for r, e in q.items() if k in e.get("editors", {}) and not e["editors"][k]["done"]]
        for r in hit:
            q[r]["editors"][k]["done"] = True
        if hit:
            write_json(p("queue.json"), q)
    if hit:
        ready = [r for r in hit if all(ed["done"] for ed in q[r]["editors"].values())]
        log("TURN END %s/%s: %s%s" % (session, agent or "main", ", ".join(hit),
                                      ("; ready: " + ", ".join(ready)) if ready else "; other editors still active"))
        if ready:
            spawn_runner()


def active():
    """the run in progress ({run, notes, pid}) or None"""
    a = read_json(p("active.json"), None)
    if a and pid_alive(a.get("pid")):
        return a
    return None


def is_ready(rel, entry):
    """a noted note is ready when all its editors' turns ended, or its last edit is QUIET_S old"""
    eds = entry.get("editors") or {}
    if eds and all(ed.get("done") for ed in eds.values()):
        return True
    return time.time() - entry.get("last_edit", 0) >= QUIET_S


# ---------- stale-note guard: a note the condenser changed after an agent last saw it must be re-read ----------
STALE_MSG = ("File content has changed since it was last read. This commonly happens when a linter or formatter run via Bash "
             "rewrites the file. Call Read on this file to refresh, then retry the edit.")  # Claude Code's own Write text


def mark_seen(session, agent, rel):
    """an agent read or wrote this note (its content is now in that agent's context)"""
    if not session:
        return
    os.makedirs(p("seen"), exist_ok=True)
    path = p("seen", safe(session) + ".json")
    with FileLock("seen.lock"):
        d = read_json(path, {})
        d.setdefault(safe(agent or "main"), {})[rel] = time.time()
        write_json(path, d)


def mark_condensed(rel):
    """the condenser changed this note"""
    with FileLock("seen.lock"):
        d = read_json(p("condensed.json"), {})
        d[rel] = time.time()
        write_json(p("condensed.json"), d)


def stale(session, agent, rel):
    """True if the condenser changed the note after this agent last read or wrote it"""
    c = read_json(p("condensed.json"), {}).get(rel)
    if not c or not session:
        return False
    s = read_json(p("seen", safe(session) + ".json"), {}).get(safe(agent or "main"), {}).get(rel)
    return s is not None and c > s


def linecheck(note, files):
    """print the non-blank lines of research/<note> at git HEAD that appear in none of the given files (whitespace and
    list markers ignored); exit 1 if any"""
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    def norm(l):
        return re.sub(r"\s+", " ", re.sub(r"^\s*(?:[-*>]|\d+\.)\s*", "", l)).strip()
    r = subprocess.run(["git", "show", "HEAD:research/" + note], cwd=REPO, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode:
        print("not in git HEAD:", note, r.stderr.strip())
        return 2
    have = set()
    for f in files or [note]:
        with open(os.path.join(RESEARCH, f), encoding="utf-8", errors="replace") as fh:
            have.update(norm(l) for l in fh)
    gone = [l.rstrip() for l in r.stdout.splitlines() if norm(l) and norm(l) not in have]
    for l in gone:
        print("MISSING " + l[:300])
    print("linecheck: %d of %d lines of the committed note are in none of %s"
          % (len(gone), sum(1 for l in r.stdout.splitlines() if norm(l)), ", ".join(files or [note])))
    return 1 if gone else 0


# ---------- turn-end check (Stop / SubagentStop hook) ----------
STOP_BLOCK_MAX = 3  # times one turn end is refused for lint errors before the agent is let go anyway


def mark_edited(session, agent, rel):
    """a writer edited this note in its current turn (checked for lint errors when the turn ends)"""
    if not session:
        return
    os.makedirs(p("edited"), exist_ok=True)
    path = p("edited", safe(session) + ".json")
    with FileLock("seen.lock"):
        d = read_json(path, {})
        e = d.setdefault(safe(agent or "main"), {"notes": [], "blocks": 0})
        if rel not in e["notes"]:
            e["notes"].append(rel)
        write_json(path, d)


def turn_edits(session, agent, block=False, clear=False):
    """{"notes": [...], "blocks": n} of this agent's turn; block=True counts one refused turn end, clear=True forgets the turn"""
    if not session:
        return {"notes": [], "blocks": 0}
    path = p("edited", safe(session) + ".json")
    k = safe(agent or "main")
    with FileLock("seen.lock"):
        d = read_json(path, {})
        e = d.get(k, {"notes": [], "blocks": 0})
        if block and k in d:
            d[k]["blocks"] = e["blocks"] = e["blocks"] + 1
        if clear:
            d.pop(k, None)
        if (block or clear) and os.path.exists(path):
            write_json(path, d)
    return e


def busy():
    """a run is active, or a live runner has a ready note queued (it runs before any held edit)"""
    if active():
        return True
    if not pid_alive(runner_pid()):
        return False
    return any(is_ready(r, e) for r, e in read_json(p("queue.json"), {}).items())


def wait_while_active(max_s=HOLD_MAX_S):
    """hold the caller (a writer's Write/Edit under research/) until no run is active and none is ready to start;
    returns seconds held"""
    t0 = time.time()
    while busy() and time.time() - t0 < max_s:
        time.sleep(1)
    return time.time() - t0


def runner_pid():
    try:
        with open(p("runner.lock"), encoding="utf-8") as f:
            return int(f.read().strip() or 0)
    except (OSError, ValueError):
        return 0


def spawn_runner():
    if pid_alive(runner_pid()):
        return
    os.makedirs(STATE_DIR, exist_ok=True)
    out = open(p("runner.out"), "a", encoding="utf-8")
    cmd = [sys.executable, "-I", os.path.abspath(__file__), "run"]
    if os.name == "nt":
        base = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        try:  # leave the hook's job object, so the runner outlives the hook
            subprocess.Popen(cmd, cwd=REPO, stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                             creationflags=base | 0x01000000, close_fds=True)  # CREATE_BREAKAWAY_FROM_JOB
        except OSError:
            subprocess.Popen(cmd, cwd=REPO, stdin=subprocess.DEVNULL, stdout=out, stderr=out, creationflags=base,
                             close_fds=True)
    else:
        subprocess.Popen(cmd, cwd=REPO, stdin=subprocess.DEVNULL, stdout=out, stderr=out, start_new_session=True)


# ---------- runner ----------
def take_runner_lock():
    os.makedirs(STATE_DIR, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(p("runner.lock"), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, str(os.getpid()).encode())
            os.close(fd)
            return True
        except FileExistsError:
            if pid_alive(runner_pid()):
                return False
            try:
                os.remove(p("runner.lock"))
            except OSError:
                return False
    return False


def drop_runner_lock():
    if runner_pid() == os.getpid():
        try:
            os.remove(p("runner.lock"))
        except OSError:
            pass


def agent_settings():
    out = {}
    with open(AGENT_FILE, encoding="utf-8") as f:
        lines = f.read().splitlines()
    for line in lines[1:]:
        if line.strip() == "---":
            break
        k, sep, v = line.partition(":")
        if sep and k.strip() in ("model", "effort"):
            out[k.strip()] = v.strip().strip("'\"")
    return out


def find_claude():
    c = os.environ.get("CLAUDE_BIN")
    if c and os.path.isfile(c):
        return c
    for name in ("claude.exe", "claude"):
        for d in os.environ.get("PATH", "").split(os.pathsep):
            f = os.path.join(d, name)
            if os.path.isfile(f):
                return f
    cands = glob.glob(os.path.join(os.path.expanduser("~"), ".vscode", "extensions", "anthropic.claude-code-*",
                                   "resources", "native-binary", "claude.exe"))
    if cands:
        return max(cands, key=os.path.getmtime)
    raise RuntimeError("claude CLI not found; set CLAUDE_BIN in local.config")


def git_status():
    try:
        r = subprocess.run(["git", "status", "--porcelain"], cwd=REPO, capture_output=True, text=True, timeout=60)
        return set(r.stdout.splitlines())
    except (OSError, subprocess.SubprocessError):
        return set()


def kill_tree(pid):
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.kill(pid, 9)
        except OSError:
            pass


def safe(s):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", str(s))[:80]


def post_reports(rec, origins):
    """write the run's report to the inbox of every agent whose edit queued one of its notes"""
    notes = ", ".join("research/" + r for r in rec["notes"])
    if rec["exit_code"] == 0 and not rec["killed"] and rec["subtype"] == "success":
        head = ("[Condenser report] After your edits of %s the background condenser fixed their size (condensed / "
                "split). Re-read any note below before editing it again. What changed / moved where:" % notes)
        body = rec["report"] or "(the condenser wrote no report; see %s)" % p("runs", rec["run"])
    else:
        head = ("[Condenser report] The background condenser run on %s did not finish (%s); the notes may be partly "
                "changed (check `git diff research/`). Nothing for you to do; it is logged in %s."
                % (notes, rec["killed"] or "exit %s, %s" % (rec["exit_code"], rec["subtype"]), p("condenser.log")))
        body = rec["report"] or ""
    text = head + "\n\n" + body.strip() + "\n"
    for o in origins:
        d = p("inbox", safe(o["session"]))
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "%s__%s.md" % (rec["run"], safe(o.get("agent") or "main"))), "w", encoding="utf-8",
                  newline="\n") as f:
            f.write(text)


def take_reports(session, agent=None):
    """reports waiting for this agent (agent None = the session's main agent), moved to delivered/; '' if none"""
    if not session:
        return ""
    d = p("inbox", safe(session))
    if not os.path.isdir(d):
        return ""
    suffix = "__%s.md" % safe(agent or "main")
    out = []
    for f in sorted(os.listdir(d)):
        if not f.endswith(suffix):
            continue
        src = os.path.join(d, f)
        try:
            with open(src, encoding="utf-8") as fh:
                out.append(fh.read())
            dst = p("delivered", safe(session))
            os.makedirs(dst, exist_ok=True)
            os.replace(src, os.path.join(dst, f))
            log("DELIVERED %s to %s/%s" % (f, session, agent or "main"))
        except OSError:
            continue
    return "\n".join(out)


def readdress_to_main(session, agent):
    """a subagent stopped: its undelivered reports go to its main agent"""
    if not session or not agent:
        return
    d = p("inbox", safe(session))
    if not os.path.isdir(d):
        return
    suffix = "__%s.md" % safe(agent)
    for f in os.listdir(d):
        if f.endswith(suffix):
            try:
                os.replace(os.path.join(d, f), os.path.join(d, f[:-len(suffix)] + "__main.md"))
                log("READDRESSED %s to %s/main" % (f, session))
            except OSError:
                pass


def run_agent(batch, origins=()):
    ts = time.strftime("%Y%m%d_%H%M%S")
    d = p("runs", ts)
    os.makedirs(d, exist_ok=True)
    status = git_status()
    lines = ["These research notes were just edited by other agents. The research lint was run once afterwards; below each "
             "note are its size lines. Fix them following your instructions (.claude/agents/condenser.md). "
             "Today is %s." % time.strftime("%Y-%m-%d"), ""]
    for rel, issues in sorted(batch.items()):
        dirty = any(s[3:].strip().strip('"') == "research/" + rel for s in status)
        lines.append("- research/%s (%d bytes; %s in git)" % (rel, note_size(rel) or 0,
                                                               "uncommitted changes" if dirty else "no uncommitted changes"))
        lines += ["    " + i for i in issues]
    lines += ["", "<Workspace> = %s" % os.environ.get("SN2_WORKSPACE", "(not set)")]
    prompt = "\n".join(lines) + "\n"
    with open(os.path.join(d, "prompt.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write(prompt)

    agent = agent_settings()
    cmd = [find_claude(), "-p", "--agent", "condenser", "--model", agent.get("model", "sonnet"),
           "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits",
           "--allowedTools", "Read", "Grep", "Glob", "Edit", "Write", "Bash(git log:*)", "Bash(git show:*)",
           "Bash(git diff:*)", "Bash(git status:*)", "Bash(python -I src/tools/research_lint.py:*)",
           # read-only helpers for checking that no line was lost (run 20261130_180458 had these refused)
           "Bash(cd:*)", "Bash(grep:*)", "Bash(tr:*)", "Bash(wc:*)", "Bash(diff:*)", "Bash(sort:*)", "Bash(head:*)",
           "Bash(tail:*)", "Bash(cat:*)", "Bash(comm:*)", "Bash(python -I src/tools/condenser.py linecheck:*)",
           "--disallowedTools", "Agent", "Task", "WebFetch", "WebSearch", "NotebookEdit"]
    if agent.get("effort"):
        cmd += ["--effort", agent["effort"]]
    ws = os.environ.get("SN2_WORKSPACE")
    if ws and os.path.isdir(ws):
        cmd += ["--add-dir", ws]
    env = dict(os.environ)
    env.pop("CLAUDECODE", None)
    env["SN2_CONDENSER"] = "1"
    log("RUN %s START %s" % (ts, ", ".join(sorted(batch))))
    stream_path = os.path.join(d, "stream.jsonl")
    with open(stream_path, "w", encoding="utf-8") as so, open(os.path.join(d, "stderr.txt"), "w", encoding="utf-8") as se:
        proc = subprocess.Popen(cmd, cwd=REPO, env=env, stdin=subprocess.PIPE, stdout=so, stderr=se,
                                creationflags=0x08000000 if os.name == "nt" else 0)  # CREATE_NO_WINDOW
        proc.stdin.write(prompt.encode("utf-8"))
        proc.stdin.close()
        t0, last_size, last_change, why = time.time(), -1, time.time(), None
        while proc.poll() is None:
            time.sleep(5)
            sz = os.path.getsize(stream_path)
            if sz != last_size:
                last_size, last_change = sz, time.time()
            if time.time() - t0 > RUN_TIMEOUT_S:
                why = "timeout %d s" % RUN_TIMEOUT_S
            elif time.time() - last_change > STALL_S:
                why = "no output for %d s" % STALL_S
            if why:
                kill_tree(proc.pid)
                proc.wait()
                break
    result, text = {}, ""
    with open(stream_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if ev.get("type") == "result":
                result = ev
            elif ev.get("type") == "assistant":
                for c in (ev.get("message") or {}).get("content") or []:
                    if c.get("type") == "text" and c.get("text", "").strip():
                        text = c["text"]
    changed = sorted(s[3:].strip().strip('"') for s in git_status() - status)
    outside = [c for c in changed if not c.startswith(ALLOWED_OUTSIDE)]
    rec = {"run": ts, "notes": sorted(batch), "exit_code": proc.returncode, "killed": why,
           "seconds": round(time.time() - t0), "cost_usd": result.get("total_cost_usd"),
           "subtype": result.get("subtype"), "permission_denials": result.get("permission_denials"),
           "changed": changed, "changed_outside_allowed": outside, "report": result.get("result") or text}
    write_json(os.path.join(d, "result.json"), rec)
    post_reports(rec, origins)
    log("RUN %s END exit=%s%s %ds $%s changed=%d%s" % (
        ts, proc.returncode, " KILLED (%s)" % why if why else "", rec["seconds"], rec["cost_usd"], len(changed),
        " OUTSIDE-ALLOWED: %s" % ", ".join(outside) if outside else ""))
    with FileLock("state.lock"):
        state = read_json(p("state.json"), {})
        for rel in batch:
            state[rel] = {"size": note_size(rel) or 0, "at": now(), "run": ts}
        write_json(p("state.json"), state)


def run():
    while True:
        if not take_runner_lock():
            return 0
        try:
            while True:
                q = read_json(p("queue.json"), {})
                if not q:
                    break

                if not any(is_ready(r, e) for r, e in q.items()):
                    time.sleep(2)
                    continue
                # active before the batch leaves the queue: held edits must not slip in between two runs
                write_json(p("active.json"), {"notes": [], "pid": os.getpid(), "started": now()})
                with FileLock("queue.lock"):
                    q = read_json(p("queue.json"), {})
                    take = {r: e for r, e in q.items() if is_ready(r, e)}
                    write_json(p("queue.json"), {r: e for r, e in q.items() if r not in take})
                q = take
                lines, state = lint_lines(), read_json(p("state.json"), {})
                batch = {}
                for r in q:
                    found = issues_for(r, lines, state)
                    if found:
                        batch[r] = found
                if not batch:
                    log("SKIP %s (lint: nothing to fix)" % ", ".join(sorted(q)))
                    try:
                        os.remove(p("active.json"))
                    except OSError:
                        pass
                    continue
                origins = []
                for r in batch:
                    for ed in (q[r].get("editors") or {}).values():
                        o = {"session": ed["session"], "agent": ed["agent"]}
                        if o not in origins:
                            origins.append(o)
                # baseline: errors present before the run; the condenser's turn-end check only holds it to new ones
                write_json(p("active.json"), {"notes": sorted(batch), "pid": os.getpid(), "started": now(),
                                              "baseline": [l for l in lines if l.startswith("ERROR ")]})
                try:
                    run_agent(batch, origins)
                except Exception as e:  # keep the runner alive; the notes can be re-queued
                    log("RUN FAILED %s: %r" % (", ".join(sorted(batch)), e))
                finally:
                    try:
                        os.remove(p("active.json"))
                    except OSError:
                        pass
        finally:
            drop_runner_lock()
        if not read_json(p("queue.json"), {}):  # a hook may have queued while the lock was being dropped
            return 0


def status():
    print("state dir:", STATE_DIR)
    pid = runner_pid()
    print("runner:", "pid %d (%s)" % (pid, "alive" if pid_alive(pid) else "dead") if pid else "not running")
    print("active run:", json.dumps(active()))
    print("queue:", json.dumps(read_json(p("queue.json"), {}), indent=1))
    try:
        with open(p("condenser.log"), encoding="utf-8") as f:
            print("last log lines:\n" + "".join(f.readlines()[-10:]))
    except OSError:
        pass


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, args = argv[0], argv[1:]
    if cmd == "queue":
        print("queued:", ", ".join(queue(args)) or "(nothing new)")
    elif cmd == "all":
        rels = set(SIZE_RE.match(l).group(1) for l in lint_lines() if is_size_line(l))
        print("noted:", ", ".join(queue(sorted(rels))) or "(nothing new)")
    elif cmd == "run":
        return run()
    elif cmd == "status":
        status()
    elif cmd == "linecheck":
        return linecheck(args[0], args[1:])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
