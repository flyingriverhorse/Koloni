import { Plus } from '@phosphor-icons/react'
import { type DragEvent, useRef, useState } from 'react'
import type { BacklogTask, BacklogTaskChange, Story } from '../api/types'
import { ordersSaid } from '../memory/memoryText'
import { CELL, type Stands } from '../ready/cells'
import { Line } from '../ready/Line'
import { Cell } from '../shell/Cell'
import { NotebookNotes } from './Notebook'
import { TaskList, standsOn } from './TaskPanel'
import { Deleting, PanelHead, TitleForm } from './TodoParts'
import { agentDone, asksDone, type Card, cardId, closable, isDone, rowId } from './tree'

export const titleOf = (card: Card) => card.story?.title ?? 'Without a story'
const doneOf = (card: Card) => card.all.filter(isDone).length

/** A row's second line, only where something is asked or wrong; the rest of a task is in its panel. */
function whyOf(task: BacklogTask): string | null {
  const said = [
    agentDone(task) ? 'An agent says it is done' : asksDone(task) && 'It waits for your Done',
    task.not_in && 'Its work is not in the project yet: take it in or discard it in its chat',
    task.status === 'blocked' && task.assessment,
    task.po?.injection?.length && ordersSaid(task.po.injection),
  ].filter(Boolean)
  return said.length ? said.join('. ') : null
}

export interface CardsProps {
  cards: Card[]
  /** The task open at the right, and one added just now: honey for a moment. */
  openTask: string | null
  isFresh: (task: BacklogTask) => boolean
  pushes: ReadonlySet<string>
  errors: Record<string, string>
  onTask: (taskId: string) => void
  onStory: (key: string) => void
  /** A story's +: the next task goes to it. */
  onAddTo: (story: string | null) => void
  onDone: (task: BacklogTask) => void
  onMove: (task: BacklogTask, change: BacklogTaskChange) => void
  onCloseStory: (story: Story) => void
}

/** What a task becomes, dropped on another: it takes its place, its priority - the list is by priority first - and story. */
function droppedOn(task: BacklogTask, on: BacklogTask): BacklogTaskChange {
  const past = task.story_id === on.story_id && task.priority === on.priority && task.position < on.position
  return {
    position: past ? on.position + 1 : on.position,
    priority: on.priority,
    ...(task.story_id !== on.story_id && { story_id: on.story_id }),
  }
}

/** Less than this from where it was pressed is no drag. */
const SLIP_PX = 16

/**
 * Dragging a task (by mouse; from the keyboard, its panel's Move up and Move down, and its story in Edit): on another
 * task it takes that one's place, on a story it goes into it. A closed story takes none.
 * Let go within a few pixels of where it was pressed, nothing moves: that was a slip of the hand.
 * shortcut: Firefox starts no drag on a button, only beside it on the row; give the row a grip if that is missed.
 */
function useDrag(onMove: CardsProps['onMove']) {
  const [task, setTask] = useState<BacklogTask | null>(null)
  const [over, setOver] = useState<string | null>(null)
  const from = useRef({ x: 0, y: 0 })
  const slip = (event: DragEvent) =>
    Math.hypot(event.clientX - from.current.x, event.clientY - from.current.y) < SLIP_PX
  const end = () => {
    setTask(null)
    setOver(null)
  }
  const drop = (at: string, takes: boolean, change: () => BacklogTaskChange) => ({
    onDragOver: (event: DragEvent) => {
      if (!task) return
      event.stopPropagation()
      const here = takes && !slip(event)
      if (here) event.preventDefault()
      setOver(here ? at : null)
    },
    onDrop: (event: DragEvent) => {
      if (!task) return
      event.stopPropagation()
      event.preventDefault()
      if (takes && !slip(event)) onMove(task, change())
      end()
    },
    'data-over': (over === at && !!task) || undefined,
  })
  return {
    row: (one: BacklogTask, card: Card) => ({
      draggable: true,
      onDragStart: (event: DragEvent) => {
        event.dataTransfer.effectAllowed = 'move'
        from.current = { x: event.clientX, y: event.clientY }
        setTask(one)
      },
      onDragEnd: end,
      ...drop(one.id, one.id !== task?.id && card.story?.state !== 'done', () => droppedOn(task!, one)),
    }),
    card: (card: Card) =>
      drop(card.key, card.story?.state !== 'done' && !card.all.some(one => one.id === task?.id), () => ({
        story_id: card.story?.id ?? null,
      })),
  }
}

