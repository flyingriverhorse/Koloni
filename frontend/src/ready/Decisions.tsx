import { useEffect, useId, useState } from 'react'
import { api, errorText } from '../api/client'
import type { Decision, DecisionLog } from '../api/types'
import { OPEN_TODO } from '../chat/TodoCards'
import { useAsk } from '../memory/useAsk'
import { useApp } from '../state/store'
import { decisionsOf, fineLine, heardOf, markdown, newestLine, stamp, weekStart, whoOf } from './decisionLog'
import { Line } from './Line'
import { DECIDED } from './ready'
import { usePressGuard } from './usePressGuard'

const MOST = 5 // rows shown before "Show all"
const LINK: Record<Decision['link']['kind'], string> = {
  question: 'The question',
  command: 'The command',
  task: 'The task',
  agent: 'The agent',
  noted: 'The chat',
}

/** Reads the project's decision log from a moment on - `unseen`: what waits for your OK, of any age. Throws ApiError. */
export type LoadDecisions = (since: string | null, unseen?: boolean) => Promise<DecisionLog>

/** What is read of the log: `shown` - what waits for your OK first, of any age, then the rest of the week -, and how many
 *  were made since you last looked (null: more than is known; undefined: read with no last look). */
interface Read {
  shown: DecisionLog
  fresh?: number | null
}

/** How many of a log's rows are from `since` on; null where it has more than it gives, all of them from then on. */
export function madeSince(log: DecisionLog, since: string): number | null {
  const rows = log.rows.filter(row => new Date(row.at) >= new Date(since))
  return log.more && rows.length === log.rows.length ? null : rows.length
}

/**
 * The project's decisions of this week - and since `last`, where that is longer ago -, with those not seen of any age:
 * read again after your OK or Change, on what the store hears change them (a task decided, a card answered or changed;
 * the Board's count)
 * and when the window comes back.
 */
export function useDecisions(onLoad: LoadDecisions, last: string | null) {
  const [read, setRead] = useState<Read | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [again, setAgain] = useState(0)
  const heard = useApp(s => heardOf(s.backlog, s.conv))
  const decided = useApp(s => s.board?.decided) // (another chat's too)
  const week = weekStart()
  const from = last && last < week ? last : week
  useEffect(() => {
    const back = () => setAgain(n => n + 1)
    window.addEventListener('focus', back)
    return () => window.removeEventListener('focus', back)
  }, [])
  useEffect(() => {
    let live = true
    Promise.all([onLoad(from), onLoad(null, true)]).then(
      ([log, unseen]) => {
        if (!live) return
        const first = new Set(unseen.rows.map(row => row.id))
        const rows = [...unseen.rows, ...log.rows.filter(row => !first.has(row.id))]
        setRead({
          shown: { ...log, rows, more: log.more || unseen.more },
          fresh: last ? madeSince(log, last) : undefined,
        })
        setError(null)
      },
      err => live && setError(errorText(err)),
    )
    return () => {
      live = false
    }
  }, [onLoad, from, last, again, heard, decided])
  return { read, error, reread: () => setAgain(n => n + 1) }
}

/**
 * Decided for you (karar defteri): what was decided for you in the project - by the Orchestrator, KOLONİ's judge or a
 * rule of yours - a line each, those you have not seen first; opened, with why, from the record, and your Change where it
 * still works. Copy as Markdown copies it as masked as shown.
 */
export function Decisions({
  log,
  error,
  onDone,
  onOpenChat,
}: {
  log: DecisionLog | null
  error: string | null
  onDone: () => void
  /** Opens a chat: where a decision's card, command or agent is. */
  onOpenChat?: (conversationId: string) => void
}) {
  const id = useId()
  const unseen = log?.rows.filter(row => row.seen === false).length ?? 0
  return (
    <section id={DECIDED} tabIndex={-1} aria-labelledby={`${id} ${id}n`} className="wk-list wk-decided">
      <header>
        <h3 id={id}>Decided for you</h3>
        <span id={`${id}n`}>{unseen > 0 && `${unseen} new`}</span>
      </header>
      {error && (
        <div role="alert" className="alert">
          The decisions could not be read: {error}
        </div>
      )}
      {!log && !error && <p className="wk-quiet">Reading what was decided…</p>}
      {log && <Body log={log} onOpenChat={onOpenChat} onDone={onDone} />}
    </section>
  )
}

type Done = (said?: string) => void

interface BodyProps {
  log: DecisionLog
  onOpenChat?: (id: string) => void
  onDone: () => void
}

