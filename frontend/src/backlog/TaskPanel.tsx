import { type ReactNode, useEffect, useRef, useState } from 'react'
import type { BacklogTask, BacklogTaskChange, NewBacklogTask } from '../api/types'
import { ordersSaid } from '../memory/memoryText'
import { CELL, taskStands, type Stands } from '../ready/cells'
import { Cell } from '../shell/Cell'
import { refocus } from './focus'
import { NotebookNotes } from './Notebook'
import { Deleting, PanelHead, STATUS_WORD, type StoryChoice, TaskFields, cleaned } from './TodoParts'
import { PANEL, agentDone, asksDone, beside, type Card, isDone } from './tree'

// What the user may set, in the order it goes; "proposed" is only ever an agent's.
const STATUSES = ['todo', 'doing', 'review', 'blocked', 'done'] as const

/** A task being changed: its fields, and the tasks it waits for. */
export interface Edit {
  task: NewBacklogTask
  after: string[]
}

/** How a task stands on To-do, in a word: an agent's done waits for the user's. `push`: the night parked its push. */
export const standsOn = (task: BacklogTask, push: boolean): [Stands, string] =>
  asksDone(task) ? ['yours', 'waits for your Done'] : taskStands(task, push)

const capital = (words: string) => words.charAt(0).toUpperCase() + words.slice(1)
const NOT_IN = 'Its work is not in the project yet: take it in or discard it in its chat.'

/** What a task is: its type, its story, a priority other than normal, and the agent that added it. */
function whatItIs(task: BacklogTask, card: Card | undefined) {
  const by = task.po?.added_by ?? (task.created_by === 'agent' ? 'an agent' : null)
  return [
    `${task.kind === 'bug' ? 'Bug' : 'Task'}${card?.story ? ` of “${card.story.title}”` : ', without a story'}`,
    task.priority !== 'normal' && `${task.priority} priority`,
    by && `added by ${by}`,
  ]
    .filter(Boolean)
    .join(', ')
}

interface Props {
  task: BacklogTask
  /** Its card, as To-do shows it: its neighbours are where it can move. */
  card: Card | undefined
  /** Every task of To-do: what it waits for, and what waits for it. */
  listed: BacklogTask[]
  /** The tasks whose push the night parked for you. */
  pushes: ReadonlySet<string>
  choice: StoryChoice
  /** Its change being typed, kept while something else is open; null: none. */
  edit: Edit | null
  onEdit: (edit: Edit | null) => void
  /** Sends a change of it: whether it went through. */
  onChange: (change: BacklogTaskChange) => Promise<boolean>
  onDelete: () => void
  onOpen: (conversationId: string) => void
  /** These words in a new chat's box: sending them stays the user's. */
  onWork?: (words: string) => void
  onTask: (taskId: string) => void
  onClose: () => void
}

/** A task opened, at To-do's right: how it stands and what is asked of you, what it says, and all it can do. */
export function TaskPanel(props: Props) {
  const { task, card, onChange, onClose } = props
  const [stands, word] = standsOn(task, props.pushes.has(task.id))
  // Its change saved or left: the form goes with the focus, which stays in the panel.
  const editing = useRef(false)
  useEffect(() => {
    if (editing.current && !props.edit) refocus(document.getElementById(PANEL))
    editing.current = !!props.edit
  }, [props.edit])
  if (props.edit) return <TaskEdit {...props} edit={props.edit} />
  return (
    <>
      <PanelHead title={task.title} sub={whatItIs(task, card)} onClose={onClose} />
      <div className="wk-state">
        <Cell {...CELL[stands]} label={word} hidden />
        <b>{word}</b>
        <select
          className="input"
          aria-label={`Status of ${task.title}`}
          value={task.status}
          onChange={e => void onChange({ status: e.target.value as (typeof STATUSES)[number] })}
        >
          {STATUSES.map(status => (
            <option key={status} value={status}>
              {STATUS_WORD[status]}
            </option>
          ))}
        </select>
      </div>
      <Next {...props} />
      <Notes {...props} />
      <Said {...props} />
      <Acts {...props} />
    </>
  )
}