/** To-do's stories, each a plain list of its tasks, and the tasks of no story as one more. */
export function StoryCards(props: CardsProps) {
  const drag = useDrag(props.onMove)
  return (
    <div className="wk-stories">
      <ul aria-label="Stories">
        {props.cards.map(card => (
          <li key={card.key} className="wk-list wk-story" {...drag.card(card)}>
            <CardHead card={card} {...props} />
            {card.shown.length > 0 && (
              <ul aria-label={`Tasks of ${titleOf(card)}`}>
                {card.shown.map(task => (
                  <TaskLine key={task.id} task={task} drag={drag.row(task, card)} {...props} />
                ))}
              </ul>
            )}
            <CardFoot card={card} onCloseStory={props.onCloseStory} />
          </li>
        ))}
      </ul>
    </div>
  )
}

/** A card's head: its name, how many of all its tasks are done, a small cell for each, and +. */
function CardHead({ card, pushes, onStory, onAddTo }: { card: Card } & CardsProps) {
  const title = titleOf(card)
  const said = card.all.length > 0 ? `${doneOf(card)} of ${card.all.length} done` : ''
  return (
    <header>
      <h3>
        <button
          id={cardId(card.key)}
          type="button"
          aria-label={said ? `${title}: ${said}` : title}
          onClick={() => onStory(card.key)}
        >
          {title}
        </button>
      </h3>
      <span>{said}</span>
      {/* (A row of cells says little past a dozen: the count does.) */}
      {card.all.length <= 12 && (
        <span className="wk-minis" aria-hidden="true">
          {card.all.map(task => {
            const [stands, word] = standsOn(task, pushes.has(task.id))
            return <Cell key={task.id} {...CELL[stands]} label={`${task.title}: ${word}`} hidden />
          })}
        </span>
      )}
      {card.story?.state !== 'done' && (
        <button
          type="button"
          className="icon-btn"
          title="Add a task"
          aria-label={card.story ? `Add a task to ${title}` : 'Add a task without a story'}
          onClick={() => onAddTo(card.story?.id ?? null)}
        >
          <Plus size={15} />
        </button>
      )}
    </header>
  )
}

function TaskLine({
  task,
  drag,
  openTask,
  isFresh,
  pushes,
  errors,
  onTask,
  onDone,
}: { task: BacklogTask; drag: object } & CardsProps) {
  const [stands, word] = standsOn(task, pushes.has(task.id))
  const marks = [...(task.priority === 'high' ? ['High'] : []), ...(task.kind === 'bug' ? ['Bug'] : [])]
  const quietMarks = task.priority === 'low' ? ['Low'] : []
  return (
    <Line
      {...drag}
      id={rowId(task.id)}
      aria-label={task.title}
      data-fresh={isFresh(task) || undefined}
      stands={stands}
      word={word}
      quiet={stands === 'queued' || asksDone(task)}
      what={task.title}
      marks={marks}
      quietMarks={quietMarks}
      why={whyOf(task)}
      open={openTask === task.id}
      beside
      onOpen={() => onTask(task.id)}
      error={openTask === task.id ? null : errors[task.id]}
      button={
        asksDone(task) && (
          <button
            type="button"
            className="btn btn-small btn-primary"
            aria-label={`Done · ${task.title}`}
            onClick={() => onDone(task)}
          >
            Done
          </button>
        )
      }
    />
  )
}

/** Under a card's tasks: that it has none, or that all are done and the story may be closed. */
function CardFoot({ card, onCloseStory }: { card: Card; onCloseStory: CardsProps['onCloseStory'] }) {
  const { story, all, shown } = card
  if (all.length === 0) return <p className="wk-quiet">No task yet.</p>
  if (!story || story.state === 'done' || !all.every(isDone)) return null
  if (!closable(card)) return shown.length === 0 ? <p className="wk-quiet">All done.</p> : null
  return (
    <p className="wk-quiet">
      All done.{' '}
      <button type="button" className="usage-open" onClick={() => onCloseStory(story)}>
        Close story
      </button>
    </p>
  )
}

/** The chat a story runs in - its task at work's, else the newest of its tasks that has one. */
const chatOf = (tasks: BacklogTask[]) =>
  (tasks.find(task => task.status === 'doing' && task.conversation_id) ?? tasks.findLast(task => task.conversation_id))
    ?.conversation_id ?? null

const STATE: Record<Story['state'], [Stands, string]> = {
  done: ['done', 'done'],
  running: ['running', 'running'],
  todo: ['queued', 'to do'],
  stuck: ['stuck', 'stuck'],
  'done?': ['yours', 'done?'],
}

