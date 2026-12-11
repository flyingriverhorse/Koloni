import { useEffect, useId, useRef, useState } from 'react'
import { api, errorText } from '../api/client'
import type { Decision, DecisionLog } from '../api/types'
import { OPEN_TODO } from '../chat/TodoCards'
import { useAsk } from '../memory/useAsk'
import { useApp } from '../state/store'
import { since } from '../usage/period'
import { fineLine, heardOf, markdown, newestLine, stamp, weekStart, whoOf } from './decisionLog'

type Chip = 'left' | 'today' | 'week' | 'unseen'
const CHIPS: [Chip, string][] = [
  ['left', 'Since I left'],
  ['today', 'Today'],
  ['week', 'Week'],
  ['unseen', 'Not seen'],
]
const EMPTY: Record<Chip, string> = {
  left: 'Nothing was decided for you since you left.',
  today: 'Nothing was decided for you today.',
  week: 'Nothing was decided for you this week.',
  unseen: 'Nothing waits for your OK.',
}
const MOST = 5 // rows shown before "Show all"
const LINK: Record<Decision['link']['kind'], string> = {
  question: 'The question',
  command: 'The command',
  task: 'The task',
  agent: 'The agent',
  noted: 'The chat',
}

interface Props {
  /** Reads the project's decision log from a moment on - `unseen`: what waits for your OK, of any age. Throws
   *  ApiError. */
  onLoad: (since: string | null, unseen?: boolean) => Promise<DecisionLog>
  /** When the project's last ☾ Away started; null: it had none ("Since I left" is not offered). */
  leftAt: string | null
  /** Opens a chat: where a decision's card, command or agent is. */
  onOpenChat?: (conversationId: string) => void
  /** "Open in Ready for you" asked for it in view - "unseen": at Not seen; `onOpened` once it is. */
  asked?: 'unseen' | 'any' | null
  onOpened?: () => void
  /** How many were decided since you left, read with "Since I left" (the page's first line); null: more than the log
   *  gives. */
  onLeft?: (count: number | null) => void
}

/**
 * Ready for you's Decided for you (karar defteri): what was decided for you in the project in a period - by the
 * Orchestrator, KOLONİ's judge or a rule of yours - with why, from the record, and your OK and Change on it where they
 * still work. Copy as Markdown copies it as masked as shown.
 */
export function Decisions({ onLoad, leftAt, onOpenChat, asked = null, onOpened, onLeft }: Props) {
  const id = useId()
  // (Since I left first where there is a ☾ Away to have left by - known once it is read: so at the render.)
  const [picked, setPicked] = useState<Chip | null>(null)
  const chip = chipOf(picked, leftAt)
  const box = useRef<HTMLElement>(null)
  const { log, error, reread } = useLog(onLoad, chip, leftAt, onLeft)

  useEffect(() => {
    if (!asked) return
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (asked === 'unseen') setPicked('unseen')
    box.current?.scrollIntoView?.({ block: 'start' })
    box.current?.focus()
    onOpened?.()
  }, [asked, onOpened])

  return (
    <section ref={box} tabIndex={-1} aria-labelledby={id} className="decisions">
      <Head id={id} log={log} chip={chip} left={leftAt !== null} onPick={setPicked} />
      {error && (
        <div role="alert" className="alert">
          The decisions could not be read: {error}
        </div>
      )}
      {log && <Body key={chip} log={log} chip={chip} onOpenChat={onOpenChat} onDone={reread} />}
    </section>
  )
}

/**
 * The log as its chip asks it: read again after your OK or Change, on what the store hears change it (a task decided, a
 * card answered or changed, a command judged or seen) and when the window comes back. Another period - or another
 * project's reader - shows none of the last one's rows meanwhile, nor copies them as its.
 */