function Body({ log, onOpenChat, onDone }: BodyProps) {
  const [all, setAll] = useState(false)
  const [said, setSaid] = useState<string | null>(null)
  // (One you said OK to here keeps its place, new or not: the rows under your pointer do not move.)
  const [kept, setKept] = useState<ReadonlyMap<string, number>>(new Map())
  const first = (row: Decision) => row.seen === false || kept.has(row.id)
  const rows = log.rows.filter(row => !kept.has(row.id))
  for (const row of log.rows.filter(row => kept.has(row.id)).sort((a, b) => kept.get(a.id)! - kept.get(b.id)!))
    rows.splice(kept.get(row.id)!, 0, row)
  const shown = rows.filter((row, i) => all || first(row) || i < MOST)
  // (With what a row's buttons are and do: its agent finished, Change becomes Change and redo.)
  const guard = usePressGuard(
    shown.length > 0 ? JSON.stringify(shown.map(row => [row.id, row.undo, row.answer, row.options])) : '',
    Number(all),
  )
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(markdown(log, 'this week, and what you have not seen'))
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
    <div className="wk-guarded" {...guard.on} aria-busy={guard.settling}>
      {guard.refused && (
        <p role="alert" className="wk-refused">
          The list changed while you were pressing: nothing was done.
        </p>
      )}
      {rows.length === 0 && <p className="wk-quiet">Nothing was decided for you this week.</p>}
      {rows.length > 0 && (
        <ol aria-label="Decisions, newest first" data-guarded>
          {shown.map((row, i) => (
            <Row
              key={row.id}
              row={row}
              onOpenChat={onOpenChat}
              onDone={done}
              onOk={() => setKept(was => new Map(was).set(row.id, i))}
            />
          ))}
        </ol>
      )}
      <p className="wk-foot">
        {rows.length > shown.length && (
          <button type="button" className="usage-open" onClick={() => setAll(true)}>
            Show all {rows.length}
          </button>
        )}
        {rows.length > 0 && (
          <button type="button" className="usage-open" onClick={() => void copy()}>
            Copy as Markdown
          </button>
        )}
        {said && <span role="status">{said}</span>}
        {log.more && <span>{newestLine(log.rows.length)}</span>}
        {log.judge_fine > 0 && <span className="wk-foot-end">{fineLine(log.judge_fine)}</span>}
      </p>
    </div>
  )
}

interface RowProps {
  row: Decision
  onOpenChat?: (id: string) => void
  onDone: Done
  onOk: () => void
}

/** A command, or what a command read: its words are code, and stand in the opened row alone. */
const isCode = (row: Decision) => row.kind === 'command' || row.kind === 'read'

/** A row: KOLONİ's sentence and the words it is of - an agent's or a model's, shown as quotes, never as markup -, who
 *  and when; OK on it while you have not seen it; opened, why, where it is and what you can still do about it. */
function Row({ row, onOpenChat, onDone, onOk }: RowProps) {
  const [open, setOpen] = useState(false)
  // (Kept with the row, not its form: what you type outlives the row folded and opened again.)
  const [words, setWords] = useState<string | null>(null)
  const { busy, error, ask } = useAsk()
  // (read again either way: refused, it may have moved on since the row was read - its row says so)
  const act: Act = (what, said) => void ask(what).then(fine => onDone(fine ? said : undefined))
  const fresh = row.seen === false
  return (
    <Line
      stands={fresh ? 'yours' : 'done'}
      word={fresh ? 'waits for your OK' : 'seen'}
      quiet
      what={
        <>
          {row.what}
          {row.quote && !isCode(row) && (
            <>
              {': '}
              <q>{row.quote}</q>
            </>
          )}
          {row.answer && ` → ${row.answer}`}
        </>
      }
      marks={fresh ? ['new'] : []}
      facts={[whoOf(row), stamp(row.at)]}
      open={open}
      onOpen={() => setOpen(was => !was)}
      button={
        fresh && (
          <button
            type="button"
            className="btn btn-small"
            title="You have seen it: it changes nothing else"
            disabled={busy}
            onClick={event => {
              // (The button goes with its press: the focus stays on its row.)
              event.currentTarget.closest('li')?.querySelector('button')?.focus()
              onOk()
              act(() => ok(row))
            }}
          >
            OK
          </button>
        )
      }
      error={error}
    >
      {isCode(row) && row.quote && (
        <p>
          <code>{row.quote}</code>
        </p>
      )}
      {row.why && (
        <p>
          Why: <q>{row.why}</q>
        </p>
      )}
      {row.lines && <Lines lines={row.lines} />}
      <Rest row={row} onOpenChat={onOpenChat} busy={busy} act={act} words={words} onWords={setWords} />
    </Line>
  )
}

