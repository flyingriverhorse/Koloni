import { ChatsCircle, FolderSimple, Graph, X } from '@phosphor-icons/react'
import { type KeyboardEvent, type ReactNode, useEffect, useLayoutEffect, useRef } from 'react'
import { titleOf } from '../agents/agentStatus'
import { waitingIn } from '../board/waiting'
import { setChatOpen, useChatIsOpen } from '../chat/chatOpen'
import { useScm } from '../git/scm'
import { useOnPhone } from '../shell/phone'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import type { FilesAt } from './WorkArea'
import { endsRow, inView } from './rowEnd'
import { CANVAS, MAP, SPACE, copyOf, draftOf, isDraft, tabsIn } from './tabs'
import { fileName, keyOf, servedOf } from './views'

function nameOf(tab: string, conv: ConvState | null): string {
  if (isDraft(tab)) return draftOf(tab, conv)?.plan?.design ? 'Design' : 'Plan'
  if (tab.startsWith('preview:')) return (conv && servedOf(conv).find(s => tab === `preview:${s.id}`)?.path) ?? tab
  if (!tab.startsWith('copy:')) return fileName(tab)
  const { agentId, path } = copyOf(tab)
  const agent = conv?.agents.find(a => agentId === a.id)
  const name = agent ? titleOf(agent.name || agent.role_name) : 'an agent'
  return path ? `${name} · ${fileName(path)}` : `${name}'s copy`
}
// B-165: two tabs of one name ("index.html" at the root and in game/) - the one in a folder says its folder.
// shortcut: only its own folder is said, so files in folders of one name (a/game, b/game) still read alike; say more of the path if met.
function namesOf(tabs: string[], conv: ConvState | null): string[] {
  const names = tabs.map(tab => nameOf(tab, conv))
  return names.map((name, n) =>
    tabs[n].includes('/') && names.some((other, m) => m !== n && other === name)
      ? tabs[n].split('/').slice(-2).join('/')
      : name,
  )
}

/** Why a file's tab is marked: its change waits for you, or an agent put it there and you have not opened it. */
function markOf(tab: string, fresh: string[], conv: ConvState | null): string | null {
  const key = keyOf(tab)
  if (conv?.fileChanges.some(c => c.status === 'proposed' && keyOf(c.path) === key)) return 'waits for you'
  return fresh.includes(key) ? 'new' : null
}

/** The Workspace tab's name, with what waits for you and whether something is new. */
const spaceLabel = (waiting: number, fresher: boolean) =>
  ['Workspace', waiting > 0 && `${waiting} waiting`, fresher && 'new'].filter(Boolean).join(' ')

// Whether Full width closed Source control's small window: Show the chat opens it again.
let scmWas = false
function fullWidth() {
  scmWas = useScm.getState().open
  if (scmWas) useScm.getState().setOpen(false)
  setChatOpen(false)
}
function showChat() {
  if (scmWas) useScm.getState().setOpen(true)
  scmWas = false
  setChatOpen(true)
}

/** The tabs that do not close, in their order. */
const alwaysThere = (phone: boolean, space: boolean) => [CANVAS, ...(phone ? [MAP] : []), ...(space ? [SPACE] : [])]
/** Whether nothing lies over the chat and the Canvas. */
const bare = (at: string) => at === CANVAS || at === MAP

/** The list of files, where the tab shown lets it be hidden or shown; else null. */
const toHide = (at: string, files: FilesAt, roomy: boolean) =>
  at === SPACE || (!bare(at) && !isDraft(at) && roomy) ? files : null

/** What its button does: a narrow Workspace has its list or what changed, one at a time. */
const FILES: Record<FilesAt, string> = { none: 'Show files', beside: 'Hide files', alone: 'Show changes' }

interface Props {
  at: string
  tabs: string[]
  /** Whether there is a Workspace: a plain chat has no folder. */
  space: boolean
  conv: ConvState | null
  /** What agents wrote or showed and you have not opened yet, by its key. */
  fresh: string[]
  files: FilesAt
  /** Whether a file has room for the list of files beside it. */
  roomy: boolean
  onFiles(on: boolean): void
}

/**
 * Canvas (on a phone Chat | Canvas) | Workspace | the files opened, as tabs over the middle (arrows, Home and End go from one to the next, Delete
 * closes a file's), and at their right what the one shown can do: Close all, its list of files, Full width.
 */
