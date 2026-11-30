#!/usr/bin/env python
"""Claude Code hooks for research/ notes: lint feedback, noting edits for the condenser, holding edits during its runs,
report delivery.

Wired in .claude/settings.json. Reads the hook JSON on stdin. Modes (argv[1]):
  pre      PreToolUse on Write/Edit/MultiEdit: while a condenser run is active, holds an edit under research/ until the run
           ends (the edit waits; the agent sees only a slow write). Then, if the condenser changed the note after this agent
           last read or wrote it, the edit is denied with Claude Code's own "content has changed since it was last read"
           text (condenser.STALE_MSG), so the agent re-reads, as with any file changed under it. Not in the condenser's session.
  post     PostToolUse, every tool.
           - Read/Write/Edit under research/: records that this agent saw the note (or, in the condenser, that it changed it).
           - Write/Edit/MultiEdit under research/ in a writer session: runs research_lint.py at once and returns its
             non-size lines in or pointing at the note (broken links, README listing, OPEN tags...) to the writer (exit 2);
             size lines are not shown. The note is also noted for the condenser (condenser.queue, tagged with this session /
             agent as an editor), which lints once more when it triggers and fixes size only.
             Condenser session (env SN2_CONDENSER=1): all errors and warnings for the edited note go back to the condenser
             (exit 2); nothing is noted.
           - Then delivers any finished condenser report addressed to this agent (additionalContext).
  prompt   UserPromptSubmit: delivers reports addressed to the main agent of this session.
  stop     Stop: first, if notes the main agent edited this turn still have non-size lint ERRORs, the turn end is refused
           ({"decision": "block"}) with the errors (user, 2026-11-30); after condenser.STOP_BLOCK_MAX refusals it is let
           go (logged). Otherwise the turn ended (condenser.mark_ready).
           In the condenser session: refused while its notes have size ERRORs (way out: the OVERSIZE label) or errors
           that were not there when its run started; nothing else.
           A note triggers when all its editors' turns have ended, or its last edit is 30 s old.
  substop  SubagentStop: same for that subagent; its undelivered reports are re-addressed to the main agent.
"""
import json
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
REPO = os.path.normcase(os.path.abspath(os.path.join(HERE, "..", "..")))
RESEARCH = os.path.join(REPO, "research")
EDIT_TOOLS = ("Write", "Edit", "MultiEdit")
SEEN_TOOLS = ("Read",) + EDIT_TOOLS
IN_CONDENSER = os.environ.get("SN2_CONDENSER") == "1"


def edited_note(data, tools=EDIT_TOOLS):
    """research-relative path of the note this tool call writes (or, with tools=SEEN_TOOLS, reads or writes), else None"""
    if data.get("tool_name") not in tools:
        return None
    ti = data.get("tool_input") or {}
    tr = data.get("tool_response") or {}
    path = ti.get("file_path") or (tr.get("filePath") if isinstance(tr, dict) else None)
    if not path:
        return None
    m = re.match(r"^/([a-zA-Z])/(.*)$", path)  # Git Bash form /c/Users/... -> C:/Users/...
    if m and os.name == "nt":
        path = m.group(1) + ":/" + m.group(2)
    full = os.path.normcase(os.path.abspath(path))
    if not full.startswith(RESEARCH + os.sep):
        return None
    return full[len(RESEARCH) + 1:].replace(os.sep, "/")


def lint_feedback(rel, writer):
    """lint right after an edit; returns (feedback lines, exit code). writer=True: size lines left out (condenser's job)"""
    p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "research_lint.py")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = p.stdout.splitlines()
    if not any(l.startswith("research_lint: ") for l in lines):
        return ["research_lint failed to run:", p.stdout[-2000:] + p.stderr[-2000:]], 2
    hits = [l for l in lines if l.startswith(("ERROR ", "WARN ")) and rel.lower() in l.lower()]
    if writer:
        import condenser
        hits = [l for l in hits if not condenser.is_size_line(l)]
    if not hits:
        return [], 0
    if writer:
        return ["research_lint after your edit of research/%s: fix these now (size is not yours; the condenser does it):"
                % rel] + hits, 2
    return ["research_lint after editing research/%s:" % rel] + hits, 2


def note_edit(data, rel):
    """writer session: note the note for the condenser (which lints once more when it triggers, for size)"""
    import condenser
    try:
        condenser.queue([rel], by={"session": data.get("session_id"), "agent": data.get("agent_id")})
    except Exception as e:  # never bother the writer with the condenser's problems; log them
        try:
            condenser.log("NOTE FAILED %s: %r" % (rel, e))
        except Exception:
            pass


WRITER_HELP = "Fix each one now; you know what the edit meant (size is not yours: the condenser does it)."
CONDENSER_HELP = ("Size errors: condense and split further (your Procedure steps 1-2). Only if steps 1-2 truly find no further "
                  "split, add the OVERSIZE label (Procedure step 5): it is your way out, the lint then reports the note as a "
                  "warning. Other errors: fix them (your section \"Lint errors\").")


def unnumbered(line):
    return re.sub(r":\d+:", ":", line)


