import { FolderSimple, X } from '@phosphor-icons/react'
import { type ReactNode, useEffect, useRef, useState } from 'react'
import { ApiError, api, errorText } from '../api/client'
import type { Conversation, FolderBrowse, Folders, ListedConversation, Project, ProjectMap } from '../api/types'
import { since } from '../board/columns'
import { FolderBrowser } from './FolderBrowser'
import { type Access, type FolderRow, HOLDS, holds, listsOf, rowsOf, WIDE } from './Folders'
import type { usePanel } from './usePanel'

type Lists = ReturnType<typeof listsOf>

interface Props {
  /** The open chat's main folder; null: a plain chat. */
  project: Project | null
  projects: Project[]
  /** Every chat, the latest first: a folder was last used when its newest chat was. */
  conversations: ListedConversation[]
  /** The open chat, where it is in `project`: its other folders are in the panel. Null: none shown. */
  conversation: Conversation | null
  /** The chat's other folders as they are to be. Throws ApiError with why not. */
  onFolders: (lists: Lists) => Promise<void>
  /** These, as the folder's default: what a new chat in it starts with. Throws ApiError. */
  onDefault: (lists: Lists) => Promise<void>
  /** The chat's main folder changed (null: none). Throws ApiError: a 409 says why it may not. */
  onMove: (projectId: string | null) => Promise<void>
  /** The part of the main folder its agents work in (null: all of it). Throws ApiError with why not. */
  onPart: (part: string | null) => Promise<void>
  /** A new chat in this folder (null: none), opened. */
  onNew: (projectId: string | null) => Promise<unknown>
  /** A folder of the disk made a project. Throws ApiError with why not. */
  onOpenFolder: (path: string) => Promise<Project>
  onBrowse: (path: string | null) => Promise<FolderBrowse>
  /** The main folder's Project page in a window (0.1.11) - a plain chat's runs without asking. */
  onProjectPage?: () => void
  /** The panel, opened by the project's name on its tab (`OpenChats`). */
  at: ReturnType<typeof usePanel<HTMLDivElement>>
  /** A chat of it runs at Full access. */
  full: boolean
  /** The project's branch, as a button; none where it is no repository. */
  branch?: ReactNode
  /** Close its tab; no chat goes. None where it is the only one: its chat stays on the canvas. */
  onClose?: () => void
}

/** Where a path's folder is: the parent of `C:\a\b` is `C:\a`, of `C:\a` the drive `C:\`, of `/a` the root. */
export function parentOf(path: string): string {
  const up = path.replace(/[\\/][^\\/]+[\\/]?$/, '')
  return /^[A-Za-z]:$/.test(up) ? `${up}\\` : up || '/'
}

/** A chat's (or its folder's default) other folders, each once: one in both lists is one to write in, as the server has it. */
const rowsOfChat = (lists: Lists) =>
  rowsOf(
    lists.also_in,
    lists.read_in.filter(f => !lists.also_in.includes(f)),
  )

/** How many other folders a chat may use. */
export const alsoCount = (lists: Lists | null) => (lists ? rowsOfChat(lists).length : 0)

/** Whether two pairs of lists hold the same folders, in any order. */
const same = (a: Lists, b: Lists) =>
  [a.also_in, a.read_in].every(
    (list, at) =>
      [...list].sort((a, b) => a.localeCompare(b)).join('\n') ===
      [...[b.also_in, b.read_in][at]].sort((a, b) => a.localeCompare(b)).join('\n'),
  )

/** A path by its last two names (`Desktop\Skyulf`); the whole of it is said in its title. */
const short = (path: string) => path.replace(/^.*[\\/](?=[^\\/]+[\\/][^\\/]+$)/, '')

const said = (access: Access) => (access === 'write' ? 'read and write' : 'read')

const row = (p: Project, at?: string) => (
  <>
    <FolderSimple size={16} weight="fill" className="folder-icon" aria-hidden />
    <span className="folder-row-name">
      <b>{p.name}</b>
      <span className="mono muted folder-row-path">
        {p.root_path}
        {at && ` · ${since(at)} ago`}
      </span>
    </span>
  </>
)

interface ChoicesProps {
  projects: Project[]
  /** Every chat, the latest first: a folder was last used when its newest chat was. */
  conversations: ListedConversation[]
  /** The tabs not offered: those open. */
  except: string[]
  onPick: (to: Project | null) => void
  /** "Choose a folder on this computer": KOLONİ's folder browser, to open where it is said (null: the home folder). */
  onBrowse: (start: string | null) => void
}

/** The projects to go to, the latest used first, a folder of the computer, and a chat with none: the tabs' "+", and a plain
 *  chat's panel. */
