import { FolderOpen, GitBranch } from '@phosphor-icons/react'
import { api } from '../api/client'
import type { FileChange, Message } from '../api/types'
import { ChangeActions } from '../changes/ChangeActions'
import { MemoryLine } from '../memory/MemoryLine'
import { useAsk } from '../memory/useAsk'
import { useApp } from '../state/store'
import { fileName } from '../views/views'

// KOLONİ's own words for a line suggest_preference added or set aside (`app/memory/preference_words.py`: ADDED,
// KEPT_HERE, UNDONE, NOT_KEPT, ON_A_CARD).
const ADDED = 'Added to your preferences: '
const KEPT_HERE = 'Kept for this project: '
const UNDONE = ' · undone'
const NOT_KEPT = 'Not kept, for this task only: '
const ON_A_CARD = ' · on a card'
// ...and for a word of yours on a model, kept as its note (`app/llm/model_notes.py`: NOTED).
const NOTED = 'Noted on '

interface Props {
  message: Message
  onShowGit?: () => void
  /** Open the Models page at a model of a provider: `model:<provider id>:<model id>`. */
  onModels?: (at: string) => void
  onRole?: (id: string) => void
  /** The attached files this turn put into the project that are still there: taken back on the line that says so. */
  put?: FileChange[]
  onRevert?: (changeId: string) => Promise<void>
}

/** A line of KOLONİ's own in the chat, which no agent wrote: on git, on where a turn's work is, or another. */
export function KoloniLine({ message, onShowGit, onModels, onRole, put = [], onRevert = async () => {} }: Props) {
  if (message.role === 'koloni' && message.chat_role)
    return <RoleLine key={message.id} title={message.content} role={message.chat_role} onRole={onRole} />
  if (message.role === 'git') {
    // What a turn did to the project's git (slice 70): a branch switched, a worktree opened.
    return (
      <div className="msg msg-from git-said" role="note">
        <GitBranch size={13} aria-hidden />
        <span className="git-said-text">{message.content}</span>
        {onShowGit && (
          <button type="button" className="btn btn-small" onClick={onShowGit}>
            Show git
          </button>
        )}
      </div>
    )
  }
  if (message.role === 'landed') {
    // B-205: under the answer, where the turn's work is - from KOLONİ's records, not the model's words.
    return (
      <div className="msg msg-from landed-said" role="note" title="From KOLONİ's records, not the model's words">
        <FolderOpen size={13} aria-hidden />
        <div>
          <span className="landed-by">KOLONİ:</span> {message.content}
          {put.map(change => (
            <ChangeActions
              key={change.id}
              change={change}
              onRevert={() => onRevert(change.id)}
              back={`Revert ${fileName(change.path)}`}
            />
          ))}
        </div>
      </div>
    )
  }
  if (message.memory?.length) return <MemoryLine message={message} ids={message.memory} />
  const way = WAYS.find(one => message.content.startsWith(one.said))
  if (way) return <WayBackLine message={message} way={way} onModels={way.said === NOTED ? onModels : undefined} />
  // A role a Lead's answer named but never opened this turn (K-lead-andigi-rol); at Take in, what stays in a copy (B-383).
  // Above the answer it follows (`answerLast`).
  return (
    <p className="msg msg-from muted" role="note">
      {message.content}
    </p>
  )
}

type ChatRole = NonNullable<Message['chat_role']>

/** All of a chat's role that keeping it keeps. */
function RoleDetails({ role }: { role: ChatRole }) {
  return (
    <>
      <div className="msg-quote">{role.instructions || 'No instructions of its own.'}</div>
      {role.sources.length > 0 && <div>Learns from: {role.sources.join(', ')}</div>}
      <div>Tools: {role.tools.join(', ') || 'None'}</div>
      <div>Servers: {role.servers.join(', ') || 'None'}</div>
      <div>Skills: {role.skills.join(', ') || 'None'}</div>
      {!role.why && <div>Model: {role.model}</div>}
    </>
  )
}