/** What the task asks of you now: your word on its done, a chat to work on it in, or nothing. */
function Next({ task, onChange, onWork }: Props) {
  const done = agentDone(task)
  const set = (status: 'done' | 'todo') => () => void onChange({ status })
  const reopen = (
    <button type="button" className="btn" onClick={set('todo')}>
      Reopen
    </button>
  )
  if (asksDone(task))
    return (
      <div className="wk-asks">
        {done ? (
          <p>
            <b>{capital(done.by)} says it is done.</b> <q>{done.evidence}</q> KOLONİ does not check this.
            {task.not_in && ' Its work is not in the project yet.'}
          </p>
        ) : (
          <p>
            <b>Is it done?</b> It waits for your word.
          </p>
        )}
        <div className="wk-acts">
          <button type="button" className="btn btn-primary" onClick={set('done')}>
            Done
          </button>
          {reopen}
        </div>
      </div>
    )
  if (isDone(task)) return <div className="wk-acts">{reopen}</div>
  if (task.status === 'review') return <p>{NOT_IN}</p>
  if (task.status === 'doing') return null
  return (
    <div>
      <div className="wk-acts">
        {onWork && (
          <button
            type="button"
            className="btn btn-primary"
            aria-describedby="todo-work-how"
            onClick={() => onWork(`Work on the To-do task: ${task.title}`)}
          >
            Work on it in a chat
          </button>
        )}
        <button type="button" className="btn" onClick={set('done')}>
          Done
        </button>
      </div>
      {onWork && (
        <p id="todo-work-how" className="wk-sub">
          Opens a chat with the words written; you press Send.
        </p>
      )}
    </div>
  )
}

/** The facts of a task that its state does not say. */
function Notes({ task, listed, pushes }: Props) {
  const held = agentDone(task) ? listed.filter(one => one.after.includes(task.id) && one.status !== 'done') : []
  const orders = task.po?.injection ?? []
  return (
    <>
      {held.length > 0 && (
        <p className="wk-sub">
          {held.map(one => `“${one.title}”`).join(', ')} {held.length === 1 ? 'waits' : 'wait'} for your Done.
        </p>
      )}
      {pushes.has(task.id) && !isDone(task) && <p className="wk-sub">Its push waits for you in its chat.</p>}
      {task.pending && <p className="wk-sub">A change to it waits under Waiting for your word.</p>}
      {orders.length > 0 && (
        <p role="note" className="wk-orders">
          {ordersSaid(orders)}. Read them before anyone works on it.
        </p>
      )}
    </>
  )
}

function Part({ name, children }: { name: string; children: ReactNode }) {
  return (
    <section className="wk-part">
      <h4>{name}</h4>
      {children}
    </section>
  )
}

/** What a task says beyond its title: an agent's view of it, its detail, what makes it done, what it waits for, its notebook. */
function Said({ task, listed, pushes, onTask }: Props) {
  const waits = listed.filter(one => task.after.includes(one.id))
  const notes = task.notes ?? []
  return (
    <>
      {task.assessment && (
        <Part name="An agent’s view">
          <q className="wk-pre">{task.assessment}</q>
          <p className="wk-sub">An opinion, not a status.</p>
        </Part>
      )}
      {task.detail && (
        <Part name="Detail">
          <p className="wk-pre">{task.detail}</p>
        </Part>
      )}
      {task.criteria && (
        <Part name="Done when">
          <p className="wk-pre">{task.criteria}</p>
        </Part>
      )}
      {waits.length > 0 && (
        <Part name="Waits for">
          <TaskList tasks={waits} onTask={onTask} pushes={pushes} />
        </Part>
      )}
      {notes.length > 0 && (
        <Part name="Its notebook">
          <NotebookNotes notes={notes} of="task" />
        </Part>
      )}
    </>
  )
}

