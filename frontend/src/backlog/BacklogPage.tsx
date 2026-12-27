import { type ReactNode, useEffect, useRef, useState } from 'react'
import type { CardDecision } from '../agents/DecisionCard'
import { errorText } from '../api/client'
import type { BacklogTask, BacklogTaskChange, NewBacklogTask, Story } from '../api/types'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { AddPanel, type NoteProps } from './AddPanel'
import { focusOn, refocus } from './focus'
import { StoryCards, StoryPanel } from './StoryCards'
import { type Edit, TaskPanel } from './TaskPanel'
import { PanelHead, Picks, TitleForm } from './TodoParts'
import { type Card, type Filter, PANEL, asksDone, cardId, cardsOf, inFilter, rowId, withMove } from './tree'
import { Declined, Waiting, waitsOf } from './Waiting'

export { HIVE_KEEPER_DOES, PLAN_ASK } from './AddPanel'

/** What To-do changes of a story; each throws ApiError, and the list is read again after it. */
interface TreeTools {
  onStory: (storyId: string, change: { title?: string; closed?: boolean }) => Promise<void>
  onDeleteStory: (storyId: string) => Promise<void>
  onNewStory: (title: string) => Promise<Story>
}

const unwired = async (): Promise<never> => {
  throw new Error('stories are not changed here')
}
const NO_TREE: TreeTools = { onStory: unwired, onDeleteStory: unwired, onNewStory: unwired }

/** Where To-do was asked to open (0.1.10): at a task - its panel -, else at its own heading. */
export interface TodoAsked {
  task?: string
  n: number
}

interface Props extends NoteProps {
  backlog: BacklogTask[] | null
  error: string | null
  /** Each throws ApiError; the backlog is read again after it. */
  onAdd: (task: NewBacklogTask) => Promise<void>
  onChange: (taskId: string, change: BacklogTaskChange) => Promise<void>
  onDelete: (taskId: string) => Promise<void>
  onDecide: (taskId: string, decision: CardDecision) => Promise<void>
  onOpen: (conversationId: string) => void
  /** These words in a new chat's box, opened: the user sends them. Throws ApiError. */
  onWork?: (words: string) => Promise<void>
  /** 0.1.8: the project's stories (null until read), and its chats' titles by id. */
  stories?: Story[] | null
  chats?: Record<string, string>
  /** A story changed or deleted, or a new one made. None: the page changes none. */
  tree?: TreeTools
  asked?: TodoAsked | null
  /** The tasks whose push the night parked for you. */
  pushes?: ReadonlySet<string>
}

/** What is open at the right, and where the focus goes as it opens (none: into the panel). */
type Side = { at: 'add' | 'new-story'; to?: string } | { at: 'task' | 'story'; key: string; to?: string }

const ADD: Side = { at: 'add' }
const HEAD = 'todo-head'

/**
 * What is asked of a task or a story, one ask of each at a time - the next waits its turn, the same one pressed again is
 * the one on its way (`name`: what is asked) -: why it did not go through, by its id; and, once it is through, the focus
 * back at `back` where what was pressed is gone.
 */
function useActs() {
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [ended, setEnded] = useState<{ back: string } | null>(null)
  const [told, setTold] = useState('')
  const last = useRef(new Map<string, { name: string; done: Promise<boolean> }>())
  useEffect(() => {
    if (ended) refocus(document.getElementById(ended.back) ?? document.getElementById(HEAD))
  }, [ended])
  const act = (id: string, back: string, name: string, action: () => Promise<void>, said = ''): Promise<boolean> => {
    const before = last.current.get(id)
    if (before?.name === name) return before.done
    setTold('')
    setErrors(({ [id]: _, ...rest }) => rest)
    const run = async () => {
      if (before) await before.done
      try {
        await action()
        setTold(said)
        return true
      } catch (err) {
        setErrors(now => ({ ...now, [id]: errorText(err) }))
        return false
      } finally {
        if (last.current.get(id) === mine) last.current.delete(id)
        setEnded({ back })
      }
    }
    const mine = { name, done: run() }
    last.current.set(id, mine)
    return mine.done
  }
  return { act, errors, told }
}