export function FolderChoices({ projects, conversations, except, onPick, onBrowse }: ChoicesProps) {
  const usedAt = (p: Project) => conversations.find(c => c.project_id === p.id)?.updated_at
  const recent = projects
    .filter(p => !except.includes(p.id))
    .map(p => [p, usedAt(p)] as const)
    .sort(([a, aAt], [b, bAt]) => Date.parse(bAt ?? b.created_at) - Date.parse(aAt ?? a.created_at))
  // Beside the folder worked in last: its parent, or the home folder.
  const near = (projects.find(p => p.id === conversations[0]?.project_id) ?? recent[0]?.[0])?.root_path
  return (
    <>
      {recent.length > 0 && (
        <section aria-label="You used before">
          <div className="kicker">You used before</div>
          <ul className="folder-list">
            {recent.map(([p, at]) => (
              <li key={p.id}>
                <button type="button" className="folder-row" onClick={() => onPick(p)}>
                  {row(p, at)}
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section aria-label="Something new">
        <div className="kicker">Something new</div>
        <ul className="folder-list">
          <li>
            <button type="button" className="folder-row" onClick={() => onBrowse(near ? parentOf(near) : null)}>
              <span className="folder-row-name">
                <b>Choose a folder on this computer</b>
                <span className="muted">Any folder can be a project</span>
              </span>
            </button>
          </li>
          {!except.includes('none') && (
            <li>
              <button type="button" className="folder-row" onClick={() => onPick(null)}>
                <span className="folder-row-name">
                  <b>Chat without a folder</b>
                  <span className="muted">Only talk: no files, no commands</span>
                </span>
              </button>
            </li>
          )}
        </ul>
      </section>
    </>
  )
}

interface AlsoProps {
  project: Project
  projects: Project[]
  conversation: Conversation
  onChange: (lists: Lists) => Promise<void>
  onDefault: (lists: Lists) => Promise<void>
  /** "Add a folder": KOLONİ's folder browser opens, to add one to read in. */
  onAdd: () => void
}

/**
 * "Other folders this chat may use" (slice 86b): each other folder the chat's agents use - read,
 * or read & write, turned with a click -, taken off with ×, added from the folder browser, and saved as the folder's
 * default for its next chats: all of them, or one at a time ("Keep for this project", also for one an agent's card added).
 */
function AlsoInChat({ project, projects, conversation, onChange, onDefault, onAdd }: AlsoProps) {
  // The places never opened, read once there is an other folder to say them of.
  const [never, setNever] = useState<string[]>([])
  const rows = rowsOfChat(conversation)
  const extra = rows.length > 0
  useEffect(() => {
    if (!extra) return
    api.get<Folders>('/folders').then(
      read => setNever(read.never.map(place => place.path)),
      () => {}, // (only what is said of a folder is missed: nothing of it is opened by this)
    )
  }, [extra])
  const [error, setError] = useState<string | null>(null)
  const lists = listsOf(rows)

  async function save(change: () => Promise<void>) {
    setError(null)
    try {
      await change()
    } catch (err) {
      setError(errorText(err))
    }
  }
  const access = (path: string, to: Access) =>
    save(() => onChange(listsOf(rows.map(r => (r.path === path ? { ...r, access: to } : r)))))
  // One folder onto the project's default, at this access, the rest of it kept: not offered for one a default folder holds
  // at that access already (write covers read).
  const defaults = rowsOfChat(project)
  const kept = (r: FolderRow) =>
    defaults.some(d => holds(d.path, r.path) && (d.access === 'write' || r.access === 'read'))
  const keep = (r: FolderRow) => save(() => onDefault(listsOf([...defaults.filter(d => d.path !== r.path), r])))
  const closed = (path: string) => never.some(place => holds(path, place))
  const notes = rows.flatMap(r => [
    ...(closed(r.path) ? [`${r.path}: ${HOLDS}`] : []),
    ...(r.access === 'write' && (closed(r.path) || projects.some(p => holds(r.path, p.root_path)))
      ? [`${r.path}: ${WIDE}`]
      : []),
  ])

  return (
    <section aria-label="Other folders this chat may use">
      <div className="kicker">Other folders this chat may use</div>
      {rows.length === 0 && <p className="muted">None. Agents see only this project.</p>}
      {rows.map(row => {
        const other = row.access === 'write' ? 'read' : 'write'
        return (
          <div key={row.path} className="folder-row">
            <span className="mono folder-row-name" title={row.path}>
              {short(row.path)}
            </span>
            <button
              type="button"
              className={`tag chat-folder-access${row.access === 'write' ? ' tag-accent' : ''}`}
              aria-label={`Access to ${row.path}: ${said(row.access)}; click for ${said(other)}`}
              onClick={() => void access(row.path, other)}
            >
              {said(row.access)}
            </button>
            {row.access === 'read' && conversation.named_in.includes(row.path) && (
              <span
                className="muted"
                title="Open to read because a message named it. Agents are not told it is read only: a change there is looked at as any step outside the project"
              >
                named in a message
              </span>
            )}
            {!kept(row) && (
              <button
                type="button"
                className="link-btn"
                aria-label={`Keep ${row.path} for this project`}
                title={`New chats in ${project.name} start with it too`}
                onClick={() => void keep(row)}
              >
                Keep for this project
              </button>
            )}
            <button
              type="button"
              className="icon-btn"
              aria-label={`Remove ${row.path} from this chat`}
              onClick={() => void save(() => onChange(listsOf(rows.filter(r => r.path !== row.path))))}
            >
              <X size={12} />
            </button>
          </div>
        )
      })}
      <div className="folder-actions">
        <button type="button" className="btn btn-small" onClick={onAdd}>
          Add a folder
        </button>
        {!same(lists, listsOf(rowsOfChat(project))) && (
          <button
            type="button"
            className="btn btn-small"
            title={`New chats in ${project.name} start with exactly these folders`}
            onClick={() => void save(() => onDefault(lists))}
          >
            Also in new chats
          </button>
        )}
      </div>
      {notes.map(note => (
        <p key={note} className="tag tag-warn folder-wide">
          {note}
        </p>
      ))}
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
    </section>
  )
}

/**
 * K-buyuk-proje: where in its folder the chat's agents work - all of it, or one of the parts its map found. Shown only
 * where the map has a part besides the root (or the chat is set to one); the Lead may still give a sub-agent another.
 */
function PartPicker({
  project,
  conversation,
  onPart,
}: {
  project: Project
  conversation: Conversation
  onPart: (part: string | null) => Promise<void>
}) {
  const [parts, setParts] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    api.get<ProjectMap>(`/projects/${project.id}/map`).then(
      map => setParts(map.parts.map(part => part.path).filter(path => path !== './')),
      () => {}, // (no map read: no part offered, the chat stays as it is)
    )
  }, [project.id])
  const chosen = conversation.part ?? ''
  // (Open where the chat was set to one as the panel opened: what limits its agents is in sight. Folding is the user's then.)
  const [unfolded] = useState(chosen !== '')
  if (!parts.length && !chosen) return null
  return (
    <details className="folder-part" open={unfolded || undefined}>
      <summary>Work in one part only</summary>
      <p className="muted">For a big project: this chat’s agents start in this part and run their commands there.</p>
      <select
        aria-label="Agents work in"
        className="input"
        value={chosen}
        onChange={async e => {
          setError(null)
          try {
            await onPart(e.target.value || null)
          } catch (err) {
            setError(errorText(err))
          }
        }}
      >
        <option value="">Whole project</option>
        {[...new Set([...parts, ...(chosen ? [chosen] : [])])].map(path => (
          <option key={path} value={path}>
            {path}
          </option>
        ))}
      </select>
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
    </details>
  )
}

interface Refused {
  why: string
  to: Project | null
  offer: boolean
}

/** What the server refused, and for a 409 a new chat in the folder it was refused for. */
function Refusal({ why, to, offer, onNew }: Refused & { onNew: (to: Project | null) => Promise<void> }) {
  return (
    <div role="alert" className="folder-refused">
      <p className="alert">{why}</p>
      {offer && (
        <button type="button" className="btn btn-small btn-primary" onClick={() => void onNew(to)}>
          {to ? `Open a new chat in ${to.name}` : 'Open a new chat with no folder'}
        </button>
      )}
    </div>
  )
}

/** What the panel is of: the project and its folder, and that a chat of it runs at Full access. */
function About({ project, full }: Pick<Props, 'project' | 'full'>) {
  return (
    <>
      <h3 className="folder-panel-title">{project?.name ?? 'No folder'}</h3>
      <p className={project ? 'mono muted folder-row-path' : 'muted'}>
        {project ? project.root_path : 'A plain chat: no files and no commands.'}
      </p>
      {full && (
        <p>
          <span className="tag level-full-access">Full access</span> A chat of it runs commands without asking.
        </p>
      )}
    </>
  )
}

/** "Change main folder", and once pressed the folders to change to (a panel opened again starts folded). */
function ChangeMain({ children }: { children: ReactNode }) {
  const [asked, setAsked] = useState(false)
  return (
    <>
      <button type="button" className="btn btn-small" aria-expanded={asked} onClick={() => setAsked(!asked)}>
        Change main folder
      </button>
      {asked && (
        <section aria-label="Change the main folder" className="folder-change">
          <p className="muted">A chat with messages keeps its folder: a new chat opens in the one you pick.</p>
          {children}
        </section>
      )}
    </>
  )
}

/**
 * What the open project's tab opens: its folder, a new chat, its Project page and branch, the chat's other folders (86b), the
 * part its agents work in, and its tab closed. Its main folder is changed here, a chat with no folder is given one: a chat that
 * has a turn keeps its own, and a new one opens there (slice 86e); one the server refuses says why, and a new chat is offered.
 */
export function ProjectPanel({
  project,
  projects,
  conversations,
  conversation,
  onFolders,
  onDefault,
  onMove,
  onPart,
  onNew,
  onOpenFolder,
  onBrowse,
  onProjectPage,
  at: { open, setOpen, close, button, panel },
  full,
  branch,
  onClose,
}: Props) {
  // What the server refused, and the folder it was refused for: a new chat there is offered for a 409.
  const [refused, setRefused] = useState<Refused | null>(null)
  // Where the folder browser opened (false: it is closed), kept as it was when it opened.
  const [browsing, setBrowsing] = useState<string | null | false>(false)
  // The folder browser is open to add one of the chat's other folders.
  const [adding, setAdding] = useState(false)
  const away = browsing !== false || adding
  // (What was refused is of the panel as it was: opened again, it starts anew.)
  if (refused && !open && !away) setRefused(null)
  // Closed, the browser gives the focus back to this button - once the page behind it is no longer out of reach.
  const browsed = useRef(false)
  useEffect(() => {
    if (!away && browsed.current) button.current?.focus()
    browsed.current = away
  }, [away, button])
  const others = conversation ? listsOf(rowsOfChat(conversation)) : null

  async function move(to: Project | null) {
    setRefused(null)
    try {
      await onMove(to?.id ?? null)
      return true
    } catch (err) {
      setOpen(true)
      setRefused({ why: errorText(err), to, offer: err instanceof ApiError && err.status === 409 })
      return false
    }
  }
  async function newChat(to: Project | null) {
    try {
      await onNew(to?.id ?? null)
      close()
    } catch (err) {
      setRefused({ why: errorText(err), to, offer: false })
    }
  }

  /** A project's own: the chat's other folders and the part its agents work in. */
  const ofProject = (main: Project) =>
    conversation && (
      <>
        <AlsoInChat
          project={main}
          projects={projects}
          conversation={conversation}
          onChange={onFolders}
          onDefault={onDefault}
          onAdd={() => {
            // (The browser stands beside the app: a click in it would close the panel, and the browser in it.)
            close()
            setAdding(true)
          }}
        />
        <PartPicker project={main} conversation={conversation} onPart={onPart} />
      </>
    )

  /** The folders the chat can be moved to. */
  const folders = () => (
    <FolderChoices
      projects={projects}
      conversations={conversations}
      except={[project?.id ?? 'none']}
      onPick={to => void move(to).then(moved => moved && close())}
      onBrowse={start => {
        close()
        setBrowsing(start)
      }}
    />
  )

  const dialog = () => (
    <div
      ref={panel}
      tabIndex={-1}
      className="allow-list-panel bar-panel folder-panel"
      role="dialog"
      aria-label="This project"
    >
      <About project={project} full={full} />
      {refused && <Refusal {...refused} onNew={newChat} />}
      <div className="folder-actions">
        <button type="button" className="btn btn-small btn-primary" onClick={() => void newChat(project)}>
          New chat
        </button>
        {onProjectPage && (
          <button
            type="button"
            className="btn btn-small"
            onClick={() => {
              // (The focus on the tab first: the window gives it back there.)
              close()
              onProjectPage()
            }}
          >
            {project ? 'Project page' : 'Runs without asking in this chat'}
          </button>
        )}
        {branch}
        {project && <ChangeMain>{folders()}</ChangeMain>}
      </div>
      {!project && folders()}
      {project && ofProject(project)}
      {onClose && (
        <div className="folder-close">
          <button
            type="button"
            className="btn btn-small"
            onClick={() => {
              close()
              onClose()
            }}
          >
            Close this tab
          </button>
          <span className="muted">Its chats and files stay.</span>
        </div>
      )}
    </div>
  )

  return (
    <>
      {open && dialog()}
      {browsing !== false && (
        <FolderBrowser
          start={browsing}
          onBrowse={onBrowse}
          onCancel={() => setBrowsing(false)}
          onOpen={async path => {
            const to = await onOpenFolder(path)
            setBrowsing(false)
            await move(to)
          }}
        />
      )}
      {adding && project && others && (
        <FolderBrowser
          adding
          // Beside the main folder: the folder it is in.
          start={parentOf(project.root_path)}
          onBrowse={onBrowse}
          onCancel={() => setAdding(false)}
          onOpen={async path => {
            await onFolders({ ...others, read_in: [...others.read_in, path] })
            setAdding(false)
          }}
        />
      )}
    </>
  )
}
