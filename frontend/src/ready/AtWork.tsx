import {
  BookOpen,
  Bug,
  Code,
  Crown,
  Eye,
  GithubLogo,
  type Icon,
  MagnifyingGlass,
  PaintBrush,
  Robot,
  TestTube,
} from '@phosphor-icons/react'
import { type CSSProperties, useId, useState } from 'react'
import { AGENT_STATUS, titleOf } from '../agents/agentStatus'
import { api } from '../api/client'
import type { WorkAgent, WorkWatch } from '../api/types'
import { since } from '../board/columns'
import { watchStop } from '../chat/StopButton'
import { useAsk } from '../memory/useAsk'
import { usePressGuard } from './usePressGuard'

/** Open a chat - `runId`: at that message's answer; `agentId`: with that agent's window. */
export type OpenWork = (conversationId: string, at?: { runId: string; agentId?: string }) => void

/** Whether an agent waits for your answer: it is not counted as working, and its card is what stands on the page. */
export const asks = (agent: WorkAgent) => agent.status === 'waiting_approval' || agent.status === 'proposed'

const ICON: Record<string, Icon> = {
  Orchestrator: Crown,
  Coder: Code,
  Tester: TestTube,
  Reviewer: Eye,
  Researcher: MagnifyingGlass,
  'UI designer': PaintBrush,
  'Docs writer': BookOpen,
  Debugger: Bug,
}
const iconOf = (who: string): Icon => ICON[who.replace(/ \d+$/, '')] ?? Robot

/** One who works, as its cell says it. */
interface Cell {
  key: string
  icon: Icon
  what: string
  /** At its right: how long, or how far. */
  word: string
  who: string
  foot: string
  /** The cell's name, whole. */
  name: string
  open: () => void
  stop: { path: string; label: string; title: string } | null
  /** How much of a GitHub watch is done, 0 to 1; undefined for an agent, whose progress is not known. */
  part?: number
}

/** An agent's Stop: what it asks the server, its name and what it does; null: it is not stopped alone. */
export function stopOf(agent: WorkAgent): Cell['stop'] {
  if (!agent.stoppable) return null
  const who = titleOf(agent.name)
  const sub = agent.depth > 0
  return {
    path: sub ? `/agents/${agent.id}/stop` : `/runs/${agent.run_id}/cancel`,
    label: `Stop ${who}`,
    title: sub ? `Stop ${who}: its work so far is kept` : 'Stop its answer',
  }
}

function agentCell(agent: WorkAgent, onOpen: OpenWork): Cell {
  const who = titleOf(agent.name)
  const status = AGENT_STATUS[agent.status][0]
  const time = agent.started_at ? since(agent.started_at) : null
  const on = agent.model_id ? `${who}, on ${agent.model_id}` : who
  // (An Orchestrator's task is what you asked; an answer KOLONİ began has none: its chat says what it is on.)
  const what = agent.task ?? `“${agent.chat}”`
  const sub = agent.depth > 0
  const works = agent.status === 'running'
  return {
    key: agent.id,
    icon: iconOf(who),
    what,
    word: works ? (time ?? '') : status,
    who: on,
    foot: works ? status : (time ?? ''),
    name: `Open ${who}: ${what}. ${[status, time, agent.model_id].filter(Boolean).join(', ')}`,
    open: () => onOpen(agent.conversation_id, { runId: agent.run_id, agentId: sub ? agent.id : undefined }),
    stop: stopOf(agent),
  }
}

function watchCell(watch: WorkWatch, onOpen: OpenWork): Cell {
  const done = watch.done ?? 0
  const far = watch.total ? `${done} of ${watch.total}` : 'no check listed yet'
  return {
    key: watch.id,
    icon: GithubLogo,
    what: `Checks of ${watch.what}`,
    word: far,
    who: 'GitHub',
    foot: '',
    name: `Open the chat that watches ${watch.what}. GitHub’s checks: ${watch.total ? `${far} done` : far}`,
    open: () => onOpen(watch.conversation_id),
    stop: watchStop(watch),
    part: watch.total ? Math.min(1, done / watch.total) : 0,
  }
}

