import { CaretDown, Plus, X } from '@phosphor-icons/react'
import {
  type ComponentProps,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type RefObject,
} from 'react'
import { AGENT_STATUS, WAITS } from '../agents/agentStatus'
import { errorText } from '../api/client'
import type { Board, FolderBrowse, ListedConversation, Project } from '../api/types'
import { standingOf } from '../board/waiting'
import { when } from '../chat/planLimits'
import { Cell } from './Cell'
import { FolderBrowser } from './FolderBrowser'
import { alsoCount, FolderChoices, ProjectPanel } from './FolderButton'
import { ADD_W, closing, fullWidth, OPEN_W, split, standingOfTab, TAB_W, tabOf } from './openTabs'
import { usePanel } from './usePanel'

/** How many of its chats the chat's name lists: the rest are on Chats. */
const RECENT = 5

interface Props {
  /** The tabs in their order, of folders that are still there (openTabs.ts `kept`): a project's id, or 'none'. */
  tabs: string[]
  conversations: ListedConversation[]
  projects: Project[]
  /** How every folder's chats stand, as last read: each tab's cell. */
  board: Board | null
  /** The open chat's tab; null: nothing is open, the "+" stands alone. */
  openTab: string | null
  /** The open chat, and its name; null: none yet. */
  chatId: string | null
  title: string
  /** Go to a project: its chat opened last, else its newest, else a new one in it. */
  onOpen: (tab: string) => void
  /** A chat of the open project. */
  onOpenChat: (id: string) => void
  /** Close its tab; no chat goes. */
  onClose: (tab: string) => void
  /** A folder of the disk made a project. Throws ApiError with why not. */
  onOpenFolder: (path: string) => Promise<Project>
  onBrowse: (path: string | null) => Promise<FolderBrowse>
  /** What the open project's panel needs beside these. */
  own: Pick<
    ComponentProps<typeof ProjectPanel>,
    'project' | 'conversation' | 'onFolders' | 'onDefault' | 'onMove' | 'onPart' | 'onNew' | 'onProjectPage' | 'branch'
  >
}

/** How wide the row is, as the window changes. */
function useRowWidth() {
  const row = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(Infinity)
  useLayoutEffect(() => {
    const at = row.current
    if (!at || typeof ResizeObserver === 'undefined') return
    const watch = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width))
    watch.observe(at)
    return () => watch.disconnect()
  }, [])
  return { row, width }
}

/** Another chat or project opened, from elsewhere too: the panel of the one before closes. */
function useClosesWith(shown: string, setOpen: (open: boolean) => void) {
  const [of, setOf] = useState(shown)
  if (of === shown) return
  setOf(shown)
  setOpen(false)
}

/** Whether the "+N" list is shown: with none left in it (the last one closed, or room again) it closes, the focus on the open
 *  tab. */
function useListed(
  open: boolean,
  setOpen: (open: boolean) => void,
  count: number,
  tab: RefObject<HTMLButtonElement | null>,
) {
  const listed = open && count > 0
  if (open && !listed) setOpen(false)
  const was = useRef(false)
  useLayoutEffect(() => {
    if (was.current && count === 0) tab.current?.focus()
    was.current = listed
  }, [listed, count, tab])
  return listed
}