function useLog(
  onLoad: Props['onLoad'],
  chip: Chip,
  leftAt: string | null,
  onLeft: Props['onLeft'],
): { log: DecisionLog | null; error: string | null; reread: () => void } {
  const [log, setLog] = useState<DecisionLog | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [again, setAgain] = useState(0)
  const heard = useApp(s => heardOf(s.backlog, s.conv))
  const shown = useRef<[string, Props['onLoad']] | null>(null)
  const from = chip === 'left' && leftAt ? leftAt : chip === 'week' ? weekStart() : since('today')!
  useEffect(() => {
    const back = () => setAgain(n => n + 1)
    window.addEventListener('focus', back)
    return () => window.removeEventListener('focus', back)
  }, [])
  useEffect(() => {
    let live = true
    const key = `${chip} ${from}`
    if (shown.current?.[0] !== key || shown.current[1] !== onLoad) {
      shown.current = [key, onLoad]
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setLog(null)
    }
    ;(chip === 'unseen' ? onLoad(null, true) : onLoad(from)).then(
      read => {
        if (!live) return
        setLog(read)
        setError(null)
        if (chip === 'left') onLeft?.(read.more ? null : read.rows.length)
      },
      err => live && (setLog(null), setError(errorText(err))),
    )
    return () => {
      live = false
    }
  }, [onLoad, from, again, chip, onLeft, heard])
  return { log, error, reread: () => setAgain(n => n + 1) }
}

/** The period shown: the one picked - Since I left only where there is a ☾ Away to have left by -, else since you left
 *  where you did, else today. */
const chipOf = (picked: Chip | null, leftAt: string | null): Chip =>
  picked === 'left' && !leftAt ? 'today' : (picked ?? (leftAt ? 'left' : 'today'))

/** Its title - how many, how many not seen - and the period's chips. */
function Head(props: { id: string; log: DecisionLog | null; chip: Chip; left: boolean; onPick: (one: Chip) => void }) {
  const { id, log, chip, left, onPick } = props
  const unseen = log?.rows.filter(row => row.seen === false).length ?? 0
  return (
    <div className="decisions-head">
      <h2 id={id}>
        Decided for you{' '}
        <span className="muted">
          {log && `${log.rows.length}${log.more ? '+' : ''}`}
          {unseen > 0 && `, ${unseen} not seen`}
        </span>
      </h2>
      <div role="group" aria-label="Decisions since" className="chips decisions-chips">
        {CHIPS.filter(([one]) => one !== 'left' || left).map(([one, label]) => (
          <button key={one} type="button" className="chip" aria-pressed={chip === one} onClick={() => onPick(one)}>
            {label}
          </button>
        ))}
      </div>
    </div>
  )
}

type Done = (said?: string) => void

interface BodyProps {
  log: DecisionLog
  chip: Chip
  onOpenChat?: (id: string) => void
  onDone: () => void
}

function Body({ log, chip, onOpenChat, onDone }: BodyProps) {
  const [all, setAll] = useState(false)
  const [said, setSaid] = useState<string | null>(null)
  const fine = log.judge_fine > 0 && <p className="muted memory-hint">{fineLine(log.judge_fine)}</p>
  if (log.rows.length === 0)
    return (
      <>
        <p className="muted">{EMPTY[chip]}</p>
        {fine}
        {said && (
          <p role="status" className="muted">
            {said}
          </p>
        )}
      </>
    )
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(markdown(log, CHIPS.find(([one]) => one === chip)![1]))
      setSaid('Copied')
    } catch (err) {
      setSaid(`Not copied: ${errorText(err)}`)
    }
  }
  const done: Done = what => {
    setSaid(what ?? null)
    onDone()
  }
  return (
    <>
      <ol className="decisions-rows" aria-label="Decisions, newest first">
        {(all ? log.rows : log.rows.slice(0, MOST)).map(row => (
          <Row key={row.id} row={row} onOpenChat={onOpenChat} onDone={done} />
        ))}
      </ol>
      {log.more && <p className="muted memory-hint">{newestLine(log.rows.length)}</p>}
      {fine}
      <p className="decisions-foot">
        {!all && log.rows.length > MOST && (
          <button type="button" className="usage-open" onClick={() => setAll(true)}>
            Show all {log.rows.length}
          </button>
        )}
        <button type="button" className="btn btn-small" onClick={() => void copy()}>
          Copy as Markdown
        </button>
        {said && (
          <span role="status" className="muted">
            {said}
          </span>
        )}
      </p>
    </>
  )
}

