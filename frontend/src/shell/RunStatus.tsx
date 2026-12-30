import { Play, Stop } from '@phosphor-icons/react'
import { type ReactNode, useLayoutEffect, useRef, useState } from 'react'
import { CompactNow } from '../agents/AgentDetails'
import { AT_WORK, titleOf } from '../agents/agentStatus'
import type { Agent, Board, Hold, Project, Run } from '../api/types'
import { activeRun, type ConvState } from '../state/applyEvent'
import { Cell, type CellFill, type CellTone } from './Cell'
import { HELD_NOW, HoldPanel, useHold } from './HoldStatus'
import { goesOn, type Look, type Now, nowIn, nowOf, shownRun } from './now'
import { contextFull, contextOf, partTokens, percentFull, readAgain, turnTokens } from './tokens'
import { usePanel } from './usePanel'

const CELL: Record<Look, [tone: CellTone, fill: CellFill]> = {
  run: ['honey', 'full'],
  wait: ['warn', 'none'],
  ok: ['ok', 'full'],
  stuck: ['warn', 'full'],
  off: ['plain', 'none'],
}

const LOST = 'Reconnecting…'
const SHORT: Partial<Record<Look, string>> = { run: 'At work', wait: 'Waits for you' }

/**
 * How full its lead's context is, as its window shows it (`contextOf`); where the window is not known, what its last
 * step sent. Null where nothing was measured.
 * shortcut: after a summary it still says what its last step sent, until a next step measures it again; say
 * "before its summary" there if that misleads.
 */
function leadContext(conv: ConvState, run: Run) {
  const lead = conv.agents.find(a => a.run_id === run.id && a.depth === 0 && a.started_at)
  if (!lead) return null
  const { used, window } = contextOf(lead, conv.live[lead.id])
  return contextFull(used, window) ?? (used === null ? null : `context ${used.toLocaleString('en-US')} tokens`)
}

