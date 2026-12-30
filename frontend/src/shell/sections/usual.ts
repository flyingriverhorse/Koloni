import type { AppSettings, Project } from '../../api/types'
import type { ProjectSettingsValues } from '../ProjectSettings'

/**
 * Each setting as a new project (or, How agents work's and When you're asked's, a new KOLONİ: 0.1.11) has it:
 * app/db/models.py `Project`'s and app/db/settings_models.py `AppSettings`' column defaults
 * (tests/test_settings_usual.py keeps them the same). A cell says "the default" where a value is this.
 */
export const USUAL = {
  also_in: [],
  read_in: [],
  full_auto_judge: true,
  when_away: 'lead',
  away_minutes: 5,
  longest_command: 0,
  pass_env: null,
  canary: true,
  measure_command: null,
  monthly_budget: null,
  turn_token_limit: null,
  max_agents: null,
  spawn_max_parallel: null,
  spawn_max_depth: 2,
  spawn_max_agents: null,
  discussion_budget: null,
  candidates_most: 3,
  evolve_rounds: 4,
  memory_links: [],
  search_url: null,
  search_order: 'cli',
  search_agy: false,
  notify_desktop: false,
  new_chat_mode: 'full_auto',
  new_chat_plan_first: 'off',
  new_chat_provider_id: null,
  new_chat_model_id: null,
} as const satisfies Partial<Record<keyof Project | keyof AppSettings, unknown>>

/** The settings kept by endpoints of their own, as a new KOLONİ has them (the same test holds them to the server's). */
export const OWN_USUAL = {
  compact_at: 75,
  asks_most: 3,
  from_words: 'add',
  stuck_minutes: 30,
  turn_hours: 8,
  max_files: 50000,
  max_mb: 300,
} as const

/** Each setting the Project page's Save sends, by the name it has there: the save bar says these. */
const NAMES: Record<keyof ProjectSettingsValues, string> = {
  also_in: 'Other folders',
  read_in: 'Other folders',
  pass_env: 'Secret variables commands may see',
  measure_command: 'Measure command',
  memory_links: 'Also look in the memory of',
}

/** What the Project page's Save would change, by name, each once: what its patch sends that is not what is saved. */
export function changes(saved: Project, patch: ProjectSettingsValues): string[] {
  const kept = saved as unknown as Record<string, unknown>
  const moved = Object.entries(patch).filter(
    ([key, value]) => JSON.stringify(value ?? null) !== JSON.stringify(kept[key] ?? null),
  )
  return [...new Set(moved.map(([key]) => NAMES[key as keyof typeof NAMES] ?? key))]
}
