/**
 * The chat the message box is about (0.1.11, slice 4): what the box shows is what the chat gets. A pick in the box - the
 * level, Plan first, the model - before there is a chat makes it, in one request with the pick and what the box shows;
 * a pick in a chat (or in the one being made) is set by that chat's id, after what was asked there before. A message
 * (or a comparison) is for the chat open as Send is pressed, else the one being made, else one made then: it waits only
 * for what was asked about that chat, and goes only where none of that failed meanwhile and that chat is still the one
 * open. The box is the truth: nothing is remembered of a pick that failed once it is said there. Beside the main store
 * (`state/store.ts` is at its size limit), as `settings.ts` is.
 */
import { api, errorText } from '../api/client'
import type { Conversation, NewChat } from '../api/types'
import { levelOf } from '../chat/levels'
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
  /** The level it is made at (null: Settings', which the box did not show). */
  level: NewChat['permission_mode']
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
  const all = before ? before.then(() => saved) : saved
  asked.set(id, all)
  const done = () => void (asked.get(id) === all && asked.delete(id))
  all.then(done, done)
  return saved
}

/** The chat made for the box: with what was picked and, where nothing was, what the box shows - its level, Plan first
 *  and automatic (a page with no chat open is not told of Settings changed elsewhere); the model only where picked. */
function make(picked: NewChat = {}): Making {
  const shown = useSettings.getState().settings
  const level = picked.permission_mode ?? shown?.new_chat_mode ?? null
  const { projectId } = useApp.getState()
  const body = {
    project_id: projectId,
    ...(level && { permission_mode: level }),
    ...(shown && { plan_first: shown.new_chat_plan_first, lead_auto: shown.new_chat_lead_auto }),
    ...picked,
  }
  const id = api.post<Conversation>('/conversations', body).then(made => made.id)
  const now: Making = { id, level, from: `new in ${projectId ?? ''}` }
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
  const { drafts, setDraft } = useApp.getState()
  if (!m.made || !drafts[m.from] || drafts[m.made]) return
  setDraft(m.made, drafts[m.from])
  setDraft(m.from, '')
}

/** The chat a file added in the box goes to: the one open, else the one being made, else one made now. */
export function boxChat(): Promise<string> {
  const open = useApp.getState().conv?.conversation.id
  return open ? Promise.resolve(open) : opening(making ?? make())
}

const NOT_HERE = 'Not sent: another chat was opened before it went. Its words are in the box of the chat they were for.'

/**
 * A message (or a comparison) sent now, by `post`, into the chat it is for - `to`, else the one open, else the one
 * being made, else one made at what the box shows - noted before any wait; once what was asked about it is answered.
 * Not sent (thrown, its words left in the box of the chat they were for) where the box did not show the level a new
 * chat starts at, the chat could not be made or opened - or had to be opened for it, the box not showing it - something
 * picked there failed meanwhile, or another chat was opened meanwhile.
 */
export async function sendInto<T>(post: (id: string) => Promise<T>, to?: string): Promise<T> {
  const open = to ?? useApp.getState().conv?.conversation.id
  if (open) return post(await checked(open, !to))
  if (making?.shut) return shownFirst(making)
  if (!(making ? making.level : useSettings.getState().settings)) await unknown()
  const m = making ?? make()
  m.sent = true
  const id = await opening(m).catch((err: unknown) => notStarted(err, m))
  return checked(id, true)
    .then(post)
    .catch((err: unknown) => {
      carry(m)
      throw err
    })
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

/** A chat made before whose opening failed: a message is for it, but the box was not showing it - it is opened, and
 *  that message not sent (the box shows its level now); the next goes. */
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
