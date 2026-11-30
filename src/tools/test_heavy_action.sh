#!/usr/bin/env bash
# Automated tests for heavy_action.sh (+ heavy_lock.sh, heavy_enter.sh, ue_run.py lock access). Scratch lock dir and fake heavy processes
# (renamed copies of ping.exe: sn2testheavy.exe = "game", sn2testeditor.exe = "editor"); the real lock, game and editor are never touched.
# Takes ~4 min.   bash src/tools/test_heavy_action.sh [dir holding heavy_action.sh heavy_lock.sh heavy_enter.sh]   (default: this folder)
SRC="${1:-$(cd "$(dirname "$0")" && pwd)}"
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
T="$(mktemp -d)"
mkdir -p "$T/src/tools" "$T/src/modkit/tools" "$T/ws" "$T/game"
cp "$SRC/heavy_action.sh" "$SRC/heavy_lock.sh" "$SRC/heavy_enter.sh" "$T/src/tools/"
cp "$REPO/src/tools/sn2_env.sh" "$T/src/tools/"
cp "$REPO/src/modkit/tools/ue_run.py" "$T/src/modkit/tools/"
: > "$T/local.config"
export SN2_GAME_DIR="$T/game" SN2_WORKSPACE="$T/ws" SN2_LOCK_DIR="$T/locks" SN2_MODKIT_DIR="$T/modkit"
export SN2_HEAVY_PROCS="sn2testheavy sn2testeditor" SN2_HEAVY_DOTNET="sn2nomatchxyz" SN2_ADOPT_EDITOR="sn2testeditor"
export SN2_LOCK_IDLE=30 SN2_LOCK_POLL=1 SN2_LOCK_QTTL=5
export SN2_ACTION_POLL=1 SN2_ACTION_SCAN=2 SN2_ACTION_RENEW=5 SN2_ACTION_APPEAR=20
export SN2_ACTION_EDITOR_RE='^sn2testeditor\.exe ' SN2_ACTION_EDITOR_IDLE=6 SN2_EDITOR_QUIT_MAX=20
export SN2_EDITOR_QUIT_CMD='touch "$SN2_WORKSPACE/quit_called"; taskkill //F //IM sn2testeditor.exe'
unset CLAUDE_PID SN2_LOCK_OWNER SN2_LOCK_OWNER_PID SN2_HEAVY_ACTION SN2_LOCK_DIRECT
PING_EXE="$(command -v ping || echo /c/Windows/System32/PING.EXE)"
FAKE="$T/sn2testheavy.exe"; cp "$PING_EXE" "$FAKE"
FED="$T/sn2testeditor.exe"; cp "$PING_EXE" "$FED"
HAS="$T/src/tools/heavy_action.sh"; HLS="$T/src/tools/heavy_lock.sh"
STARTF="'$FAKE' -t localhost >/dev/null 2>&1 &"     # a step that leaves a fake game running
STARTE="'$FED' -t localhost >/dev/null 2>&1 &"      # ... a fake editor
PASS=0; FAILN=0
ok()  { PASS=$((PASS+1)); echo "PASS  $1"; }
bad() { FAILN=$((FAILN+1)); echo "FAIL  $1"; }
check() { local name="$1"; shift; if "$@"; then ok "$name"; else bad "$name"; fi; }
HA() { OUT="$(bash "$HAS" "$@" 2>&1)"; RC=$?; }
expect() { if [ "$RC" = "$2" ]; then ok "$1"; else bad "$1 (rc=$RC want $2) :: $(echo "$OUT" | tail -4)"; fi; }
held() { bash "$HLS" status 2>/dev/null | grep -q 'verdict: HELD'; }
free() { bash "$HLS" status 2>/dev/null | grep -q 'verdict: FREE'; }
alive() { tasklist //FI "IMAGENAME eq $1" //NH 2>/dev/null | grep -qi "$1"; }
gone() { ! alive "$1"; }
dump() { echo "  -- action log $1:"; sed 's/^/  | /' "$SN2_LOCK_DIR/actions/$1.log" 2>/dev/null | tail -15; echo "  -- history:"; sed 's/^/  | /' "$SN2_LOCK_DIR/history.log" 2>/dev/null | tail -6; }   # failure context
until_() { local s="$1" i; shift; for i in $(seq 1 "$s"); do "$@" && return 0; sleep 1; done; return 1; }
killfakes() { taskkill //F //IM sn2testheavy.exe >/dev/null 2>&1; taskkill //F //IM sn2testeditor.exe >/dev/null 2>&1; sleep 1; }
reset() { killfakes; rm -rf "$SN2_LOCK_DIR"; }
session() { "$PING_EXE" -t localhost >/dev/null 2>&1 & echo "$(cat /proc/$!/winpid) $!"; }   # live non-heavy stand-in for a claude.exe
cleanup() { killfakes; jobs -p | xargs -r kill 2>/dev/null; rm -rf "$T"; }
trap cleanup EXIT
echo "== code under test: $SRC  (scratch $T)"

echo "== usage and refusals"
reset
HA --what game -- 'true';                               expect "1 no --timeout -> 8" 8
HA --what game --timeout 60;                            expect "1b no steps -> 2" 2
HA --timeout 60 -- 'true';                              expect "1c no --what -> 2" 2
OUT="$(SN2_LOCK_OWNER=someone bash "$HLS" acquire game 2>&1)"; RC=$?
expect "2 direct acquire by a non-action owner is refused (rc 7)" 7
OUT="$(SN2_LOCK_DIRECT=1 SN2_LOCK_OWNER=someone bash "$HLS" acquire game 2>&1)"; RC=$?
expect "2b SN2_LOCK_DIRECT=1 is no bypass (7)" 7
OUT="$(bash "$HLS" hold 2>&1)"; RC=$?
expect "2c heavy_lock.sh hold no longer exists (2)" 2

echo "== steps run in order, lock released afterwards"
reset
HA --what game --timeout 60 -- 'echo one-$SN2_HEAVY_ACTION' 'bash "$SN2_LOCK_DIR/../src/tools/heavy_lock.sh" check 2>/dev/null; echo two-held-$?'
expect "3 two steps rc 0" 0
echo "$OUT" | grep -q 'one-game-' && echo "$OUT" | grep -q 'two-held-0' && ok "3b steps ran in order with the action identity" || bad "3b :: $OUT"
check "3c lock free after the action" free
grep -q 'RELEASE owner=action:game-' "$SN2_LOCK_DIR/history.log" && ok "3d release logged for the action owner" || bad "3d"
HA --what game --timeout 60 -- 'exit 3' 'echo SHOULD_NOT_RUN'
expect "4 first failing step stops the action, rc = its rc" 3
echo "$OUT" | grep -qx SHOULD_NOT_RUN && bad "4b later step ran" || ok "4b later step skipped"
HA --what game --timeout 60 --keep-going -- 'exit 3' 'echo RAN_ANYWAY'
expect "5 --keep-going: rc of the failing step" 3
echo "$OUT" | grep -q RAN_ANYWAY && ok "5b --keep-going ran the next step" || bad "5b"

echo "== busy, queue, cancel while queued"
reset
bash "$HAS" --what game --timeout 60 -- 'sleep 8' > "$T/a.out" 2>&1 & A=$!
until_ 10 held
HA --what game --timeout 60 -- 'echo B';                expect "6 second action refused while the first holds (rc 4)" 4
HA --what game --timeout 60 --busy-exit 2 -- 'echo B';  expect "6b --busy-exit 2" 2
HA --what game --timeout 60 --wait 30 -- 'echo B-RAN';  expect "7 queued action runs after the first ends" 0
echo "$OUT" | grep -q B-RAN && ok "7b queued action ran its step" || bad "7b"
wait $A
bash "$HAS" --what game --timeout 60 -- 'sleep 10' > "$T/a.out" 2>&1 & A=$!
until_ 10 held
bash "$HAS" --what game --timeout 60 --wait 60 --id qB -- 'echo SHOULD_NOT_RUN' > "$T/b.out" 2>&1 & B=$!
until_ 10 test -d "$SN2_LOCK_DIR/actions/qB"; sleep 2
HA end --id qB;                                          expect "8 end of a queued action accepted" 0
wait $B; RC=$?; OUT="$(cat "$T/b.out")";                expect "8b queued action ends NOT_STARTED rc 130" 130
wait $A

echo "== wait phase: the lock lives as long as what the steps started"
reset
HA --what game --timeout 60 --detach --id w1 -- "$STARTF"
expect "9 --detach returns after the steps (rc 0)" 0
held && ok "9b lock HELD while the launched game runs" || { bad "9b lock HELD while the launched game runs"; dump w1; }
check "9c status shows the action phase" bash -c "bash '$HLS' status | grep -q 'action: id=w1 phase=wait'"
sleep 3; check "9d still held 3 s later" held
taskkill //F //IM sn2testheavy.exe >/dev/null 2>&1
check "9e lock freed after the game exits" until_ 15 free
reset
HA --what game --timeout 60 --detach --id w2 -- "$STARTF"
HA end --id w2 --wait 30;                                expect "10 end in the wait phase" 0
check "10b end closed the game" gone sn2testheavy.exe
check "10c lock free after end" free
reset
HA --what game --timeout 60 --then close -- "$STARTF"
expect "11 --then close rc 0" 0
check "11b --then close closed the game" until_ 5 gone sn2testheavy.exe
check "11c lock free" free

echo "== claim timeout, session death, idle"
reset
T0=$(date +%s); HA --what game --timeout 6 -- 'sleep 60'; T1=$(date +%s)
expect "12 claim timeout during a step -> 124" 124
[ $((T1 - T0)) -lt 25 ] && ok "12b ended within the timeout margin ($((T1 - T0)) s)" || bad "12b took $((T1 - T0)) s"
check "12c lock free after timeout" free
HA --what game --timeout 8 --detach --id to2 -- "$STARTF"
check "13 claim timeout in the wait phase frees the lock" until_ 25 free
check "13b ... and closed the game" gone sn2testheavy.exe
reset
read -r SW SP < <(session)
CLAUDE_PID=$SW bash "$HAS" --what game --timeout 120 --detach --id sd -- "$STARTF" >/dev/null 2>&1
check "14 action of a live session holds" held
kill "$SP" 2>/dev/null; taskkill //F //PID "$SW" >/dev/null 2>&1
check "14b session gone -> lock freed" until_ 25 free
check "14c ... and the game closed" gone sn2testheavy.exe
reset
HA --what game --timeout 120 --idle 5 --detach --id id1 -- "$STARTF"
bash "$HAS" attach --id id1 -- sleep 9 & AT=$!
sleep 8; check "15 an attached command keeps the idle timer from firing" held
wait $AT
check "15b idle after the attached command ended -> closed + freed" until_ 20 free
check "15c ... game closed" gone sn2testheavy.exe

echo "== editor: idle default, quit command, ue_run.py access"
reset; rm -f "$SN2_WORKSPACE/quit_called"
read -r SA SAP < <(session); read -r SW SP < <(session)    # the action's session and another session
OUT="$(CLAUDE_PID=$SA bash "$HAS" --what editor --timeout 120 --detach --id ed -- "$STARTE" 2>&1)"
check "16 editor action holds" held
OUT="$(CLAUDE_PID=$SA python -I "$T/src/modkit/tools/ue_run.py" -c "print(1)" 2>&1)"; RC=$?
echo "$OUT" | grep -q "HEAVY LOCK NOT HELD" && bad "17 ue_run.py from the same session refused :: $OUT" || ok "17 ue_run.py auto-attaches to the session's editor action (rc $RC; the editor client import is expected to fail here)"
OUT="$(CLAUDE_PID=$SW python -I "$T/src/modkit/tools/ue_run.py" -c "print(1)" 2>&1)"; RC=$?
[ "$RC" = 5 ] && ok "17b ue_run.py from another session refused (rc 5)" || bad "17b rc=$RC :: $OUT"
OUT="$(CLAUDE_PID=$SW bash "$HAS" attach -- echo hi 2>&1)"; RC=$?
expect "17c attach from another session refused (rc 5)" 5
OUT="$(CLAUDE_PID=$SA bash "$HAS" attach -- echo hi 2>&1)"; RC=$?
expect "17d attach from the action's own session runs" 0
check "18 open editor with no use for the default idle (6 s) -> closed + freed" until_ 25 free
[ -f "$SN2_WORKSPACE/quit_called" ] && ok "18b the editor was asked to quit first" || bad "18b quit command not called"
kill "$SAP" "$SP" 2>/dev/null; taskkill //F //PID "$SA" >/dev/null 2>&1; taskkill //F //PID "$SW" >/dev/null 2>&1
reset
OUT="$(python -I "$T/src/modkit/tools/ue_run.py" -c "print(1)" 2>&1)"; RC=$?
expect "19 ue_run.py with no action -> 5" 5
HA --what editor --timeout 60 -- 'python -I "$SN2_LOCK_DIR/../src/modkit/tools/ue_run.py" -c "print(1)" 2>&1 | grep -c "HEAVY LOCK NOT HELD"; exit 0'
echo "$OUT" | grep -q '^0$' && ok "19b ue_run.py inside a step is allowed" || bad "19b :: $OUT"

echo "== killed wrapper: next acquirer closes what it left"
reset
HA --what game --timeout 120 --detach --id kw -- "$STARTF"
WP="$(sed -n 's/^wrapper_pid=//p' "$SN2_LOCK_DIR/actions/kw/info" | tr -d '\r')"
sleep 3   # let it record the game in owned
taskkill //F //PID "$WP" >/dev/null 2>&1; sleep 2
alive sn2testheavy.exe && ok "20 the fake game survives its killed wrapper" || { bad "20 the fake game survives its killed wrapper"; dump kw; }
HA --what game --timeout 60 -- 'echo NEXT'
expect "20b next action gets the lock" 0
check "20c ... after closing the dead action's game" gone sn2testheavy.exe
grep -q 'REAP owner=action:game-' "$SN2_LOCK_DIR/history.log" && ok "20d REAP logged" || bad "20d :: $(tail -3 "$SN2_LOCK_DIR/history.log")"

echo "== launcher declares its process (heavy_expect)"
reset
HA --what game --timeout 60 --detach --id ex -- ". '$T/src/tools/heavy_enter.sh'; heavy_expect '^sn2testheavy'; ( sleep 4; '$FAKE' -t localhost >/dev/null 2>&1 ) &"
expect "21 launcher step returns before its process exists" 0
check "21b the action holds until the process appears and while it runs" bash -c "sleep 7; bash '$HLS' status | grep -q 'verdict: HELD'"
killfakes; check "21c freed after it exits" until_ 15 free

echo "== tools wrap themselves (heavy_enter)"
reset
cat > "$T/src/tools/tool.sh" <<'EOF'
#!/usr/bin/env bash
. "$(dirname "$0")/sn2_env.sh" 2>/dev/null
ORIG=("$@")
. "$(dirname "$0")/heavy_enter.sh"
heavy_enter --what game --wait 0 --busy-exit 4 --timeout 60 --then close --note "tool" -- "$0" "${ORIG[@]}"
echo "INSIDE action=${SN2_HEAVY_ACTION:-none} args=[$1] [$2]"
EOF
OUT="$(bash "$T/src/tools/tool.sh" "a b" 'c$d' 2>&1)"; RC=$?
expect "22 direct tool call wraps itself and succeeds" 0
echo "$OUT" | grep -q 'INSIDE action=game-.* args=\[a b\] \[c\$d\]' && ok "22b ran inside an action with its arguments intact" || bad "22b :: $OUT"
check "22c lock free afterwards" free
bash "$HAS" --what game --timeout 60 -- 'sleep 6' >/dev/null 2>&1 & A=$!
until_ 10 held
OUT="$(bash "$T/src/tools/tool.sh" x 2>&1)"; RC=$?; expect "23 tool while another action holds -> its busy code 4" 4
wait $A
mkdir -p "$SN2_LOCK_DIR"; printf 'owner=legacy
owner_pid=
what=game
note=
since=%s
seen=0
renewed=%s
' "$(date +%s)" "$(date +%s)" > "$SN2_LOCK_DIR/heavy.info"
OUT="$(SN2_LOCK_OWNER=legacy bash "$T/src/tools/tool.sh" x 2>&1)"; RC=$?
expect "24 an old non-action holder entry gets no inline run: the tool wraps itself and is busy (4)" 4
echo "$OUT" | grep -q 'INSIDE' && bad "24b ran :: $OUT" || ok "24b did not run"
rm -f "$SN2_LOCK_DIR/heavy.info"


echo "== heavy work started from inside an action (tool or nested heavy_action) runs inline under the parent's lock"
reset
HA --what game --timeout 60 --id outer -- "bash '$T/src/tools/tool.sh' x"
expect "25 a tool as a step of an action" 0
echo "$OUT" | grep -q 'INSIDE action=outer ' && ok "25b the tool ran inside the outer action (no second action)" || bad "25b :: $OUT"
ts=$(date +%s)
HA --what game --timeout 60 --id outer -- "bash '$HAS' --what game --wait 30 --timeout 60 -- 'echo inner-\$SN2_HEAVY_ACTION' 'bash \"\$SN2_LOCK_DIR/../src/tools/heavy_lock.sh\" check; echo inner-held-\$?'"
expect "26 nested heavy_action with --wait does not deadlock behind its parent" 0
[ $(( $(date +%s) - ts )) -lt 20 ] && ok "26b ... and does not wait for its --wait" || bad "26b took $(( $(date +%s) - ts )) s"
echo "$OUT" | grep -qx '.*inner-outer' && echo "$OUT" | grep -q 'inner-held-0' && ok "26c nested steps ran in order inside the parent's lock" || bad "26c :: $OUT"
check "26d lock free afterwards" free
HA --what game --timeout 60 --id outer -- "bash '$HAS' --what game --timeout 60 -- 'exit 5' 'echo never-run'" 'echo outer-step-2'
expect "27 a failing nested step fails the parent step (rc 5)" 5
echo "$OUT" | grep -qxE 'never-run|outer-step-2' && bad "27b later steps ran :: $OUT" || ok "27b later nested and outer steps skipped"
HA --what game --timeout 60 --id outer -- "bash '$HAS' --what game --timeout 2 -- 'sleep 30'"
expect "28 nested --timeout bounds the nested steps (124)" 124
echo "$OUT" | grep -q 'nested --timeout 2s reached' && ok "28b reported as the nested timeout" || bad "28b :: $OUT"
check "28c lock free afterwards" free
HA --what game --timeout 60 --then close --id outer -- "bash '$HAS' --what game --timeout 60 --detach -- \"$STARTF\""
expect "29 nested --detach launcher returns" 0
check "29b the game it started belongs to the parent and was closed with it" until_ 10 gone sn2testheavy.exe
check "29c lock free" free
OUT="$(SN2_HEAVY_ACTION=ghost SN2_LOCK_OWNER=action:ghost bash "$HAS" --what game --timeout 60 -- 'echo ran' 2>&1)"; RC=$?
expect "30 nested call whose parent no longer holds the lock -> busy 4" 4
echo "$OUT" | grep -q '^ran' && bad "30b ran without the lock" || ok "30b did not run"

echo "== process list without answer right after the steps (tasklist fails under load)"
reset
touch "$T/pidsfail"
SN2_TEST_PIDS_FAIL="$T/pidsfail" bash "$HAS" --what game --timeout 60 --detach --id nf -- "$STARTF" > "$T/nf.out" 2>&1 & NF=$!
sleep 7; rm -f "$T/pidsfail"; wait $NF
held && ok "31 unanswered scans do not end the action: lock HELD while the game runs" || { bad "31 unanswered scans ended the action"; dump nf; }
grep -q '^phase=wait' "$SN2_LOCK_DIR/actions/nf/info" && ok "31b action in its wait phase" || bad "31b :: $(cat "$SN2_LOCK_DIR/actions/nf/info" 2>&1 | tr '\n' ' ')"
taskkill //F //IM sn2testheavy.exe >/dev/null 2>&1
check "31c lock freed after the game exits" until_ 15 free

echo
echo "RESULT: $PASS passed, $FAILN failed"
[ "$FAILN" = 0 ]