/** Tasks named in a panel, each with how it stands: a press opens it. */
export function TaskList({
  tasks,
  onTask,
  pushes,
}: {
  tasks: BacklogTask[]
  onTask: (taskId: string) => void
  pushes: ReadonlySet<string>
}) {
  return (
    <ul className="wk-tasks">
      {tasks.map(task => {
        const [stands, word] = standsOn(task, pushes.has(task.id))
        return (
          <li key={task.id}>
            <button type="button" onClick={() => onTask(task.id)}>
              <Cell {...CELL[stands]} label={word} hidden /> <span>{task.title}</span>{' '}
              <span className="wk-sub">{word}</span>
            </button>
          </li>
        )
      })}
    </ul>
  )
}

/** Open chat, Edit, its place, Delete. */
function Acts({ task, card, onChange, onDelete, onOpen, onEdit }: Props) {
  const [deleting, setDeleting] = useState(false)
  // "Keep it" was pressed: the Delete it brings back takes the focus.
  const [kept, setKept] = useState(false)
  const [above, below] = [beside(card, task, -1), beside(card, task, 1)]
  const edit = () =>
    onEdit({
      task: {
        title: task.title,
        detail: task.detail ?? '',
        criteria: task.criteria ?? '',
        priority: task.priority,
        kind: task.kind,
        story_id: task.story_id,
      },
      after: task.after,
    })
  if (deleting)
    return (
      <Deleting
        title={task.title}
        said="Delete this task? It cannot be brought back."
        onDelete={onDelete}
        onKeep={() => {
          setDeleting(false)
          setKept(true)
        }}
      />
    )
  // (A move at the list's end keeps its button, so that the keyboard stays on it.)
  const move = (name: string, to: BacklogTask | undefined, position: number) => (
    <button
      type="button"
      className="btn btn-small"
      aria-disabled={!to}
      onClick={() => to && void onChange({ position })}
    >
      {name}
    </button>
  )
  return (
    <div className="wk-acts wk-panel-foot">
      {task.conversation_id && (
        <button type="button" className="btn btn-small" onClick={() => onOpen(task.conversation_id ?? '')}>
          Open chat
        </button>
      )}
      <button type="button" className="btn btn-small" onClick={edit}>
        Edit
      </button>
      {move('Move up', above, above?.position ?? 0)}
      {move('Move down', below, (below?.position ?? 0) + 1)}
      <button type="button" className="btn btn-small" autoFocus={kept} onClick={() => setDeleting(true)}>
        Delete
      </button>
    </div>
  )
}

/** The task being changed: its fields, what it waits for, Save and Cancel. Esc leaves it as it was, as Cancel does. */
function TaskEdit({ task, listed, choice, edit, onEdit, onChange, onClose }: Props & { edit: Edit }) {
  const others = listed.filter(one => one.id !== task.id && (one.status !== 'done' || edit.after.includes(one.id)))
  const save = async () => {
    if (await onChange({ ...cleaned(edit.task), after: edit.after })) onEdit(null)
  }
  const wait = (id: string, on: boolean) =>
    onEdit({ ...edit, after: on ? [...edit.after, id] : edit.after.filter(one => one !== id) })
  return (
    <>
      <PanelHead title="Edit the task" sub={task.title} onClose={onClose} />
      <form
        className="wk-edit"
        aria-label={`Edit ${task.title}`}
        onKeyDown={event => {
          if (event.key !== 'Escape') return
          event.stopPropagation()
          onEdit(null)
        }}
        onSubmit={event => {
          event.preventDefault()
          void save()
        }}
      >
        <TaskFields
          id={`task-${task.id}`}
          task={edit.task}
          onTask={next => onEdit({ ...edit, task: next })}
          {...choice}
        />
        {others.length > 0 && (
          <fieldset className="wk-waits-for">
            <legend>Waits for (a note the Orchestrator reads: these first)</legend>
            {others.map(one => (
              <label key={one.id}>
                <input
                  type="checkbox"
                  checked={edit.after.includes(one.id)}
                  onChange={e => wait(one.id, e.target.checked)}
                />
                {one.title}
              </label>
            ))}
          </fieldset>
        )}
        <div className="wk-acts">
          <button type="submit" className="btn btn-primary" disabled={!edit.task.title.trim()}>
            Save
          </button>
          <button type="button" className="btn" onClick={() => onEdit(null)}>
            Cancel
          </button>
        </div>
      </form>
    </>
  )
}
