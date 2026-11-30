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

/** A level picked in the message box before there was a chat, while its chat is made and set to it. */
let picking: Promise<unknown> | null = null

/** Remember a level picked before there is a chat (`store.setPermissionMode`): the first message waits for it. */
export async function picked(setting: Promise<unknown>): Promise<void> {
  picking = setting
  await setting
}

/**
 * Before a message (or a comparison) is sent: what the box showed is what the chat gets. A level picked before there
 * was a chat is set first - where that failed, this message is not sent, and the box shows the level there is. With no
 * chat and Settings not read (not yet, or the read failed), no chat is made: they are read again, and the message waits
 * for the user's Send - the box shows the level by then.
 */
export async function readyToSend(): Promise<void> {
  const pick = picking
  picking = null
  try {
    await pick
  } catch (err) {
    throw new Error(
      `Not sent: the level you picked could not be set (${errorText(err)}). See the level, then send again.`,
    )
  }
  if (useApp.getState().conv || useSettings.getState().settings) return
  try {
    await loadSettings()
  } catch (err) {
    throw new Error(
      `Not sent: the level a new chat starts at is not known - Settings could not be read (${errorText(err)}).`,
    )
  }
  const level = levelOf(useSettings.getState().settings?.new_chat_mode ?? null).name
  throw new Error(
    `Not sent: a new chat starts at ${level}, as Settings say, and the box had not shown it. Send again to start it so.`,
  )
}