/** "17,304 in, 123 out"; what no model reported stays unknown, never a zero - null where none of it is known. */
function tokensOf(conv: ConvState, run: Run): string | null {
  const parts = partTokens(conv, run)
  if (parts) return parts
  const { input_tokens: sent, output_tokens: wrote } = turnTokens(conv, run)
  if (sent === null && wrote === null) return null
  const show = (n: number | null) => (n === null ? 'unknown' : n.toLocaleString('en-US'))
  return `${show(sent)} in, ${show(wrote)} out`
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

/** What each agent of the answer holds - its last step's input, of its model's window, or what its CLI says - with Compact
 *  now for an Orchestrator on an API model (`CompactNow` keeps to those) and, for a CLI, who compacts it (`cliNote`). */
function Contexts({ conv, run }: { conv: ConvState; run: Run }) {
  return (
    <section aria-label="Each agent’s context">
      <div className="kicker">How full each agent is</div>
      <p className="muted context-note">
        Its last step’s input, of its model’s window: after a summary, still that until its next step. A native CLI’s is
        what the CLI last said itself.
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
    </section>
  )
}

interface Props {
  conv: ConvState | null
  connection: 'open' | 'reconnecting'
  /** Every chat of every project, as last read: what goes on elsewhere. */
  board: Board | null
  /** The last two reads of it had no answer: it is what was read before them. */
  boardFailed?: boolean
  every: number
  /** The open chat, with its project's name, on a page that shows neither. */
  place?: string | null
  /** A chat, opened on the canvas. */
  onOpen: (conversationId: string) => void
  /** For the names beside the chats listed. */
  projects: Project[]
  /** The open project, the one Work shows; null: none. */
  projectId: string | null
}

/** The open chat's last answer in tokens, how many of them were only the chat read again, and its agents' contexts. */
function Spent({ now, conv, run }: { now: Now; conv: ConvState; run: Run }) {
  const again = readAgain(conv, run)
  const spent = tokensOf(conv, run)
  const line = [
    now.elsewhere && `The open chat: ${nowIn(conv)!.words}.`,
    spent && `${now.elsewhere ? 'Its last answer' : 'This answer'}: ${spent}`,
  ].filter(Boolean)
  return (
    <>
      {line.length > 0 && <p className="muted">{line.join(' ')}</p>}
      {again && <p className="muted">{again}</p>}
      <Contexts conv={conv} run={run} />
    </>
  )
}

/** The chats it is said of, where there are several: each with its project, a press opens it. */
function Chats({
  chats,
  projects,
  onOpen,
}: {
  chats: NonNullable<Now['elsewhere']>
  projects: Project[]
  onOpen: (conversationId: string) => void
}) {
  return (
    <ul className="folder-list now-chats">
      {chats.map(({ id, title, project_id }) => {
        const project = project_id ? (projects.find(p => p.id === project_id)?.name ?? 'A folder') : 'No folder'
        return (
          <li key={id}>
            <button type="button" className="folder-row" aria-label={`${title}, ${project}`} onClick={() => onOpen(id)}>
              <span className="folder-row-name" title={`${title}, ${project}`}>
                <b>{title}</b>
                <span className="muted">{project}</span>
              </span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}

/** The list, where the state is said of several chats. */
const listOf = (now: Now, projects: Project[], onOpen: (conversationId: string) => void) =>
  now.elsewhere && now.elsewhere.length > 1 ? <Chats chats={now.elsewhere} projects={projects} onOpen={onOpen} /> : null

/** Under the open chat's own state: the others that wait. */
const othersOf = ({ others }: Now, projects: Project[], onOpen: (conversationId: string) => void) =>
  others && (
    <>
      <p>{others.length === 1 ? '1 other chat waits' : `${others.length} other chats wait`} for you</p>
      <Chats chats={others} projects={projects} onOpen={onOpen} />
    </>
  )

/** Whether Work has all of what waits: it shows the open project's chats alone. */
const onWorkToo = (now: Now, conv: ConvState | null, projectId: string | null) =>
  projectId !== null &&
  (now.elsewhere?.every(chat => chat.project_id === projectId) ?? conv?.conversation.project_id === projectId)

/** The state's panel: what goes on, where to answer it, the open chat's tokens and contexts - and Stop everything while the
 *  bar has no Stop of its own. */
function NowPanel({
  now,
  conv,
  lost,
  held,
  place,
  stop,
  onGo,
  onWork,
  list,
  others,
}: {
  now: Now
  conv: ConvState | null
  lost: boolean
  held: boolean
  place?: string | null
  stop?: () => void
  onGo?: () => void
  /** Work has it too. */
  onWork: boolean
  list?: ReactNode
  others?: ReactNode
}) {
  const run = conv && shownRun(conv)
  return (
    <>
      {place && <p className="muted">The open chat: {place}</p>}
      <h3 className="folder-panel-title">{now.words}</h3>
      {held && (
        <p>
          {now.words !== 'Held' && 'Held. '}
          {HELD_NOW}
        </p>
      )}
      {lost && <p>KOLONİ does not answer. This is what it said last; the page tries again by itself.</p>}
      {now.look === 'wait' && onWork && <p className="muted">It asks in the chat, and on Work.</p>}
      {list}
      {onGo && (
        <div className="change-actions">
          <button type="button" className="btn btn-small btn-primary" onClick={onGo}>
            {now.look === 'wait' ? 'Go to it' : 'Open the chat'}
          </button>
        </div>
      )}
      {others}
      {run?.started_at && <Spent now={now} conv={conv} run={run} />}
      {stop && (
        // (At the right: the question that takes its place has the one that stops at the left, not under this press.)
        <div className="change-actions now-stop">
          <button type="button" className="btn btn-small" onClick={stop}>
            Stop everything
          </button>
        </div>
      )}
    </>
  )
}

/** Where the panel's button goes: the one chat it is said of; none where several are listed, or none says it. */
function goOf(now: Now, openId: string | undefined, onOpen: Props['onOpen']) {
  const ids = now.elsewhere?.map(chat => chat.id) ?? (now.look === 'wait' && openId ? [openId] : [])
  return ids.length === 1 ? () => onOpen(ids[0]) : undefined
}

/** What the state's button says: the state - its connection lost, that alone -, and beside it the open chat's tokens and how
 *  full its lead's context is, but not beside another chat's state. */
function saidOf(conv: ConvState | null, now: Now, lost: boolean) {
  const run = conv && shownRun(conv)
  // (over, with agents of it at work still: not over yet)
  const status = nowIn(conv)?.look === 'run' ? 'running' : run?.status
  if (lost) return { status, look: 'wait' as const, words: LOST, short: LOST, said: null, full: null }
  const { look, words } = now
  const own = conv && run?.started_at && !now.elsewhere
  return {
    status,
    look,
    words,
    // (At its narrowest the strip says what goes on, not who: the whole of it is the button's name.)
    short: SHORT[look] ?? words,
    said: own ? tokensOf(conv, run) : null,
    full: own ? leadContext(conv, run) : null,
  }
}

/** Whether the strip has a Stop (or Resume) of its own: while something runs, or everything is held. */
const stopsNow = (hold: Hold, now: Now, conv: ConvState | null) =>
  hold.held || hold.running > 0 || now.look === 'run' || (now.look === 'wait' && !!conv && activeRun(conv) !== null)

type Panel = ReturnType<typeof usePanel<HTMLDivElement>>
type Holding = Omit<ReturnType<typeof useHold>, 'fresh' | 'read' | 'failed'>

/** The name of Stop everything's panel. */
const holdName = (hold: Hold) => (hold.held ? 'Everything is held' : 'Stop everything')

/** The open chat's tokens and how full its lead's context is, beside the state: what is known of them. */
const Numbers = ({ said, full }: Pick<ReturnType<typeof saidOf>, 'said' | 'full'>) =>
  (said || full) && (
    <span className="now-numbers">
      {said && <span className="now-tokens">{full ? `${said}, ` : said}</span>}
      {full}
    </span>
  )

/** The state in words, and its panel - where Stop everything asks, while the strip has no Stop. */
function StateButton({
  at,
  now,
  lost,
  stops,
  holding,
  conv,
  place,
  onOpen,
  projects,
  projectId,
}: { at: Panel; now: Now; lost: boolean; stops: boolean; holding: Holding } & Pick<
  Props,
  'conv' | 'place' | 'onOpen' | 'projects' | 'projectId'
>) {
  // Stop everything pressed in the panel: its question stands there in its place.
  const [asking, setAsking] = useState(false)
  if (asking && !at.open) setAsking(false)
  const { hold } = holding
  const { status, look, words, short, said, full } = saidOf(conv, now, lost)
  const [tone, fill] = CELL[look]
  // A chat picked in the panel: the panel closed, the chat opened.
  const pick = (id: string) => {
    at.close()
    onOpen(id)
  }
  const go = goOf(now, conv?.conversation.id, pick)
  const asks = asking && hold
  const ask = () => {
    setAsking(true)
    at.panel.current?.focus() // (the button pressed goes with what it stood in)
  }
  return (
    <>
      <button
        ref={at.button}
        type="button"
        className={`now now-${look}`}
        data-run={status}
        aria-haspopup="dialog"
        aria-expanded={at.open}
        aria-label={[words, said, full].filter(Boolean).join(', ')}
        title={words}
        onClick={() => (at.open ? at.close() : at.setOpen(true))}
      >
        <Cell tone={tone} fill={fill} label={words} hidden />
        <b className="now-words">{words}</b>
        <b className="now-short">{short}</b>
        <Numbers said={said} full={full} />
      </button>
      {at.open && (
        <div
          ref={at.panel}
          tabIndex={-1}
          className="allow-list-panel bar-panel"
          role="dialog"
          aria-label={asks ? holdName(asks) : 'What is going on'}
        >
          {asks ? (
            <HoldPanel {...holding} hold={asks} onOpen={onOpen} close={at.close} />
          ) : (
            <NowPanel
              now={now}
              conv={conv}
              lost={lost}
              held={!!hold?.held}
              place={place}
              stop={hold && !stops ? ask : undefined}
              onGo={go}
              onWork={onWorkToo(now, conv, projectId)}
              list={listOf(now, projects, pick)}
              others={othersOf(now, projects, pick)}
            />
          )}
        </div>
      )}
    </>
  )
}

/** Stop while something runs, Resume while everything is held; `onFocused` is told whether the focus is on it. */
function StopButton({ at, held, onFocused }: { at: Panel; held: boolean; onFocused: (on: boolean) => void }) {
  const [name, title, word] = held
    ? ['Held · Resume', 'Held: what was stopped and what is held, and Resume', 'Resume']
    : ['Stop everything', 'Stop every answer and agent in every chat, and hold what starts by itself', 'Stop']
  return (
    <button
      ref={at.button}
      type="button"
      className={`stop-button${held ? ' hold-held' : ''}`}
      // (Named here: at its narrowest the strip shows its sign alone.)
      aria-label={name}
      aria-haspopup="dialog"
      aria-expanded={at.open}
      title={title}
      onFocus={() => onFocused(true)}
      onBlur={() => onFocused(false)}
      onClick={() => (at.open ? at.close() : at.setOpen(true))}
    >
      {held ? <Play size={12} aria-hidden /> : <Stop size={12} weight="fill" aria-hidden />}
      <span className="stop-word">{word}</span>
    </button>
  )
}

/**
 * In the strip, on every page: what goes on, in words, with the open chat's tokens and how full its lead's context is, and
 * its panel; beside it one Stop for every answer of every chat while something runs - Resume while everything is held.
 * Stop asks first, saying what runs and what will be held.
 */
export function RunStatus({ conv, connection, board, boardFailed, every, place, onOpen, projects, projectId }: Props) {
  const state = usePanel()
  const stop = usePanel()
  const stamp = conv ? conv.runs.map(run => run.status).join() : ''
  const { fresh, read, failed, ...holding } = useHold(every, stamp, state.open || stop.open)
  const { hold } = holding
  const now = nowOf(conv, board, hold, { fresh, read })
  // (What it says of the other chats rests on reads that have no answer now: as lost as the open chat's own events.)
  const lost = connection === 'reconnecting' || ((failed || boardFailed) && !goesOn(nowIn(conv)))
  const stops = !!hold && (stop.open || stopsNow(hold, now, conv))
  // The Stop gone while the focus was on it (nothing runs any more): the focus on the state, which has it now.
  const focused = useRef(false)
  const stateButton = state.button
  useLayoutEffect(() => {
    if (stops || !focused.current) return
    focused.current = false
    stateButton.current?.focus()
  }, [stops, stateButton])
  return (
    <>
      <StateButton
        at={state}
        now={now}
        lost={lost}
        stops={stops}
        holding={holding}
        conv={conv}
        place={place}
        onOpen={onOpen}
        projects={projects}
        projectId={projectId}
      />
      {stops && <StopButton at={stop} held={hold.held} onFocused={on => (focused.current = on)} />}
      {stop.open && hold && (
        <div
          ref={stop.panel}
          tabIndex={-1}
          className="allow-list-panel bar-panel hold-panel"
          role="dialog"
          aria-label={holdName(hold)}
        >
          <HoldPanel {...holding} hold={hold} onOpen={onOpen} close={stop.close} />
        </div>
      )}
    </>
  )
}
