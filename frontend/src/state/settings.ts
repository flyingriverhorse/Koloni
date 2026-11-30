/**
 * The app's settings (0.1.11, Settings in one place): How agents work to Notifications, the same in every project
 * and chat - read at the start, saved from Settings, the level menu and a card, and taken as every chat's page is told
 * (`settings.changed`). Beside the main store (`state/store.ts` is at its size limit), as `voice/voice.ts` is.
 */
import { create } from 'zustand'
import { api } from '../api/client'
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
