import { type FormEvent, type ReactNode, useState } from 'react'
import { errorText } from '../api/client'
import type { AppSettings, AppSettingsPatch } from '../api/types'
import { saveSettings, useSettings } from '../state/settings'
import { useAgents } from './sections/Agents'
import { useAsking } from './sections/Asked'
import { type Part, SaveBar } from './sections/part'
import { changes } from './sections/usual'

/** The app's sections, in order (0.1.11: How agents work and When you're asked first, every project's and chat's). */
export type AppSection = 'agents' | 'asking' | 'app-agents' | 'voice' | 'data'
export const APP_SECTIONS: [AppSection, string][] = [
  ['agents', 'How agents work'],
  ['asking', 'When you’re asked'],
  ['app-agents', 'Agents'],
  ['voice', 'Voice'],
  ['data', 'Your data'],
]

/** The two with a Save of their own (`PATCH /api/settings`); the others save each choice as it is made. */
export type Saved = 'agents' | 'asking'
const isSaved = (section: AppSection): section is Saved => section === 'agents' || section === 'asking'

/** What was folded into them in 0.1.10, by its old name: the section it is in now, whose More opens. */
export const APP_MOVED = {
  'own-commands': ['agents', 'Slash commands'],
  commands: ['asking', 'Commands and secrets'],
} as const
export type AppPlace = keyof typeof APP_MOVED
/** Their names before 0.1.10 (This project's then), which Ctrl+K still finds them by. */
export const APP_OLD_NAMES: Partial<Record<AppSection, string[]>> = { asking: ['Asking and away'] }

interface Props {
  section: AppSection
  onSection: (section: AppSection) => void
  /** The list the sections stand in (Settings: under "The app", among the levels). */
  levels: (sections: ReactNode) => ReactNode
  /** The open chat's folder: its slash commands are listed under How agents work › More; none for a plain chat. */
  projectId: string | null
  /** A More asked open (a link, Ctrl+K), each time with a new count. */
  more?: { section: Saved; n: number }
  /** The other sections' views, each hidden but where it is shown. */
  children: ReactNode
}

/**
 * Settings › The app (0.1.11): its sections listed on the left - How agents work and When you’re asked with a Save of
 * their own, as This project's have; the app's other sections beside them. What is typed in one stays while another is
 * shown, and a field changed elsewhere (the level menu, a card) shows its new value unless it was typed in.
 */
export function AppSections({ section, onSection, levels, projectId, more, children }: Props) {
  const settings = useSettings(s => s.settings)
  const list = (changed: Partial<Record<Saved, boolean>>) =>
    levels(
      APP_SECTIONS.map(([key, name]) => (
        <button
          key={key}
          type="button"
          className="conv-row agents-row"
          aria-current={section === key ? 'true' : undefined}
          aria-describedby={isSaved(key) && changed[key] ? `unsaved-${key}` : undefined}
          onClick={() => onSection(key)}
        >
          <span className="conv-row-title">{name}</span>
          {isSaved(key) && changed[key] && (
            <span id={`unsaved-${key}`} className="tag" aria-hidden="true">
              not saved
            </span>
          )}
        </button>
      )),
    )
  if (!settings)
    return (
      <div className="agents-page">
        {list({})}
        <div className="role-editor">
          {isSaved(section) && <p className="muted">The app’s settings are not read yet.</p>}
          {children}
        </div>
      </div>
    )
  return (
    <Form settings={settings} section={section} projectId={projectId} more={more} list={list}>
      {children}
    </Form>
  )
}

function Form({
  settings,
  section,
  projectId,
  more,
  list,
  children,
}: Omit<Props, 'onSection' | 'levels'> & {
  settings: AppSettings
  list: (changed: Partial<Record<Saved, boolean>>) => ReactNode
}) {
  const opens = (at: Saved) => (more?.section === at ? more.n : undefined)
  // (Both, each time: what is typed in one stays while the other is shown.)
  const parts: Record<Saved, Part<AppSettingsPatch>> = {
    agents: useAgents(settings, projectId, opens('agents')),
    asking: useAsking(settings, opens('asking')),
  }
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ section: Saved; text: string } | null>(null)
  // The section last saved, said under its Save until it is changed again.
  const [savedSection, setSaved] = useState<Saved | null>(null)
  const shown = isSaved(section) ? parts[section] : null

  async function submit(event: FormEvent) {
    event.preventDefault()
    // (Nothing changed: an Enter in a field sends nothing.)
    if (!shown?.changed || !isSaved(section)) return
    const saving = section
    setBusy(true)
    setError(null)
    setSaved(null)
    try {
      await saveSettings(shown.patch)
      setSaved(saving)
    } catch (err) {
      setError({ section: saving, text: errorText(err) })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="agents-page project-settings">
      {list({ agents: parts.agents.changed, asking: parts.asking.changed })}
      <div className="role-editor">
        {/* (Its own form: the app's other sections have forms of their own, never inside this one.) */}
        {shown && (
          <form aria-label={APP_SECTIONS.find(([key]) => key === section)?.[1]} onSubmit={submit}>
            {shown.view}
            {error?.section === section && (
              <div role="alert" className="alert">
                {error.text}
              </div>
            )}
            <SaveBar
              changed={shown.changed}
              valid={shown.valid}
              busy={busy}
              said={changes(settings, shown.patch)}
              saved={savedSection === section && !shown.changed ? 'Saved' : ''}
            />
          </form>
        )}
        {children}
      </div>
    </div>
  )
}
