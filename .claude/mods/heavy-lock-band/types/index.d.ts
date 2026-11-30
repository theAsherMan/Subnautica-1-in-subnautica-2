export type Holder = {
  owner: string
  ownerPid: string
  what: string
  note: string
  /** epoch ms of the last acquire */
  since: number
  /** epoch ms of the newest of since / seen / renewed */
  lastActive: number
  /** null = not known (no pid in the lock file, or process list not read yet) */
  isOwnerAlive: boolean | null
}

/** The heavy action holding the lock (src/tools/heavy_action.sh, <locks>/actions/<id>/info). */
export type ActionView = {
  id: string
  what: string
  note: string
  /** lock_wait | steps | wait */
  phase: string
  step: number
  steps: number
  /** the running step's command line, or "holding <procs>" in the wait phase */
  cmd: string
  /** wait | close: what happens after the last step */
  then: string
  /** epoch ms of the claim timeout (0 = not granted yet) */
  deadline: number
  /** wait-phase idle limit in seconds (0 = off) */
  idleS: number
  /** epoch ms of the last attached command (activity file), 0 = none */
  activityAt: number
  sessionPid: string
  /** started by this Claude session */
  isMine: boolean
}

export type QueueEntry = { owner: string; what: string; isMine: boolean }

export type HeavyProc = { name: string; count: number; startedAt: number }

export type LockView = {
  holder: Holder | null
  /** null when the holder is not a heavy action (or its state file is missing) */
  action: ActionView | null
  queue: QueueEntry[]
  procs: HeavyProc[]
  error: string | null
}

declare module 'claude-code' {
  interface PluginState {
    'heavy-lock-band': { view: LockView | null; now: number }
  }
}