/** The open chat's name, beside its project's: the project's latest chats, and a new one. */
function ChatName({
  title,
  chatId,
  chats,
  board,
  onOpen,
  onNew,
}: {
  title: string
  chatId: string | null
  chats: ListedConversation[]
  board: Board | null
  onOpen: (id: string) => void
  onNew: () => Promise<unknown>
}) {
  const { open, setOpen, close, button, panel } = usePanel()
  useClosesWith(`${chatId}`, setOpen)
  const [refused, setRefused] = useState<string | null>(null)
  if (refused && !open) setRefused(null)
  const said = (id: string) => {
    const on = board?.conversations.find(c => c.conversation_id === id)
    const standing = standingOf(on)
    if (standing === 'waits') return WAITS
    if (on?.at_limit?.at) return `goes on ${when(on.at_limit.at)}`
    return standing === 'working' ? 'at work' : standing && AGENT_STATUS[standing][0]
  }
  return (
    <>
      <button
        ref={button}
        type="button"
        className="chat-name"
        aria-label={`Chat: ${title}`}
        aria-haspopup="dialog"
        aria-expanded={open}
        title={title}
        onClick={() => (open ? close() : setOpen(true))}
      >
        <span className="chat-name-title">{title}</span>
        <CaretDown size={11} aria-hidden />
      </button>
      {open && (
        <div
          ref={panel}
          tabIndex={-1}
          className="allow-list-panel bar-panel"
          role="dialog"
          aria-label="Chats of this project"
        >
          <h3 className="folder-panel-title">Recent chats</h3>
          <ul className="folder-list">
            {chats.slice(0, RECENT).map(chat => (
              <li key={chat.id}>
                <button
                  type="button"
                  className="folder-row"
                  aria-current={chat.id === chatId || undefined}
                  onClick={() => {
                    close()
                    if (chat.id !== chatId) onOpen(chat.id)
                  }}
                >
                  <span className="folder-row-name">
                    <b>{chat.title}</b>
                    <span className="muted">
                      {[chat.id === chatId && 'open now', said(chat.id)].filter(Boolean).join(', ') ||
                        (board ? 'no answer yet' : 'Reading…')}
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <div className="folder-actions">
            <button
              type="button"
              className="btn btn-small btn-primary"
              onClick={() =>
                void onNew().then(close, err => {
                  setRefused(errorText(err))
                })
              }
            >
              New chat
            </button>
          </div>
          {refused && (
            <p role="alert" className="alert">
              {refused}
            </p>
          )}
        </div>
      )}
    </>
  )
}

/** "+": the projects that are not open, a folder of the computer, a chat with none - each in a tab of its own. */
function AddTab({
  tabs,
  conversations,
  projects,
  onOpen,
  onOpenFolder,
  onBrowse,
}: Pick<Props, 'tabs' | 'conversations' | 'projects' | 'onOpen' | 'onOpenFolder' | 'onBrowse'>) {
  const { open, setOpen, close, button, panel } = usePanel()
  // Where the folder browser opened (false: it is closed).
  const [browsing, setBrowsing] = useState<string | null | false>(false)
  const name = tabs.length > 0 ? 'Open another project' : 'Open a project'
  // Closed, the browser gives the focus back to "+".
  const browsed = useRef(false)
  useEffect(() => {
    if (browsing === false && browsed.current) button.current?.focus()
    browsed.current = browsing !== false
  }, [browsing, button])
  return (
    <>
      <button
        ref={button}
        type="button"
        className="icon-btn open-chats-add"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label={name}
        title={name}
        onClick={() => (open ? close() : setOpen(true))}
      >
        <Plus size={13} aria-hidden />
      </button>
      {open && (
        <div
          ref={panel}
          tabIndex={-1}
          className="allow-list-panel bar-panel folder-panel"
          role="dialog"
          aria-label={name}
        >
          <h3 className="folder-panel-title">{name}</h3>
          <p className="muted">It gets its own tab, with its own chats and files.</p>
          <FolderChoices
            projects={projects}
            conversations={conversations}
            except={tabs}
            onPick={to => {
              close()
              onOpen(tabOf(to?.id ?? null))
            }}
            onBrowse={start => {
              close()
              setBrowsing(start)
            }}
          />
        </div>
      )}
      {browsing !== false && (
        <FolderBrowser
          start={browsing}
          onBrowse={onBrowse}
          onCancel={() => setBrowsing(false)}
          onOpen={async path => {
            const to = await onOpenFolder(path)
            setBrowsing(false)
            onOpen(to.id)
          }}
        />
      )}
    </>
  )
}

/** A tab's cell, name, and what is to know of it in words: that a chat of it waits, or runs at Full access - how many do,
 *  where the open one is none of them -; on the open one, how many `also` folders its chat may use. */
function TabLook({
  about,
  selected = false,
  also = 0,
}: {
  about: ReturnType<typeof aboutTab>
  selected?: boolean
  also?: number
}) {
  const { name, waits, works, full, own } = about
  return (
    <>
      <Cell
        tone={waits ? 'warn' : works ? 'honey' : 'plain'}
        fill={waits ? 'none' : works ? 'full' : 'thin'}
        label={name}
        hidden
      />
      <span className="open-chat-title">{name}</span>
      {/* (The open one's is the strip's to say.) */}
      {waits && !selected && <span className="open-chat-word">waits</span>}
      {full > 0 && (
        <span className="tag level-full-access">
          {/* (one line of words in it: a tag sets its own pieces apart) */}
          <span>
            {!own && (
              <>
                {full}
                <span className="open-chat-access"> {chatsOf(full)}</span> at{' '}
              </>
            )}
            Full<span className="open-chat-access"> access</span>
          </span>
        </span>
      )}
      {also > 0 && <span className="tag tag-accent open-chat-also">+{also}</span>}
    </>
  )
}

const chatsOf = (n: number) => (n === 1 ? 'chat' : 'chats')

function aboutTab(
  tab: string,
  { conversations, projects, board, chatId }: Pick<Props, 'conversations' | 'projects' | 'board' | 'chatId'>,
) {
  const name = tab === 'none' ? 'No folder' : (projects.find(p => p.id === tab)?.name ?? 'A folder')
  const said = standingOfTab(tab, conversations, board)
  // (0.2.1: a chat of it at Full access - no judge, no card there - marked on its tab as on its row)
  const at = conversations.filter(
    c => tabOf(c.project_id) === tab && !c.archived_at && c.permission_mode === 'full_access',
  )
  const full = at.length
  const own = at.some(c => c.id === chatId)
  const level = full > 0 && `${own ? 'this chat' : `${full} ${chatsOf(full)}`} at Full access`
  const label = [name, said, level].filter(Boolean).join(', ')
  return { name, waits: said === WAITS, works: said !== null && said !== WAITS, full, own, label }
}

/** What the open tab's Full access mark takes: its own chat's, or how many others'. */
const fullMark = ({ full, own }: ReturnType<typeof aboutTab>) => (full ? (own ? 90 : 150) : 0)

/**
 * The tabs over the canvas, one per project (slice 86e): the open one holds its project's name and its chat's, each opening a
 * panel of its own; the others are their names and how their chats stand; those with no room are in a "+N" list, and "+" opens
 * another project.
 */
export function OpenChats(props: Props) {
  const { conversations, projects, board, openTab, chatId, title, onOpen, onOpenChat, onClose, own } = props
  // (A chat open whose tab is not remembered - or not yet - has it all the same.)
  const tabs = openTab === null || props.tabs.includes(openTab) ? props.tabs : [...props.tabs, openTab]
  const { row, width } = useRowWidth()
  const project = usePanel()
  const { open, setOpen, close, button, panel } = usePanel()
  const about = (tab: string) => aboutTab(tab, props)
  const least = (tab: string) => (about(tab).full ? fullWidth(about(tab).waits) : undefined)
  const also = alsoCount(own.conversation)
  const roomOf = (tab: string) =>
    tab === openTab ? OPEN_W + fullMark(about(tab)) + (also > 0 ? 35 : 0) : (least(tab) ?? TAB_W)
  const { shown, more } = split(tabs, openTab, width - ADD_W, roomOf)
  const at = `${openTab} ${chatId}`
  useClosesWith(at, project.setOpen)
  const listed = useListed(open, setOpen, more.length, project.button)
  const waiting = more.filter(tab => about(tab).waits).length

  function closeTab(tab: string) {
    onClose(tab)
    // (the focus stays among the tabs: on the neighbour that opens in its place, else on the open one; none left, on "+")
    const next = closing(tabs, tab, openTab).next ?? openTab
    requestAnimationFrame(() =>
      row.current?.querySelector<HTMLElement>(`[data-tab="${next}"], .open-chats-add`)?.focus(),
    )
  }
  // Arrows, Home and End move the focus only; Enter opens (each opening reads a chat and draws its canvas anew).
  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const all = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('[role="tab"]'))
    const at = all.indexOf(event.target as HTMLElement)
    if (at < 0) return
    if (event.key === 'Delete') return closeTab(shown[at])
    const to = ({ ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: all.length - 1 } as Record<string, number>)[
      event.key
    ]
    if (to === undefined) return
    event.preventDefault()
    all[(to + all.length) % all.length].focus()
  }

  const tabButton = (tab: string) => {
    const it = about(tab)
    const selected = tab === openTab
    const folders = selected && also > 0 ? `, and ${also} more folder${also === 1 ? '' : 's'} in this chat` : ''
    return (
      <button
        ref={selected ? project.button : undefined}
        type="button"
        role="tab"
        aria-selected={selected}
        aria-label={it.label + folders}
        aria-keyshortcuts="Delete"
        aria-haspopup={selected ? 'dialog' : undefined}
        aria-expanded={selected ? project.open : undefined}
        data-tab={tab}
        tabIndex={selected ? 0 : -1}
        className="open-chat-tab"
        title={selected ? `${it.label}: its folders and branch` : `${it.label}. Delete closes the tab, its chats stay.`}
        onClick={() => {
          if (!selected) onOpen(tab)
          else if (project.open) project.close()
          else project.setOpen(true)
        }}
      >
        <TabLook about={it} selected={selected} also={selected ? also : 0} />
        {selected && <CaretDown size={11} aria-hidden />}
      </button>
    )
  }

  return (
    <div ref={row} className="open-chats">
      {tabs.length > 0 && (
        <div role="tablist" aria-label="Open projects" onKeyDown={onKeyDown}>
          {shown.map(tab => (
            // (A tab and its chat's name, side by side: a button inside a button is not one.)
            <div
              key={tab}
              role="presentation"
              className={`open-chat${tab === openTab ? ' open-chat-open' : ''}`}
              style={tab === openTab ? undefined : { minWidth: least(tab) }}
            >
              {tabButton(tab)}
              {tab !== openTab && (
                // (The mouse's: the keyboard has Delete on the tab.)
                <button
                  type="button"
                  tabIndex={-1}
                  className="open-chat-close"
                  aria-label={`Close ${about(tab).name}`}
                  title="Close the tab, its chats stay"
                  onClick={() => closeTab(tab)}
                >
                  <X size={11} aria-hidden />
                </button>
              )}
              {tab === openTab && (
                <ChatName
                  title={title}
                  chatId={chatId}
                  chats={conversations.filter(c => tabOf(c.project_id) === tab && !c.archived_at)}
                  board={board}
                  onOpen={onOpenChat}
                  onNew={() => own.onNew(own.project?.id ?? null)}
                />
              )}
            </div>
          ))}
        </div>
      )}
      {more.length > 0 && (
        <button
          ref={button}
          type="button"
          className="open-chats-more"
          aria-haspopup="dialog"
          aria-expanded={open}
          aria-label={`${more.length} more open project${more.length === 1 ? '' : 's'}${waiting ? `, ${waiting} waiting` : ''}`}
          onClick={() => (open ? close() : setOpen(true))}
        >
          +{more.length}
          {waiting > 0 && (
            <span className="open-chat-word">
              {waiting} {waiting === 1 ? 'waits' : 'wait'}
            </span>
          )}
        </button>
      )}
      <AddTab {...props} tabs={tabs} />
      {listed && (
        <div
          ref={panel}
          tabIndex={-1}
          className="allow-list-panel bar-panel"
          role="dialog"
          aria-label="More open projects"
        >
          <div className="open-chats-head">
            <h3 className="folder-panel-title">Also open</h3>
            <button
              type="button"
              className="btn btn-small"
              title="Close every tab but this one, their chats stay"
              onClick={() => {
                // (those in the bar too; the panel then closes by itself, `useListed`)
                for (const tab of tabs) if (tab !== openTab) onClose(tab)
              }}
            >
              Close the others
            </button>
          </div>
          <ul className="open-chats-list">
            {more.map(tab => (
              <li key={tab} className="open-chat">
                <button
                  type="button"
                  className="open-chat-tab"
                  aria-label={about(tab).label}
                  onClick={() => {
                    close()
                    onOpen(tab)
                  }}
                >
                  <TabLook about={about(tab)} />
                </button>
                <button
                  type="button"
                  className="icon-btn"
                  aria-label={`Close ${about(tab).name}`}
                  title="Close the tab, its chats stay"
                  onClick={() => {
                    onClose(tab)
                    panel.current?.focus() // (the row pressed goes)
                  }}
                >
                  <X size={12} aria-hidden />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {openTab !== null && (
        <ProjectPanel
          key={at}
          {...own}
          at={project}
          projects={projects}
          conversations={conversations}
          onOpenFolder={props.onOpenFolder}
          onBrowse={props.onBrowse}
          full={about(openTab).full > 0}
          onClose={() => closeTab(openTab)}
        />
      )}
    </div>
  )
}
