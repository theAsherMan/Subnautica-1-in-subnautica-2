# Sourced by every tool that starts or touches a heavy job (game, editor, cook, SN1). Not run on its own.
#   heavy_enter [heavy_action.sh run options...] -- "$0" "${original args[@]}"
# Inside a heavy action (or for an owner that already holds the lock) it returns and the tool carries on.
# Called directly by a session, it replaces the tool with a one-step heavy action that runs the same command line:
#   exec bash src/tools/heavy_action.sh run <options> -- 'bash <tool> <args>'
# so every direct call still declares its heavy work up front and can never leave the lock held. See research/process/heavy_lock.md.
_HE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
heavy_enter() {
  local opts=() busy=4 i self
  while [ $# -gt 0 ] && [ "$1" != -- ]; do opts+=("$1"); shift; done
  [ "${1:-}" = -- ] && shift
  bash "$_HE_DIR/heavy_lock.sh" check && return 0
  for ((i = 0; i < ${#opts[@]}; i++)); do [ "${opts[i]}" = --busy-exit ] && busy="${opts[i + 1]}"; done
  if [ -n "${SN2_HEAVY_ACTION:-}" ]; then echo "REFUSED: heavy action $SN2_HEAVY_ACTION no longer holds the heavy lock"; exit "$busy"; fi
  self="$1"; shift
  self="$(cd "$(dirname "$self")" && pwd)/$(basename "$self")"
  exec bash "$_HE_DIR/heavy_action.sh" run "${opts[@]}" -- "$(printf '%q ' bash "$self" "$@")"
}
# heavy_expect <regex on "<image> <pid>">: a launcher tells its action which heavy process it is starting, so the action's wait phase waits
# for that process to appear (up to SN2_ACTION_APPEAR s, default 300) instead of ending while it is still starting. No-op outside an action.
heavy_expect() {
  [ -n "${SN2_HEAVY_ACTION:-}" ] || return 0
  local d="${SN2_LOCK_DIR:-$SN2_WORKSPACE/locks}/actions/$SN2_HEAVY_ACTION"
  [ -d "$d" ] && printf '%s\n' "$1" >> "$d/expect"
  return 0
}
# heavy_expect_busy <shell cmd>: while the expected process has not appeared, the action runs this command each poll; exit 0 = the launch is
# still in progress (e.g. Steam updating the game first), so the appear window starts again (the claim timeout still applies). No-op outside an action.
heavy_expect_busy() {
  [ -n "${SN2_HEAVY_ACTION:-}" ] || return 0
  local d="${SN2_LOCK_DIR:-$SN2_WORKSPACE/locks}/actions/$SN2_HEAVY_ACTION"
  [ -d "$d" ] && printf '%s\n' "$1" > "$d/expect_busy"
  return 0
}
