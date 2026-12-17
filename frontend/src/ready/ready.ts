import type { BacklogTask, MemoryRecord, ProjectMemory } from '../api/types'
import { type Waiting, waitingOf } from '../chat/waiting'
import type { ConvState } from '../state/applyEvent'

/** Where a row of Ready for you comes from: its filter on the page (tek-ev §1). */
export type ReadySource = 'chat' | 'todo' | 'memory' | 'other'

export const SOURCES: [ReadySource, string][] = [
  ['chat', 'Chats'],
  ['todo', 'To-do'],
  ['memory', 'Memory'],
  ['other', 'Other folders'],
]

/** One thing that waits for your word, with what its card is drawn from; `at`: since when, '' where no record says. */
export type ReadyItem = { key: string; source: ReadySource; at: string } & (
  | { what: 'card'; state: ConvState; row: Waiting }
  | { what: 'task'; task: BacklogTask; kind: TaskWait }
  | { what: 'memory'; record: MemoryRecord; suggestion: boolean }
)

/** A To-do decision, as the To-do list's own rows name it (`WaitRow`'s `only`). */
export type TaskWait = 'new task' | 'done?' | 'change'

/** Since when a chat's card waits: its record's own time, else its turn's. */
function atOf(state: ConvState, row: Waiting): string {
  const item = row.item
  if ('created_at' in item && typeof item.created_at === 'string') return item.created_at
  const runId = 'run_id' in item ? item.run_id : null
  return state.runs.find(run => run.id === runId)?.created_at ?? ''
}

interface Sources {
  /** The open chat, and the other chats where something waits (`readyChats`). */
  conv: ConvState | null
  chats: Record<string, ConvState>
  /** The open chat's folder, and its To-do list and memory. */
  projectId: string | null
  backlog: BacklogTask[] | null
  memory: ProjectMemory | null
}

/**
 * Everything that waits for your word, in one list, oldest first (tek-ev §1): each chat's cards as its chat counts them (`waitingOf`, what can be answered now), the folder's
 * To-do items, Memory's proposals and suggestions. Each decision once: a task whose work waits for Take in is its chat's
 * card.
 */
export function readyItems({ conv, chats, projectId, backlog, memory }: Sources): ReadyItem[] {
  const states = [
    conv,
    ...Object.values(chats).filter(state => state.conversation.id !== conv?.conversation.id),
  ].filter((state): state is ConvState => state !== null)
  const cards: ReadyItem[] = states.flatMap(state =>
    waitingOf(state)
      .filter(row => row.current)
      .map(row => ({
        what: 'card' as const,
        key: row.key,
        // (A plain chat is in no folder: not "another folder's".)
        source: state.conversation.project_id && state.conversation.project_id !== projectId ? 'other' : 'chat',
        at: atOf(state, row),
        state,
        row,
      })),
  )
  // Each decision a row, as on the To-do list: a new task, a "done?" (not one whose work waits for Take in), a change.
  // shortcut: a task says no time, so To-do items stand after those that do; give BacklogTaskOut its created_at if that misleads.
  const tasks: ReadyItem[] = (backlog ?? []).flatMap(task =>
    (
      [
        // (Not one the Orchestrator said no to at Full auto: that is under "Decided for you" in its chat.)
        [task.status === 'proposed' && task.po?.lead !== 'no', 'new task'],
        [task.status === 'review' && !task.not_in, 'done?'],
        [task.pending != null, 'change'],
      ] as const
    )
      .filter(([waits]) => waits)
      .map(([, kind]) => ({
        what: 'task' as const,
        key: `todo:${task.id}:${kind}`,
        source: 'todo' as const,
        at: '',
        task,
        kind,
      })),
  )
  const records: ReadyItem[] = [
    ...(memory?.proposals ?? []).map(record => ({ record, suggestion: false })),
    ...(memory?.suggestions ?? []).map(record => ({ record, suggestion: true })),
  ].map(({ record, suggestion }) => ({
    what: 'memory',
    key: `memory:${record.id}`,
    source: 'memory',
    at: record.created_at,
    record,
    suggestion,
  }))
  // Oldest first; those with no time last, in the order they came.
  return [...cards, ...tasks, ...records].sort((a, b) =>
    !a.at || !b.at ? Number(!a.at) - Number(!b.at) : a.at.localeCompare(b.at),
  )
}

/** The open chat's own, and the rest: the panel's two parts. */
export const ofChat = (items: ReadyItem[], conversationId: string | undefined) =>
  items.filter(item => item.what === 'card' && item.state.conversation.id === conversationId)

/** The chat a row belongs to, where it has one: "Open chat" goes there. */
export function chatOf(item: ReadyItem): string | null {
  if (item.what === 'card') return item.state.conversation.id
  if (item.what === 'task') return item.task.conversation_id
  return item.record.conversation_id
}

/** Whether a chat of this project is shown under `scope` (`scopeOf`): null is every project; a plain chat is in none. */
export const inScope = (projectId: string | null, scope: string | null): boolean =>
  scope === null || projectId === scope

/** Ready for you's greeting, by this machine's hour. */
export function greeting(now = new Date()): string {
  const hour = now.getHours()
  return hour >= 5 && hour < 12 ? 'Good morning' : hour >= 12 && hour < 18 ? 'Good afternoon' : 'Good evening'
}

/** A row's element, by its key: where the panel is asked to bring one into view. */
export const readyId = (key: string) => `ready-${key}`

/** The panel's element. */
export const READY_PANEL = 'ready-panel'
