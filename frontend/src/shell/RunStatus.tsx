import { CompactNow } from '../agents/AgentDetails'
import { AT_WORK, titleOf, WAITS } from '../agents/agentStatus'
import type { Agent, Run } from '../api/types'
import { pendingMerge } from '../changes/copies'
import { answersOf, atWorkIn as agentsAtWork, endedOf, workedOn } from '../canvas/turns'
import { TERMINAL, activeRun, type ConvState } from '../state/applyEvent'
import { contextFull, contextOf, partTokens, percentFull, tokens, turnTokens } from './tokens'
import { usePanel } from './usePanel'

// The words the agents and the turn list say these in, in capitals. (A turn queued behind another is
// QUEUED, as its message says in the chat: it waits for that turn, not for a slot.)
const LABEL: Record<Run['status'], [text: string, tag: string]> = {
  queued: ['QUEUED', 'tag'],
  running: ['WORKING', 'tag tag-accent'],
  waiting_approval: [WAITS.toUpperCase(), 'tag tag-warn'],
  completed: ['DONE', 'tag tag-ok'],
  failed: ['FAILED', 'tag tag-del'],
  cancelled: ['STOPPED', 'tag'],
  interrupted: ['INTERRUPTED', 'tag tag-warn'],
}

/** The run the top bar reports on: the active one, else the latest that actually ran. */
function shownRun(conv: ConvState): Run | null {
  const active = activeRun(conv)
  if (active) return active
  const ran = conv.runs.filter(r => TERMINAL.has(r.status) && r.started_at)
  return ran[ran.length - 1] ?? null
}

/** Whom the bar names, and how many of the turn's agents are at work. */
function atWorkIn(conv: ConvState, run: Run) {
  // While a sub-agent is the one at work, say which.
  const worker = !TERMINAL.has(run.status)
    ? conv.agents.findLast(a => a.run_id === run.id && a.depth > 0 && a.status === 'running')
    : undefined
  // Several may be at work at the same time.
  const atWork = !TERMINAL.has(run.status)
    ? conv.agents.filter(a => a.run_id === run.id && a.status === 'running').length
    : 0
  // The turn waits for your word on what an agent changed in its working copy: that agent
  // is done, and is the one to name - not whoever else is still at work.
  const decides =
    run.status === 'waiting_approval'
      ? conv.agents.find(a => a.run_id === run.id && pendingMerge(conv, a.id) !== null)
      : undefined
  return { named: decides ?? (atWork > 1 ? undefined : worker), atWork }
}

/**
 * How full its lead's context is, as its window shows it (`contextOf`); where the window is not known, what its last
 * step sent. "–" where nothing was measured: the button is there all the same, for its panel (each agent's context,
 * and Compact now).
 * shortcut: after a summary it still says what its last step sent, until a next step measures it again; say
 * "before its summary" there if that misleads.
 */
function leadContext(conv: ConvState, run: Run) {
  const lead = conv.agents.find(a => a.run_id === run.id && a.depth === 0 && a.started_at)
  if (!lead) return null
  const { used, window } = contextOf(lead, conv.live[lead.id])
  return contextFull(used, window) ?? (used === null ? 'context –' : `context ${used.toLocaleString('en-US')} tokens`)
}

/** A turn's word and tag; over while agents of its request work on, as its box on the canvas says it. */
function labelOf(conv: ConvState, run: Run): [text: string, tag: string] {
  const ids = answersOf(conv, run).map(one => one.id)
  const left = workedOn(endedOf(run), agentsAtWork(conv, ids))
  return left ? [left.replace(/^[^·]+/, word => word.toUpperCase()), LABEL.running[1]] : LABEL[run.status]
}

