#!/usr/bin/env bash
# Open the modkit editor (via Launch-Editor.cmd) inside a heavy action (src/tools/heavy_action.sh), so parallel sessions never run the
# editor next to the game or a cook. The .cmd stays for double-clicking by hand (the lock sees that editor as an unowned heavy process).
# Usage: bash src/modkit/tools/launch_editor.sh [editor args...]
#   Direct call: wraps itself in a DETACHED action (kind editor; tries the lock once, SN2_LOCK_WAIT=<s> queues, exit 4 if not granted)
#   and returns once the editor process exists. The action keeps the lock while the editor runs; ue_run.py calls from this Claude session
#   attach to it by themselves. It ends when the editor exits, after 20 min without ue_run.py calls (SN2_ACTION_EDITOR_IDLE), at the claim
#   timeout (SN2_ACTION_TIMEOUT, default 8 h), or on `bash src/tools/heavy_action.sh end` - each time closing the editor (quit_editor first).
#   As a step of your own action: heavy_action.sh --what editor ... -- 'bash src/modkit/tools/launch_editor.sh' 'python -I src/modkit/tools/ue_run.py --wait 1500 <script>' ...
. "$(dirname "$0")/../../tools/sn2_env.sh"
. "$SN2_REPO/src/tools/heavy_enter.sh"
heavy_enter --what editor --wait "${SN2_LOCK_WAIT:-0}" --busy-exit 4 --timeout "${SN2_ACTION_TIMEOUT:-28800}" --then wait --detach --note "modkit editor" -- "$0" "$@"
heavy_expect '^UnrealEditor\.exe '
if tasklist 2>/dev/null | grep -qi "^UnrealEditor.exe"; then echo "editor already open - not starting a second one (the action adopts it)"; exit 0; fi
CMDFILE="$(cygpath -w "$SN2_REPO/src/modkit/Launch-Editor.cmd")"
powershell -NoProfile -c "& '$CMDFILE' $*"
echo "editor starting (first load takes minutes); ue_run.py answers once it is up (ue_run.py --wait <s> retries until then)"
