import type { BacklogTask, BacklogTaskChange, Story } from '../api/types'

/** A task the Scout proposed and the Orchestrator said no to at Full auto: under "Decided for you" in its chat, not waiting. */
export const declined = (task: BacklogTask) => task.status === 'proposed' && task.po?.lead === 'no'

/** An agent's done of a task (change_task, 0.2.0) while it stands: who said so, and the evidence it gave. */
export const agentDone = (task: BacklogTask) => (task.status === 'done' ? task.po?.done : null)

/** Whether a task is done by the user's word: an agent's done is a record, which waits for it. */
export const isDone = (task: BacklogTask) => task.status === 'done' && !agentDone(task)

/** Whether a task waits for the user's Done. One at "done?" whose work is not in the project yet is taken in first. */
export const asksDone = (task: BacklogTask) => !!agentDone(task) || (task.status === 'review' && !task.not_in)

/** What To-do shows: the tasks still open, those done, or every one. */
export type Filter = 'open' | 'done' | 'all'

export const inFilter = (task: BacklogTask, filter: Filter) => filter === 'all' || isDone(task) === (filter === 'done')

const RANK: Record<BacklogTask['priority'], number> = { high: 0, normal: 1, low: 2 }
/** Tasks in the To-do list's order: by priority, then by their place. */
export const inOrder = (tasks: BacklogTask[]) =>
  [...tasks].sort((a, b) => RANK[a.priority] - RANK[b.priority] || a.position - b.position)

/** A card of To-do: a story, or the tasks of no story (`story` null) - all of its tasks, and those shown. */
export interface Card {
  key: string
  story: Story | null
  all: BacklogTask[]
  shown: BacklogTask[]
}

/** The card of the tasks of no story. */
export const LOOSE = 'none'

/**
 * To-do's cards: the open stories in their order, then the tasks of no story, then the closed stories. A story no task
 * of which is shown stands under Open while it is open - it is empty, or waits to be closed -, else under All only.
 * Proposals are in none (they wait for your word above), nor is a story an agent opened that holds only those.
 * `kept`: tasks whose state was set just now: they stay in sight until another filter is picked.
 */
export function cardsOf(tasks: BacklogTask[], stories: Story[], filter: Filter, kept: ReadonlySet<string>): Card[] {
  const listed = inOrder(tasks.filter(task => task.status !== 'proposed'))
  const known = [...stories]
    .filter(story => story.created_by !== 'agent' || listed.some(task => task.story_id === story.id))
    .sort((a, b) => a.position - b.position)
  const ids = new Set(known.map(story => story.id))
  const card = (story: Story | null): Card => {
    // (A task of a story not known - gone since the list was read - stands with those of no story.)
    const all = listed.filter(
      task => (task.story_id && ids.has(task.story_id) ? task.story_id : null) === (story?.id ?? null),
    )
    return {
      key: story?.id ?? LOOSE,
      story,
      all,
      shown: all.filter(task => kept.has(task.id) || inFilter(task, filter)),
    }
  }
  const closed = (story: Story) => story.state === 'done'
  const loose = card(null)
  return [
    ...known.filter(story => !closed(story)).map(card),
    ...(loose.shown.length > 0 ? [loose] : []),
    ...known.filter(closed).map(card),
  ].filter(
    one => one.shown.length > 0 || filter === 'all' || (filter === 'open' && one.story !== null && !closed(one.story)),
  )
}

/** The tasks with one of them moved, as the server does it (app/todo/backlog.py `renumber`): before the first other whose
 *  place was `position` or later, and all numbered anew. */
export function withMove(tasks: BacklogTask[], id: string, change: BacklogTaskChange): BacklogTask[] {
  const task = tasks.find(one => one.id === id)
  if (!task) return tasks
  const { position, ...rest } = change
  const moved = { ...task, ...rest } as BacklogTask
  if (position == null) return tasks.map(one => (one === task ? moved : one))
  const others = tasks.filter(one => one !== task).sort((a, b) => a.position - b.position)
  const at = others.findIndex(one => one.position >= position)
  others.splice(at < 0 ? others.length : at, 0, moved)
  return others.map((one, place) => ({ ...one, position: place }))
}

/** The task beside this one in its card that a move goes past: of its priority, as the list is by priority first. */
export function beside(card: Card | undefined, task: BacklogTask, by: -1 | 1): BacklogTask | undefined {
  const at = card ? card.shown.findIndex(one => one.id === task.id) : -1
  const next = at < 0 ? undefined : card?.shown[at + by]
  return next?.priority === task.priority ? next : undefined
}

/** Whether a story may be closed: each of its tasks (proposals left out) done - one at "done?" waits for your word first. */
export const closable = ({ story, all }: Card) =>
  story?.state === 'done?' && all.length > 0 && all.every(task => task.status === 'done')

/** To-do's right: what is open. */
export const PANEL = 'todo-side'
/** An opened thing's own element, where the focus goes back as it closes. */
export const cardId = (key: string) => `todo-card-${key}`
export const rowId = (taskId: string) => `todo-task-${taskId}`
