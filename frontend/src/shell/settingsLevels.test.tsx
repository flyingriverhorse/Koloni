import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { act } from 'react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Project } from '../api/types'
import { useSettings } from '../state/settings'
import { useApp } from '../state/store'
import { appSettings, conversation, convState } from '../test-fixtures'
import { APP_OLD_NAMES } from './AppSections'
import { APP_SECTIONS, Settings } from './Settings'

const project: Project = {
  id: 'p',
  name: 'demo',
  root_path: 'C:/demo',
  created_at: 't',
  exec_location: 'docker',
  docker_image: 'python:3.12',
  docker_network: false,
  continue_steps: 25,
  measure_command: null,
  tests_found: {},
  tests_look: null,
  test_commands: {},
  memory_links: [],
  finish_way: null,
  also_in: [],
  read_in: [],
  teams_mode: 'none',
  teams: [],
  pass_env: null,
  held_env: [],
  koloni: { settings_kept: false, rules_kept: false, rules: null, broken: [], asks: {} },
}
const other = { ...project, id: 'o', name: 'other' }

/** Settings as the app opens it: a place asked of the store is the one shown. */
function Opened({ folder = project as Project | null }) {
  const picked = useApp(s => s.settingsAsked)
  return (
    <Settings
      project={folder}
      picked={picked ?? undefined}
      dockerAvailable
      dockerError={null}
      desktopAvailable
      onSave={vi.fn()}
      onClose={vi.fn()}
    />
  )
}

beforeEach(() => {
  useSettings.setState({ settings: appSettings })
  vi.spyOn(api, 'get').mockImplementation(async (path: string) => {
    if (path.endsWith('/map')) throw new Error('no map')
    const read: Record<string, unknown> = {
      '/answer-in': { answer_in: null },
      '/compaction': { compact_at: 75 },
      '/steps': { max_steps: 25 },
      '/unattended': { stuck_minutes: 30, turn_hours: 8 },
      '/knowledge-limits': { max_files: 50000, max_mb: 300 },
      '/test-load': { runs_at_once: 1, workers: 2 },
      '/folders': { never: [] },
      '/storage': { db_mb: 1, backups_mb: 1, copies_mb: 1, logs_mb: 1 },
    }
    return (read[path] ??
      (path.endsWith('/others-instructions')
        ? { paths: [], more: 0, partial: false }
        : path.endsWith('/pull-request')
          ? { why_not: null }
          : [])) as never
  })
  useApp.setState({ conv: convState(), projects: [project, other], teams: [], settingsAsked: null })
})
afterEach(() => {
  useApp.setState({ conv: null, projects: [], settingsAsked: null })
  vi.restoreAllMocks()
})

const nav = () => within(screen.getByRole('navigation', { name: 'Settings levels' }))
const levelNames = () =>
  nav()
    .getAllByRole('button')
    .filter(b => b.classList.contains('settings-level'))
    .map(b => b.textContent)
const current = () =>
  nav()
    .getAllByRole('button')
    .filter(b => b.getAttribute('aria-current') === 'true')
    .map(b => b.textContent)

test('two levels in a fixed order - This chat › The app - each saying what it covers; This project’s sections are the app’s (0.1.11)', async () => {
  const { unmount } = render(<Opened />)
  expect(levelNames()).toEqual(['This chat', 'The app'])
  expect(nav().getByRole('button', { name: 'This chat' })).toHaveAccessibleDescription('Fix greeting')
  expect(nav().getByRole('button', { name: 'The app' })).toHaveAccessibleDescription('every project and chat')
  // ⚙ opens The app's How agents work; the chat's level shows what it takes from it, read only, with the way there.
  expect(current()).toEqual(['The app', 'How agents work'])
  await userEvent.click(nav().getByRole('button', { name: 'This chat' }))
  const from = screen.getByRole('region', { name: 'Limits, from the app' })
  expect(within(from).queryByRole('combobox')).toBeNull()
  expect(within(from).queryByRole('textbox')).toBeNull()
  await userEvent.click(within(from).getByRole('button', { name: 'Change in The app › Limits and money' }))
  expect(current()).toEqual(['The app', 'Limits and money'])
  // (and what it takes from the app, every chat's: the way there too - 0.1.11)
  await userEvent.click(nav().getByRole('button', { name: 'This chat' }))
  const app = screen.getByRole('region', { name: 'From the app' })
  expect(within(app).queryByRole('combobox')).toBeNull()
  await userEvent.click(within(app).getByRole('button', { name: 'Change in The app › How agents work' }))
  expect(current()).toEqual(['The app', 'How agents work'])
  unmount()
  useApp.setState({ conv: convState({ conversation: { ...conversation, project_id: null } }) })
  render(<Opened folder={null} />)
  expect(levelNames()).toEqual(['This chat', 'The app'])
  // (the place asked last, The app's How agents work: a plain chat has it too)
  expect(current()).toEqual(['The app', 'How agents work'])
})

