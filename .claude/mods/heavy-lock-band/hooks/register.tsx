import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { ActionView, HeavyProc, Holder, LockView, QueueEntry } from '../types'

// Shows the SN2 project's heavy lock above the prompt. The lock is taken only by heavy actions
// (src/tools/heavy_action.sh, owner "action:<id>"), so the band shows the holding action: its kind and note, its phase
// (running step i/n with the command line, or holding the game / editor it started), the time left before its claim
// timeout, the idle timer of an open editor, and the queue. Actions started by this Claude session are marked "yours".
// Reads <Workspace>/locks/heavy.info, <locks>/actions/<id>/info, <locks>/queue/ (Workspace = SN2_WORKSPACE in
// local.config) and the process list (wmic). Heavy process names, dotnet tokens and the lease come from heavy_lock.sh.

const view = atom({ plugin: 'heavy-lock-band', key: 'view' } as const, null)
const now = atom({ plugin: 'heavy-lock-band', key: 'now' } as const, 0)

const FILE_EVERY = 2 // seconds between lock-file reads
const PROCS_EVERY = 10 // seconds between process-list reads

type Config = {
  locksDir: string
  procs: string[]
  dotnetHeavy: string[]
  idleMs: number
}

const DEFAULTS = {
  procs: 'Subnautica2-Win64 UnrealEditor AutomationTool UnrealBuildTool UnrealPak ShaderCompileWorker sn1build Subnautica.exe',
  dotnet: 'AutomationTool UnrealBuildTool',
  idle: 300,
}

const words = (s: string) => s.split(/\s+/).filter(w => w !== '')

async function readText($: EngineInterface, path: string): Promise<string | null> {
  try {
    const text = await $.fs.read(path)
    return typeof text === 'string' ? text : null
  } catch {
    return null
  }
}

async function loadConfig($: EngineInterface): Promise<Config | string> {
  const cfg = await readText($, 'local.config')
  if (cfg === null) return 'local.config not found in the working directory'
  const ws = /^\s*SN2_WORKSPACE\s*=\s*"?([^"\r\n]*)"?/m.exec(cfg)
  const wsDir = ws?.[1]?.trim() ?? ''
  if (wsDir === '') return 'SN2_WORKSPACE not set in local.config'
  const script = (await readText($, 'src/tools/heavy_lock.sh')) ?? ''
  const procs = /SN2_HEAVY_PROCS:-([^}"]*)\}/.exec(script)?.[1] ?? DEFAULTS.procs
  const dotnet = /SN2_HEAVY_DOTNET:-([^}"]*)\}/.exec(script)?.[1] ?? DEFAULTS.dotnet
  const idle = Number(/SN2_LOCK_IDLE:-(\d+)\}/.exec(script)?.[1] ?? DEFAULTS.idle)
  return {
    locksDir: `${wsDir.replace(/[\\/]+$/, '')}/locks`,
    procs: words(procs).map(p => p.toLowerCase()),
    dotnetHeavy: words(dotnet),
    idleMs: idle * 1000,
  }
}

function parseInfo(text: string): Record<string, string> {
  const out: Record<string, string> = {}
  for (const line of text.split(/\r?\n/)) {
    const i = line.indexOf('=')
    if (i > 0) out[line.slice(0, i)] = line.slice(i + 1).trim()
  }
  return out
}

// wmic CreationDate: yyyymmddHHMMSS.ffffff+UUU (UUU = minutes east of UTC)
function parseWmicDate(s: string): number {
  const m = /^(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})(\d{2})\.\d+([+-]\d+)$/.exec(s.trim())
  if (!m) return 0
  const n = m.slice(1).map(Number) as [number, number, number, number, number, number, number]
  return Date.UTC(n[0], n[1] - 1, n[2], n[3], n[4], n[5]) - n[6] * 60000
}

type ProcRow = { name: string; pid: string; startedAt: number }

async function listProcesses($: EngineInterface): Promise<ProcRow[]> {
  const r = await $.process.run(['wmic', 'process', 'get', 'Name,ProcessId,CreationDate', '/format:csv'], {
    timeoutMs: 15000,
  })
  const rows: ProcRow[] = []
  for (const raw of r.stdout.replace(/\0/g, '').split(/\r?\n/)) {
    const f = raw.trim().split(',')
    if (f.length < 4 || f[0] === 'Node') continue
    rows.push({ name: f.slice(2, -1).join(','), pid: f[f.length - 1] ?? '', startedAt: parseWmicDate(f[1] ?? '') })
  }
  return rows
}

