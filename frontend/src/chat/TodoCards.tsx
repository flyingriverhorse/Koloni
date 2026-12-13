import type { BacklogTask, Run, Story } from '../api/types'
import { useAsk } from '../memory/useAsk'
import { useApp } from '../state/store'
import { storyDone } from './todo'

/** A card's buttons, and what went wrong with the last press. */
function Buttons({ items, error }: { items: [string, () => void, boolean?][]; error: string | null }) {
  return (
    <>
      <div className="todo-card-actions">
        {items.map(([label, run, disabled]) => (
          <button key={label} type="button" className="btn btn-small" disabled={disabled} onClick={run}>
            {label}
          </button>
        ))}
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </>
  )
}

/** Under a To-do task's last turn while it waits at "done?": the Scout's view, and the user's word. */
export function DoneCard({
  task,
  onChange,
}: {
  task: BacklogTask
  onChange: (taskId: string, change: { status: 'done' | 'todo' }) => Promise<void>
}) {
  const { busy, error, ask } = useAsk()
  return (
    <div className="cmd-approval todo-card" role="group" aria-label={`Done? — “${task.title}”`}>
      <div className="kicker cmd-approval-kicker">Done? — “{task.title}”</div>
      {task.assessment && <p className="card-said">{task.assessment}</p>}
      <Buttons
        error={error}
        items={[
          ['Yes, done', () => void ask(() => onChange(task.id, { status: 'done' })), busy],
          ['Not yet', () => void ask(() => onChange(task.id, { status: 'todo' })), busy],
        ]}
      />
    </div>
  )
}

/** Under a story's last turn in the chat once every task of it is done: close it. */
export function StoryDoneCard({ story, onClose }: { story: Story; onClose: (storyId: string) => Promise<void> }) {
  const { busy, error, ask } = useAsk()
  const title = `Story done? — “${story.title}”`
  return (
    <div className="cmd-approval todo-card" role="group" aria-label={title}>
      <div className="kicker cmd-approval-kicker">{title}</div>
      <Buttons error={error} items={[['Close the story', () => void ask(() => onClose(story.id)), busy]]} />
    </div>
  )
}

/** What a To-do card in the chat asks the app for: the To-do page, at that task's row. */
export const OPEN_TODO = 'koloni:open-todo'

/**
 * Under a turn of a To-do task in the chat (0.1.8): its Done? card, under the task's last turn here - and
 * Story done? under its story's last task turn here, once every task of it is done. Drawn from the task's state alone.
 */
export function TodoTurnCards({ runs, runId }: { runs: Run[]; runId: string }) {
  const backlog = useApp(s => s.backlog) ?? []
  const stories = useApp(s => s.stories) ?? []
  const app = useApp.getState()
  const taskOf = (run: Run) => backlog.find(one => one.id === run.task_id)
  const task = backlog.find(one => one.id === runs.find(run => run.id === runId)?.task_id)
  if (!task) return null
  const last = (match: (run: Run) => boolean) => runs.findLast(match)?.id === runId
  const story = stories.find(one => one.id === task.story_id)
  const lastOfStory = story && last(run => taskOf(run)?.story_id === story.id)
  return (
    <>
      {last(run => run.task_id === task.id) && task.status === 'review' && (
        <DoneCard task={task} onChange={app.changeTask} />
      )}
      {lastOfStory && storyDone(story, backlog) && (
        <StoryDoneCard story={story} onClose={id => app.changeStory(id, { closed: true })} />
      )}
    </>
  )
}
