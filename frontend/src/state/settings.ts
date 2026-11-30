/**
 * The app's settings (0.1.11, Settings in one place): How agents work to Notifications, the same in every project
 * and chat - read at the start, saved from Settings, the level menu and a card, and taken as every chat's page is told
 * (`settings.changed`). Beside the main store (`state/store.ts` is at its size limit), as `voice/voice.ts` is.
 */
import { create } from 'zustand'
import { api, errorText } from '../api/client'
import { levelOf } from '../chat/levels'
import { useApp } from './store'
import type { AppSettings, AppSettingsPatch } from '../api/types'

interface SettingsState {
  /** As the server last said; null until read (an older server has none). */
  settings: AppSettings | null
}

export const useSettings = create<SettingsState>()(() => ({ settings: null }))

const take = (settings: AppSettings) => useSettings.setState({ settings })

/** Read them (at the start; again after a card's "Allow such deletes in every project"). */
export const loadSettings = () => api.get<AppSettings>('/settings').then(take)

/** Save what changed - every project's and chat's from now on. A new budget: this month's spend is read against it. */
export async function saveSettings(values: AppSettingsPatch) {
  take(await api.patch<AppSettings>('/settings', values))
  if ('monthly_budget' in values)
    void useApp
      .getState()
      .loadBudget()
      .catch(() => {})
}

/** A chat's page was told they changed (`settings.changed`), as they are now. */
export const settingsTold = (payload: unknown) => take(payload as AppSettings)

/** A level picked in the message box, while it is set: a message waits for it. */
let setting: Promise<unknown> | null = null
/** A level picked before there was a chat that could not be set: the chat made meanwhile (none: undefined) and why. */
let unset: { chat: string | undefined; why: string } | null = null

/** A level picked in the box (`store.setPermissionMode`) - `first`: before there was a chat, which it makes. Set, it
 *  holds nothing back; a first one that failed holds back that chat's next message. */
export async function levelPicked(picked: Promise<unknown>, first: boolean): Promise<void> {
  // (`setting` settles only once `unset` says how it went: a message waiting for it reads that, never the step before)
  const done = picked.then(
    () => void (unset = null),
    (err: unknown) => {
      if (first) unset = { chat: useApp.getState().conv?.conversation.id, why: errorText(err) }
      throw err
    },
  )
  setting = done
  await done
}

/**
 * Before a message (or a comparison) is sent: what the box showed is what the chat gets. A level being picked is set
 * first; where one picked before there was a chat could not be set, that chat's next message is not sent, and the box
 * shows the level there is. With no chat and Settings not read (not yet, or the read failed), no chat is made: they are
 * read again, and the message waits for the user's Send - the box shows the level by then.
 */
export async function readyToSend(): Promise<void> {
  await setting?.catch(() => {}) // (what failed is in `unset`, or said over the box already)
  const held = unset
  setting = unset = null
  if (held && held.chat === useApp.getState().conv?.conversation.id)
    throw new Error(`Not sent: the level you picked could not be set (${held.why}). See the level, then send again.`)
  if (useApp.getState().conv || useSettings.getState().settings) return
  try {
    await loadSettings()
  } catch (err) {
    // (a level picked then makes the chat and sets it: `store.setPermissionMode`)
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
