import { type FormEvent, type ReactNode, useState } from 'react'
import { errorText } from '../api/client'
import type { AppSettings, AppSettingsPatch, Budget, Project } from '../api/types'
import { saveSettings, useSettings } from '../state/settings'
import { useAgents } from './sections/Agents'
import { useAppRows } from './sections/AppRows'
import { useAsking } from './sections/Asked'
import { useChecks } from './sections/Checks'
import { useLimits } from './sections/Limits'
import { useMemoryWeb } from './sections/MemoryWeb'
import { useNotifications } from './sections/Notifications'
import { type Part, SaveBar } from './sections/part'
import { changes } from './sections/usual'

/** Settings' sections, in order (0.1.11: one list, every project's and chat's - no levels). */
export type AppSection = 'agents' | 'asking' | 'checks' | 'limits' | 'memory' | 'notifications' | 'voice' | 'data'
export const APP_SECTIONS: [AppSection, string][] = [
  ['agents', 'How agents work'],
  ['asking', 'When you’re asked'],
  ['checks', 'When the work is done'],
  ['limits', 'Limits and money'],
  ['memory', 'Memory and web'],
  ['notifications', 'Notifications'],
  ['voice', 'Voice'],
  ['data', 'Your data'],
]

/** The six with a Save of their own; the others save each choice as it is made. */
export type Saved = 'agents' | 'asking' | 'checks' | 'limits' | 'memory' | 'notifications'
const SAVED: Saved[] = ['agents', 'asking', 'checks', 'limits', 'memory', 'notifications']
const isSaved = (section: AppSection): section is Saved => (SAVED as AppSection[]).includes(section)

/** What was folded into them, by its old name: the section it is in now, whose More opens. */
export const APP_MOVED = {
  'own-commands': ['agents', 'Slash commands'],
  commands: ['asking', 'Commands and secrets'],
  'more-limits': ['limits', 'More limits'],
} as const
export type AppPlace = keyof typeof APP_MOVED
/** Their names before - This project's sections before 0.1.10, The app's Agents (most of its rows are How agents
 *  work's) before 0.1.11 - which Ctrl+K still finds them by. */
export const APP_OLD_NAMES: Partial<Record<AppSection, string[]>> = {
  agents: ['Agents'],
  asking: ['Asking and away'],
  checks: ['Checks and git'],
}

interface Props {
  section: AppSection
  onSection: (section: AppSection) => void
  /** Under the list: the open chat's project's own page, where it has one. */
  foot?: ReactNode
  /** The open chat's folder: its slash commands are listed under How agents work › More, its test commands named by
   *  After a change, its page a link away from the step limit; none for a plain chat. */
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
 * Settings' sections (0.1.11: one list, no levels), listed on the left - the six with a Save of their own, then Voice and
 * Your data. What is typed in one stays while another is shown, and a field changed elsewhere (the level menu, a card)
 * shows its new value unless it was typed in.
 */
export function AppSections({ section, onSection, foot, children, ...rest }: Props) {
  const settings = useSettings(s => s.settings)
  const list = (changed: Partial<Record<Saved, boolean>>) => (
    <nav className="agents-list" aria-label="Settings sections">
      {APP_SECTIONS.map(([key, name]) => (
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
      ))}
      {foot}
    </nav>
  )
  if (!settings)
    return (
      <div className="agents-page">
        {list({})}
        <div className="role-editor">
          {isSaved(section) && <p className="muted">The settings are not read yet.</p>}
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
}: Omit<Props, 'onSection' | 'foot'> & {
  settings: AppSettings
  list: (changed: Partial<Record<Saved, boolean>>) => ReactNode
}) {
  const opens = (at: Saved) => (more?.section === at ? more.n : undefined)
  // (Once, for the page: the rows kept by their own endpoints, each handed to the section that holds it.)
  const rows = useAppRows()
  // (Every one, each time: what is typed in one stays while another is shown.)
  const parts: Record<Saved, Part<AppSettingsPatch>> = {
    agents: useAgents(settings, rows, project?.id ?? null, opens('agents')),
    asking: useAsking(settings, opens('asking')),
    checks: useChecks(settings, rows, project),
    limits: useLimits(settings, rows, spend, project !== null, opens('limits')),
    memory: useMemoryWeb(settings, rows),
    notifications: useNotifications(settings, desktopAvailable),
  }
  const shown = isSaved(section) ? parts[section] : null
  const saving = useSaving()

  function submit(event: FormEvent) {
    event.preventDefault()
    // (Nothing changed, or a value that cannot be sent: an Enter in a field sends nothing.)
    if (shown?.changed && shown.valid && isSaved(section)) void saving.save(section, shown)
  }

  return (
    <div className="agents-page project-settings">
      {list(Object.fromEntries(SAVED.map(key => [key, parts[key].changed])))}
      <div className="role-editor">
        {rows.error && (
          <p role="alert" className="alert">
            A setting could not be read: {rows.error}
          </p>
        )}
        {/* (Its own form: Voice and Your data have forms of their own, never inside this one.) */}
        {shown && (
          <form aria-label={APP_SECTIONS.find(([key]) => key === section)?.[1]} onSubmit={submit}>
            {shown.view}
            {saving.error?.section === section && (
              <div role="alert" className="alert">
                {saving.error.text}
              </div>
            )}
            <SaveBar
              changed={shown.changed}
              valid={shown.valid}
              busy={saving.busy}
              said={[
                ...changes(settings, shown.patch),
                ...(shown.others ?? []).filter(o => o.changed).map(o => o.name),
              ]}
              saved={saving.saved === section && !shown.changed ? 'Saved' : ''}
            />
          </form>
        )}
        {children}
      </div>
    </div>
  )
}

/**
 * A section's one Save: its `PATCH /api/settings` where it has anything to send, then each of its rows kept by an
 * endpoint of its own that changed, in order. A refusal stops there and is said under that section; what was saved
 * stays saved (the store holds the PATCH's answer, each row what its own endpoint answered), so its bar then names only
 * what is left, and Save sends that.
 */
function useSaving() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ section: Saved; text: string } | null>(null)
  // The section last saved, said under its Save until it is changed again.
  const [saved, setSaved] = useState<Saved | null>(null)
  async function save(section: Saved, shown: Part<AppSettingsPatch>) {
    setBusy(true)
    setError(null)
    setSaved(null)
    try {
      if (Object.keys(shown.patch).length) await saveSettings(shown.patch)
      for (const other of shown.others ?? []) if (other.changed) await other.save()
      setSaved(section)
    } catch (err) {
      setError({ section, text: errorText(err) })
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, saved, save }
}