def turn_end_errors(session, agent):
    """Stop / SubagentStop: block text if this agent's notes still have lint errors, else "" (and the turn's record is cleared).
    Writer: non-size ERRORs naming the notes it edited this turn (notes an active condenser run holds are skipped).
    Condenser (IN_CONDENSER): size ERRORs of its batch notes and of the notes it wrote (escape: the OVERSIZE label), plus
    other ERRORs naming them that were not there when the run started (active.json "baseline").
    Gives up after condenser.STOP_BLOCK_MAX refusals in one turn (logged), so a turn can always end."""
    import condenser
    e = condenser.turn_edits(session, agent)
    act = condenser.read_json(condenser.p("active.json"), None) or {}
    notes = list(e["notes"])
    if IN_CONDENSER:
        notes += [n for n in act.get("notes") or [] if n not in notes]
    if not notes:
        return ""
    p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "research_lint.py")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    errs = [l for l in p.stdout.splitlines() if l.startswith("ERROR ") and any(n in l for n in notes)]
    if IN_CONDENSER:
        base = set(unnumbered(l) for l in act.get("baseline") or [])
        hits = [l for l in errs if condenser.is_size_line(l) or unnumbered(l) not in base]
        help_text = CONDENSER_HELP
    else:
        held = (act.get("notes") or []) if condenser.active() else []  # a running condenser may have them half-moved
        hits = [l for l in errs if not condenser.is_size_line(l) and not any(b in l for b in held)]
        help_text = WRITER_HELP
    who = "%s/%s%s" % (session, agent or "main", " (condenser)" if IN_CONDENSER else "")
    if hits and e["blocks"] < condenser.STOP_BLOCK_MAX:
        if not e["notes"]:  # condenser that edited nothing: create the record so the refusals are counted
            condenser.mark_edited(session, agent, notes[0])
        condenser.turn_edits(session, agent, block=True)
        condenser.log("STOP BLOCKED %s (%d/%d): %d lint errors" % (who, e["blocks"] + 1, condenser.STOP_BLOCK_MAX, len(hits)))
        return ("Not done yet: research notes you worked on still have lint errors.\n" + "\n".join(hits) + "\n" + help_text)
    if hits:
        condenser.log("STOP LET GO %s after %d refusals; still %d lint errors: %s"
                      % (who, e["blocks"], len(hits), " | ".join(hits)[:600]))
    condenser.turn_edits(session, agent, clear=True)
    return ""


def emit_context(event, text):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": text}}))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "post"
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    if os.environ.get("SN2_HOOK_DEBUG"):  # test aid: append every hook input to this file
        with open(os.environ["SN2_HOOK_DEBUG"], "a", encoding="utf-8") as f:
            f.write(json.dumps({"mode": mode, "keys": sorted(data), "session_id": data.get("session_id"),
                                "agent_id": data.get("agent_id"), "agent_type": data.get("agent_type"),
                                "tool_name": data.get("tool_name")}) + "\n")
    if IN_CONDENSER and mode in ("pre", "substop"):
        return 0
    if IN_CONDENSER and mode == "stop":
        reason = turn_end_errors(data.get("session_id"), None)
        if reason:
            print(json.dumps({"decision": "block", "reason": reason}))
        return 0
    if mode == "pre":
        if edited_note(data):
            import condenser
            rel = edited_note(data)
            held = condenser.wait_while_active()
            if held > 1:
                condenser.log("HELD %s of %s for %.0f s" % (data.get("tool_name"), rel, held))
            if condenser.stale(data.get("session_id"), data.get("agent_id"), rel):
                condenser.log("STALE %s of %s denied (condenser changed it after %s/%s last saw it)"
                              % (data.get("tool_name"), rel, data.get("session_id"), data.get("agent_id") or "main"))
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                         "permissionDecisionReason": condenser.STALE_MSG}}))
        return 0
    if mode in ("stop", "substop"):
        import condenser
        agent = data.get("agent_id") if mode == "substop" else None
        reason = turn_end_errors(data.get("session_id"), agent)
        if reason:
            print(json.dumps({"decision": "block", "reason": reason}))
            return 0
        if mode == "substop":
            condenser.readdress_to_main(data.get("session_id"), agent)
        condenser.mark_ready(data.get("session_id"), agent)
        return 0
    feedback, code = [], 0
    if mode == "post":
        seen = edited_note(data, SEEN_TOOLS)
        if seen:
            import condenser
            if IN_CONDENSER:
                if data.get("tool_name") in EDIT_TOOLS:
                    condenser.mark_condensed(seen)
                    condenser.mark_edited(data.get("session_id"), None, seen)
            else:
                condenser.mark_seen(data.get("session_id"), data.get("agent_id"), seen)
        rel = edited_note(data)
        if rel and not IN_CONDENSER:
            note_edit(data, rel)
            import condenser
            condenser.mark_edited(data.get("session_id"), data.get("agent_id"), rel)
        if rel:
            feedback, code = lint_feedback(rel, writer=not IN_CONDENSER)
    reports = ""
    if not IN_CONDENSER:
        import condenser
        agent = data.get("agent_id") if mode == "post" else None
        reports = condenser.take_reports(data.get("session_id"), agent)
    if code:
        sys.stderr.write("\n".join(feedback) + "\n" + (("\n" + reports) if reports else ""))
        return code
    if reports:
        emit_context("UserPromptSubmit" if mode == "prompt" else "PostToolUse", reports)
    return 0


if __name__ == "__main__":
    sys.exit(main())
