/**
 * The chat the message box is about (0.1.11, slice 4): what the box shows is what the chat gets. A pick in the box - the
 * level, Plan first, the model - before there is a chat makes it, in one request with the pick and what the box shows;
 * a pick in a chat (or in the one being made) is set by that chat's id, after what was asked there before. A message
 * (or a comparison) is for the chat open as Send is pressed, else the one being made, else one made then: it waits only
 * for what was asked about that chat, and goes only where none of that failed meanwhile and that chat is still the one
 * open. The box is the truth: nothing is remembered of a pick that failed once it is said there. A message carries the
 * level the box showed as Send was pressed, and the server takes it into no chat above that (409). Beside the main store
 * (`state/store.ts` is at its size limit), as `settings.ts` is.
 */
import { api, ApiError, errorText } from '../api/client'
import type { Conversation, NewChat, PermissionMode } from '../api/types'
import { levelOf, startLevel, startOf } from '../chat/levels'
import { loadSettings, useSettings } from './settings'
import { useApp } from './store'

/** The picks not answered yet, by their chat's id: the next pick there goes after them, and a message waits for them
 *  all - not sent where any of them failed. */
const asked = new Map<string, Promise<unknown>>()

/** The chat being made for the box. */
interface Making {
  /** Its id once the server made it - then `made`. */
  id: Promise<string>
  made?: string
  /** It opened; `shut`: opening it failed - it is opened again when next needed, and no other is made in its place. */
  opened?: Promise<string>
  shut?: boolean
  /** The draft of the box it was made from; whether a message is on its way into it (with its words). */
  from: string
  sent?: boolean
}
let making: Making | null = null

export function forgetFirstChat() {
  asked.clear()
  making = null
}

/** A pick in the box: set on the chat open, or the one being made, by its id; with neither, the chat is made with it.
 *  (One on the chat being made is asked for as soon as the server has made it - before it is open.) */
export function pick(picked: NewChat): Promise<Conversation | void> {
  const open = useApp.getState().conv?.conversation.id
  if (open) return set(open, picked)
  if (!making) return opening(make(picked)).then(() => {})
  const saved = making.id.then(id => set(id, picked))
  void saved.catch(() => {}) // (said by what is returned)
  return opening(making).then(() => saved)
}

function set(id: string, picked: NewChat): Promise<Conversation> {
  const before = asked.get(id)
  const saved = (before?.catch(() => {}) ?? Promise.resolve()).then(() =>
    api.patch<Conversation>(`/conversations/${id}`, picked),
  )
  // (Until every pick in it is answered: one failing does not let a Send waiting on a later pick go before it.)
  const all = before ? saved.finally(() => before) : saved
  asked.set(id, all)
  const done = () => void (asked.get(id) === all && asked.delete(id))
  all.then(done, done)
  return saved
}

/** The chat made for the box: with what was picked and, where nothing was, what the box shows - its level and Plan
 *  first (a page with no chat open is not told of Settings changed elsewhere); the model only where picked. */
function make(picked: NewChat = {}): Making {
  const shown = useSettings.getState().settings
  const { projectId, providers } = useApp.getState()
  // (its model's provider's own level first, as the box shows it: `startLevel`)
  const provider = picked.provider_id !== undefined ? picked.provider_id : (shown?.new_chat_provider_id ?? null)
  const level = picked.permission_mode ?? startLevel(shown, providers, provider)
  const body = {
    project_id: projectId,
    ...(level && { permission_mode: level }),
    ...(shown && { plan_first: shown.new_chat_plan_first }),
    ...picked,
  }
  const id = api.post<Conversation>('/conversations', body).then(made => made.id)
  const now: Making = { id, from: `new in ${projectId ?? ''}` }
  id.then(
    id => void (now.made = id),
    () => void (making === now && (making = null)), // (none made: the next makes one)
  )
  making = now
  return now
}

/** The chat being made, opened - again where opening it failed: it is made, and no other is made in its place. */
function opening(m: Making): Promise<string> {
  if (m.opened && !m.shut) return m.opened
  m.shut = false
  const opened = m.id.then(async id => {
    await useApp.getState().openConversation(id) // (it reads the list of chats again, for one not in it)
    return id
  })
  m.opened = opened
  opened.then(
    () => {
      if (making === m) making = null
      if (!m.sent) carry(m)
    },
    () => void (m.shut = true),
  )
  return opened
}

/** The words written in the box before there was a chat go into the box of the chat made from it. */
function carry(m: Making) {
  const { drafts, moveDraft } = useApp.getState()
  if (!m.made || !drafts[m.from] || drafts[m.made]) return
  moveDraft(m.from, m.made)
}

/** The chat a file added in the box goes to: the one open, else the one being made, else one made now. */
export function boxChat(): Promise<string> {
  const open = useApp.getState().conv?.conversation.id
  return open ? Promise.resolve(open) : opening(making ?? make())
}

const NOT_HERE = 'Not sent: another chat was opened before it went. Its words are in the box of the chat they were for.'

/** The level the box shows: the open chat's, else the one a new chat starts at (null: not known) - or, for chat `to`
 *  sent into unshown, that chat's as this page has it. */
export function shownLevel(to?: string): PermissionMode | null {
  const { conv, conversations } = useApp.getState()
  if (to && conv?.conversation.id !== to) return conversations.find(c => c.id === to)?.permission_mode ?? null
  return startOf(conv?.conversation, useSettings.getState().settings, useApp.getState().providers).permission_mode
}

