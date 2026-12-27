import { ChatsCircle, FolderSimple, Graph, X } from '@phosphor-icons/react'
import { type KeyboardEvent, type ReactNode, useEffect, useLayoutEffect, useRef, useSyncExternalStore } from 'react'
import { titleOf } from '../agents/agentStatus'
import { waitingIn } from '../board/waiting'
import { setChatOpen, useChatIsOpen } from '../chat/chatOpen'
import { useScm } from '../git/scm'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import type { FilesAt } from './WorkArea'
import { endsRow, inView } from './rowEnd'
import { CANVAS, SPACE, tabsIn } from './tabs'
import { fileName, servedOf } from './views'

/** From this width down the first tab is the chat's: a file may take the chat's room (base.css), and it leads back to it. */
const CHAT_FIRST = '(max-width: 1100px)'
const watched = (told: () => void) => {
  const media = window.matchMedia?.(CHAT_FIRST)
  media?.addEventListener?.('change', told)
  return () => media?.removeEventListener?.('change', told)
}
const useChatFirst = () => useSyncExternalStore(watched, () => window.matchMedia?.(CHAT_FIRST).matches ?? false)

/** A tab's name: a file's, an agent's copy or a server's address. */
function nameOf(tab: string, conv: ConvState | null): string {
  if (tab.startsWith('preview:')) return (conv && servedOf(conv).find(s => tab === `preview:${s.id}`)?.path) ?? tab
  if (!tab.startsWith('copy:')) return fileName(tab)
  const agent = conv?.agents.find(a => tab === `copy:${a.id}`)
  return `${agent ? titleOf(agent.name || agent.role_name) : 'an agent'}'s copy`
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

/** The list of files, where the tab shown lets it be hidden or shown; else null. */
const toHide = (at: string, files: FilesAt, roomy: boolean) =>
  at !== CANVAS && files !== 'alone' && (at === SPACE || roomy) ? files : null

interface Props {
  at: string
  tabs: string[]
  conv: ConvState | null
  /** The views not opened yet. */
  fresh: string[]
  files: FilesAt
  /** Whether a file has room for the list of files beside it. */
  roomy: boolean
  onFiles(on: boolean): void
  onTouch(): void
}

/**
 * Canvas | Workspace | the files opened, as tabs over the middle (arrows, Home and End go from one to the next, Delete
 * closes a file's), and at their right what the one shown can do: Close all, its list of files, Full width.
 */
export function WorkTabs({ at, tabs, conv, fresh, files, roomy, onFiles, onTouch }: Props) {
  const { showTab, closeFile } = useApp.getState()
  const chatOpen = useChatIsOpen()
  // (what waits for you in the open chat, as the Board counts it)
  const waiting = useApp(s => waitingIn(s.everywhere, s.conv?.conversation.id)) ?? 0
  const chatFirst = useChatFirst()
  const row = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => endsRow(row.current?.closest('.stage')), [])
  const drawn = tabsIn(tabs, conv)
  const names = namesOf(drawn, conv)
  const all = [CANVAS, SPACE, ...drawn]
  const fresher = fresh.length > 0 && at !== SPACE
  const glows = at === CANVAS && (fresh.length > 0 || waiting > 0)
  useEffect(inView, [at])
  // (the focus stays among the tabs: on the one shown now)
  const focusShown = () =>
    requestAnimationFrame(() => row.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.focus())
  function go(to: string) {
    onTouch()
    showTab(to)
  }
  function close(tab?: string) {
    onTouch()
    closeFile(tab)
    focusShown()
  }
  function onKeyDown(event: KeyboardEvent) {
    const now = all.indexOf(at)
    if (event.key === 'Delete' && now > 1) return close(at)
    const to = ({ ArrowRight: now + 1, ArrowLeft: now - 1, Home: 0, End: all.length - 1 } as Record<string, number>)[
      event.key
    ]
    if (to === undefined) return
    event.preventDefault()
    go(all[(to + all.length) % all.length])
    focusShown()
  }
  const tab = (id: string, label: ReactNode, more: { title?: string; name?: string; className?: string } = {}) => (
    <button
      key={id}
      type="button"
      role="tab"
      aria-selected={at === id}
      aria-controls={id === CANVAS ? undefined : 'files-window'}
      aria-label={more.name}
      aria-keyshortcuts={id === CANVAS || id === SPACE ? undefined : 'Delete'}
      tabIndex={at === id ? 0 : -1}
      className={`view-tab${more.className ?? ''}`}
      title={more.title}
      onClick={() => go(id)}
    >
      {label}
    </button>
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
        {tab(
          CANVAS,
          <>
            {chatFirst ? <ChatsCircle size={15} aria-hidden /> : <Graph size={15} aria-hidden />}
            {chatFirst ? 'Chat' : 'Canvas'}
          </>,
        )}
        {tab(
          SPACE,
          <>
            <FolderSimple size={15} aria-hidden />
            Workspace
            {waiting > 0 && <span className="mono view-tab-count">{waiting}</span>}
            {fresher && <span className="view-dot" aria-hidden />}
          </>,
          {
            name: spaceLabel(waiting, fresher),
            title: "The project's files, what agents changed, wrote or showed, and what waits for you",
            className: glows ? ' glow' : '',
          },
        )}
        {/* A tab's × is for the mouse; from the keyboard Delete closes it (a tablist holds tabs only). */}
        {drawn.map((id, n) =>
          tab(
            id,
            <>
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
            { title: id, className: ' view-tab-file' },
          ),
        )}
      </div>
      <Tools
        many={drawn.length > 2}
        files={toHide(at, files, roomy)}
        wide={at === CANVAS ? null : !chatOpen}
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
          {p.files === 'none' ? 'Show files' : 'Hide files'}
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