/** An ask to open To-do, taken once its list is read: the task asked opens, else the heading takes the focus. */
function useAsked(asked: TodoAsked | null | undefined, backlog: BacklogTask[] | null, open: (side: Side) => void) {
  const [taken, setTaken] = useState(0)
  useEffect(() => {
    if (!asked || asked.n === taken || !backlog) return
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setTaken(asked.n)
    const task = backlog.find(one => one.id === asked.task && one.status !== 'proposed')
    if (!task) return focusOn(document.getElementById(HEAD))
    open({ at: 'task', key: task.id })
    document.getElementById(rowId(task.id))?.scrollIntoView?.({ block: 'center' })
  }, [asked, taken, backlog, open])
}

/** The panel at the right: Add to To-do, till a task or a story is opened; closed, the focus is back where it was opened. */
function useSide() {
  const [side, setSide] = useState<Side>(ADD)
  const first = useRef(true)
  useEffect(() => {
    if (first.current) return void (first.current = false)
    const to = document.getElementById(side.to ?? PANEL)
    focusOn(to ?? document.getElementById(HEAD))
  }, [side])
  return [side, setSide] as const
}

/** The task added just now, told from those there before: honey for a moment. */
function useFresh(tasks: BacklogTask[]) {
  const [added, setAdded] = useState<{ title: string; known: Set<string> } | null>(null)
  return {
    isFresh: (task: BacklogTask) => added?.title === task.title && !added.known.has(task.id),
    adding: (title: string) => setAdded({ title: title.trim(), known: new Set(tasks.map(task => task.id)) }),
  }
}

/** What is said of a change that is a move - dragged, or its panel's Move up and Move down; '': it is none. */
function movedSaid(what: BacklogTaskChange, stories: Story[]): string {
  const { position, priority: _, story_id, ...rest } = what
  if (Object.keys(rest).length > 0 || (position === undefined && story_id === undefined)) return ''
  if (story_id === undefined) return 'Moved.'
  const story = stories.find(one => one.id === story_id)
  return story ? `Moved to “${story.title}”.` : 'Moved out of its story.'
}

/** The list with the moves on their way: a task stands in its new place at once, and in its old one again if that fails. */
function useMoves(read: BacklogTask[] | null) {
  const [moves, setMoves] = useState<{ id: string; what: BacklogTaskChange }[]>([])
  const moving = (id: string, what: BacklogTaskChange, done: Promise<boolean>) => {
    const move = { id, what }
    setMoves(all => [...all, move])
    void done.then(() => setMoves(all => all.filter(one => one !== move)))
  }
  return { backlog: read && moves.reduce((tasks, { id, what }) => withMove(tasks, id, what), read), moving }
}