/** For a decision on turn `runId` (a plan approved, Fix it on held work, Send again): the open chat where that turn is
 *  one of its; none where it is not (the Work page) - the box does not show that chat's level. */
export function chatOfRun(runId: string): string | undefined {
  const conv = useApp.getState().conv
  return conv?.runs.some(run => run.id === runId) ? conv.conversation.id : undefined
}

/**
 * A request by which the page starts work in chat `cid` (a decision on its turn, a To-do task's Fix it, Add a task or
 * Do in chat): where it is the open chat - on the To-do page too, which does not show its level - it carries the level
 * the page has for it, and on the server's 409 for a chat above that the chat is read again, as after a message
 * (`refreshed`): the box shows its level, and the next click carries it. Elsewhere it goes as it is.
 */
export function postShown<T>(path: string, body: object, cid?: string): Promise<T> {
  const chat = useApp.getState().conv?.conversation
  if (!cid || chat?.id !== cid) return api.post<T>(path, body)
  const shown = chat.permission_mode
  return api.post<T>(path, { ...body, shown_level: shown }).catch(refreshed(cid, shown))
}

/**
 * A message (or a comparison) sent now, by `post`, into the chat it is for - `to`, else the one open, else the one
 * being made, else one made at what the box shows - noted before any wait; once what was asked about it is answered.
 * Not sent (thrown, its words left in the box of the chat they were for) where the box did not show a level, the chat
 * could not be made or opened, something picked there failed meanwhile, or another chat was opened meanwhile - nor
 * (the server's 409) where that chat is above the level the box showed.
 */
export async function sendInto<T>(post: (id: string, shown: PermissionMode) => Promise<T>, to?: string): Promise<T> {
  // "What the box showed" is the level it shows at this line: as Send is pressed, nothing awaited between the press and
  // here, before any wait for picks or a chat being made. It goes with the message, never a level read after a wait:
  // a pick still being set, a chat made at another level, another tab's change - each shows only after the press, and
  // the server refuses the message where the chat is above this.
  const shown = shownLevel(to)
  const open = to ?? useApp.getState().conv?.conversation.id
  if (!shown) return open ? Promise.reject(new Error(NOT_HERE)) : making ? shownFirst(making) : unknown()
  const go = (id: string) => post(id, shown).catch(refreshed(id, shown))
  if (open) return go(await checked(open, !to))
  const m = making ?? make()
  m.sent = true
  const id = await opening(m).catch((err: unknown) => notStarted(err, m))
  return checked(id, true)
    .then(go)
    .catch((err: unknown) => {
      carry(m)
      throw err
    })
}

/** How the server's refusal of a chat above the level shown begins (`app.api.conversations.ABOVE_SHOWN`). */
const ABOVE = 'Nothing was done: this chat is at '

/** The server's word that chat `id` is above the level the box showed (409; a message's, or `postShown`'s): where this
 *  page's copy of it is not, it is read again - the box then shows its level. */
function refreshed(id: string, shown: PermissionMode) {
  return (err: unknown): never => {
    const chat = useApp.getState().conv?.conversation
    const stale = chat?.id === id && levelOf(chat.permission_mode).cells <= levelOf(shown).cells
    if (stale && err instanceof ApiError && err.status === 409 && err.detail.startsWith(ABOVE))
      void useApp
        .getState()
        .openConversation(id)
        .catch(() => {})
    throw err
  }
}

/** Chat `id` once what was asked about it is answered: not where any of that failed, nor (`here`) where another chat
 *  is open now. */
async function checked(id: string, here: boolean): Promise<string> {
  await asked.get(id)?.catch((err: unknown) => {
    throw new Error(
      `Not sent: what you picked under the message box could not be set (${errorText(err)}). ` +
        'The box shows the chat as it is now: send again.',
    )
  })
  if (here && useApp.getState().conv?.conversation.id !== id) throw new Error(NOT_HERE)
  return id
}

/** A chat made before, a message for it, and the box showing no level (Settings not read): it is opened, and that
 *  message not sent - the box shows its level now; the next goes. */
async function shownFirst(m: Making): Promise<never> {
  await opening(m).catch((err: unknown) => notStarted(err, m))
  carry(m)
  throw new Error(
    'Not sent: the chat was made before, and it is open now - see its level under the box, then send again.',
  )
}

function notStarted(err: unknown, m: Making): never {
  m.sent = false
  if (m.made)
    throw new Error(
      `Not sent: the chat was made, but it could not be opened (${errorText(err)}). Send again to open it.`,
    )
  const level = useSettings.getState().settings?.new_chat_mode
  const again = level
    ? `A new chat starts at ${levelOf(level).name}: send again to start it so.`
    : 'Pick a level under the message box, then send again.'
  throw new Error(`Not sent: the chat could not be started (${errorText(err)}). ${again}`)
}

/** No chat, and the level a new one starts at not shown (Settings not read, not yet or the read failed): read again. */
async function unknown(): Promise<never> {
  try {
    await loadSettings()
  } catch (err) {
    // (a level picked then makes the chat at it: `pick`)
    throw new Error(
      `Not sent: the level a new chat starts at is not known - Settings could not be read (${errorText(err)}). ` +
        'Pick a level under the message box to start the chat at it, or reload the page.',
    )
  }
  const level = levelOf(useSettings.getState().settings?.new_chat_mode ?? null).name
  throw new Error(
    `Not sent: a new chat starts at ${level}, as Settings say, and the box had not shown it. Send again to start it so.`,
  )
}
