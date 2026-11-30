/**
 * The chat the message box is about (0.1.11, slice 4): what the box shows is what the chat gets. A pick in the box - the
 * level, Plan first, the model - before there is a chat makes it, in one request with the pick, at the level the box
 * shows; a pick in a chat (or in the one being made) is set by that chat's id, after what was asked there before. A
 * message (or a comparison) is for the chat open as Send is pressed, else the one being made, else one made then: it
 * waits only for what was asked about that chat, and goes only while that chat is still the one open. Beside the main
 * store (`state/store.ts` is at its size limit), as `settings.ts` is.
 */
import { api, errorText } from '../api/client'
import type { Conversation, NewChat } from '../api/types'
import { levelOf } from '../chat/levels'
import { loadSettings, useSettings } from './settings'
import { useApp } from './store'

/** A pick's request not answered yet, by its chat's id: the next pick there, and a message, go after it. */
const asked = new Map<string, Promise<unknown>>()
/** The chat being made for the box, and the level it is made at (null: Settings', which the box did not show). */
let making: { id: Promise<string>; level: NewChat['permission_mode'] } | null = null

export function forgetFirstChat() {
  asked.clear()
  making = null
}

/** A pick in the box: set on the chat open, or the one being made, by its id; with neither, the chat is made with it. */
export function pick(picked: NewChat): Promise<Conversation | void> {
  const open = useApp.getState().conv?.conversation.id
  if (open) return set(open, picked)
  if (making) return making.id.then(id => set(id, picked))
  return make(picked).then(() => {})
}

function set(id: string, picked: NewChat): Promise<Conversation> {
  const after = asked.get(id)?.catch(() => {}) ?? Promise.resolve()
  const saved = after.then(() => api.patch<Conversation>(`/conversations/${id}`, picked))
  asked.set(id, saved)
  const done = () => void (asked.get(id) === saved && asked.delete(id))
  saved.then(done, done)
  return saved
}

/** The chat made for the box: with what was picked, at the level the box shows where no level was. */
function make(picked: NewChat = {}): Promise<string> {
  const level = picked.permission_mode ?? useSettings.getState().settings?.new_chat_mode ?? null
  const id = useApp.getState().newConversation(undefined, { ...picked, ...(level && { permission_mode: level }) })
  const now = (making = { id, level })
  const done = () => void (making === now && (making = null))
  id.then(done, done)
  return id
}

/** The chat a file added in the box goes to: the one open, else the one being made, else one made now. */
export const boxChat = (): Promise<string> =>
  Promise.resolve(useApp.getState().conv?.conversation.id ?? making?.id ?? make())

/**
 * The chat a message (or a comparison) sent now goes to - `to`, else the one open, else the one being made, else one
 * made at the level the box shows - noted before any wait; once what was asked about it is answered, and while it is
 * still the one open. Not sent (thrown, the words left where they were written) where the box did not show the level
 * a new chat starts at, the chat could not be made, a pick there failed, or another chat was opened meanwhile.
 */
export async function chatFor(to?: string): Promise<string> {
  const open = to ?? useApp.getState().conv?.conversation.id
  const joined = making
  if (!open && !(joined ? joined.level : useSettings.getState().settings)) await unknown()
  const id = open ?? (await (joined?.id ?? make()).catch(notStarted))
  await asked.get(id)?.catch((err: unknown) => {
    throw new Error(
      `Not sent: what you picked under the message box could not be set (${errorText(err)}). ` +
        'See what it shows now, then send again.',
    )
  })
  if (!to && useApp.getState().conv?.conversation.id !== id)
    throw new Error('Not sent: another chat was opened before it went. It is still in the box where you wrote it.')
  return id
}

function notStarted(err: unknown): never {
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