/** Where the i-th cell stands with `n` side by side: every second column half a cell lower. */
const rowIn = (i: number, n: number) => 2 * Math.floor(i / n) + ((i % n) % 2 ? 2 : 1)
/** Its place at two, three and four columns; which holds is the frame's width's to say (theme/work.css). */
const placeOf = (i: number, part?: number) =>
  ({
    '--r2': rowIn(i, 2),
    '--r3': rowIn(i, 3),
    '--r4': rowIn(i, 4),
    ...(part === undefined ? {} : { '--part': `${Math.round(part * 100)}%` }),
  }) as CSSProperties

/** No cell to show: nobody is at work - or it is not read yet. */
const Nobody = ({ read }: { read: boolean }) => (
  <div className="wk-calm">
    {read ? (
      <>
        <b>No agent is at work</b>
        <span>Ask for something in a chat; who works on it shows here.</span>
      </>
    ) : (
      <span>Reading who is at work…</span>
    )}
  </div>
)

/**
 * Who is at work in the project's chats, and GitHub's checks KOLONİ watches for them: a cell each, always one height -
 * the frame's width changes how many stand side by side. A cell opens its window; past a few (4, 7 or 10, as the frame is
 * wide), "Show all".
 */
export function AtWorkNow(props: {
  /** null: not read yet. */
  agents: WorkAgent[] | null
  watches: WorkWatch[]
  onOpen: OpenWork
  onStopped: () => void
}) {
  const { agents, watches, onOpen, onStopped } = props
  const id = useId()
  const [all, setAll] = useState(false)
  const stopping = useAsk()
  const cells = [
    ...(agents ?? []).filter(agent => !asks(agent)).map(agent => agentCell(agent, onOpen)),
    ...watches.map(watch => watchCell(watch, onOpen)),
  ]
  const guard = usePressGuard(cells.map(cell => cell.key).join(), Number(all))
  const n = cells.length
  return (
    <section className="wk-frame wk-atwork" aria-labelledby={id}>
      <div className="wk-bar">
        <h3 id={id}>At work now</h3>
        {n > 0 && <span>{n}</span>}
      </div>
      {n === 0 && <Nobody read={agents !== null} />}
      {n > 0 && (
        <div className="wk-box" {...guard.on} aria-busy={guard.settling}>
          <ul className={`wk-cells${all ? ' wk-cells-all' : ''}`}>
            {cells.map((cell, i) => (
              <li
                key={cell.key}
                className={`wk-cell${cell.part === undefined ? '' : ' wk-cell-part'}`}
                style={placeOf(i, cell.part)}
              >
                <button
                  type="button"
                  className="wk-cell-go"
                  aria-label={cell.name}
                  title={cell.what}
                  onClick={cell.open}
                />
                <span className="wk-cell-top">
                  <cell.icon size={16} aria-hidden="true" />
                  <b>{cell.what}</b>
                  <span>{cell.word}</span>
                </span>
                <span className="wk-cell-who">{cell.who}</span>
                <span className="wk-cell-foot">
                  <span>{cell.foot}</span>
                  {cell.stop && (
                    <button
                      type="button"
                      data-guarded
                      aria-label={cell.stop.label}
                      title={cell.stop.title}
                      disabled={stopping.busy}
                      onClick={() => {
                        const { path } = cell.stop!
                        void stopping.ask(async () => void (await api.post(path))).then(ok => ok && onStopped())
                      }}
                    >
                      Stop
                    </button>
                  )}
                </span>
              </li>
            ))}
          </ul>
          {stopping.error && (
            <p role="alert" className="wk-refused">
              Not stopped: {stopping.error}
            </p>
          )}
          {guard.refused && (
            <p role="alert" className="wk-refused">
              The list changed while you were pressing: nothing was stopped.
            </p>
          )}
          {/* (Whether there are more than the frame shows is its width's to say: the button stands only then.) */}
          {n > 4 && (
            <button
              type="button"
              className={`usage-open wk-more${n > 7 ? ' wk-more-8' : ''}${n > 10 ? ' wk-more-11' : ''}`}
              aria-expanded={all}
              onClick={() => setAll(was => !was)}
            >
              {all ? 'Show fewer' : `Show all ${n}`}
            </button>
          )}
        </div>
      )}
    </section>
  )
}
