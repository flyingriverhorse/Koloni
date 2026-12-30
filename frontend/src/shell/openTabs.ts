import { AGENT_STATUS, WAITS } from '../agents/agentStatus'
import type { Board, Conversation, ListedConversation, Project } from '../api/types'
import { standingOf } from '../board/waiting'

/**
 * Where the tabs are remembered, in this browser: one per project (slice 86e) - its id, or 'none' for the chats
 * with no folder. 86d kept a tab per chat here, by the chat's id: `kept` reads each as its chat's folder.
 */
const KEY = 'koloni-open-chats'
/** The chat last opened in each tab's project, by the tab. */
const LAST = 'koloni-tab-chats'

/** The room a tab is given (theme/bar.css: it may shrink further), the open one with its chat's name, the "+N" button beside
 *  them, and the "+" that is always there. */
export const TAB_W = 140
export const OPEN_W = 300
export const MORE_W = 96
export const ADD_W = 40

// shortcut: widths as measured of the words in the bundled fonts, measure them in the page once those words are translated.
/** The least a tab needs for its words whole beside a few letters of its name, where a chat of it runs at Full access. */
export const fullWidth = (waits: boolean) => (waits ? 310 : 260)

/** A chat's tab: its folder's, or 'none'. */
export const tabOf = (projectId: string | null) => projectId ?? 'none'

export function remembered(): string[] {
  try {
    const kept: unknown = JSON.parse(localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(kept) ? kept.filter(id => typeof id === 'string') : []
  } catch {
    return [] // storage is closed to the page, or what it holds is not a list: no tabs
  }
}

/** The last tab was closed here: no tab is remembered - not a browser that never remembered any. */
export function closedAll(): boolean {
  try {
    return localStorage.getItem(KEY) === '[]'
  } catch {
    return false // storage is closed to the page: as a first visit
  }
}

export function remember(tabs: string[]) {
  try {
    localStorage.setItem(KEY, JSON.stringify(tabs))
  } catch {
    // storage is closed to the page: remembered while it is open
  }
}

function lastChats(): Record<string, unknown> {
  try {
    const kept: unknown = JSON.parse(localStorage.getItem(LAST) ?? '{}')
    return kept && typeof kept === 'object' ? (kept as Record<string, unknown>) : {}
  } catch {
    return {} // storage is closed to the page, or what it holds is not one: each tab opens its newest chat
  }
}

/** The chat opened last in a tab's project. */
export function rememberChat(tab: string, id: string) {
  try {
    localStorage.setItem(LAST, JSON.stringify({ ...lastChats(), [tab]: id }))
  } catch {
    // storage is closed to the page: each tab opens its newest chat
  }
}

/** The chat a tab opens: the one opened last in its project, while it is there and not archived; else its newest (the list is the latest first); null: none, a new one is made. */
export function chatOf(tab: string, conversations: ListedConversation[]): string | null {
  const its = conversations.filter(c => !c.archived_at && tabOf(c.project_id) === tab)
  const last = lastChats()[tab]
  return (its.find(c => c.id === last) ?? its[0])?.id ?? null
}

/** A project's tab gets its place at the end; one that has a tab keeps its place. */
export const opened = (tabs: string[], tab: string) => (tabs.includes(tab) ? tabs : [...tabs, tab])

/** The tabs of folders that are still there, each once: an 86d tab (a chat's id) is its chat's folder's, and one of a chat gone goes. */
export function kept(tabs: string[], conversations: ListedConversation[], projects: Project[]): string[] {
  const tabFor = (id: string) => {
    const chat = conversations.find(c => c.id === id)
    if (chat) return tabOf(chat.project_id)
    return id === 'none' || projects.some(p => p.id === id) || conversations.some(c => c.project_id === id) ? id : null
  }
  return [...new Set(tabs.map(tabFor).filter(tab => tab !== null))]
}

/** The tabs with the one of the open `chat`'s folder, remembered with it. It was in that folder, or came there from `was`:
 *  then the tab it left becomes the folder's where no other chat is there (a new chat's "No folder"). */
export function tabsWith(
  open: { tabs: string[]; conversations: ListedConversation[]; projects: Project[] },
  chat: Pick<Conversation, 'id' | 'project_id'>,
  was = chat.project_id,
): string[] {
  const [from, tab] = [tabOf(was), tabOf(chat.project_id)]
  const alone = !open.conversations.some(c => c.id !== chat.id && !c.archived_at && tabOf(c.project_id) === from)
  const left = kept(open.tabs, open.conversations, open.projects)
  const tabs = [...new Set(opened(alone ? left.map(one => (one === from ? tab : one)) : left, tab))]
  remember(tabs)
  rememberChat(tab, chat.id)
  return tabs
}

/** Its tab closed: the tab to open in its place - its right neighbour, else its left - only when it was the open one. */
export function closing(tabs: string[], tab: string, openTab: string | null): { tabs: string[]; next: string | null } {
  const at = tabs.indexOf(tab)
  const left = tabs.filter(other => other !== tab)
  return { tabs: left, next: tab === openTab ? (tabs[at + 1] ?? tabs[at - 1] ?? null) : null }
}

/** How a project's chats stand, in a word: one waits for you, else one works; null: neither, or not read yet. */
export function standingOfTab(tab: string, conversations: ListedConversation[], board: Board | null): string | null {
  const ids = new Set(conversations.filter(c => tabOf(c.project_id) === tab).map(c => c.id))
  const standings = (board?.conversations ?? []).filter(c => ids.has(c.conversation_id)).map(standingOf)
  if (standings.includes('waits')) return WAITS
  if (standings.includes('working')) return AGENT_STATUS.running[0]
  return null
}

/** The tabs that fit in `width` px, each given `roomOf` it, and those that go into the "+N" list; the open tab is always shown, in its place. */
export function split(
  tabs: string[],
  openTab: string | null,
  width: number,
  roomOf: (tab: string) => number = tab => (tab === openTab ? OPEN_W : TAB_W),
): { shown: string[]; more: string[] } {
  const others = tabs.filter(tab => tab !== openTab)
  const room = width - (openTab !== null && others.length < tabs.length ? roomOf(openTab) : 0)
  // How far each reaches, side by side.
  const ends = others.map((_, at) => others.slice(0, at + 1).reduce((sum, tab) => sum + roomOf(tab), 0))
  const all = (ends.at(-1) ?? 0) <= room
  const more = all ? [] : others.filter((_, at) => ends[at] > room - MORE_W)
  return { shown: tabs.filter(tab => !more.includes(tab)), more }
}