export function WorkTabs({ at, tabs, space, conv, fresh, files, roomy, onFiles }: Props) {
  const { showTab, closeFile } = useApp.getState()
  const chatOpen = useChatIsOpen()
  // (what waits for you in the open chat, as the Board counts it)
  const waiting = useApp(s => waitingIn(s.everywhere, s.conv?.conversation.id)) ?? 0
  const phone = useOnPhone()
  const row = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => endsRow(row.current?.closest('.stage')), [])
  const drawn = tabsIn(tabs, conv)
  const names = namesOf(drawn, conv)
  const all = [...alwaysThere(phone, space), ...drawn]
  // (new with no tab of its own: in the Workspace's list)
  const fresher = at !== SPACE && fresh.some(key => !drawn.some(id => keyOf(id) === key))
  const glows = bare(at) && (fresh.length > 0 || waiting > 0)
  useEffect(inView, [at])
  // (the focus stays among the tabs: on the one shown now)
  const focusShown = () =>
    requestAnimationFrame(() => row.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.focus())
  function close(tab?: string) {
    closeFile(tab)
    focusShown()
  }
  function onKeyDown(event: KeyboardEvent) {
    const now = all.indexOf(at)
    if (event.key === 'Delete' && drawn.includes(at)) return close(at)
    const keys = {
      ArrowRight: now + 1,
      ArrowLeft: now - 1,
      Home: 0,
      End: all.length - 1,
      ...(now > 0 && { Escape: 0 }),
    }
    const to = (keys as Record<string, number>)[event.key]
    if (to === undefined) return
    event.preventDefault()
    event.stopPropagation()
    showTab(all[(to + all.length) % all.length])
    focusShown()
  }
  const tab = (id: string, label: ReactNode, more: { title?: string; name?: string; className?: string } = {}) => (
    <button
      key={id}
      type="button"
      role="tab"
      aria-selected={at === id}
      aria-controls={bare(id) ? undefined : 'files-window'}
      aria-label={more.name}
      aria-keyshortcuts={bare(id) || id === SPACE ? undefined : 'Delete'}
      tabIndex={at === id ? 0 : -1}
      className={`view-tab${more.className ?? ''}`}
      title={more.title}
      onClick={() => showTab(id)}
    >
      {label}
    </button>
  )
  const named = (id: string, name: string, Icon: typeof Graph) =>
    tab(
      id,
      <>
        <Icon size={15} aria-hidden />
        <span className="view-tab-word">{name}</span>
      </>,
      { name, title: name },
    )
  return (
    <>
      <div
        ref={row}
        className="view-tabs"
        role="tablist"
        aria-label="Canvas, Workspace and open files"
        onKeyDown={onKeyDown}
      >
        {phone && named(CANVAS, 'Chat', ChatsCircle)}
        {named(phone ? MAP : CANVAS, 'Canvas', Graph)}
        {space &&
          tab(
            SPACE,
            <>
              <FolderSimple size={15} aria-hidden />
              <span className="view-tab-word">Workspace</span>
              {waiting > 0 && <span className="mono view-tab-count">{waiting}</span>}
              {fresher && <span className="view-dot" aria-hidden />}
            </>,
            {
              name: spaceLabel(waiting, fresher),
              title: "Workspace: the project's files, what agents changed, wrote or showed, and what waits for you",
              className: glows ? ' glow' : '',
            },
          )}
        {/* A tab's × is for the mouse; from the keyboard Delete closes it (a tablist holds tabs only). */}
        <div className="view-tabs-files" role="presentation">
          {drawn.map((id, n) => {
            const mark = id === at ? null : markOf(id, fresh, conv)
            return tab(
              id,
              <>
                {mark && <span className={mark === 'new' ? 'view-dot' : 'view-dot view-dot-waits'} aria-hidden />}
                <span className="view-tab-name">{names[n]}</span>
                <span
                  className="view-tab-close"
                  aria-hidden
                  title={`Close ${names[n]}`}
                  onClick={event => {
                    event.stopPropagation()
                    close(id)
                  }}
                >
                  <X size={11} />
                </span>
              </>,
              { name: mark ? `${names[n]} ${mark}` : undefined, title: id, className: ' view-tab-file' },
            )
          })}
        </div>
      </div>
      <Tools
        many={drawn.length > 2}
        files={toHide(at, files, roomy)}
        wide={bare(at) ? null : !chatOpen}
        onCloseAll={() => close()}
        onFiles={onFiles}
      />
    </>
  )
}

/** At the tabs' right end. `files`, `wide`: null where there is nothing to choose. */
function Tools(p: {
  many: boolean
  files: FilesAt | null
  wide: boolean | null
  onCloseAll(): void
  onFiles(on: boolean): void
}) {
  if (!p.many && p.files === null && p.wide === null) return null
  return (
    <div className="work-tools">
      {p.many && (
        <button type="button" className="btn btn-small" onClick={p.onCloseAll}>
          Close all
        </button>
      )}
      {p.files !== null && (
        <button type="button" className="btn btn-small" onClick={() => p.onFiles(p.files === 'none')}>
          {FILES[p.files]}
        </button>
      )}
      {p.wide !== null && (
        <button
          type="button"
          className="btn btn-small work-wide"
          title={p.wide ? 'The chat beside it again' : 'Without the chat and Source control beside it'}
          onClick={p.wide ? showChat : fullWidth}
        >
          {p.wide ? 'Show the chat' : 'Full width'}
        </button>
      )}
    </div>
  )
}