/** Where a row is: its chat's title, or To-do. */
const whereOf = (row: Decision) => row.chat ?? (row.kind === 'task' ? 'To-do' : null)

/** A row: when, who, where, KOLONİ's sentence and the words it is of - an agent's or a model's, shown as quotes, never
 *  as markup - why, and what you can still do about it. */
function Row({ row, onOpenChat, onDone }: { row: Decision; onOpenChat?: (id: string) => void; onDone: Done }) {
  const where = whereOf(row)
  return (
    <li className="decision">
      <span className="muted decision-time">{stamp(row.at)}</span>
      <div className="decision-body">
        <span className="decision-head">
          <b className={`decision-who who-${row.who}`}>{whoOf(row)}</b>
          {where && <span className="muted decision-where">{where}</span>}
          {row.seen === false && (
            <span className="decision-unseen" title="Not seen yet: OK says you have">
              new
            </span>
          )}
        </span>
        <span>
          {row.what}
          {row.quote && (
            <>
              {': '}
              {row.kind === 'command' || row.kind === 'read' ? <code>{row.quote}</code> : <q>{row.quote}</q>}
            </>
          )}
          {row.answer && (
            <>
              {' → '}
              <b className="decided-a">{row.answer}</b>
            </>
          )}
        </span>
        {row.why && <q className="muted decision-why">{row.why}</q>}
        {row.kind === 'not_done' ? <NotDone row={row} onDone={onDone} /> : row.lines && <Lines lines={row.lines} />}
        <RowActions row={row} onOpenChat={onOpenChat} onDone={onDone} />
      </div>
    </li>
  )
}

/** A turn's commands run as with Full auto's judge off (`kind` "unasked"): its count, and each line on unfold. */
function Lines({ lines }: { lines: NonNullable<Decision['lines']> }) {
  return (
    <details className="decision-lines">
      <summary>{lines.length === 1 ? 'The command' : `The ${lines.length} commands`}</summary>
      <ul>
        {lines.map(line => (
          <li key={line.id}>
            <code>{line.command}</code>
          </li>
        ))}
      </ul>
    </details>
  )
}

/** A turn's "Not done this turn" (0.1.13): what the judge refused and the reads not read, each with why. Nothing runs
 *  from here: Allow and go on opens one turn of the chat in which the agent may do each allowed call once; Leave lets it
 *  be. Your own words in the chat work too. */
