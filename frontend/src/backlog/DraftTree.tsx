import { X } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import type { BacklogDraft, DraftStory, NewBacklogTask, TodoTreeAdded, TodoTreeIn } from '../api/types'
import { useAsk } from '../memory/useAsk'
import { refocus } from './focus'
import { PriorityField, TextField, cleaned } from './TodoParts'

type Task = NewBacklogTask
type Shaped = { title: string; notes: string[]; tasks: Task[] }

interface Props {
  draft: BacklogDraft
  /** Adds this part of it: what was added. Throws ApiError. */
  onAdd: (tree: TodoTreeIn) => Promise<TodoTreeAdded>
  /** Nothing of it is left. */
  onDrop: () => void
}

const editable = (task: Task): Task => ({ ...task, detail: task.detail ?? '', criteria: task.criteria ?? '' })
const shapedOf = (story: DraftStory): Shaped => ({ ...story, tasks: story.tasks.map(editable) })

/**
 * The draft of a rough note (0.1.8): its stories - each with its notes and tasks - and the tasks that stand alone, all
 * to change as you like; a story's Add adds it, Add all the rest, ✕ leaves a task out. Nothing is saved until added.
 * (0.1.10: no goal - To-do's goal level is hidden.)
 */
export function DraftTree({ draft, onAdd, onDrop }: Props) {
  const adding = useAsk()
  const box = useRef<HTMLElement>(null)
  // (It comes in the note's place, whose button had the focus - unless something else is open by then.)
  useEffect(() => refocus(box.current), [])
  const [stories, setStories] = useState<Shaped[]>((draft.stories ?? []).map(shapedOf))
  const [loose, setLoose] = useState<Task[]>(draft.tasks.map(editable))
  const left = (nextStories: Shaped[], nextLoose: Task[]) => {
    setStories(nextStories)
    setLoose(nextLoose)
    if (!nextStories.length && !nextLoose.length) onDrop()
  }
  const add = async (some: Shaped[], alone: Task[]) => {
    await adding.ask(async () => {
      await onAdd({
        stories: some.map(one => ({ title: one.title.trim(), notes: one.notes, tasks: one.tasks.map(cleaned) })),
        tasks: alone.map(cleaned),
      })
      left(
        stories.filter(one => !some.includes(one)),
        loose.filter(one => !alone.includes(one)),
      )
    })
    // (What was pressed is gone, or was held off meanwhile.)
    refocus(box.current)
  }
  const setTask = (story: Shaped | null, one: Task, next: Task) =>
    story
      ? setStories(now => now.map(s => (s === story ? { ...s, tasks: s.tasks.map(t => (t === one ? next : t)) } : s)))
      : setLoose(now => now.map(t => (t === one ? next : t)))
  const drop = (story: Shaped | null, one: Task) =>
    story
      ? left(
          stories
            .map(s => (s === story ? { ...s, tasks: s.tasks.filter(t => t !== one) } : s))
            .filter(s => s.tasks.length),
          loose,
        )
      : left(
          stories,
          loose.filter(t => t !== one),
        )
  // Each draft is numbered through the tree: "Draft 3" is the third task wherever it stands.
  let n = 0
  const taskRow = (story: Shaped | null, one: Task) => {
    const i = ++n
    return (
      <div key={i} role="group" aria-label={`Draft ${i}`} className="wk-draft-task">
        <div className="wk-acts">
          <input
            id={`draft-${i}-title`}
            className="input"
            aria-label="Title"
            maxLength={200}
            value={one.title}
            onChange={e => setTask(story, one, { ...one, title: e.target.value })}
          />
          {one.kind === 'bug' && <span className="wk-mark">Bug</span>}
          <button
            type="button"
            className="icon-btn"
            aria-label={`Remove draft ${i}`}
            title="Leave this task out"
            onClick={() => drop(story, one)}
          >
            <X size={14} />
          </button>
        </div>
        <TextField
          id={`draft-${i}`}
          label="Done when"
          field="criteria"
          task={one}
          onTask={next => setTask(story, one, next)}
        />
        <details>
          <summary>Priority and detail</summary>
          <PriorityField id={`draft-${i}`} task={one} onTask={next => setTask(story, one, next)} />
          <TextField
            id={`draft-${i}`}
            label="Detail"
            field="detail"
            task={one}
            onTask={next => setTask(story, one, next)}
          />
        </details>
      </div>
    )
  }
  const untitled = (tasks: Task[]) => tasks.some(one => !one.title.trim())
  return (
    <section ref={box} tabIndex={-1} className="wk-draft" aria-label="Drafted tasks">
      <p className="wk-sub">Written by {draft.by}: change them as you like. Nothing is saved until you add it.</p>
      {/* Held while adding: a draft changed then would be another, and added twice. */}
      <fieldset disabled={adding.busy}>
        {stories.map((story, s) => (
          <div key={s} role="group" aria-label={`Story ${s + 1}`} className="wk-draft-story">
            <div className="field">
              <label htmlFor={`draft-story-${s}`}>Story</label>
              <input
                id={`draft-story-${s}`}
                className="input"
                maxLength={200}
                value={story.title}
                onChange={e =>
                  setStories(now => now.map(one => (one === story ? { ...one, title: e.target.value } : one)))
                }
              />
            </div>
            {story.notes.length > 0 && (
              <ul className="muted" aria-label={`Notes of ${story.title}`}>
                {story.notes.map((note, i) => (
                  <li key={i}>{note}</li>
                ))}
              </ul>
            )}
            {story.tasks.map(one => taskRow(story, one))}
            <div className="wk-acts">
              <button
                type="button"
                className="btn"
                disabled={!story.title.trim() || untitled(story.tasks)}
                onClick={() => void add([story], [])}
              >
                Add
              </button>
            </div>
          </div>
        ))}
        {loose.length > 0 && (
          <div role="group" aria-label="Without a story" className="wk-draft-story">
            {stories.length > 0 && <b>Without a story</b>}
            {loose.map(one => taskRow(null, one))}
            <div className="wk-acts">
              <button type="button" className="btn" disabled={untitled(loose)} onClick={() => void add([], loose)}>
                Add
              </button>
            </div>
          </div>
        )}
        <div className="wk-acts">
          <button
            type="button"
            className="btn btn-primary"
            disabled={stories.some(one => !one.title.trim() || untitled(one.tasks)) || untitled(loose)}
            onClick={() => void add(stories, loose)}
          >
            Add all
          </button>
          <button type="button" className="btn" onClick={onDrop}>
            Drop the draft
          </button>
        </div>
      </fieldset>
      {adding.error && (
        <p role="alert" className="wk-refused">
          {adding.error}
        </p>
      )}
    </section>
  )
}
