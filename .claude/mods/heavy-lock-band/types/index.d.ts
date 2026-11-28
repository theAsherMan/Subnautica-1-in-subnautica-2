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

export type HeavyProc = { name: string; count: number; startedAt: number }

export type LockView = {
  holder: Holder | null
  procs: HeavyProc[]
  error: string | null
}

declare module 'claude-code' {
  interface PluginState {
    'heavy-lock-band': { view: LockView | null; now: number }
  }
}