const NO_PUSH: ReadonlySet<string> = new Set()
const NONE_KEPT: ReadonlySet<string> = new Set()
const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`

/** How the list stands, in a sentence. */
function sentence(listed: BacklogTask[], words: number): string {
  const [done, blocked, doing, chats] = [
    listed.filter(asksDone).length,
    listed.filter(task => task.status === 'blocked').length,
    listed.filter(task => task.status === 'doing' && !task.waiting).length,
    listed.filter(task => (task.status === 'doing' && task.waiting) || (task.status === 'review' && task.not_in))
      .length,
  ]
  const said = [
    words > 0 && plural(words, 'waits for your word.', 'wait for your word.'),
    done > 0 && plural(done, 'task waits for your Done.', 'tasks wait for your Done.'),
    chats > 0 && plural(chats, 'waits for you in its chat.', 'wait for you in their chats.'),
    blocked > 0 && plural(blocked, 'is blocked.', 'are blocked.'),
    doing > 0 && plural(doing, 'is being worked on.', 'are being worked on.'),
  ].filter(Boolean)
  return said.join(' ') || 'Nothing waits for you here.'
}

/**
 * The project's To-do (the Work page's To-do tab): each story a plain list of its tasks, the tasks of no story one more;
 * at the right what is open - Add to To-do, a task or a story. Nothing on it starts by itself: the user tells the
 * Orchestrator which tasks to work on. What waits for your word on the list is over it.
 */
export function BacklogPage(props: Props) {
  const { error, stories, tree = NO_TREE, pushes = NO_PUSH, onAdd, onChange, onDecide, onWork } = props
  const [filter, setFilter] = useState<Filter>('open')
  const [kept, setKept] = useState(NONE_KEPT)
  const [side, open] = useSide()
  const [to, setTo] = useState({ story: null as string | null, n: 0 })
  const { act, errors, told } = useActs()
  const { backlog, moving } = useMoves(props.backlog)
  const listed = backlog?.filter(task => task.status !== 'proposed') ?? []
  const fresh = useFresh(listed)
  const known = stories ?? []
  useAsked(props.asked, backlog, open)

  const show = (next: Filter) => {
    setFilter(next)
    setKept(NONE_KEPT)
  }
  /** A task's change. Its row stays where it is till another filter is picked, whatever its state is now. */
  const change = (id: string, back: string, what: BacklogTaskChange) => {
    if (what.status) setKept(new Set([...kept, id]))
    const said = movedSaid(what, known)
    const done = act(id, back, JSON.stringify(what), () => onChange(id, what), said)
    if (said) moving(id, what, done)
    return done
  }
  const onStory = (story: Story, what: { title?: string; closed?: boolean }, back: string) =>
    act(
      story.id,
      back,
      JSON.stringify(what),
      () => tree.onStory(story.id, what),
      what.closed ? `“${story.title}” is closed. It is under All.` : '',
    )
  const newStory = async (title: string) => (await tree.onNewStory(title)).id
  const addTo = (story: string | null) => {
    setTo({ story, n: to.n + 1 })
    open({ at: 'add', to: 'new-task-title' })
  }
  const at = 'key' in side ? side.key : side.at
  const work = onWork && ((words: string) => void act(at, PANEL, words, () => onWork(words)))
  const cards = cardsOf(listed, known, filter, kept)
  const all = cardsOf(listed, known, 'all', NONE_KEPT)
  const unread = error && (
    <div role="alert" className="alert">
      The To-do list could not be read: {error}
    </div>
  )

  return (
    <section className="todo-half" aria-label="To-do">
      <div className="wk-todo">
        <div className="wk-todo-list">
          {!backlog && unread}
          <Waiting backlog={backlog} onDecide={onDecide} onChange={onChange} />
          <TodoHead
            listed={listed}
            words={backlog && sentence(listed, waitsOf(backlog).length)}
            filter={filter}
            onFilter={show}
            onNewStory={() => open({ at: 'new-story', to: 'todo-story-title' })}
          />
          <p role="status" className="wk-told wk-told-kept">
            {told}
          </p>
          {Object.entries(errors).map(
            ([id, said]) =>
              // (A task's is on its row, what is open's in its panel: the rest is said here.)
              id !== at &&
              !listed.some(task => task.id === id) && (
                <p key={id} role="alert" className="wk-refused">
                  {said}
                </p>
              ),
          )}
          <Cards backlog={backlog} error={error} empty={all.length === 0} none={cards.length === 0} filter={filter}>
            <StoryCards
              cards={cards}
              openTask={side.at === 'task' ? side.key : null}
              isFresh={fresh.isFresh}
              pushes={pushes}
              errors={errors}
              onTask={id => open({ at: 'task', key: id })}
              onStory={key => open({ at: 'story', key })}
              onAddTo={addTo}
              onDone={task => void change(task.id, rowId(task.id), { status: 'done' })}
              onMove={(task, what) => void change(task.id, rowId(task.id), what)}
              onCloseStory={story => void onStory(story, { closed: true }, HEAD)}
            />
          </Cards>
          {/* (A later reading that failed is said under the list: over it, it would move the rows.) */}
          {backlog && unread}
          <Declined backlog={backlog} onDecide={onDecide} />
          <TodoNotes />
        </div>
        <Reading
          {...props}
          side={side}
          open={open}
          cards={cards}
          all={all}
          listed={listed}
          errors={errors}
          pushes={pushes}
          choice={{ stories: known, onNewStory: newStory }}
          change={(id, what) => change(id, PANEL, what)}
          onDeleteTask={id => void act(id, PANEL, 'delete', () => props.onDelete(id), 'Deleted.')}
          onStoryChange={(story, what) => onStory(story, what, PANEL)}
          onDeleteStory={story =>
            void act(story.id, PANEL, 'delete', () => tree.onDeleteStory(story.id), `“${story.title}” is deleted.`)
          }
          onNewStory={async title => {
            let made: string | null = null
            if (await act('new-story', PANEL, title, async () => void (made = await newStory(title)))) addTo(made)
          }}
          onWork={work}
        >
          <AddPanel
            {...props}
            hidden={side.at !== 'add'}
            to={to}
            stories={known}
            onNewStory={newStory}
            onAdd={async task => {
              fresh.adding(task.title)
              await onAdd(task)
              if (filter === 'done') show('open')
            }}
          />
        </Reading>
      </div>
    </section>
  )
}

interface ReadingProps extends Pick<Props, 'backlog' | 'onOpen' | 'chats'> {
  side: Side
  open: (side: Side) => void
  /** The cards as they are shown - a move goes past what is seen -, and every one of them. */
  cards: Card[]
  all: Card[]
  listed: BacklogTask[]
  errors: Record<string, string>
  pushes: ReadonlySet<string>
  choice: { stories: Story[]; onNewStory: (title: string) => Promise<string> }
  change: (taskId: string, change: BacklogTaskChange) => Promise<boolean>
  onDeleteTask: (taskId: string) => void
  onStoryChange: (story: Story, change: { title?: string; closed?: boolean }) => Promise<boolean>
  onDeleteStory: (story: Story) => void
  onNewStory: (title: string) => Promise<void>
  onWork?: (words: string) => void
  /** Add to To-do: always there, hidden while something else is open. */
  children: ReactNode
}

/** The right of To-do: what is open. Its Close and Esc - not one inside a form, which is the form's - go back to adding. */
function Reading({ children, ...props }: ReadingProps) {
  const { side, open, backlog, errors } = props
  const key = 'key' in side ? side.key : side.at
  const task = side.at === 'task' ? props.listed.find(one => one.id === key) : undefined
  const card = side.at === 'story' ? props.all.find(one => one.key === key) : undefined
  // Gone from under it - deleted, here or elsewhere: back to adding, the heading takes the focus.
  const gone = 'key' in side && !!backlog && !task && !card
  useEffect(() => {
    if (gone) open({ at: 'add', to: HEAD })
  }, [gone, open])
  const adding = side.at === 'add' || gone
  const close = () => open({ at: 'add', to: task ? rowId(key) : card ? cardId(key) : 'todo-new-story' })
  return (
    <aside
      id={PANEL}
      tabIndex={-1}
      className={adding ? 'wk-side' : 'wk-side todo-panel'}
      aria-labelledby={adding ? 'todo-add-title' : 'todo-panel-title'}
      onKeyDown={event => {
        if (event.key === 'Escape' && !adding && !(event.target as Element).closest('form')) close()
      }}
    >
      {children}
      <Opened {...props} task={task} card={card} close={close} />
      {!adding && errors[key] && (
        <p role="alert" className="wk-refused">
          {errors[key]}
        </p>
      )}
    </aside>
  )
}

/** The task or the story open, or a new one's title. */
function Opened({
  task,
  card,
  close,
  ...props
}: Omit<ReadingProps, 'children'> & { task?: BacklogTask; card?: Card; close: () => void }) {
  // A task's change being typed is kept while something else is opened.
  const [edits, setEdits] = useState<Record<string, Edit | null>>({})
  const onTask = (id: string) => props.open({ at: 'task', key: id })
  if (task)
    return (
      <TaskPanel
        key={task.id}
        task={task}
        card={props.cards.find(one => one.shown.some(it => it.id === task.id))}
        listed={props.listed}
        pushes={props.pushes}
        choice={props.choice}
        edit={edits[task.id] ?? null}
        onEdit={edit => setEdits(now => ({ ...now, [task.id]: edit }))}
        onChange={what => props.change(task.id, what)}
        onDelete={() => props.onDeleteTask(task.id)}
        onOpen={props.onOpen}
        onWork={props.onWork}
        onTask={onTask}
        onClose={close}
      />
    )
  if (card)
    return (
      <StoryPanel
        key={card.key}
        card={card}
        pushes={props.pushes}
        chats={props.chats ?? {}}
        onOpen={props.onOpen}
        onStory={props.onStoryChange}
        onDelete={props.onDeleteStory}
        onWork={props.onWork}
        onTask={onTask}
        onClose={close}
      />
    )
  if (props.side.at !== 'new-story') return null
  return (
    <>
      <PanelHead title="New story" sub="A story holds the tasks and bugs that go on together." onClose={close} />
      <TitleForm
        id="todo-story-title"
        label="New story’s title"
        title=""
        save="Create"
        onSave={title => void props.onNewStory(title)}
        onCancel={close}
      />
    </>
  )
}

/** How the list stands, what of it is shown, and New story. */
function TodoHead({
  listed,
  words,
  filter,
  onFilter,
  onNewStory,
}: {
  listed: BacklogTask[]
  words: string | null
  filter: Filter
  onFilter: (filter: Filter) => void
  onNewStory: () => void
}) {
  const of = (name: string, one: Filter): [Filter, string] => [
    one,
    `${name} ${listed.filter(task => inFilter(task, one)).length}`,
  ]
  return (
    <div className="wk-todo-head">
      <h2 id={HEAD} tabIndex={-1}>
        <span className={words ? 'visually-hidden' : undefined}>To-do{words && ':'}</span> {words}
      </h2>
      {words && (
        <>
          <Picks
            label="Show tasks"
            value={filter}
            of={[of('Open', 'open'), of('Done', 'done'), of('All', 'all')]}
            onPick={onFilter}
          />
          <span className="wk-acts">
            <button id="todo-new-story" type="button" className="btn" onClick={onNewStory}>
              New story
            </button>
            <Hint doc={GUIDE.todoStories}>
              A story holds the tasks and bugs that go on together. A story is done only when you close it.
            </Hint>
          </span>
        </>
      )}
    </div>
  )
}

const NONE: Record<Filter, string> = { open: 'No task is open.', done: 'Nothing is done yet.', all: '' }

/** The stories once the list is read; before, that it is being read; with nothing on it, how to start. */
function Cards({
  backlog,
  error,
  empty,
  none,
  filter,
  children,
}: Pick<Props, 'backlog' | 'error'> & { empty: boolean; none: boolean; filter: Filter; children: ReactNode }) {
  if (!backlog) return !error && <p className="muted">Reading the To-do list…</p>
  if (empty)
    return (
      <div className="wk-list wk-calm">
        <b>No task yet</b>
        <p>
          A task is work for later. Write one under Add to To-do, or a rough note: the Hive keeper splits it into
          stories and tasks.
        </p>
      </div>
    )
  return none ? <p className="muted">{NONE[filter]}</p> : children
}

/** How To-do is worked: in sight, never behind an ⓘ. */
function TodoNotes() {
  return (
    <p className="muted wk-todo-foot">
      Nothing here starts by itself: tell the Orchestrator in a chat what to work on.{' '}
      <Hint doc={GUIDE.todoInChat}>
        The Orchestrator reads To-do with its tools, adds and changes tasks, and marks a task doing in the chat it works
        on it in - that starts nothing by itself: it opens agents as for any message. A task that waits for others
        (Edit, Waits for) says so to it. Going away? Say so in the chat - “do these two, I’m going” - and its agents
        work on after its answer.
      </Hint>
    </p>
  )
}