interface PanelProps {
  card: Card
  pushes: ReadonlySet<string>
  chats: Record<string, string>
  onOpen: (conversationId: string) => void
  /** Changes the story: whether it went through. */
  onStory: (story: Story, change: { title?: string; closed?: boolean }) => Promise<boolean>
  onDelete: (story: Story) => void
  onWork?: (words: string) => void
  onTask: (taskId: string) => void
  onClose: () => void
}

/** A story opened, at To-do's right: how it stands, its chat, its tasks and its notebook, and what is done with all of it. */
export function StoryPanel(props: PanelProps) {
  const { card, pushes, onTask, onClose } = props
  const { story, all } = card
  return (
    <>
      <PanelHead title={titleOf(card)} sub={story ? 'Story' : 'Tasks of no story'} onClose={onClose} />
      {story && <StoryFacts story={story} {...props} />}
      <StoryGo {...props} />
      <section className="wk-part">
        <h4>Tasks</h4>
        {all.length > 0 ? (
          <TaskList tasks={all} onTask={onTask} pushes={pushes} />
        ) : (
          <p className="wk-sub">No task yet.</p>
        )}
      </section>
      {story && story.notes.length > 0 && (
        <section className="wk-part" aria-label="The job’s notebook">
          <h4>The job’s notebook</h4>
          <NotebookNotes notes={story.notes} of="story" />
        </section>
      )}
      {story && <StoryActs story={story} {...props} />}
    </>
  )
}

/** How a story stands, from the record, and its chat. */
function StoryFacts({ story, card, chats, onOpen }: { story: Story } & PanelProps) {
  const chat = chatOf(card.all)
  const [stands, word] = STATE[story.state]
  return (
    <>
      <div className="wk-state">
        <Cell {...CELL[stands]} label={word} hidden />
        <b>{word}</b>
        <span className="wk-sub">
          {doneOf(card)} of {card.all.length} done
        </span>
      </div>
      {chat && (
        <p className="wk-sub">
          {chats[chat] && `In “${chats[chat]}”. `}
          <button type="button" className="usage-open" onClick={() => onOpen(chat)}>
            Open its chat
          </button>
        </p>
      )}
    </>
  )
}

/** Its open tasks taken to a chat; the story closed, or opened again. */
function StoryGo({ card, onStory, onWork }: PanelProps) {
  const { story } = card
  const work = !!onWork && card.all.some(task => task.status === 'todo')
  return (
    <div>
      <div className="wk-acts">
        {work && (
          <button
            type="button"
            className="btn btn-primary"
            aria-describedby="todo-work-how"
            onClick={() =>
              onWork(
                story ? `Work through the To-do story: ${story.title}` : 'Work through the To-do tasks without a story',
              )
            }
          >
            Work through it in a chat
          </button>
        )}
        {story && closable(card) && (
          <button type="button" className="btn" onClick={() => void onStory(story, { closed: true })}>
            Close story
          </button>
        )}
        {story?.state === 'done' && (
          <button type="button" className="btn" onClick={() => void onStory(story, { closed: false })}>
            Open it again
          </button>
        )}
      </div>
      {work && (
        <p id="todo-work-how" className="wk-sub">
          Opens a chat with the words written; you press Send.
        </p>
      )}
      {closable(card) && <p className="wk-sub">Closing changes its state only: no check, no merge.</p>}
    </div>
  )
}

/** A story's Rename and Delete. */
function StoryActs({ story, onStory, onDelete }: { story: Story } & Pick<PanelProps, 'onStory' | 'onDelete'>) {
  const [doing, setDoing] = useState<'rename' | 'delete' | null>(null)
  // Left again: the button it was opened from takes the focus.
  const [left, setLeft] = useState<'rename' | 'delete' | null>(null)
  const go = (to: typeof doing) => {
    setLeft(doing)
    setDoing(to)
  }
  if (doing === 'rename')
    return (
      <TitleForm
        id="todo-story-title"
        label={`Rename “${story.title}”`}
        title={story.title}
        save="Save"
        onSave={title => void onStory(story, { title }).then(done => done && go(null))}
        onCancel={() => go(null)}
      />
    )
  if (doing === 'delete')
    return (
      <Deleting
        title={story.title}
        said="Delete this story? Its tasks stay, without a story."
        onDelete={() => onDelete(story)}
        onKeep={() => go(null)}
      />
    )
  return (
    <div className="wk-acts wk-panel-foot">
      <button type="button" className="btn btn-small" autoFocus={left === 'rename'} onClick={() => go('rename')}>
        Rename
      </button>
      <button type="button" className="btn btn-small" autoFocus={left === 'delete'} onClick={() => go('delete')}>
        Delete
      </button>
    </div>
  )
}
