import { X } from '@phosphor-icons/react'
import { type ReactNode, useEffect, useRef, useState } from 'react'
import type { BacklogTask, NewBacklogTask, Story } from '../api/types'
import { StoryPicker } from './StoryPicker'

/** To-do's small parts: a panel's head, a picker of a few words, a task's fields, a story's Rename, and Delete. */

type Priority = NewBacklogTask['priority']
type Kind = NewBacklogTask['kind']

export const PRIORITIES: [Priority, string][] = [
  ['high', 'High'],
  ['normal', 'Normal'],
  ['low', 'Low'],
]
export const KINDS: [Kind, string][] = [
  ['task', 'Task'],
  ['bug', 'Bug'],
]
/** A task's status in words. "proposed" is only ever an agent's: the user sets the others. */
export const STATUS_WORD: Record<BacklogTask['status'], string> = {
  proposed: 'proposed',
  todo: 'to do',
  doing: 'doing',
  review: 'done?',
  done: 'done',
  blocked: 'blocked',
}

export const EMPTY: NewBacklogTask = { title: '', detail: '', criteria: '', priority: 'normal', kind: 'task' }
/** A task as it is sent: an empty detail or criteria is none. */
export const cleaned = (task: NewBacklogTask): NewBacklogTask => ({
  ...task,
  title: task.title.trim(),
  detail: task.detail?.trim() || null,
  criteria: task.criteria?.trim() || null,
})

/** What a task's form needs to choose its story: the project's stories, and a new one made by its title. */
export type StoryChoice = { stories: Story[]; onNewStory: (title: string) => Promise<string> }

/** The panel's title - what names the panel - with what it is under it, and its Close. */
export function PanelHead({ title, sub, onClose }: { title: string; sub?: ReactNode; onClose: () => void }) {
  return (
    <header className="todo-panel-head">
      <div>
        <h3 id="todo-panel-title">{title}</h3>
        {sub && <p className="wk-sub">{sub}</p>}
      </div>
      <button type="button" className="icon-btn" aria-label={`Close ${title}`} onClick={onClose}>
        <X size={16} />
      </button>
    </header>
  )
}

/** A few words to choose one of, side by side. */
export function Picks<T extends string>({
  label,
  value,
  of,
  onPick,
  wide = false,
}: {
  label: string
  value: T
  of: [T, ReactNode][]
  onPick: (value: T) => void
  wide?: boolean
}) {
  return (
    <div role="group" aria-label={label} className={wide ? 'wk-picks wk-picks-wide' : 'wk-picks'}>
      {of.map(([one, said]) => (
        <button key={one} type="button" aria-pressed={one === value} onClick={() => onPick(one)}>
          {said}
        </button>
      ))}
    </div>
  )
}

type FieldsProps = { id: string; task: NewBacklogTask; onTask: (task: NewBacklogTask) => void }

/** A task's text of lines: its detail, or what makes it done. */
export function TextField({
  id,
  label,
  task,
  field,
  onTask,
  focused,
}: FieldsProps & { label: string; field: 'detail' | 'criteria'; focused?: boolean }) {
  return (
    <div className="field">
      <label htmlFor={`${id}-${field}`}>{label}</label>
      <textarea
        id={`${id}-${field}`}
        className="input"
        rows={2}
        maxLength={4000}
        autoFocus={focused}
        value={task[field] ?? ''}
        onChange={e => onTask({ ...task, [field]: e.target.value })}
      />
    </div>
  )
}

export function PriorityField({ id, task, onTask }: FieldsProps) {
  return (
    <div className="field">
      <label htmlFor={`${id}-priority`}>Priority</label>
      <select
        id={`${id}-priority`}
        className="input"
        value={task.priority}
        onChange={e => onTask({ ...task, priority: e.target.value as Priority })}
      >
        {PRIORITIES.map(([value, said]) => (
          <option key={value} value={value}>
            {said}
          </option>
        ))}
      </select>
    </div>
  )
}

/** All a task being edited says. */
export function TaskFields({ id, task, onTask, ...choice }: FieldsProps & StoryChoice) {
  return (
    <>
      <div className="field">
        <label htmlFor={`${id}-title`}>Title</label>
        <input
          id={`${id}-title`}
          className="input"
          autoFocus
          required
          maxLength={200}
          value={task.title}
          onChange={e => onTask({ ...task, title: e.target.value })}
        />
      </div>
      <div className="field">
        <label htmlFor={`${id}-story`}>Story</label>
        <StoryPicker
          id={`${id}-story`}
          value={task.story_id ?? null}
          onChange={story_id => onTask({ ...task, story_id })}
          {...choice}
        />
      </div>
      <div className="wk-pair">
        <PriorityField id={id} task={task} onTask={onTask} />
        <div className="field">
          <label htmlFor={`${id}-kind`}>Type</label>
          <select
            id={`${id}-kind`}
            className="input"
            value={task.kind}
            onChange={e => onTask({ ...task, kind: e.target.value as Kind })}
          >
            {KINDS.map(([value, said]) => (
              <option key={value} value={value}>
                {said}
              </option>
            ))}
          </select>
        </div>
      </div>
      <TextField id={id} label="Detail" field="detail" task={task} onTask={onTask} />
      <TextField id={id} label="Done when (optional)" field="criteria" task={task} onTask={onTask} />
    </>
  )
}

/** A story's title, typed: a new one's, or one changed in place. Enter keeps it, Esc leaves it. */
export function TitleForm({
  id,
  label,
  title,
  save,
  onSave,
  onCancel,
}: {
  id: string
  label: string
  title: string
  save: string
  onSave: (title: string) => void
  onCancel: () => void
}) {
  const [value, setValue] = useState(title)
  return (
    <form
      className="wk-change"
      onSubmit={event => {
        event.preventDefault()
        if (value.trim()) onSave(value.trim())
      }}
      onKeyDown={event => event.key === 'Escape' && onCancel()}
    >
      <label className="visually-hidden" htmlFor={id}>
        {label}
      </label>
      <input
        id={id}
        className="input"
        autoFocus
        required
        maxLength={200}
        placeholder={label}
        value={value}
        onChange={e => setValue(e.target.value)}
      />
      <button type="submit" className="btn btn-primary">
        {save}
      </button>
      <button type="button" className="btn" onClick={onCancel}>
        Cancel
      </button>
    </form>
  )
}

/** Delete asked twice: what goes with it is said first. */
export function Deleting({
  title,
  said,
  onDelete,
  onKeep,
}: {
  title: string
  said: string
  onDelete: () => void
  onKeep: () => void
}) {
  // (The second word is asked for where the first was given: it takes the focus.)
  const asked = useRef<HTMLButtonElement>(null)
  useEffect(() => asked.current?.focus(), [])
  return (
    <div>
      <p>{said}</p>
      <div className="wk-acts">
        <button ref={asked} type="button" className="btn btn-danger" onClick={onDelete}>
          {`Delete “${title}”`}
        </button>
        <button type="button" className="btn" onClick={onKeep}>
          Keep it
        </button>
      </div>
    </div>
  )
}