async function dotnetHeavy($: EngineInterface, tokens: string[]): Promise<ProcRow[]> {
  const r = await $.process.run(
    ['wmic', 'process', 'where', "name='dotnet.exe'", 'get', 'CommandLine,CreationDate,ProcessId', '/format:list'],
    { timeoutMs: 15000 },
  )
  const rows: ProcRow[] = []
  for (const block of r.stdout.replace(/\0/g, '').split(/(?:\r?\n\s*){2,}/)) {
    const cmd = /CommandLine=(.*)/.exec(block)?.[1] ?? ''
    const date = /CreationDate=(.*)/.exec(block)?.[1] ?? ''
    const pid = /ProcessId=(\d+)/.exec(block)?.[1] ?? ''
    const hit = tokens.find(t => cmd.toLowerCase().includes(t.toLowerCase()))
    if (hit) rows.push({ name: `dotnet:${hit}`, pid, startedAt: parseWmicDate(date) })
  }
  return rows
}

function groupHeavy(rows: ProcRow[]): HeavyProc[] {
  const byName = new Map<string, HeavyProc>()
  for (const r of rows) {
    const name = r.name.replace(/\.exe$/i, '')
    const g = byName.get(name)
    if (g) {
      g.count += 1
      if (r.startedAt && (!g.startedAt || r.startedAt < g.startedAt)) g.startedAt = r.startedAt
    } else {
      byName.set(name, { name, count: 1, startedAt: r.startedAt })
    }
  }
  return [...byName.values()].sort((a, b) => a.startedAt - b.startedAt)
}

function fmtDur(ms: number): string {
  const s = Math.max(0, Math.floor(ms / 1000))
  if (s < 60) return `${s}s`
  const m = Math.floor(s / 60)
  if (m < 60) return `${m}m ${String(s % 60).padStart(2, '0')}s`
  return `${Math.floor(m / 60)}h ${String(m % 60).padStart(2, '0')}m`
}

const clip = (s: string, n: number) => (s.length > n ? `${s.slice(0, Math.max(0, n - 1))}…` : s)
const actionId = (owner: string) => (owner.startsWith('action:') ? owner.slice(7) : null)

// Module state: rebuilt by the timer after a reload, so nothing here needs to survive one.
const S = {
  config: null as Config | string | null,
  myPid: null as string | null,
  holder: null as Holder | null,
  action: null as ActionView | null,
  queue: [] as QueueEntry[],
  procs: [] as HeavyProc[],
  pids: new Set<string>(),
  isProcsKnown: false,
  procError: null as string | null,
  isListing: false,
  ticks: 0,
}

async function publish($: EngineInterface) {
  const held = S.holder
  const isKnown = S.isProcsKnown
  const pids = S.pids
  const next: LockView = {
    holder: held && { ...held, isOwnerAlive: held.ownerPid === '' || !isKnown ? null : pids.has(held.ownerPid) },
    action: S.action,
    queue: S.queue,
    procs: S.procs,
    error: typeof S.config === 'string' ? S.config : S.procError,
  }
  await update($, view, () => next)
}

async function readActionInfo($: EngineInterface, cfg: Config, id: string): Promise<Record<string, string> | null> {
  const text = await readText($, `${cfg.locksDir}/actions/${id}/info`)
  return text === null ? null : parseInfo(text)
}

async function readAction($: EngineInterface, cfg: Config, id: string): Promise<ActionView | null> {
  const A = await readActionInfo($, cfg, id)
  if (A === null) return null
  let activityAt = 0
  try {
    activityAt = (await $.fs.stat(`${cfg.locksDir}/actions/${id}/activity`)).mtimeMs
  } catch {
    activityAt = 0
  }
  const sessionPid = A.session_pid ?? ''
  return {
    id,
    what: A.what ?? '?',
    note: A.note ?? '',
    phase: A.phase ?? '?',
    step: Number(A.step || 0),
    steps: Number(A.steps || 0),
    cmd: A.cmd ?? '',
    then: A.then ?? '',
    deadline: Number(A.deadline || 0) * 1000,
    idleS: Number(A.idle || 0),
    activityAt,
    sessionPid,
    isMine: sessionPid !== '' && sessionPid === S.myPid,
  }
}

