import { afterEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import { appSettings, conversation } from '../test-fixtures'
import { loadSettings, mergedSeen, saveSettings, settingsTold, useSettings } from './settings'
import { useApp } from './store'

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

test('the app’s settings are read, saved and seen through their own endpoints, and kept as the server says them', async () => {
  vi.spyOn(api, 'get').mockResolvedValue(appSettings as never)
  const patch = vi
    .spyOn(api, 'patch')
    .mockImplementation(async (_path, body) => ({ ...appSettings, ...(body as object) }) as never)
  const post = vi.spyOn(api, 'post').mockResolvedValue({ ...appSettings, merged_seen_at: 't' } as never)
  await loadSettings()
  expect(useSettings.getState().settings).toEqual(appSettings)
  await saveSettings({ full_auto_judge: false })
  expect(patch).toHaveBeenCalledWith('/settings', { full_auto_judge: false })
  expect(useSettings.getState().settings?.full_auto_judge).toBe(false)
  await mergedSeen()
  expect(post).toHaveBeenCalledWith('/settings/merged/seen')
  expect(useSettings.getState().settings?.merged_seen_at).toBe('t')
  settingsTold({ ...appSettings, lead_work: 'itself' })
  expect(useSettings.getState().settings?.lead_work).toBe('itself')
})

/** The browser's EventSource as far as the page uses it: a frame with no id reports the last one's. */
class Source {
  static last: Source
  listeners = new Map<string, (event: MessageEvent<string>) => void>()
  private lastId = ''
  onopen: (() => void) | null = null
  onerror: (() => void) | null = null
  url: string
  constructor(url: string) {
    this.url = url
    Source.last = this
  }
  addEventListener(type: string, listener: (event: MessageEvent<string>) => void) {
    this.listeners.set(type, listener)
  }
  close() {}
  frame(type: string, data: unknown, id?: number) {
    if (id !== undefined) this.lastId = String(id)
    this.listeners.get(type)?.({ data: JSON.stringify(data), lastEventId: this.lastId } as MessageEvent<string>)
  }
}

test('a change told to the open chat (`settings.changed`, sent with no id) reaches the page’s settings: the level menu, a card and Settings show it', async () => {
  vi.stubGlobal('EventSource', Source)
  const snapshot = {
    conversation: { ...conversation, id: 'c' },
    messages: [],
    runs: [],
    tool_calls: [],
    file_changes: [],
    commands: [],
    allowed_commands: [],
    agents: [],
    channel_messages: [],
    pending_roles: [],
    questions: [],
    discussions: [],
    discussion_posts: [],
    board_posts: [],
    last_event_id: 4,
  }
  vi.spyOn(api, 'get').mockImplementation(async (path: string) =>
    path.startsWith('/conversations/c?') ? (snapshot as never) : ([] as never),
  )
  useSettings.setState({ settings: appSettings })
  await useApp.getState().openConversation('c')
  Source.last.frame('message.created', {}, 5)
  Source.last.frame('settings.changed', { ...appSettings, full_auto_judge: false, disposable_deletes: true })
  expect(useSettings.getState().settings).toMatchObject({ full_auto_judge: false, disposable_deletes: true })
})
