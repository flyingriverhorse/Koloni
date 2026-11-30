import { useState } from 'react'
import { vi } from 'vitest'
import type { Project } from './api/types'
import { ProjectWindow, usePageAsk } from './shell/ProjectWindow'
import { Settings } from './shell/Settings'
import { useApp } from './state/store'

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
      <Settings project={folder} picked={picked ?? undefined} desktopAvailable onClose={vi.fn()} />
      <ProjectWindow
        project={folder}
        asked={page.asked}
        shown={page.shown}
        onClose={page.close}
        chat={chat}
        dockerAvailable
        dockerError={null}
        onSave={onSave}
      />
    </>
  )
}