/** A turn's commands run where Full auto's judge could not look (`kind` "unasked"): its count, and each line on unfold. */
function Lines({ lines }: { lines: NonNullable<Decision['lines']> }) {
  return (
    <details>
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

/** Your Change of a To-do choice, the other way - only in the state its row showed (`expect`): one moved on since is
 *  refused, never an agent's change dropped or applied by it. (A question's row has no Change since k-soru-2: the
 *  Orchestrator answers for you no more - an old row has Change and redo once its agent has finished.) */
async function change(row: Decision): Promise<void> {
  const s = useApp.getState()
  const added = row.answer === 'Add'
  await api.post(`/backlog/${recordOf(row)}/decide`, {
    decision: added ? 'reject' : 'approve',
    expect: added ? 'added' : 'proposed',
  })
  await Promise.all([s.loadBacklog(), s.loadBoard()])
}

/** Change and redo: your answer in place of the Orchestrator's on a card whose agent has finished, and a new turn of its
 *  chat that goes on with it - KOLONİ's message, never yours. Refused (409) where it moved on since the row was read. */
async function redo(row: Decision, answer: string): Promise<void> {
  await api.post(`${decisionsOf(useApp.getState().projectId)}/${recordOf(row)}/redo`, { answer })
}

/** The other answers Change - or Change and redo - can give a row: a card's, as kept; a To-do choice's, the other way. */
const choicesOf = (row: Decision) =>
  row.undo === 'none' ? [] : row.kind === 'task' ? [row.answer === 'Add' ? 'Reject' : 'Add'] : (row.options ?? [])

type Act = (what: () => Promise<void>, said?: string) => void

/** A row's Change buttons, one an answer: to the agent while it works - or, its agent finished, Change and redo, which
 *  says what it costs (no figure: KOLONİ has no estimate of a turn's cost). */
function Changes({ row, busy, act }: { row: Decision; busy: boolean; act: Act }) {
  const again = row.undo === 'change_and_redo'
  const [word, what, said] = again
    ? (['Change and redo', redo, 'Its chat started a new answer'] as const)
    : (['Change', change, undefined] as const)
  // (what it costs: on the row, and on its buttons)
  const costs = 'starts a new answer'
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
      {again && <span className="muted">{costs}</span>}
    </>
  )
}

/** How a row with no Change is undone: by the Revert of the change it made, or not at all, and why; null: nothing said. */
function undoSaid(row: Decision): string | null {
  if (row.undo === 'revert') return 'Revert on its change can take it back, unless the file changed since'
  if (row.undo !== 'none' || !row.undo_reason) return null
  // (a noted decision a later one replaced: no Change, and nothing to undo)
  return row.kind === 'noted' ? row.undo_reason : `Can't be undone: ${row.undo_reason}`
}

interface RestProps {
  row: Decision
  onOpenChat?: (id: string) => void
  busy: boolean
  act: Act
  words: string | null
  onWords: (words: string | null) => void
}

/** What an opened row says last: why it can't be undone, Change while it works, and where it is. */
function Rest({ row, onOpenChat, busy, act, words, onWords }: RestProps) {
  const undone = undoSaid(row)
  return (
    <>
      {undone && <p className="muted">{undone}</p>}
      <div className="wk-acts">
        {row.kind !== 'noted' ? (
          <Changes row={row} busy={busy} act={act} />
        ) : (
          row.undo !== 'none' && <NotedChange row={row} busy={busy} act={act} words={words} onWords={onWords} />
        )}
        <RowLink row={row} onOpenChat={onOpenChat} />
        {row.chat && <span className="muted">in “{row.chat}”</span>}
      </div>
    </>
  )
}

/** Change on a decision the Orchestrator noted (0.1.11): what you decide instead, in your own words - into its turn while
 *  it works, else a turn of its chat. `words`: what is typed; null: not asked for yet. */
function NotedChange({ row, busy, act, words, onWords }: Omit<RestProps, 'onOpenChat'>) {
  if (words === null)
    return (
      <button type="button" className="btn btn-small" disabled={busy} onClick={() => onWords('')}>
        Change
      </button>
    )
  return (
    <form
      className="wk-change"
      onSubmit={event => {
        event.preventDefault()
        if (words.trim())
          act(
            () => api.post(`/decisions/${recordOf(row)}/change`, { words }).then(() => onWords(null)),
            'Sent to the Orchestrator',
          )
      }}
    >
      <input
        className="input"
        aria-label="What you decide instead"
        placeholder="What you decide instead…"
        maxLength={1000}
        autoFocus
        value={words}
        onChange={event => onWords(event.target.value)}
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
