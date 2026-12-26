import { Fragment, useId, useState } from 'react'
import type { CardDecision } from '../agents/DecisionCard'
import { errorText } from '../api/client'
import type { BacklogTask, BacklogTaskChange } from '../api/types'
import { count } from '../board/columns'
import { ordersSaid } from '../memory/memoryText'
import { useAsk } from '../memory/useAsk'
import { usePressGuard } from '../ready/usePressGuard'
import { STATUS_WORD } from './TodoParts'
import { declined } from './tree'

const FIELD_WORD: Record<string, string> = {
  title: 'Title',
  detail: 'Detail',
  criteria: 'Done when',
  priority: 'Priority',
  status: 'Status',
  kind: 'Type',
}

interface Asks {
  backlog: BacklogTask[] | null
  onDecide: (taskId: string, decision: CardDecision) => Promise<void>
  onChange: (taskId: string, change: BacklogTaskChange) => Promise<void>
}

/** Where adding a proposal puts it (review M2): its story, "(new)" where an agent's proposal opened it, and a bug said. */
const placeOf = (task: BacklogTask) =>
  [
    task.story_title && `In story “${task.story_title}”${task.story_by === 'agent' ? ' (new)' : ''}`,
    task.kind === 'bug' && 'bug',
  ]
    .filter(Boolean)
    .join(' · ')

// A field's value as the page says it: a status in its words ("done?" for review).
const shown = (field: string, value: unknown) =>
  field === 'status' ? STATUS_WORD[value as BacklogTask['status']] : String(value ?? 'none')

/** One of what waits for your word, as it is listed: its kind, its row's name and second line, and its buttons. */
interface Wait {
  key: string
  task: BacklogTask
  kind: 'new task' | 'change'
  name: string
  line: string
  buttons: [label: string, decision: CardDecision][]
}

/** A task an agent proposed. (Who is known only as "an agent", but for the Scout's, with the words it came from.) */
const proposal = (task: BacklogTask): Wait => ({
  key: `${task.id}:new`,
  task,
  kind: 'new task',
  name: `Proposed task: ${task.title}`,
  line: [
    task.po?.why
      ? `Proposed by the Scout, from: “${task.po.why}”`
      : task.created_by === 'agent' && 'Proposed by an agent',
    // (As a text that read like orders is told everywhere: the rule, never the text - here the task is the text.)
    task.po?.injection?.length && `${ordersSaid(task.po.injection)}; read them before you add it`,
    placeOf(task),
    task.detail,
    task.criteria && `Done when: ${task.criteria}`,
  ]
    .filter(Boolean)
    .join(' · '),
  buttons: [
    ['Add to To-do', 'approve'],
    ['Not wanted', 'reject'],
  ],
})

/** A change an agent proposed, in its words. */
const change = (task: BacklogTask): Wait => ({
  key: `${task.id}:change`,
  task,
  kind: 'change',
  name: `Proposed change: ${task.title}`,
  line: Object.entries(task.pending ?? {})
    .map(
      ([field, value]) =>
        `${FIELD_WORD[field] ?? field} ${shown(field, task[field as keyof BacklogTask])} → ${shown(field, value)}`,
    )
    .join(' · '),
  buttons: [
    ['Change', 'approve'],
    ['Reject', 'reject'],
  ],
})

/** What waits for your word: the tasks proposed, then the changes. (A task at "done?" asks for its Done on its row.) */
export const waitsOf = (tasks: BacklogTask[]): Wait[] => [
  ...tasks.filter(task => task.status === 'proposed' && !declined(task)).map(proposal),
  ...tasks.filter(task => task.pending).map(change),
]

/** One decision's row. Its second line is never cut: what is decided is read whole before its button. */
function Decision({
  wait,
  off,
  failed,
  onDecide,
  onChange,
}: { wait: Wait; off: boolean; failed?: string } & Omit<Asks, 'backlog'>) {
  const { busy, error, ask } = useAsk()
  const [editing, setEditing] = useState(false)
  const { task } = wait
  const said = error ?? failed
  return (
    // Several rows stand on the page: each is a group named by its task, so their buttons are told apart.
    <li role="group" aria-label={wait.name} className="wk-wait">
      <span className="wk-mark">{wait.kind}</span>
      <div className="wk-wait-text">
        <b>{task.title}</b>
        {task.priority !== 'normal' && <span className="wk-mark">{task.priority}</span>}
        {wait.line && <p>{wait.line}</p>}
        {said && (
          <p role="alert" className="wk-refused">
            {said}
          </p>
        )}
      </div>
      {editing ? (
        <ProposalEdit
          task={task}
          busy={busy}
          onAdd={fields =>
            ask(async () => {
              await onChange(task.id, fields)
              await onDecide(task.id, 'approve')
            })
          }
          onCancel={() => setEditing(false)}
        />
      ) : (
        <div className="wk-acts" data-guarded>
          {wait.buttons.map(([label, decision], i) => (
            <Fragment key={label}>
              <button
                type="button"
                className={i === 0 ? 'btn btn-small btn-primary' : 'btn btn-small'}
                disabled={busy || off}
                onClick={() => void ask(() => onDecide(task.id, decision))}
              >
                {label}
              </button>
              {i === 0 && wait.kind === 'new task' && (
                <button type="button" className="btn btn-small" disabled={busy || off} onClick={() => setEditing(true)}>
                  Edit
                </button>
              )}
            </Fragment>
          ))}
        </div>
      )}
    </li>
  )
}