async function readQueue($: EngineInterface, cfg: Config): Promise<QueueEntry[]> {
  let entries: { name: string; kind: string }[] = []
  try {
    entries = await $.fs.list(`${cfg.locksDir}/queue`)
  } catch {
    return []
  }
  const out: QueueEntry[] = []
  for (const e of entries.filter(x => x.kind === 'file').sort((a, b) => a.name.localeCompare(b.name))) {
    const owner = ((await readText($, `${cfg.locksDir}/queue/${e.name}`)) ?? '').split(/\r?\n/)[0]?.trim() ?? ''
    if (owner === '') continue
    const id = actionId(owner)
    const A = id ? await readActionInfo($, cfg, id) : null
    out.push({
      owner: id ?? owner,
      what: A?.what ?? '',
      isMine: !!A?.session_pid && A.session_pid === S.myPid,
    })
  }
  return out
}

async function readLock($: EngineInterface, cfg: Config) {
  S.queue = await readQueue($, cfg)
  const text = await readText($, `${cfg.locksDir}/heavy.info`)
  if (text === null || text.trim() === '') {
    S.holder = null
    S.action = null
    return
  }
  const L = parseInfo(text)
  const sec = (k: string) => Number(L[k] || 0) * 1000
  S.holder = {
    owner: L.owner ?? '?',
    ownerPid: L.owner_pid ?? '',
    what: L.what ?? '?',
    note: L.note ?? '',
    since: sec('since'),
    lastActive: Math.max(sec('since'), sec('seen'), sec('renewed')),
    isOwnerAlive: null,
  }
  const id = actionId(S.holder.owner)
  S.action = id ? await readAction($, cfg, id) : null
}

async function readProcs($: EngineInterface, cfg: Config) {
  if (S.isListing) return
  S.isListing = true
  try {
    const all = await listProcesses($)
    S.pids = new Set(all.map(r => r.pid))
    const heavy = all.filter(r => cfg.procs.some(p => r.name.toLowerCase().startsWith(p)))
    if (all.some(r => r.name.toLowerCase() === 'dotnet.exe')) heavy.push(...(await dotnetHeavy($, cfg.dotnetHeavy)))
    S.procs = groupHeavy(heavy)
    S.isProcsKnown = all.length > 0
    S.procError = all.length > 0 ? null : 'process list empty (wmic)'
  } catch (err) {
    S.procError = `process list failed: ${String(err).slice(0, 120)}`
  } finally {
    S.isListing = false
  }
}

async function tick($: EngineInterface) {
  const t = S.ticks++
  await update($, now, () => Date.now())
  if (S.myPid === null) {
    try {
      S.myPid = (await $.env.get('CLAUDE_PID')) ?? ''
    } catch {
      S.myPid = ''
    }
  }
  if (S.config === null || (typeof S.config === 'string' && t % 30 === 0)) S.config = await loadConfig($)
  const cfg = S.config
  if (typeof cfg === 'string') {
    if (t % 30 === 0) await publish($)
    return
  }
  let isChanged = false
  if (t % FILE_EVERY === 0) {
    await readLock($, cfg)
    isChanged = true
  }
  if (t % PROCS_EVERY === 0) {
    await readProcs($, cfg)
    isChanged = true
  }
  if (isChanged) await publish($)
}

