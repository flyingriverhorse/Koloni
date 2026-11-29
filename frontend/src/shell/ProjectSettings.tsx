import { type FormEvent, type ReactNode, useState } from 'react'
import { errorText } from '../api/client'
import type { Budget, Project } from '../api/types'
import { useAgents } from './sections/Agents'
import { type AskedFor, useAsking } from './sections/Asked'
import { useChecks } from './sections/Checks'
import { useLimits } from './sections/Limits'
import { useMemoryWeb } from './sections/MemoryWeb'
import { useNotifications } from './sections/Notifications'
import { type Part, SaveBar } from './sections/part'
import { changes } from './sections/usual'

export { Row } from './sections/part'
export { LEAD_WORK } from './sections/Agents'

export interface ProjectSettingsValues {
  /** Where commands run: the three are sent together, and only by the Commands section's Save. */
  exec_location?: Project['exec_location']
  docker_image?: string | null
  docker_network?: boolean
  /** Whether commands see secret files as denied or empty, and the secret variables they are given all the same: each sent only when changed, with the three above. */
  hide_secrets?: boolean
  pass_env?: string
  /** 0.1.8: the longest a command (KOLONİ's own test runs too) may take, 10 to 60 minutes. Sent only when changed. */
  longest_command?: number
  /** The most agents at work at once in all the project's conversations; null: no limit. Sent only when changed. */
  max_agents?: number | null
  /** K-devam-butce: the steps a stopped agent gets on top when told to go on with none left. Sent only when changed. */
  continue_steps?: number
  /** 101: whether each turn's commands get a planted test key that stops the turn if sent out. Sent only when changed. */
  canary?: boolean
  /** The web settings: each is sent only when it was changed. Empty: none. */
  search_url?: string
  search_order?: Project['search_order']
  search_agy?: boolean
  notify_desktop?: boolean
  /** "HH:MM": when the day's summary is sent; null: it is not. Sent only when changed. */
  day_note_at?: string | null
  /** The most tokens a turn may report before it is stopped; null takes the limit away. Sent only when changed. */
  turn_token_limit?: number | null
  /** What a calendar month's turns may cost, in the prices' currency; null: no budget. Sent only when changed. */
  monthly_budget?: number | null
  /** K-evrim: the command that scores a candidate's work - the last line of its output, 0–100; empty: none. Sent only when changed. */
  measure_command?: string
  /** Kanıtlı bitiş: what KOLONİ checks after a turn that changed code - Test and review, Tests only or Nothing. Sent only when changed. */
  after_change?: Project['after_change']
  /** S11: the rounds spent and a test still failing, the next stronger tier tries. Sent only when changed. */
  stronger_model?: boolean
  /** S3: how often failing tests and the Reviewer's blocking findings go back - 1 to 10, or "until" it passes (k-canli-016). Sent only when changed. */
  fix_rounds?: number | 'until'
  /** S5a: Check by kind of work - the kinds switched, merged into the project's. Sent only when changed. */
  check_kinds?: Record<string, boolean>
  /** S1b: forget the test command KOLONİ found and saved, and its look; found again at the next change. */
  forget_tests_found?: boolean
  /** Whether what is taken from a sub-agent is offered for a commit. Sent only when changed. */
  git_commit?: boolean
  /** K-dal-takim D2: how a team's finished branch reaches yours - merged here, or as a pull request. Sent only when changed. */
  finish_way?: 'merge' | 'pull_request'
  /** Whether the Scout suggests follow-up tasks after each turn, and from which tier. Sent only when changed. */
  suggest_tasks?: boolean
  suggest_tier?: Project['suggest_tier']
  /** tek-ev: every chat's sub-agent settings, the project's. Each sent only when changed. */
  lead_work?: Project['lead_work']
  when_away?: Project['when_away']
  away_minutes?: number
  spawn_approval?: Project['spawn_approval']
  /** 0.1.9: whether Full auto's judge looks at each command the list does not stop. Sent only when changed. */
  full_auto_judge?: boolean
  /** §8: whether it also lets a harmful-looking command a line of yours names run. Sent only when changed. */
  judge_words?: boolean
  /** What it does with a command it finds risky: refused, its agent goes on, or a card. Sent only when changed. */
  judge_risky?: Project['judge_risky']
  /** Coordination §4: whether a delete KOLONİ checks is disposable goes without a card. Sent only when changed. */
  disposable_deletes?: boolean
  spawn_max_depth?: number
  spawn_max_agents?: number
  spawn_max_parallel?: number
  /** null takes the limit away. */
  discussion_budget?: number | null
  /** Whether a fast model notes what a finished turn found. Sent only when changed. */
  auto_notes?: boolean
  /** 22c: the other projects whose memory an agent's recall also looks in (ids): the whole list. Sent only when changed. */
  memory_links?: string[]
  /** The extra folders a new chat in this folder starts with (slice 86b), to work and to read only in: each whole list. */
  also_in?: string[]
  read_in?: string[]
  /** The teams a new chat in this folder starts with (slice 84b), from "Teams for this chat". */
  teams_mode?: Project['teams_mode']
  teams?: Project['teams']
}

