// Settings' sections as Settings shows them, for tests: what each section's Save sends to `PATCH /api/settings` is heard.
import { act, render } from '@testing-library/react'
import { useState } from 'react'
import { vi } from 'vitest'
import { api } from '../api/client'
import type { AppSettings, Budget, Project } from '../api/types'
import { useSettings } from '../state/settings'
import { appSettings } from '../test-fixtures'
import { type AppSection, AppSections, type Saved } from './AppSections'

interface Shown {
  /** The open chat's folder; null: a chat with no folder. Its id only, where nothing else of it is read. */
  project?: Project | null
  section?: AppSection
  more?: { section: Saved; n: number }
  spend?: Budget | null
  desktopAvailable?: boolean
}

/** What a new KOLONİ's server answers for the rows kept by their own endpoints (0.1.11: in the sections that hold them). */
export const APP_ROWS: Record<string, unknown> = {
  '/answer-in': { answer_in: null },
  '/compaction': { compact_at: 75 },
  '/steps': { max_steps: 25 },
  '/unattended': { stuck_minutes: 30, turn_hours: 8 },
  '/knowledge-limits': { max_files: 50000, max_mb: 300 },
  '/test-load': { runs_at_once: 1, workers: 2 },
  '/experimental-clis': { show: false },
  '/preferences/from-words': { mode: 'add' },
}

/** The sections with the settings `over` a new KOLONİ's: `onSave` hears what a Save sends, which then is saved. A read
 *  not stood in for by the test itself is answered as a new KOLONİ's server answers it (anything else: an empty list). */
export function renderApp(onSave = vi.fn(), over: Partial<AppSettings> = {}, shown: Shown = {}) {
  act(() => useSettings.setState({ settings: { ...appSettings, ...over } }))
  if (!vi.isMockFunction(api.get))
    vi.spyOn(api, 'get').mockImplementation(async (path: string) => (APP_ROWS[path] ?? []) as never)
  vi.spyOn(api, 'patch').mockImplementation(async (_path: string, body: unknown) => {
    await onSave(body)
    // (as the server saves it: "until" is none, the kinds merged into what is saved)
    const sent = body as Omit<Partial<AppSettings>, 'fix_rounds'> & { fix_rounds?: number | 'until' | null }
    const was = useSettings.getState().settings!
    return {
      ...was,
      ...sent,
      ...(sent.fix_rounds === 'until' && { fix_rounds: null }),
      ...(sent.check_kinds && { check_kinds: { ...was.check_kinds, ...sent.check_kinds } }),
    } as never
  })
  return render(<AppShown {...shown} />)
}

function AppShown({ project = null, section: first, more, spend = null, desktopAvailable = true }: Shown) {
  const [section, setSection] = useState<AppSection>(first ?? more?.section ?? 'agents')
  return (
    <AppSections
      section={section}
      onSection={setSection}
      project={project}
      spend={spend}
      desktopAvailable={desktopAvailable}
      more={more}
    >
      {null}
    </AppSections>
  )
}