test('moving between levels, by a level’s button or a link in another level, keeps the focus: on the level now shown', async () => {
  render(<Opened />)
  nav().getByRole('button', { name: 'The app' }).focus()
  await userEvent.keyboard('{Enter}')
  // (it opens on its first section, How agents work)
  expect(current()).toEqual(['The app', 'How agents work'])
  expect(nav().getByRole('button', { name: 'The app' })).toHaveFocus()
  // (the levels in their order, the keys going up them: This chat is just above)
  await userEvent.tab({ shift: true })
  expect(nav().getByRole('button', { name: 'This chat' })).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(nav().getByRole('button', { name: 'This chat' })).toHaveFocus()
  // (a link of the chat's level, hidden as it goes: the focus is on the level now shown)
  screen.getByRole('button', { name: 'Change in The app › Limits and money' }).focus()
  await userEvent.keyboard('{Enter}')
  expect(current()).toEqual(['The app', 'Limits and money'])
  expect(nav().getByRole('button', { name: 'The app' })).toHaveFocus()
})

test('each place a link or Ctrl+K asks for lands on its level and its section', () => {
  render(<Opened />)
  const places: [string, string[]][] = [
    ['chat', ['This chat']],
    ...APP_SECTIONS.map(([key, name]) => [key, ['The app', name]] as [string, string[]]),
  ]
  for (const [place, shown] of places) {
    act(() => useApp.getState().askSettings(place as never))
    expect(current(), place).toEqual(shown)
  }
})

/**
 * Every setting Settings has a field for, by its field's name, and where it is since 0.1.10's regroup (its section
 * before, after #) - or, since 0.1.11, on the Project page, opened from the foot of Settings' list (This project's
 * sections are The app's since 0.1.11): each is found once, walking every level and section with its More open, then
 * the Project page. (The chat's level, Plan first and model
 * stay under the message box; its teams and folders in their own panels; the project map's tests, slash commands and
 * runs without asking are rows.)
 */
const WHERE: [string | RegExp, string][] = [
  ['Page scripts', 'This chat'],
  ['Who changes the files', 'The app › How agents work'], // # Agents
  [/^Suggest follow-up tasks after each turn/, 'The app › How agents work'], // # Agents
  ['Follow-up tasks from', 'The app › How agents work'], // # Agents
  ['New chats’ teams', 'Project page'], // # New chats start with; This project › How agents work in 0.1.10
  ['Name', 'The app › How agents work'], // # Slash commands, under More
  [/^Full auto’s judge/, 'The app › When you’re asked'], // # Asking and away
  ['When the judge finds a command risky', 'The app › When you’re asked'], // # Asking and away
  [/^It also lets a delete or a push run/, 'The app › When you’re asked'], // # Asking and away
  ['When you’re away', 'The app › When you’re asked'], // # Asking and away
  ['Minutes before the Orchestrator answers', 'The app › When you’re asked'], // # Asking and away
  ['Opening a sub-agent', 'The app › When you’re asked'], // # Asking and away
  [/^Agents may delete what is disposable/, 'The app › When you’re asked'], // # Asking and away, under More
  [/^This machine/, 'Project page'], // # Commands and secrets; When you’re asked › More in 0.1.10
  [/^Docker container/, 'Project page'], // # Commands and secrets; When you’re asked › More in 0.1.10
  ['Image', 'Project page'], // # Commands and secrets; When you’re asked › More in 0.1.10
  ['Allow network access', 'Project page'], // # Commands and secrets; When you’re asked › More in 0.1.10
  ['Longest command (minutes)', 'The app › When you’re asked'], // # Commands and secrets, under More
  [/^Hide secret files from commands/, 'The app › When you’re asked'], // # Commands and secrets, under More
  ['Secret variables commands may see', 'Project page'], // # Commands and secrets; When you’re asked › More in 0.1.10
  [/^Planted test key/, 'The app › When you’re asked'], // # Commands and secrets, under More
  ['After a change', 'The app › When the work is done'], // # Checks and git; This project's in 0.1.10
  ['Fix rounds', 'The app › When the work is done'], // # Checks and git
  [/^Then a stronger model/, 'The app › When the work is done'], // # Checks and git
  [/^Save each sub-agent’s work as a git commit/, 'The app › When the work is done'], // # Checks and git
  [/Merge here/, 'Project page'], // # Checks and git; When the work is done in 0.1.10
  [/Open a pull request/, 'Project page'], // # Checks and git; When the work is done in 0.1.10
  ['Documents', 'The app › When the work is done'], // # Checks and git (Check by kind of work), under More
  ['Measure command', 'Project page'], // # Checks and git; When the work is done › More in 0.1.10
  ['Monthly budget', 'The app › Limits and money'], // This project's in 0.1.10
  ['Stop the work on a message over this many tokens', 'The app › Limits and money'],
  ['At most this many agents at work', 'The app › Limits and money'], // under More limits
  ['Agents at the same time', 'The app › Limits and money'], // under More limits
  ['Sub-agent levels', 'The app › Limits and money'], // under More limits
  ['Sub-agents per request', 'The app › Limits and money'], // under More limits
  ['Continue gives this many more steps', 'Project page'], // Limits and money › More limits in 0.1.10
  ['A discussion’s tokens, at most', 'The app › Limits and money'], // under More limits
  [/^Note what the work found, by itself/, 'The app › Memory and web'], // This project's in 0.1.10
  ['Search address (SearXNG)', 'The app › Memory and web'],
  ['Otherwise search with', 'The app › Memory and web'],
  ['Also look in the memory of other', 'Project page'], // Memory and web › More in 0.1.10
  [/^Show a desktop notification/, 'The app › Notifications'], // This project's in 0.1.10
  ['Send the day’s summary at', 'The app › Notifications'],
  ['Answer in', 'The app › Agents'],
  ['Summarise a long context at (%)', 'The app › Agents'],
  ['Judge model', 'The app › Agents'],
  [/^Show experimental features/, 'The app › Agents'],
  ['Steps an agent may take', 'The app › Agents'], // under More limits
  ['Stuck after this many minutes with no progress', 'The app › Agents'], // under More limits
  ['An unattended turn runs at most (hours)', 'The app › Agents'], // under More limits
  ['Knowledge reads at most (files)', 'The app › Agents'], // under More limits
  ['Knowledge reads at most (MB)', 'The app › Agents'], // under More limits
  ['KOLONİ’s test runs at once', 'The app › Agents'], // under More limits
  ['Test processes per run', 'The app › Agents'], // under More limits
  [/^Whole answer/, 'The app › Voice'],
  [/^Short summary/, 'The app › Voice'],
  ['Dictation language', 'The app › Voice'],
  ['Voice', 'The app › Voice'],
  ['Rate', 'The app › Voice'],
  ['Pitch', 'The app › Voice'],
  [/How the Orchestrator speaks/, 'The app › Voice'],
]

