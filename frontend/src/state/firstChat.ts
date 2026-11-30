/**
 * The chat the message box is about (0.1.11, slice 4): what the box shows is what the chat gets. A pick in the box - the
 * level, Plan first, the model - before there is a chat makes it, in one request with the pick and what the box shows;
 * a pick in a chat (or in the one being made) is set by that chat's id, after what was asked there before. A message
 * (or a comparison) is for the chat open as Send is pressed, else the one being made, else one made then: it waits only
 * for what was asked about that chat, and goes only while that chat is still the one open and nothing picked there is
 * left unset. Beside the main store (`state/store.ts` is at its size limit), as `settings.ts` is.
 */
import { api, errorText } from '../api/client'
import type { Conversation, NewChat } from '../api/types'
import { levelOf } from '../chat/levels'
import { loadSettings, useSettings } from './settings'
import { useApp } from './store'

/** A pick's request not answered yet, by its chat's id: the next pick there, and a message, go after it. */
const asked = new Map<string, Promise<unknown>>()
/** What a pick could not set, by chat, then by part (its level, Plan first, model) and why: no message goes into that
 *  chat until that part is picked again and set - another part set since is no answer to it. */
const notSet = new Map<string, Map<string, string>>()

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
  notSet.clear()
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

const partOf = (field: string) =>
  field === 'permission_mode' ? 'level' : field === 'plan_first' ? 'Plan first' : 'model'

function set(id: string, picked: NewChat): Promise<Conversation> {
  const after = asked.get(id)?.catch(() => {}) ?? Promise.resolve()
  const saved = after.then(() => api.patch<Conversation>(`/conversations/${id}`, picked))
  asked.set(id, saved)
  const parts = Object.keys(picked).map(partOf)
  const left = notSet.get(id) ?? new Map<string, string>()
  notSet.set(id, left)
  saved.then(
    () => parts.forEach(part => left.delete(part)),
    (err: unknown) => parts.forEach(part => left.set(part, errorText(err))),
  )
  const done = () => void (asked.get(id) === saved && asked.delete(id))
  saved.then(done, done)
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
 * The chat a message (or a comparison) sent now goes to - `to`, else the one open, else the one being made, else one
 * made at what the box shows - noted before any wait; once what was asked about it is answered. Not sent (thrown, the
 * words left in the box of the chat they were for) where the box did not show the level a new chat starts at, the
 * chat could not be made or opened, something picked there is not set, or another chat was opened meanwhile.
 */
export async function chatFor(to?: string): Promise<string> {
  const open = to ?? useApp.getState().conv?.conversation.id
  if (open) return checked(open, !to)
  if (!(making ? making.level : useSettings.getState().settings)) await unknown()
  const m = making ?? make()
  m.sent = true
  const id = await opening(m).catch((err: unknown) => notStarted(err, m))
  return checked(id, true).catch((err: unknown) => {
    carry(m)
    throw err
  })
}

/** Chat `id` once what was asked about it is answered: not where a part picked there is not set, nor (`here`) where
 *  another chat is open now. */
async function checked(id: string, here: boolean): Promise<string> {
  await asked.get(id)?.catch(() => {})
  const [left] = notSet.get(id) ?? []
  if (left) {
    const [part, why] = left
    throw new Error(
      `Not sent: the ${part} you picked under the message box could not be set (${why}). ` +
        `Pick the ${part} again - or the one it shows - then send again.`,
    )
  }
  if (here && useApp.getState().conv?.conversation.id !== id) throw new Error(NOT_HERE)
  return id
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
