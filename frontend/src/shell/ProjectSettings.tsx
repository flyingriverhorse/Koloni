import type { Project } from '../api/types'

/** What the Project page's Save sends (`PATCH /api/projects/{id}`): a project's own settings, each sent only when
 *  changed. (0.1.11: the rest of what This project had - the checks, the limits and the budget, the search and the
 *  notifications - is the app's: `AppSettingsPatch`.) */
export interface ProjectSettingsValues {
  /** Where commands run: the three are sent together, and only by the Commands group's Save. */
  exec_location?: Project['exec_location']
  docker_image?: string | null
  docker_network?: boolean
  /** The secret variables commands are given all the same: sent only when changed, with the three above. */
  pass_env?: string
  /** K-devam-butce: the steps a stopped agent gets on top when told to go on with none left. */
  continue_steps?: number
  /** K-evrim: the command that scores a candidate's work - the last line of its output, 0–100; empty: none. */
  measure_command?: string
  /** S1b: forget the test command KOLONİ found and saved, and its look; found again at the next change. */
  forget_tests_found?: boolean
  /** K-dal-takim D2: how a team's finished branch reaches yours - merged here, or as a pull request. */
  finish_way?: 'merge' | 'pull_request'
  /** 22c: the other projects whose memory an agent's recall also looks in (ids): the whole list. */
  memory_links?: string[]
  /** The extra folders a new chat in this folder starts with (slice 86b), to work and to read only in: each whole list. */
  also_in?: string[]
  read_in?: string[]
  /** The teams a new chat in this folder starts with (slice 84b), from "Teams for this chat". */
  teams_mode?: Project['teams_mode']
  teams?: Project['teams']
}

/** "Answer in"'s short list; any other language is typed. Auto: the agents answer in the language you write in. */
export const LANGUAGES = ['Auto', 'English', 'Türkçe', 'Deutsch', 'Español', 'Français', 'Italiano', 'Português']

/** Said once, by the save that put a setting or the rules into the folder’s .koloni/ (slice 86c). */
export const KEPT_IN_FOLDER = 'Saved in .koloni/ in this folder (kept in git)'

/** Under a section's Save, once it is saved and not changed since: that it is - and, by the save that put the settings into the folder, that. */
export const savedSaid = (saved: boolean, keptBefore: boolean, koloni: Project['koloni'] | undefined) =>
  saved ? (!keptBefore && koloni?.settings_kept ? KEPT_IN_FOLDER : 'Saved') : ''