interface Props {
  project: Project
  /** Whether this system can show a desktop notification at all. */
  desktopAvailable: boolean
  onSave: (values: ProjectSettingsValues) => Promise<void>
  /** A place asked for (Ctrl+K, a link), each time with a new count: its section shown - and what it names in it, where
   *  that is folded - and what is not saved elsewhere stays. */
  picked?: { section: ProjectPlace; n: number }
  /** This month's spend against the budget, as last read: its currency, and whether the budget is enforced. */
  spend?: Budget | null
  /** The list the sections stand in (Settings: under "This project", among the levels); alone, a list of its own. */
  levels?: (sections: ReactNode) => ReactNode
  /** The app's step limit, from Limits and money. */
  toApp?: () => void
  /** What the Project page's "Use them" took, each time with a new count: the fields here it set show it. */
  taken?: { now: Project; n: number }
}

/** "Answer in"'s short list; any other language is typed. Auto: the agents answer in the language you write in. */
export const LANGUAGES = ['Auto', 'English', 'Türkçe', 'Deutsch', 'Español', 'Français', 'Italiano', 'Português']

/** Said once, by the save that put a setting or the rules into the folder’s .koloni/ (slice 86c). */
export const KEPT_IN_FOLDER = 'Saved in .koloni/ in this folder (kept in git)'

export type Section = 'agents' | 'asking' | 'checks' | 'limits' | 'memory' | 'notifications'

/** This project's sections (0.1.10: by job, and fewer), in order. (0.1.11: This folder is the Project page.) */
export const SECTIONS: [Section, string][] = [
  ['agents', 'How agents work'],
  ['asking', 'When you’re asked'],
  ['checks', 'When the work is done'],
  ['limits', 'Limits and money'],
  ['memory', 'Memory and web'],
  ['notifications', 'Notifications'],
]

/**
 * The sections before 0.1.10 and what was folded into one now: the section that holds it, and what opens there - its
 * More. A link, Ctrl+K and the old names still find them. (0.1.11: New chats start with, Runs without asking and
 * where commands run are places of the Project page: `PAGE_PLACES`; what is left of Commands and secrets is here.)
 */
const MOVED = {
  'own-commands': ['agents', 'more', 'Slash commands'],
  commands: ['asking', 'more', 'Commands and secrets'],
  'more-limits': ['limits', 'more', ''],
} as const satisfies Record<string, [Section, AskedFor['what'], string]>

/** A place in This project a link or Ctrl+K may ask for. */
export type ProjectPlace = Section | keyof typeof MOVED

/** A section's names before 0.1.10, which Ctrl+K still finds it by. */
export const OLD_NAMES: Partial<Record<Section, string[]>> = {
  agents: ['Agents', MOVED['own-commands'][2]],
  asking: ['Asking and away', MOVED.commands[2]],
  checks: ['Checks and git'],
}

/** The sections folded into another in 0.1.10, by their old names: the place each is in now (`MOVED`). */
export const MOVED_PLACES = Object.entries(MOVED)
  .filter(([, [, , name]]) => name)
  .map(([place, [section, , name]]) => [place as ProjectPlace, section as Section, name as string] as const)

/** A place asked for: its section, and what opens in it then (each time with a new count). */
function opened(picked: { section: ProjectPlace; n: number }): [Section, Opening | undefined] {
  if (!(picked.section in MOVED)) return [picked.section as Section, undefined]
  const [section, what] = MOVED[picked.section as keyof typeof MOVED]
  return [section, { section, what, n: picked.n }]
}
type Opening = AskedFor & { section: Section }