function NotDone({ row, onDone }: { row: Decision; onDone: Done }) {
  const { busy, error, ask } = useAsk()
  // (every line not said on yet, shown or not: the row shows 50)
  const open = row.open_lines ?? 0
  const post = (body: { allow?: string[]; leave?: string[]; every?: 'allow' | 'leave' }, allows: boolean) =>
    void ask(() => api.post(`/decisions/not-done/${recordOf(row)}`, { allow: [], leave: [], ...body })).then(fine =>
      onDone(fine && allows ? 'A new turn of its chat started' : undefined),
    )
  const say = (allow: string[], leave: string[]) => post({ allow, leave }, allow.length > 0)
  return (
    <div className="decision-lines">
      <ul aria-label="Not done this turn">
        {(row.lines ?? []).map(line => (
          <NotDoneLine key={line.id} line={line} busy={busy} say={say} />
        ))}
      </ul>
      {!!row.more_lines && <p className="muted">and {row.more_lines} more</p>}
      {open > 1 && (
        <p className="decision-actions">
          <button
            type="button"
            className="btn btn-small"
            disabled={busy}
            onClick={() => post({ every: 'allow' }, true)}
          >
            Allow all {open} and go on
          </button>
          <button
            type="button"
            className="btn btn-small"
            disabled={busy}
            onClick={() => post({ every: 'leave' }, false)}
          >
            Leave all {open}
          </button>
        </p>
      )}
      {open > 0 && <p className="muted memory-hint">or tell the Orchestrator what you want done</p>}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}

type Line = NonNullable<Decision['lines']>[number]
/** Your word on a line, told apart: allowed - and done once its call was made in the turn it opened - or left. */
const SAID: Record<NonNullable<Line['said']>, string> = { allowed: 'allowed', done: 'allowed · done', left: 'left' }

/** A line of "Not done this turn": the command or the read, why it was not done, and what you can say on it. */
function NotDoneLine({ line, busy, say }: { line: Line; busy: boolean; say: (a: string[], l: string[]) => void }) {
  return (
    <li>
      {line.kind === 'read' ? 'Read ' : 'Run '}
      <code>{line.command}</code>
      {line.why && <q className="muted decision-why">{line.why}</q>}
      {line.instead_of && <span className="muted decided-note"> (asked {line.instead_of})</span>}
      {line.seen ? (
        <span className="muted decided-note"> {SAID[line.said ?? 'left']}</span>
      ) : (
        <>
          {' '}
          <button type="button" className="btn btn-small" disabled={busy} onClick={() => say([line.id], [])}>
            Allow and go on
          </button>
          <button type="button" className="btn btn-small" disabled={busy} onClick={() => say([], [line.id])}>
            Leave
          </button>
        </>
      )}
    </li>
  )
}

/** The record a row is of, by its id ("answer:<question id>"). */
const recordOf = (row: Decision) => row.id.slice(row.id.indexOf(':') + 1)
/** Whether a row is of the open chat: its store is told at once, as its own box told it. */
const here = (row: Decision) =>
  row.conversation_id !== null && useApp.getState().conv?.conversation.id === row.conversation_id

/** Your OK on a row: it stays, seen. On a To-do task it decides nothing - the Orchestrator's word seen, the task as it is.
 *  The project's board is read again with it: the chat's line says its count (K1). */
async function ok(row: Decision): Promise<void> {
  await okOnly(row)
  await useApp.getState().loadBoard()
}

async function okOnly(row: Decision): Promise<void> {
  const s = useApp.getState()
  const id = recordOf(row)
  if (row.kind === 'task') return s.seenTask(id)
  if (row.kind === 'noted') return void (await api.post(`/decisions/${id}/ok`))
  if (row.kind === 'command') return commandOk(row, id)
  // (a turn's commands run as with the judge off: one OK, each of them seen)
  if (row.kind === 'unasked') return void (await Promise.all((row.lines ?? []).map(line => commandOk(row, line.id))))
  return here(row) ? s.decidedOk(id) : void (await api.post(`/questions/${id}/ok`))
}

/** Your OK on a command: the open chat's store is told at once. */
const commandOk = async (row: Decision, id: string) =>
  here(row) ? useApp.getState().commandSeen(id) : void (await api.post(`/commands/${id}/seen`))

/** Your Change: another answer, to the agent that asked while it works; a To-do choice the other way - only in the state
 *  its row showed (`expect`): one moved on since is refused, never an agent's change dropped or applied by it. */
async function change(row: Decision, answer: string): Promise<void> {
  const s = useApp.getState()
  const id = recordOf(row)
  if (row.kind === 'task') {
    const added = row.answer === 'Add'
    await api.post(`/backlog/${id}/decide`, {
      decision: added ? 'reject' : 'approve',
      expect: added ? 'added' : 'proposed',
    })
    await Promise.all([s.loadBacklog(), s.loadBoard()])
    return
  }
  if (here(row)) return s.decidedChange(id, answer)
  await api.post(`/questions/${id}/change`, { answer })
}

/** Change and redo: your answer in place of the Orchestrator's on a card whose agent has finished, and a new turn of its
 *  chat that goes on with it - KOLONİ's message, never yours. Refused (409) where it moved on since the row was read. */
async function redo(row: Decision, answer: string): Promise<void> {
  await api.post(`/projects/${useApp.getState().projectId}/decisions/${recordOf(row)}/redo`, { answer })
}

/** The other answers Change - or Change and redo - can give a row: a card's, as kept; a To-do choice's, the other way. */
const choicesOf = (row: Decision) =>
  row.undo === 'none' ? [] : row.kind === 'task' ? [row.answer === 'Add' ? 'Reject' : 'Add'] : (row.options ?? [])

type Act = (what: () => Promise<void>, said?: string) => void

/** A row's Change buttons, one an answer: to the agent while it works - or, its agent finished, Change and redo, which
 *  says what it costs (no figure: KOLONİ has no estimate of a turn's cost). */
function Changes({ row, busy, act }: { row: Decision; busy: boolean; act: Act }) {
  const again = row.undo === 'change_and_redo'
  const sent = row.kind === 'task' ? undefined : 'Sent to the agent that asked, while it works'
  const [word, what, said] = again
    ? (['Change and redo', redo, 'A new turn of its chat started'] as const)
    : (['Change', change, sent] as const)
  // (what it costs, and - a job's branch you pushed - what it adds to: on the row, and on its buttons)
  const costs = ['starts a new turn', row.undo_note].filter(Boolean).join('; ')
  return (
    <>
      {choicesOf(row).map(choice => (
        <button
          key={choice}
          type="button"
          className="btn btn-small"
          disabled={busy}
          title={again ? costs : undefined}
          onClick={() => act(() => what(row, choice), said)}
        >
          {word} → {choice}
        </button>
      ))}
      {again && <span className="muted decided-note">{costs}</span>}
    </>
  )
}

/** What can still be done about a row: where it is, your OK while it is not seen, and Change while it works - or why it
 *  can't be undone. */
function RowActions({ row, onOpenChat, onDone }: { row: Decision; onOpenChat?: (id: string) => void; onDone: Done }) {
  const { busy, error, ask } = useAsk()
  // (read again either way: refused, it may have moved on since the row was read - its row says so)
  const act: Act = (what, said) => void ask(what).then(fine => onDone(fine ? said : undefined))
  return (
    <div className="decision-actions">
      <RowLink row={row} onOpenChat={onOpenChat} />
      {row.seen === false && row.kind !== 'not_done' && (
        <button type="button" className="btn btn-small" disabled={busy} onClick={() => act(() => ok(row))}>
          OK
        </button>
      )}
      {row.kind === 'noted' ? (
        <NotedChange row={row} busy={busy} act={act} />
      ) : (
        <Changes row={row} busy={busy} act={act} />
      )}
      {row.undo === 'none' && row.undo_reason && (
        <span className="muted decided-note">can't be undone: {row.undo_reason}</span>
      )}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}

/** Change on a decision the Orchestrator noted (0.1.11): what you decide instead, in your own words - into its turn while
 *  it works, else a turn of its chat. */
function NotedChange({ row, busy, act }: { row: Decision; busy: boolean; act: Act }) {
  const [open, setOpen] = useState(false)
  const [words, setWords] = useState('')
  if (!open)
    return (
      <button type="button" className="btn btn-small" disabled={busy} onClick={() => setOpen(true)}>
        Change
      </button>
    )
  return (
    <form
      className="decision-change"
      onSubmit={event => {
        event.preventDefault()
        if (words.trim())
          act(
            () => api.post(`/decisions/${recordOf(row)}/change`, { words }).then(() => setOpen(false)),
            'Sent to the Orchestrator',
          )
      }}
    >
      <input
        className="input"
        aria-label="What you decide instead"
        placeholder="What you decide instead…"
        maxLength={1000}
        value={words}
        onChange={event => setWords(event.target.value)}
      />
      <button type="submit" className="btn btn-small" disabled={busy || !words.trim()}>
        Send
      </button>
    </form>
  )
}

/** Where a row's decision is: its task on To-do; the chat of its card, command or agent. */
function RowLink({ row, onOpenChat }: { row: Decision; onOpenChat?: (id: string) => void }) {
  const cid = row.conversation_id
  const open =
    row.link.kind === 'task'
      ? () => window.dispatchEvent(new CustomEvent(OPEN_TODO, { detail: row.link.id }))
      : cid && onOpenChat
        ? () => onOpenChat(cid)
        : null
  if (!open) return null
  const where = row.link.kind === 'task' ? 'on To-do' : 'in its chat'
  return (
    <button
      type="button"
      className="usage-open"
      aria-label={`${LINK[row.link.kind]} ${where}: ${row.what}`}
      onClick={open}
    >
      {LINK[row.link.kind]}
    </button>
  )
}
