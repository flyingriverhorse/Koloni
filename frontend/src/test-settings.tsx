import { act, render } from '@testing-library/react'
import { type ComponentProps, useState } from 'react'
import { vi } from 'vitest'
import { api } from './api/client'
import type { AppSettings, Project } from './api/types'
import { ProjectWindow, usePageAsk } from './shell/ProjectWindow'
import { Settings } from './shell/Settings'
import { useOwn } from './shell/settings/now'
import { resetSavesForTests } from './shell/settings/saves'
import { useSettings } from './state/settings'
import { useApp } from './state/store'
import { appSettings } from './test-fixtures'

/** Settings as the app opens it, with the Project page's window (tests only): a place a link or Ctrl+K asks of the
 *  store is the one shown - Settings', or the window's over it, as `App` routes them. */
export function OpenedSettings({
  folder,
  chat,
  onSave = vi.fn(),
}: {
  folder: Project | null
  chat?: { id: string; title: string }
  onSave?: (values: object) => Promise<void>
}) {
  const picked = useApp(s => s.settingsAsked)
  const page = usePageAsk(folder?.id ?? null)
  const [heard, setHeard] = useState(picked)
  if (picked !== heard) {
    setHeard(picked)
    page.opensSettings(picked)
  }
  return (
    <>
      <Settings project={folder} picked={picked ?? undefined} desktopAvailable onClose={vi.fn()} onPage={vi.fn()} />
      <ProjectWindow
        project={folder}
        asked={page.asked}
        shown={page.shown}
        onClose={page.close}
        chat={chat}
        onSave={onSave}
      />
    </>
  )
}

/** What a new KOLONİ's server answers for what Settings reads beside `/settings`. */
const NEW: Record<string, unknown> = {
  '/answer-in': { answer_in: null },
  '/keep-awake': { keep_awake: true, can: true },
  '/compaction': { compact_at: 75 },
  '/advisor': { provider_id: null, model_id: null, choices: [] },
  '/advisor/asks': { asks_most: 3 },
  '/preferences/from-words': { mode: 'add' },
  '/judge': {
    provider_id: null,
    model_id: null,
    now: { provider_id: 'x', model_id: 'm', cli: false },
    first: { provider_id: 'x', model_id: 'm', cli: false },
    closed_too: false,
    choices: [],
  },
  '/unattended': { stuck_minutes: 30, turn_hours: 8 },
  '/knowledge-limits': { max_files: 50000, max_mb: 300 },
  '/folders': { never: [] },
  '/storage': { db_mb: null, backups_mb: null, copies_mb: null, logs_mb: null },
  '/backup/staged': { staged: null, failed: null },
}

/** A server that keeps what Settings sends it, a new KOLONİ's but for `over` and `rows` (by path), and the page as
 *  that server has it, nothing on its way. `refuse`: by path, why what is sent there next is not saved. */
export function settingsServer(over: Partial<AppSettings> = {}, rows: Record<string, unknown> = {}) {
  const kept: Record<string, unknown> = {
    ...NEW,
    ...rows,
    '/settings': { ...appSettings, search_order: 'cli', ...over },
  }
  const refuse: Record<string, string | undefined> = {}
  const sent: [path: string, body: object][] = []
  const save = async (path: string, body?: unknown) => {
    sent.push([path, body as object])
    if (refuse[path]) throw new Error(refuse[path])
    return (kept[path] = { ...(kept[path] as object), ...(body as object) }) as never
  }
  resetSavesForTests()
  act(() => {
    useOwn.setState(useOwn.getInitialState(), true)
    useSettings.setState({ settings: kept['/settings'] as AppSettings })
  })
  vi.spyOn(api, 'get').mockImplementation(async (path: string) => (kept[path] ?? []) as never)
  vi.spyOn(api, 'patch').mockImplementation(save)
  vi.spyOn(api, 'put').mockImplementation(save)
  return { kept, refuse, sent }
}

/** Settings over that server; every row kept by an endpoint of its own is read. */
export async function openSettings(
  over: Partial<AppSettings> = {},
  { rows, ...props }: { rows?: Record<string, unknown> } & Partial<ComponentProps<typeof Settings>> = {},
) {
  const server = settingsServer(over, rows)
  const page = render(<Settings project={null} desktopAvailable onClose={vi.fn()} onPage={vi.fn()} {...props} />)
  await act(async () => {}) // (what it reads as it opens is answered)
  return { ...server, ...page }
}
