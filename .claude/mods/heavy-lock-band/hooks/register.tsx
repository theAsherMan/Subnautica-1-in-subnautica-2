import { atom, read, update } from 'claude-code'
import type { EngineInterface, Register } from 'claude-code'

import type { HeavyProc, Holder, LockView } from '../types'

// Shows the state of the SN2 project's heavy lock (src/tools/heavy_lock.sh) above the prompt:
// who holds it, for which job, and how long the heavy processes have been running.
// Reads <Workspace>/locks/heavy.info (Workspace = SN2_WORKSPACE in local.config) and the process list (wmic).
// The heavy process names, the dotnet tokens and the lease length are read from heavy_lock.sh itself.

const view = atom({ plugin: 'heavy-lock-band', key: 'view' } as const, null)
const now = atom({ plugin: 'heavy-lock-band', key: 'now' } as const, 0)

const FILE_EVERY = 2 // seconds between lock-file reads
const PROCS_EVERY = 10 // seconds between process-list reads

type Config = {
  infoPath: string
  procs: string[]
  dotnetHeavy: string[]
  idleMs: number
}

const DEFAULTS = {
  procs: 'Subnautica2-Win64 UnrealEditor AutomationTool UnrealBuildTool UnrealPak ShaderCompileWorker sn1build Subnautica.exe',
  dotnet: 'AutomationTool UnrealBuildTool',
  idle: 600,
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
    infoPath: `${wsDir.replace(/\/+$/, '')}/locks/heavy.info`,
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

// Module state: rebuilt by the timer after a reload, so nothing here needs to survive one.
const S = {
  config: null as Config | string | null,
  holder: null as Holder | null,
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
    procs: S.procs,
    error: typeof S.config === 'string' ? S.config : S.procError,
  }
  await update($, view, () => next)
}

async function readLock($: EngineInterface, cfg: Config) {
  const text = await readText($, cfg.infoPath)
  if (text === null || text.trim() === '') {
    S.holder = null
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

    if (v === null) return <Text dimColor>heavy lock: reading…</Text>

    const idleMs = typeof S.config === 'object' && S.config !== null ? S.config.idleMs : DEFAULTS.idle * 1000
    const procLine =
      v.procs.length === 0
        ? null
        : v.procs
            .map(p => `${p.name}${p.count > 1 ? ` ×${p.count}` : ''} running ${p.startedAt ? fmtDur(t - p.startedAt) : '?'}`)
            .join(' · ')
    const err = v.error ? <Text color="error">  {v.error}</Text> : null

    if (v.holder === null) {
      if (procLine === null) {
        return (
          <Box flexDirection="column">
            <Text color="success">○ heavy lock free</Text>
            {err}
          </Box>
        )
      }
      return (
        <Box flexDirection="column">
          <Text color="error" bold>● heavy lock: no holder, but heavy work is running (BUSY)</Text>
          <Text>  {procLine}</Text>
          {err}
        </Box>
      )
    }

    const lock = v.holder
    let stale: string | null = null
    if (lock.isOwnerAlive === false) stale = `holder session gone (pid ${lock.ownerPid})`
    else if (v.procs.length === 0 && t - lock.lastActive > idleMs) stale = `lease expired, idle ${fmtDur(t - lock.lastActive)}`

    const head = (
      <Text>
        <Text color={stale ? 'subtle' : 'warning'} bold>
          {stale ? '◌' : '●'} heavy lock: {lock.what}
        </Text>
        {lock.note ? <Text> "{lock.note}"</Text> : null}
        <Text dimColor>
          {' '}· {lock.owner} · held {lock.since ? fmtDur(t - lock.since) : '?'}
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
        {err}
      </Box>
    )
  })
}