/** A proposed task's Edit (6 Nov): its title and detail as you want them, then Add to To-do. */
function ProposalEdit({
  task,
  busy,
  onAdd,
  onCancel,
}: {
  task: BacklogTask
  busy: boolean
  onAdd: (fields: { title: string; detail: string | null }) => Promise<boolean>
  onCancel: () => void
}) {
  const [title, setTitle] = useState(task.title)
  const [detail, setDetail] = useState(task.detail ?? '')
  const id = `proposal-${task.id}`
  return (
    <form
      className="wk-wait-edit"
      onSubmit={event => {
        event.preventDefault()
        void onAdd({ title: title.trim(), detail: detail.trim() || null })
      }}
    >
      <div className="field">
        <label htmlFor={`${id}-title`}>Title</label>
        <input
          id={`${id}-title`}
          className="input"
          autoFocus
          required
          maxLength={200}
          value={title}
          onChange={e => setTitle(e.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor={`${id}-detail`}>Detail</label>
        <textarea
          id={`${id}-detail`}
          className="input"
          rows={2}
          maxLength={4000}
          value={detail}
          onChange={e => setDetail(e.target.value)}
        />
      </div>
      <div className="wk-acts" data-guarded>
        <button type="submit" className="btn btn-small btn-primary" disabled={busy || !title.trim()}>
          Add to To-do
        </button>
        <button type="button" className="btn btn-small" disabled={busy} onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  )
}

/**
 * What on To-do waits for your word, over the stories while there is any: a task an agent proposed, a change one
 * proposed. The new tasks are approved together - one after another, each as its own button does it, one that fails
 * left on its row with why.
 */
export function Waiting({ backlog, onDecide, onChange }: Asks) {
  const id = useId()
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const waits = waitsOf(backlog ?? [])
  // (One guard for all of it: an agent may change what it proposed, and a row that goes or comes moves the others.)
  const guard = usePressGuard(
    waits.length > 0 ? JSON.stringify(waits.map(({ key, task, line }) => [key, task.title, task.priority, line])) : '',
    0,
  )
  if (waits.length === 0) return null
  const proposals = waits.filter(wait => wait.kind === 'new task')
  async function approveAll() {
    setBusy(true)
    const failed: Record<string, string> = {}
    for (const { key, task } of proposals) {
      try {
        await onDecide(task.id, 'approve')
      } catch (err) {
        failed[key] = errorText(err)
      }
    }
    setErrors(failed)
    setBusy(false)
  }
  return (
    <section className="wk-list wk-waiting" aria-labelledby={id} {...guard.on} aria-busy={guard.settling}>
      <header>
        <h3 id={id}>
          Waiting for your word <span className="muted">{waits.length}</span>
        </h3>
        {proposals.length > 1 && (
          <button
            type="button"
            className="btn btn-small btn-primary"
            data-guarded
            disabled={busy}
            onClick={() => void approveAll()}
          >
            Approve all {count(proposals.length, 'proposal')}
          </button>
        )}
      </header>
      <ul>
        {waits.map(wait => (
          <Decision
            key={wait.key}
            wait={wait}
            off={busy}
            failed={errors[wait.key]}
            onDecide={onDecide}
            onChange={onChange}
          />
        ))}
      </ul>
      {/* (Under the rows: said over them it would move them once more.) */}
      {guard.refused && (
        <p role="alert" className="wk-refused">
          The list changed while you were pressing: nothing was done.
        </p>
      )}
    </section>
  )
}

/** The Scout's proposals the Orchestrator rejected at Full auto, folded: still yours to add. */
export function Declined({ backlog, onDecide }: Pick<Asks, 'backlog' | 'onDecide'>) {
  const tasks = (backlog ?? []).filter(declined)
  if (tasks.length === 0) return null
  return (
    <details className="wk-list wk-declined">
      <summary>Rejected by the Orchestrator ({tasks.length})</summary>
      <ul>
        {tasks.map(task => (
          <DeclinedRow key={task.id} task={task} onDecide={onDecide} />
        ))}
      </ul>
    </details>
  )
}

function DeclinedRow({ task, onDecide }: { task: BacklogTask } & Pick<Asks, 'onDecide'>) {
  const { busy, error, ask } = useAsk()
  return (
    <li role="group" aria-label={`Rejected: ${task.title}`} className="wk-wait">
      <div className="wk-wait-text">
        <b>{task.title}</b>
        {task.po?.lead_why && <p>“{task.po.lead_why}”</p>}
        {error && (
          <p role="alert" className="wk-refused">
            {error}
          </p>
        )}
      </div>
      <button
        type="button"
        className="btn btn-small"
        disabled={busy}
        onClick={() => void ask(() => onDecide(task.id, 'approve'))}
      >
        Add
      </button>
    </li>
  )
}
