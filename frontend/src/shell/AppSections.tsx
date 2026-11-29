import { type FormEvent, type ReactNode, useState } from 'react'
import { errorText } from '../api/client'
import type { AppSettings, AppSettingsPatch, Budget, Project } from '../api/types'
import { saveSettings, useSettings } from '../state/settings'
import { useAgents } from './sections/Agents'
import { useAsking } from './sections/Asked'
import { useChecks } from './sections/Checks'
import { useLimits } from './sections/Limits'
import { useMemoryWeb } from './sections/MemoryWeb'
import { useNotifications } from './sections/Notifications'
import { type Part, SaveBar } from './sections/part'
import { changes } from './sections/usual'

/** The app's sections, in order (0.1.11: every project's and chat's - the first six were This project's before). */
export type AppSection =
  'agents' | 'asking' | 'checks' | 'limits' | 'memory' | 'notifications' | 'app-agents' | 'voice' | 'data'
export const APP_SECTIONS: [AppSection, string][] = [
  ['agents', 'How agents work'],
  ['asking', 'When you’re asked'],
  ['checks', 'When the work is done'],
  ['limits', 'Limits and money'],
  ['memory', 'Memory and web'],
  ['notifications', 'Notifications'],
  ['app-agents', 'Agents'],
  ['voice', 'Voice'],
  ['data', 'Your data'],
]

/** The six with a Save of their own (`PATCH /api/settings`); the others save each choice as it is made. */
export type Saved = 'agents' | 'asking' | 'checks' | 'limits' | 'memory' | 'notifications'
const SAVED: Saved[] = ['agents', 'asking', 'checks', 'limits', 'memory', 'notifications']
const isSaved = (section: AppSection): section is Saved => (SAVED as AppSection[]).includes(section)

/** What was folded into them in 0.1.10, by its old name: the section it is in now, whose More opens. */
export const APP_MOVED = {
  'own-commands': ['agents', 'Slash commands'],
  commands: ['asking', 'Commands and secrets'],
  'more-limits': ['limits', 'More limits'],
} as const
export type AppPlace = keyof typeof APP_MOVED
/** Their names before 0.1.10 (This project's then), which Ctrl+K still finds them by. */
export const APP_OLD_NAMES: Partial<Record<AppSection, string[]>> = {
  asking: ['Asking and away'],
  checks: ['Checks and git'],
}

interface Props {
  section: AppSection
  onSection: (section: AppSection) => void
  /** The list the sections stand in (Settings: under "The app", among the levels). */
  levels: (sections: ReactNode) => ReactNode
  /** The open chat's folder: its slash commands are listed under How agents work › More, its test commands named by
   *  After a change; none for a plain chat. */
  project: Project | null
  /** This month's spend against the budget, as last read (Limits and money). */
  spend?: Budget | null
  /** Whether this system can show a desktop notification at all (Notifications). */
  desktopAvailable: boolean
  /** A More asked open (a link, Ctrl+K), each time with a new count. */
  more?: { section: Saved; n: number }
  /** The other sections' views, each hidden but where it is shown. */
  children: ReactNode
}

/**
 * Settings › The app (0.1.11): its sections listed on the left - the six that were This project's (How agents work to
 * Notifications) with a Save of their own; the app's other sections beside them. What is typed in one stays while
 * another is shown, and a field changed elsewhere (the level menu, a card) shows its new value unless it was typed in.
 */
export function AppSections({ section, onSection, levels, children, ...rest }: Props) {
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
    <Form settings={settings} section={section} list={list} {...rest}>
      {children}
    </Form>
  )
}

function Form({
  settings,
  section,
  project,
  spend = null,
  desktopAvailable,
  more,
  list,
  children,
}: Omit<Props, 'onSection' | 'levels'> & {
  settings: AppSettings
  list: (changed: Partial<Record<Saved, boolean>>) => ReactNode
}) {
  const opens = (at: Saved) => (more?.section === at ? more.n : undefined)
  // (Every one, each time: what is typed in one stays while another is shown.)
  const parts: Record<Saved, Part<AppSettingsPatch>> = {
    agents: useAgents(settings, project?.id ?? null, opens('agents')),
    asking: useAsking(settings, opens('asking')),
    checks: useChecks(settings, project),
    limits: useLimits(settings, spend, opens('limits')),
    memory: useMemoryWeb(settings),
    notifications: useNotifications(settings, desktopAvailable),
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
      {list(Object.fromEntries(SAVED.map(key => [key, parts[key].changed])))}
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
