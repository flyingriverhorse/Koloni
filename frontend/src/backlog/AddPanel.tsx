import { ArrowUp, Bug, ChatsCircle, Check, ListChecks } from '@phosphor-icons/react'
import {
  type ClipboardEvent,
  type FormEvent,
  Fragment,
  type ReactNode,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from 'react'
import type { BacklogDraft, BacklogDrafter, NewBacklogTask, Provider, TodoTreeAdded, TodoTreeIn } from '../api/types'
import { type Range, usePastedBox } from '../chat/pastedMarks'
import { useAsk } from '../memory/useAsk'
import { paidOf, type Paid } from '../models/cards'
import { DraftTree } from './DraftTree'
import { refocus } from './focus'
import { StoryPicker, goesTo } from './StoryPicker'
import { EMPTY, KINDS, PRIORITIES, Picks, type StoryChoice, TextField, cleaned } from './TodoParts'

export interface NoteProps {
  /** Who Split into tasks asks, or why nobody can; null until read. */
  drafter?: BacklogDrafter | null
  providers: Provider[]
  /** What is typed, written as stories and tasks by a model asked once; nothing is saved. Throws ApiError. */
  onDraft?: (text: string) => Promise<BacklogDraft>
  /** A draft's stories and tasks (or a part of them) added at once. Throws ApiError. */
  onAddTree?: (tree: TodoTreeIn) => Promise<TodoTreeAdded>
  /** A new chat in the project, with this as its first message, opened. Throws ApiError.
   *  `typed`: the user's own note within KOLONİ's words - what is theirs of the message (`Message.typed`). */
  onPlan?: (message: string, typed: string, pasted: Range[]) => Promise<void>
}

type Props = NoteProps &
  StoryChoice & {
    hidden: boolean
    /** A story's + pressed: the story the next task goes to, each press with a new count. */
    to: { story: string | null; n: number }
    /** Throws ApiError; the list is read again after it. */
    onAdd: (task: NewBacklogTask) => Promise<void>
  }

/** "Plan it in a chat": the Lead is asked for the Hive keeper, whose tasks wait on cards as any agent's proposal does. */
export const PLAN_ASK = 'Have the Hive keeper break this into To-do tasks: '
export const HIVE_KEEPER_DOES =
  'The Hive keeper writes stories and tasks from it. You change them before anything is saved.'
const PLAN_DOES = 'Starts a chat with your note, to talk it through first.'
const PLAN_USES = 'The note is sent at once, to the model your new chats start with.'
const COSTS: Record<Paid, string> = {
  subscription: 'one request on your plan',
  'API key': 'one request you pay for',
  'this machine': 'one request on this machine, free',
}

/** Who writes the drafts and what that costs - or why nobody can, or that it is not read yet. */
const whoWrites = (drafter: BacklogDrafter | null | undefined, asked: Provider | undefined) =>
  drafter?.why ??
  (asked
    ? `${asked.name} (${drafter?.model_id ?? asked.default_model ?? 'its default model'}) writes them: ${COSTS[paidOf(asked)]}.`
    : 'Who writes them is not read yet.')

const PRIORITY_PICKS = PRIORITIES.map(([value, said]): [typeof value, ReactNode] => [
  value,
  value === 'high' ? (
    <>
      <ArrowUp size={13} aria-hidden /> {said}
    </>
  ) : (
    said
  ),
])
const KIND_PICKS = KINDS.map(([value, said]): [typeof value, ReactNode] => [
  value,
  value === 'bug' ? (
    <>
      <Bug size={13} aria-hidden /> {said}
    </>
  ) : (
    said
  ),
])

type Mode = 'one' | 'note'
const MODES: [Mode, ReactNode][] = [
  [
    'one',
    <>
      <Check size={15} aria-hidden /> One task
    </>,
  ],
  [
    'note',
    <>
      <ListChecks size={15} aria-hidden /> A rough note
    </>,
  ],
]

/**
 * Add to To-do, two ways: one task, its name typed in its own cell, then Enter; or a rough note, which the Hive keeper
 * splits into stories and tasks, or a chat talks through. Both stay as they were left while something else is open.
 */
export function AddPanel({ hidden, to, onAdd, stories, onNewStory, ...note }: Props) {
  const [mode, setMode] = useState<Mode>('one')
  const [task, setTask] = useState(EMPTY)
  const [seen, setSeen] = useState(to.n)
  const box = usePastedBox()
  if (seen !== to.n) {
    setSeen(to.n)
    setMode('one')
    setTask({ ...task, story_id: to.story })
  }
  const noted = !!(note.onDraft || note.onPlan)
  return (
    <div hidden={hidden}>
      <h3 id="todo-add-title">Add to To-do</h3>
      {noted && <Picks<Mode> label="What you write" value={mode} of={MODES} onPick={setMode} wide />}
      <OneTask
        hidden={mode !== 'one'}
        task={task}
        onTask={setTask}
        onAdd={onAdd}
        stories={stories}
        onNewStory={onNewStory}
        onLines={
          noted
            ? text => {
                box.paste(text)
                setMode('note')
              }
            : undefined
        }
      />
      {noted && <RoughNote hidden={mode !== 'note'} box={box} {...note} />}
    </div>
  )
}

/** One task: its name, then Enter. Its story stays chosen for the next one. `onLines`: several lines are a note. */
function OneTask({
  hidden,
  task,
  onTask,
  onAdd,
  stories,
  onNewStory,
  onLines,
}: StoryChoice & {
  hidden: boolean
  task: NewBacklogTask
  onTask: (change: NewBacklogTask | ((was: NewBacklogTask) => NewBacklogTask)) => void
  onAdd: Props['onAdd']
  onLines?: (text: string) => void
}) {
  const { busy, error, ask } = useAsk()
  const [more, setMore] = useState({ detail: false, criteria: false })
  const [told, setTold] = useState('')
  const form = useRef<HTMLFormElement>(null)
  const title = useRef<HTMLInputElement>(null)
  const latest = useRef(task)
  useLayoutEffect(() => void (latest.current = task))
  const story = goesTo(task.story_id, stories)
  async function submit(event: FormEvent) {
    event.preventDefault()
    const into = stories.find(one => one.id === story)?.title
    setTold('')
    const done = await ask(() => onAdd({ ...cleaned(task), story_id: story ?? undefined }))
    if (done) {
      // Emptied - and its Detail and Done when folded - only if nothing was typed since: the list shows the task before
      // the add is through (the board is read too), and the next title may be typed by then.
      if (latest.current === task) {
        onTask({ ...EMPTY, story_id: story })
        setMore({ detail: false, criteria: false })
      }
      setTold(`Added${into ? ` to “${into}”` : ''}. Write the next one.`)
    }
    // (Its button is off once the title is sent: the focus is the next title's - unless it went elsewhere meanwhile.)
    if (form.current?.contains(document.activeElement?.closest('button') ?? null)) title.current?.focus()
    else refocus(title.current)
  }
  function paste(event: ClipboardEvent) {
    const text = event.clipboardData.getData('text').trim()
    if (!onLines || !/[\r\n]/.test(text)) return
    event.preventDefault()
    onLines(text)
  }
  const field = (name: 'detail' | 'criteria', label: string) =>
    more[name] && <TextField id="new-task" label={label} field={name} task={task} onTask={onTask} focused />
  return (
    <form ref={form} hidden={hidden} aria-label="Add a task" onSubmit={event => void submit(event)}>
      <div className={task.title.trim() ? 'wk-cell-in wk-cell-in-full' : 'wk-cell-in'}>
        <input
          ref={title}
          id="new-task-title"
          aria-label="What needs doing?"
          placeholder="What needs doing?"
          autoComplete="off"
          required
          maxLength={200}
          value={task.title}
          onPaste={paste}
          onChange={e => {
            setTold('')
            onTask({ ...task, title: e.target.value })
          }}
        />
      </div>
      <dl className="wk-add">
        <dt>
          <label htmlFor="new-task-story">Story</label>
        </dt>
        <dd>
          <StoryPicker
            id="new-task-story"
            value={story}
            stories={stories}
            onChange={story_id => onTask(now => ({ ...now, story_id }))}
            onNewStory={onNewStory}
          />
        </dd>
        <dt>Priority</dt>
        <dd>
          <Picks
            label="Priority"
            value={task.priority}
            of={PRIORITY_PICKS}
            onPick={priority => onTask({ ...task, priority })}
          />
        </dd>
        <dt>Type</dt>
        <dd>
          <Picks label="Type" value={task.kind} of={KIND_PICKS} onPick={kind => onTask({ ...task, kind })} />
        </dd>
      </dl>
      {field('detail', 'Detail')}
      {field('criteria', 'Done when')}
      {!(more.detail && more.criteria) && (
        <div className="wk-acts wk-add-more">
          {!more.detail && (
            <button type="button" className="usage-open" onClick={() => setMore({ ...more, detail: true })}>
              Add detail
            </button>
          )}
          {!more.criteria && (
            <button type="button" className="usage-open" onClick={() => setMore({ ...more, criteria: true })}>
              Say when it is done
            </button>
          )}
        </div>
      )}
      <div className="wk-acts">
        <button type="submit" className="btn btn-primary" disabled={busy || !task.title.trim()}>
          Add task
        </button>
        <span className="muted">or press Enter</span>
      </div>
      <p role="status" className="wk-told">
        {told}
      </p>
      {error && (
        <p role="alert" className="wk-refused">
          {error}
        </p>
      )}
    </form>
  )
}

/** One of the two things to do with a note, and what it does - and uses - before it is pressed. */
function Way({
  id,
  icon,
  name,
  says,
  submit,
  off,
  onPress,
}: {
  id: string
  icon: ReactNode
  name: string
  says: string[]
  submit?: boolean
  off: boolean
  onPress?: () => void
}) {
  return (
    <button
      type={submit ? 'submit' : 'button'}
      className="wk-way"
      aria-labelledby={`${id}-name`}
      aria-describedby={id}
      disabled={off}
      onClick={onPress}
    >
      {icon}
      <b id={`${id}-name`}>{name}</b>
      <span id={id}>
        {says.map(one => (
          <Fragment key={one}>
            <span>{one}</span>{' '}
          </Fragment>
        ))}
      </span>
    </button>
  )
}

/**
 * The rough note (6 Nov; 0.1.8 as a tree): what you type is split by the Hive keeper, a model asked once, into stories
 * and their tasks - shown in its place to change, each part added by your word; or planned in a chat.
 */
function RoughNote({
  hidden,
  box,
  onDraft,
  onPlan,
  onAddTree,
  providers,
  drafter,
}: NoteProps & { hidden: boolean; box: ReturnType<typeof usePastedBox> }) {
  const drafting = useAsk()
  const [draft, setDraft] = useState<BacklogDraft | null>(null)
  const asked = providers.find(one => one.id === drafter?.provider_id)
  const text = box.value.trim()
  // The draft added or dropped: the note comes back in its place, and takes the focus the draft had.
  const note = useRef<HTMLTextAreaElement>(null)
  const drafted = useRef(false)
  useEffect(() => {
    if (drafted.current && !draft) refocus(note.current)
    drafted.current = !!draft
  }, [draft])
  const split = (event: FormEvent) => {
    event.preventDefault()
    if (onDraft) void drafting.ask(async () => setDraft(await onDraft(text)))
  }
  return (
    <div hidden={hidden}>
      {/* (The note stays as it was, under its draft: it cost a request, and may be split anew.) */}
      <form hidden={!!draft} aria-label="A rough note" onSubmit={split}>
        <label className="visually-hidden" htmlFor="hive-note">
          Your rough note
        </label>
        <textarea
          ref={note}
          id="hive-note"
          className="input"
          rows={6}
          placeholder="Write what you have in mind, roughly: “reports as PDF too, and not stuck on a big file”"
          maxLength={4201}
          value={box.value}
          onChange={box.onChange}
          onPaste={box.onPaste}
          onKeyDown={box.onKeyDown}
        />
        {onDraft && (
          <Way
            id="draft-who"
            submit
            icon={<ListChecks size={20} aria-hidden />}
            name={drafting.busy ? 'Splitting…' : 'Split into tasks'}
            says={[HIVE_KEEPER_DOES, whoWrites(drafter, asked)]}
            off={!text || !asked || !!drafter?.why || drafting.busy}
          />
        )}
        {onPlan && (
          <Way
            id="plan-who"
            icon={<ChatsCircle size={20} aria-hidden />}
            name="Plan it in a chat"
            says={[PLAN_DOES, PLAN_USES]}
            off={!text || drafting.busy}
            onPress={() => void drafting.ask(() => onPlan(PLAN_ASK + text, text, box.sent()))}
          />
        )}
        {drafting.error && (
          <p role="alert" className="wk-refused">
            {drafting.error}
          </p>
        )}
      </form>
      {draft && onAddTree && (
        // (A new draft is a new tree: what was changed in the one before is not carried over.)
        <DraftTree key={JSON.stringify(draft)} draft={draft} onAdd={onAddTree} onDrop={() => setDraft(null)} />
      )}
    </div>
  )
}