test('each setting is set in one place, the one it moved to: walking every level and section with its More open, each field is found exactly once', async () => {
  render(<Opened />)
  const seen = new Map<string | RegExp, string[]>(WHERE.map(([label]) => [label, []]))
  const look = (where: string) => {
    for (const [label] of WHERE) {
      const found = screen
        .queryAllByLabelText(label)
        .filter(field => field.matches('input, select, textarea') && !field.closest('[hidden]'))
      if (found.length) seen.get(label)!.push(`${where} ×${found.length}`)
    }
  }
  const visit = async (level: string, sections: string[]) => {
    await userEvent.click(nav().getByRole('button', { name: level }))
    if (sections.length === 0) look(level)
    for (const section of sections) {
      await userEvent.click(nav().getByRole('button', { name: new RegExp(`^${section}`) }))
      for (const more of Array.from(document.querySelectorAll<HTMLElement>('.set-more-button[aria-expanded="false"]')))
        if (!more.closest('[hidden]')) await userEvent.click(more)
      look(`${level} › ${section}`)
    }
  }
  await visit('This chat', [])
  await visit(
    'The app',
    APP_SECTIONS.map(([, name]) => name),
  )
  await userEvent.click(nav().getByRole('button', { name: 'Project page →' }))
  look('Project page')
  for (const [label, where] of WHERE) expect(seen.get(label), String(label)).toEqual([`${where} ×1`])
})

/** What a hint or note names as "Settings › …" in the app's own words, read from the source. */
const sources = import.meta.glob(['../**/*.tsx', '!../**/*.test.tsx'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>

test('every “Settings › …” the app’s words point to is a level there is, and a section of it - by its name, or one it had before 0.1.10 that Ctrl+K still finds it by', () => {
  const sections: Record<string, string[]> = {
    'This chat': [],
    'The app': APP_SECTIONS.flatMap(([key, name]) => [name, ...(APP_OLD_NAMES[key] ?? [])]),
  }
  // (A level is one or two words; after it, the words go on past the section's name: the section is the one they start with.)
  const named = Object.entries(sources).flatMap(([file, text]) =>
    [...text.matchAll(/Settings › (This \w+|The \w+|[A-Z]\w*)(?: › ([^\n]{1,60}))?/g)].map(
      m => [file, m[1], m[2]] as const,
    ),
  )
  expect(named.length).toBeGreaterThan(5)
  for (const [file, level, rest] of named) {
    expect(Object.keys(sections), `${file}: Settings › ${level}`).toContain(level)
    if (rest)
      expect(
        sections[level].some(name => rest.startsWith(name)),
        `${file}: Settings › ${level} › ${rest}`,
      ).toBe(true)
  }
})