/** The turn the bar reports on: its word (or, waiting, whom), its tokens, and its lead's context. */
function runTag(conv: ConvState, run: Run) {
  const { named, atWork } = atWorkIn(conv, run)
  const full = leadContext(conv, run)
  const [word, tag] = labelOf(conv, run)
  return (
    <>
      {/* (Waiting: the dot and whom, its word in its title - how many wait, and the way there, is the rail's Work
          badge: tek-ev §1; the top bar's Ready pill went in 0.1.11.) */}
      <span className={tag} data-run={run.status} title={run.status === 'waiting_approval' ? WAITS : undefined}>
        <span className="dot" />
        {run.status === 'waiting_approval' ? named && titleOf(named.name || named.role_name) : word}
        {run.status !== 'waiting_approval' &&
          (named ? ` · ${titleOf(named.name || named.role_name)}` : atWork > 1 && ` · ${atWork} agents`)}
        {/* (its word for a screen reader: the dot alone says nothing there - "Coder 2, waits for you", never a "2 waits"
            count read off the bar) */}
        {run.status === 'waiting_approval' && <span className="visually-hidden">, {WAITS}</span>}
      </span>
      <span className="mono muted topbar-tokens">{partTokens(conv, run) ?? tokens(turnTokens(conv, run))}</span>
      {full && <Contexts conv={conv} run={run} label={full} />}
    </>
  )
}

export function RunStatus({ conv, connection }: { conv: ConvState | null; connection: 'open' | 'reconnecting' }) {
  const run = conv && shownRun(conv)
  return (
    <>
      {connection === 'reconnecting' && <span className="tag tag-warn">Reconnecting…</span>}
      {run && runTag(conv, run)}
    </>
  )
}

const count = (n: number | null) => (n === null ? '–' : n.toLocaleString('en-US'))
// A CLI run step by step: each step is a CLI started anew, sent a trimmed history (the API's 409 says the same).
const STEP_TRIMMED = 'each step is sent a trimmed history; not compacted'
// A CLI started anew each answer: summarised after one (`_idle_after`), on the history's size - not the CLI's own
// figure in the row - and only where a window for it is known.
const KOLONI_SUMMARISES = 'KOLONİ summarises a very long chat where its window is known'

/** What a CLI's row says where an API model's has Compact now. */
function cliNote(a: Agent): string | null {
  if (a.compacts_itself) return a.provider_mode === 'step' ? STEP_TRIMMED : 'compacts itself'
  // (At work its session is taken, to be kept again when it returns: which of the two it is cannot be told then.)
  return a.provider_mode && !AT_WORK.has(a.status) ? KOLONI_SUMMARISES : null
}

/**
 * The lead's context, as a button: it opens what each agent of the turn holds - its last step's input, of its model's
 * window, or what its CLI says - with Compact now for an Orchestrator on an API model (`CompactNow` keeps to those) and,
 * for a CLI, a note of who compacts it (`cliNote`).
 */
function Contexts({ conv, run, label }: { conv: ConvState; run: Run; label: string }) {
  const { open, setOpen, close, button, panel } = usePanel()
  return (
    <>
      <button
        ref={button}
        type="button"
        className="mono muted topbar-context"
        aria-expanded={open}
        onClick={() => (open ? close() : setOpen(true))}
      >
        {label}
      </button>
      {open && (
        <div ref={panel} tabIndex={-1} className="allow-list-panel" role="dialog" aria-label="Each agent’s context">
          <div className="kicker">Each agent’s context</div>
          <p className="muted context-note">
            Its last step’s input, of its model’s window: after a summary, still that until its next step. A native
            CLI’s is what the CLI last said itself.
          </p>
          <ul className="context-list">
            {/* (Not one that never started: proposed, rejected, or stopped before it began.) */}
            {conv.agents
              .filter(a => a.run_id === run.id && a.started_at)
              .map(a => ({ a, ...contextOf(a, conv.live[a.id]) }))
              .map(({ a, used, window }) => (
                <li key={a.id}>
                  <div className="context-row">
                    <span className="context-name">{titleOf(a.name || a.role_name)}</span>
                    <span className="mono">{percentFull(used, window) ?? '–'}</span>
                    <span className="mono muted">
                      {count(used)} / {count(window)}
                    </span>
                  </div>
                  {cliNote(a) ? (
                    <span className="muted context-note">{cliNote(a)}</span>
                  ) : (
                    // (The agent window's Edit is not locked meanwhile: the server refuses its Save while this compacts.)
                    <CompactNow agent={a} goesOn={conv.agents.some(b => b.continues_id === a.id)} onBusy={() => {}} />
                  )}
                </li>
              ))}
          </ul>
        </div>
      )}
    </>
  )
}