/** Under a section's Save, once it is saved and not changed since: that it is - and, by the save that put the settings into the folder, that. */
export const savedSaid = (saved: boolean, keptBefore: boolean, koloni: Project['koloni'] | undefined) =>
  saved ? (!keptBefore && koloni?.settings_kept ? KEPT_IN_FOLDER : 'Saved') : ''

const alone = (sections: ReactNode) => (
  <nav className="agents-list" aria-label="Project settings sections">
    {sections}
  </nav>
)

/** Settings › This project: the project's sections listed on the left, the chosen one on the right with a Save of its own. */
export function ProjectSettings({
  project,
  desktopAvailable,
  onSave,
  picked,
  spend = null,
  levels = alone,
  toApp,
  taken,
}: Props) {
  const [first, firstOpening] = picked ? opened(picked) : (['agents', undefined] as const)
  const [section, setSection] = useState<Section>(first)
  const [opening, setOpening] = useState<Opening | undefined>(firstOpening)
  const [asked, setAsked] = useState(picked?.n)
  if (picked && picked.n !== asked) {
    setAsked(picked.n)
    const [now, then] = opened(picked)
    setSection(now)
    setOpening(then)
  }
  // What a link asked to open in a section, each time with a new count.
  const opens = (at: Section, what: AskedFor['what']) =>
    opening?.section === at && opening.what === what ? opening.n : undefined
  // (Every section's, each time: what is typed in one stays while another is shown.)
  const parts: Record<Section, Part> = {
    agents: useAgents(project, opens('agents', 'more')),
    asking: useAsking(project, opens('asking', 'more')),
    checks: useChecks(project),
    limits: useLimits(project, spend, toApp, opens('limits', 'more')),
    memory: useMemoryWeb(project),
    notifications: useNotifications(project, desktopAvailable),
  }
  useTaken(taken, parts.memory.take)
  const shown = parts[section]
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ section: Section; text: string } | null>(null)
  // The section last saved, said under its Save until it is changed again.
  const [savedSection, setSaved] = useState<Section | null>(null)
  // Whether .koloni/settings.json was there before the last save: the save that put it there says so, once.
  const [keptBefore, setKeptBefore] = useState(true)
  // (A server older than the page has no .koloni/ to say anything of.)
  const koloni = project.koloni as Project['koloni'] | undefined

  async function submit(event: FormEvent) {
    event.preventDefault()
    // (Nothing changed: an Enter in a field sends nothing.)
    if (!shown.changed) return
    // (Another section may be chosen while this one is saved: what comes back stays with this one.)
    const saving = section
    setBusy(true)
    setError(null)
    setSaved(null)
    setKeptBefore(koloni?.settings_kept ?? true)
    try {
      await onSave(shown.patch)
      setSaved(saving)
    } catch (err) {
      setError({ section: saving, text: errorText(err) })
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="agents-page project-settings" aria-label="Project settings" onSubmit={submit}>
      {levels(
        SECTIONS.map(([key, name]) => (
          <button
            key={key}
            type="button"
            className="conv-row agents-row"
            aria-current={section === key ? 'true' : undefined}
            // The mark describes the row rather than naming it: "not saved" in a name would be found as a "Save" button.
            aria-describedby={parts[key].changed ? `unsaved-${key}` : undefined}
            onClick={() => setSection(key)}
          >
            <span className="conv-row-title">{name}</span>
            {parts[key].changed && (
              <span id={`unsaved-${key}`} className="tag" aria-hidden="true">
                not saved
              </span>
            )}
          </button>
        )),
      )}
      <div className="role-editor">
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
          said={changes(project, shown.patch)}
          saved={savedSaid(savedSection === section && !shown.changed, keptBefore, koloni)}
        />
      </div>
    </form>
  )
}

/** What the Project page's "Use them" took, each time with a new count (Settings keeps both mounted): `take` shows it -
 *  Memory and web's search order, so that a Save here does not send the one it had before back. */
function useTaken(taken: Props['taken'], take: Part['take']) {
  const [took, setTook] = useState(taken?.n)
  if (taken && taken.n !== took) {
    setTook(taken.n)
    take?.(taken.now)
  }
}
