import type { AppSettings, AppSettingsPatch, Project } from '../../api/types'
import type { ProjectSettingsValues } from '../ProjectSettings'

/**
 * Each setting as a new project (or, How agents work's and When you're asked's, a new KOLONİ: 0.1.11) has it:
 * app/db/models.py `Project`'s and app/db/settings_models.py `AppSettings`' column defaults
 * (tests/test_settings_usual.py keeps them the same). A cell says "the default" where a value is this.
 */
export const USUAL = {
  lead_work: 'delegates',
  suggest_tasks: true,
  suggest_tier: 'fast',
  teams_mode: 'none',
  also_in: [],
  read_in: [],
  full_auto_judge: true,
  judge_risky: 'refuse',
  judge_words: false,
  when_away: 'lead',
  away_minutes: 5,
  spawn_approval: 'auto',
  disposable_deletes: false,
  exec_location: 'host',
  docker_image: null,
  docker_network: false,
  longest_command: 0,
  hide_secrets: true,
  pass_env: null,
  canary: true,
  after_change: 'check',
  fix_rounds: null,
  stronger_model: true,
  check_kinds: {},
  measure_command: null,
  git_commit: false,
  finish_way: null,
  monthly_budget: null,
  turn_token_limit: null,
  max_agents: null,
  spawn_max_parallel: 2,
  spawn_max_depth: 2,
  spawn_max_agents: 6,
  continue_steps: 25,
  discussion_budget: null,
  candidates_most: 3,
  evolve_rounds: 4,
  auto_notes: false,
  memory_links: [],
  search_url: null,
  search_order: 'builtin',
  search_agy: false,
  notify_desktop: false,
  day_note_at: null,
  new_chat_mode: 'ask',
  new_chat_plan_first: false,
  new_chat_provider_id: null,
  new_chat_model_id: null,
  new_chat_lead_auto: false,
} as const satisfies Partial<Record<keyof Project | keyof AppSettings, unknown>>

/** Each setting a section's Save sends, by the name it has on the page: the save bar says these. */
const NAMES: Record<keyof ProjectSettingsValues | keyof AppSettingsPatch, string> = {
  lead_work: 'Who changes the files',
  suggest_tasks: 'Suggest follow-up tasks after each turn',
  suggest_tier: 'Follow-up tasks from',
  teams_mode: 'New chats’ teams',
  teams: 'New chats’ teams',
  also_in: 'Other folders',
  read_in: 'Other folders',
  full_auto_judge: 'Full auto’s judge',
  judge_risky: 'When the judge finds a command risky',
  judge_words: 'Lets a delete or a push run when a line you saved names it',
  when_away: 'When you’re away',
  away_minutes: 'When you’re away',
  spawn_approval: 'Opening a sub-agent',
  disposable_deletes: 'Agents may delete what is disposable without asking',
  exec_location: 'Run commands on',
  docker_image: 'Image',
  docker_network: 'Allow network access',
  longest_command: 'Longest command (minutes)',
  hide_secrets: 'Hide secret files from commands',
  pass_env: 'Secret variables commands may see',
  canary: 'Planted test key (canary)',
  after_change: 'After a change',
  fix_rounds: 'Fix rounds',
  stronger_model: 'Then a stronger model',
  check_kinds: 'Check by kind of work',
  forget_tests_found: 'Forget the test command found',
  measure_command: 'Measure command',
  git_commit: 'Each sub-agent’s work as a git commit',
  finish_way: 'How a team’s finished branch reaches yours',
  monthly_budget: 'Monthly budget',
  turn_token_limit: 'Tokens a message’s work may take',
  max_agents: 'At most this many agents at work',
  spawn_max_parallel: 'Agents at the same time',
  spawn_max_depth: 'Sub-agent levels',
  spawn_max_agents: 'Sub-agents per request',
  continue_steps: 'Continue gives this many more steps',
  discussion_budget: 'A discussion’s tokens, at most',
  candidates_most: 'Candidates at most',
  evolve_rounds: 'Evolve rounds',
  auto_notes: 'Note what the work found, by itself',
  memory_links: 'Also look in the memory of',
  search_url: 'Search address (SearXNG)',
  search_order: 'Otherwise search with',
  search_agy: 'Let agy search too',
  notify_desktop: 'Show a desktop notification',
  day_note_at: 'Send the day’s summary at',
  new_chat_mode: 'New chats’ permission level',
  new_chat_plan_first: 'New chats’ Plan first',
  new_chat_provider_id: 'New chats’ model',
  new_chat_model_id: 'New chats’ model',
  new_chat_lead_auto: 'New chats’ Orchestrator model: automatic',
}

/**
 * What a section's Save would change, by name, each once: what its patch sends that is not what is saved. (Where
 * commands run is sent whole with the rest of its section: only a value that moved is a change.)
 */
export function changes(saved: Project | AppSettings, patch: ProjectSettingsValues | AppSettingsPatch): string[] {
  const kept = saved as unknown as Record<string, unknown>
  const moved = Object.entries(patch).filter(
    ([key, value]) => JSON.stringify(value ?? null) !== JSON.stringify(kept[key] ?? null),
  )
  return [...new Set(moved.map(([key]) => NAMES[key as keyof typeof NAMES] ?? key))]
}