function RoleLine({ title, role, onRole }: Pick<Props, 'onRole'> & { title: string; role: ChatRole }) {
  const { busy, error, ask } = useAsk()
  const listed = useApp(s => s.roles.some(one => one.id === role.id))
  const keep = () =>
    void ask(async () => {
      await api.post('/roles/' + encodeURIComponent(role.id) + '/keep')
      await useApp.getState().loadRoles()
    })
  const can = [
    `Model: ${role.model}`,
    role.tools.length === 1 ? '1 tool' : `${role.tools.length} tools`,
    ...role.servers.map(one => `server ${one}`),
    ...role.skills.map(one => `skill ${one}`),
  ]
  if (!role.why)
    return (
      <details className="msg msg-from muted">
        <summary>{title}</summary>
        {role.description && <div>{role.description}</div>}
        <RoleDetails role={role} />
      </details>
    )
  return (
    <div className="msg msg-from" role="note">
      <div className="role-offer">
        <strong>
          {role.kept || listed ? `${title} is on your Agents page` : `Keep ${title} for your other chats?`}
        </strong>
        <div>{role.why}</div>
        <div className="muted">
          {role.description && <div>{role.description}</div>}
          <div>{can.join(' · ')}</div>
          <details>
            <summary>What it is told, and all it may use</summary>
            <RoleDetails role={role} />
          </details>
        </div>
        {role.kept || listed ? (
          <button type="button" className="usage-open" onClick={() => onRole?.(role.id)}>
            Open it
          </button>
        ) : (
          <button type="button" className="btn btn-small" disabled={busy} onClick={keep}>
            Keep this role
          </button>
        )}
        {error && (
          <span role="alert" className="alert">
            {error}
          </span>
        )}
      </div>
    </div>
  )
}

/** Its own lines on your words, each with its one way back, which goes once (its line then ends with `done`). */
const WAYS = [
  // Kept at once (Add them, tell me), for every project or this one: Undo takes exactly that line out of where it is kept.
  { said: ADDED, done: UNDONE, label: 'Undo', path: 'undo' },
  { said: KEPT_HERE, done: UNDONE, label: 'Undo', path: 'undo' },
  // Not kept (the Orchestrator heard a wish for this task alone): Keep it anyway puts it on its card - never added by itself.
  { said: NOT_KEPT, done: ON_A_CARD, label: 'Keep it anyway', path: 'keep' },
  // A model's note, written from the chat: Undo gives back the note before.
  { said: NOTED, done: UNDONE, label: 'Undo', path: 'undo' },
]

function WayBackLine({ message, way, onModels }: Props & { way: (typeof WAYS)[number] }) {
  const { busy, error, ask } = useAsk()
  const noted = way.said === NOTED
  // The model the line names, on the first provider that lists it: where See opens.
  const at = useApp(s => s.providers)
    .flatMap(p => p.models.map(m => ({ id: p.id, name: m.name })))
    .find(m => message.content.startsWith(`${NOTED}${m.name} (`))
  const done = message.content.endsWith(way.done)
  return (
    <p className="msg msg-from muted" role="note">
      <span>
        {message.content}
        {onModels && at && (
          <>
            {' · '}
            <button type="button" className="usage-open" onClick={() => onModels(`model:${at.id}:${at.name}`)}>
              See in Models
            </button>
          </>
        )}
        {!done && (
          <>
            {' · '}
            <button
              type="button"
              className="usage-open"
              disabled={busy}
              onClick={() =>
                void ask(async () => {
                  await api.post(`${noted ? '/tiers/notes' : '/preference-lines'}/${message.id}/${way.path}`)
                  await (noted ? useApp.getState().loadProviders() : useApp.getState().loadMemory())
                })
              }
            >
              {way.label}
            </button>
          </>
        )}
      </span>
      {error && (
        <span role="alert" className="alert">
          {error}
        </span>
      )}
    </p>
  )
}