export const register: Register = on => {
  on('session.start', async ($, e, next) => {
    void tick($)
    $.clock.every(1000, () => tick($))
    return next(e)
  })

  on('ui.render', { component: 'AbovePrompt' }, async ($, e, next) => {
    if (e.props.hasSurvey) return next(e)
    const v = await read($, view)
    const t = (await read($, now)) || Date.now()
    const { Box, Text } = $.ui.resolve(e)
    const width = Math.max(40, (e.props.columns ?? 100) - 4)

    if (v === null) return <Text dimColor>heavy lock: reading…</Text>

    // a view stored by an older version of this mod has no action / queue (they fill in at the next read)
    const action = v.action ?? null
    const queue = v.queue ?? []
    const idleMs = typeof S.config === 'object' && S.config !== null ? S.config.idleMs : DEFAULTS.idle * 1000
    const procLine =
      v.procs.length === 0
        ? null
        : v.procs
            .map(p => `${p.name}${p.count > 1 ? ` ×${p.count}` : ''} running ${p.startedAt ? fmtDur(t - p.startedAt) : '?'}`)
            .join(' · ')
    const queueLine =
      queue.length === 0 ? null : (
        <Text dimColor>
          {'  '}queue ({queue.length}): {queue.map(q => `${q.owner}${q.isMine ? ' (yours)' : ''}`).join(', ')}
        </Text>
      )
    const err = v.error ? <Text color="error">  {v.error}</Text> : null

    if (v.holder === null) {
      if (procLine === null) {
        return (
          <Box flexDirection="column">
            <Text color="success">○ heavy lock free</Text>
            {queueLine}
            {err}
          </Box>
        )
      }
      return (
        <Box flexDirection="column">
          <Text color="error" bold>● heavy lock: no holder, but heavy work is running (BUSY)</Text>
          <Text>  {procLine}</Text>
          {queueLine}
          {err}
        </Box>
      )
    }

    const lock = v.holder
    const isAction = lock.owner.startsWith('action:')
    let stale: string | null = null
    if (lock.isOwnerAlive === false) {
      stale = isAction
        ? `action process gone (pid ${lock.ownerPid}); the next taker closes what it left running`
        : `holder gone (pid ${lock.ownerPid})`
    } else if (v.procs.length === 0 && t - lock.lastActive > idleMs) {
      stale = `lease expired, idle ${fmtDur(t - lock.lastActive)}`
    }

    // ---- a heavy action holds the lock (the normal case)
    if (isAction && action !== null) {
      const left = action.deadline ? action.deadline - t : 0
      const head = (
        <Text>
          <Text color={stale ? 'subtle' : 'warning'} bold>
            {stale ? '◌' : '●'} heavy action: {action.what}
          </Text>
          {action.note ? <Text> "{clip(action.note, 60)}"</Text> : null}
          {action.isMine ? <Text color="suggestion"> (yours)</Text> : null}
          <Text dimColor>
            {' '}· {action.id} · held {lock.since ? fmtDur(t - lock.since) : '?'}
            {action.deadline ? ` · claim ${left > 0 ? `${fmtDur(left)} left` : 'timeout reached'}` : ''}
          </Text>
        </Text>
      )
      let second
      if (stale) {
        second = <Text color="subtle">  stale: {stale}</Text>
      } else if (action.phase === 'steps') {
        second = (
          <Text>
            {'  '}step {action.step}/{action.steps}: {clip(action.cmd || '?', width - 14)}
          </Text>
        )
      } else if (action.phase === 'wait') {
        const idleLeft =
          action.idleS > 0 && action.activityAt
            ? ` · closes after ${fmtDur(action.idleS * 1000 - (t - action.activityAt))} more idle`
            : ''
        second = (
          <Text>
            {'  '}waiting while {procLine ?? (action.cmd.replace(/^holding /, '') || 'its processes')} run{idleLeft}
          </Text>
        )
      } else {
        second = <Text dimColor>  phase {action.phase}</Text>
      }
      const third =
        !stale && action.phase === 'steps' && procLine ? <Text dimColor>  {procLine}</Text> : null
      return (
        <Box flexDirection="column">
          {head}
          {second}
          {third}
          {queueLine}
          {err}
        </Box>
      )
    }

    // ---- any other holder: an old lock file, or an action whose state file is gone
    const head = (
      <Text>
        <Text color={stale ? 'subtle' : 'warning'} bold>
          {stale ? '◌' : '●'} heavy lock: {lock.what}
        </Text>
        {lock.note ? <Text> "{clip(lock.note, 60)}"</Text> : null}
        <Text dimColor>
          {' '}· {lock.owner}
          {isAction ? '' : ' (not a heavy action)'} · held {lock.since ? fmtDur(t - lock.since) : '?'}
        </Text>
      </Text>
    )
    const second = stale ? (
      <Text color="subtle">  stale: {stale} (free to take)</Text>
    ) : procLine ? (
      <Text>  {procLine}</Text>
    ) : (
      <Text dimColor>
        {'  '}no heavy process running · lease idle {fmtDur(t - lock.lastActive)} of {fmtDur(idleMs)}
      </Text>
    )
    return (
      <Box flexDirection="column">
        {head}
        {second}
        {queueLine}
        {err}
      </Box>
    )
  })
}
