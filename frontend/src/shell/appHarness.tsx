// Settings › The app as Settings shows it, for tests: what each section's Save sends to `PATCH /api/settings` is heard.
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

/** The app's sections with the settings `over` a new KOLONİ's: `onSave` hears what a Save sends, which then is saved. */
export function renderApp(onSave = vi.fn(), over: Partial<AppSettings> = {}, shown: Shown = {}) {
  act(() => useSettings.setState({ settings: { ...appSettings, ...over } }))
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
      levels={sections => <nav aria-label="App settings sections">{sections}</nav>}
      project={project}
      spend={spend}
      desktopAvailable={desktopAvailable}
      more={more}
    >
      {null}
    </AppSections>
  )
}
