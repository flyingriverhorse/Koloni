import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { act } from 'react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Project } from '../api/types'
import { useSettings } from '../state/settings'
import { useApp } from '../state/store'
import { appSettings, convState } from '../test-fixtures'
import { APP_MOVED, APP_OLD_NAMES } from './AppSections'
import { PAGE_PLACES } from './ProjectPage'
import { APP_SECTIONS } from './Settings'
import { OpenedSettings } from '../test-settings'

// 0.1.11, "Settings in one place": one list of sections - no levels. Where a link or Ctrl+K lands, the keyboard in the
// list, and where every setting is now.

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
  test_commands: {},
  test_runs: [],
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

/** Settings as the app opens it, with the Project page's window: a place asked of the store is the one shown. */
const Opened = ({ folder = project as Project | null }) => <OpenedSettings folder={folder} />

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
      '/preferences/from-words': { mode: 'add' },
      // (experimental features shown: Let agy search too is offered, and walked)
      '/experimental-clis': { show: true },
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

const nav = () => within(screen.getByRole('navigation', { name: 'Settings sections' }))
const current = () =>
  nav()
    .getAllByRole('button')
    .filter(b => b.getAttribute('aria-current') === 'true')
    .map(b => b.textContent)

test('one list, whatever chat is open - a folder’s, a plain one: no level to choose, nothing of This chat in it (0.1.11)', () => {
  const { unmount } = render(<Opened />)
  expect(current()).toEqual(['How agents work'])
  expect(screen.queryByRole('navigation', { name: 'Settings levels' })).toBeNull()
  expect(nav().queryByRole('button', { name: 'This chat' })).toBeNull()
  expect(screen.queryByLabelText('Page scripts')).toBeNull()
  // (No line of the Project page under the list, with a folder or without: its ways are ⚙ beside the folder button,
  // the Chats page and Ctrl+K.)
  const only = () => {
    expect(
      nav()
        .getAllByRole('button')
        .map(b => b.textContent),
    ).toEqual(APP_SECTIONS.map(([, name]) => name))
    expect(screen.queryByText(/has its own page/)).toBeNull()
  }
  only()
  unmount()
  useApp.setState({ conv: convState({ conversation: { ...convState().conversation, project_id: null } }) })
  render(<Opened folder={null} />)
  only()
})

test('the list is buttons in their order, reached by the keyboard; a section chosen keeps the focus on its button, a place asked for puts it on the heading', async () => {
  render(<Opened />)
  const buttons = nav().getAllByRole('button')
  buttons[0].focus()
  for (const button of buttons.slice(1)) {
    await userEvent.tab()
    expect(button).toHaveFocus()
  }
  // (the last is Your data; back up to Notifications, chosen from the keyboard)
  for (let i = 0; i < 2; i++) await userEvent.tab({ shift: true })
  expect(nav().getByRole('button', { name: 'Notifications' })).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(current()).toEqual(['Notifications'])
  expect(nav().getByRole('button', { name: 'Notifications' })).toHaveFocus()
  // A place asked for from elsewhere (a link, Ctrl+K): the focus is on its section's heading.
  act(() => useApp.getState().askSettings('memory'))
  expect(current()).toEqual(['Memory and web'])
  expect(screen.getByRole('heading', { name: 'Memory and web' })).toHaveFocus()
})

test('each place a link or Ctrl+K asks for lands on its section - a place folded into one, its More open; a place of the Project page, its window over Settings', () => {
  render(<Opened />)
  for (const [key, name] of APP_SECTIONS) {
    act(() => useApp.getState().askSettings(key))
    expect(current(), key).toEqual([name])
  }
  for (const [place, [section, old]] of Object.entries(APP_MOVED)) {
    act(() => useApp.getState().askSettings(place as never))
    expect(current(), place).toEqual([APP_SECTIONS.find(([key]) => key === section)![1]])
    expect(
      screen.getByRole('button', { name: new RegExp(`^${old === 'More limits' ? 'More limits' : 'More'} ·`) }),
      place,
    ).toHaveAttribute('aria-expanded', 'true')
  }
  for (const { place } of PAGE_PLACES) {
    act(() => useApp.getState().askSettings(place))
    expect(screen.getByRole('dialog', { name: 'Project · demo' }), place).toBeVisible()
    expect(screen.getByRole('region', { name: 'Settings' }), place).toBeInTheDocument()
  }
})

/**
 * Every setting Settings and the Project page have a field for, by its field's name, and where it is since 0.1.11's one
 * list (its place before, after #). Each is found once, walking every section with its More open, then the Project
 * page. (The chat's level, Plan first and model stay under the message box; its teams and folders on their own buttons,
 * its page scripts over a page's preview; the project map's test commands, slash commands and runs without asking are rows.)
 */
const WHERE: [string | RegExp, string][] = [
  ['Who changes the files', 'How agents work'], // # This project › How agents work
  ['Answer in', 'How agents work'], // # The app › Agents
  [/^Suggest follow-up tasks after each turn/, 'How agents work'],
  ['Follow-up tasks from', 'How agents work'],
  ['Permission level', 'How agents work'], // A new chat starts with (0.1.11, slice 4)
  [/^Plan first/, 'How agents work'],
  ['Model', 'How agents work'],
  [/^Orchestrator model: automatic/, 'How agents work'],
  ['Summarise a long context at (%)', 'How agents work'], // under More; # The app › Agents
  ['Advisor model', 'How agents work'], // under More; # The app › Agents
  ['New preferences from your words', 'How agents work'], // under More; # The app › Agents
  [/^Show experimental features/, 'How agents work'], // under More; # The app › Agents
  ['Name', 'How agents work'], // # Slash commands, under More
  [/^Full auto’s judge/, 'When you’re asked'],
  ['When the judge finds a command risky', 'When you’re asked'], // under More (0.1.11)
  [/^It also lets a delete or a push run/, 'When you’re asked'],
  ['Judge model', 'When you’re asked'], // # The app › Agents
  ['When you’re away', 'When you’re asked'],
  ['Minutes before the Orchestrator answers', 'When you’re asked'],
  ['Opening a sub-agent', 'When you’re asked'],
  [/^Agents may delete what is disposable/, 'When you’re asked'], // under More
  ['Longest command (minutes)', 'When you’re asked'], // under More
  [/^Hide secret files from commands/, 'When you’re asked'], // under More
  [/^Planted test key/, 'When you’re asked'], // under More
  ['After a change', 'When the work is done'],
  ['Fix rounds', 'When the work is done'],
  [/^Then a stronger model/, 'When the work is done'],
  [/^Save each sub-agent’s work as a git commit/, 'When the work is done'],
  ['Documents', 'When the work is done'], // Check by kind of work, under More
  ['KOLONİ’s test runs at once', 'When the work is done'], // under More; # The app › Agents
  ['Test processes per run', 'When the work is done'], // under More; # The app › Agents
  ['Monthly budget', 'Limits and money'],
  ['Stop the work on a message over this many tokens', 'Limits and money'],
  ['At most this many agents at work', 'Limits and money'], // under More limits
  ['Agents at the same time', 'Limits and money'], // under More limits
  ['Sub-agent levels', 'Limits and money'], // under More limits
  ['Sub-agents per request', 'Limits and money'], // under More limits
  ['A discussion’s tokens, at most', 'Limits and money'], // under More limits
  ['Candidates at most', 'Limits and money'], // under More limits
  ['Evolve rounds', 'Limits and money'], // under More limits
  ['Stuck after this many minutes with no progress', 'Limits and money'], // under More limits; # The app › Agents
  ['An unattended turn runs at most (hours)', 'Limits and money'], // under More limits; # The app › Agents
  ['Steps an agent may take', 'Limits and money'], // under More limits; # The app › Agents
  [/^Note what the work found, by itself/, 'Memory and web'],
  ['Search address (SearXNG)', 'Memory and web'],
  ['Otherwise search with', 'Memory and web'],
  [/^Let agy search too/, 'Memory and web'], // (with experimental features shown)
  ['Knowledge reads at most (files)', 'Memory and web'], // under More; # The app › Agents
  ['Knowledge reads at most (MB)', 'Memory and web'], // under More; # The app › Agents
  [/^Show a desktop notification/, 'Notifications'],
  ['Send the day’s summary at', 'Notifications'],
  [/^Whole answer/, 'Voice'],
  [/^Short summary/, 'Voice'],
  ['Dictation language', 'Voice'],
  ['Voice', 'Voice'],
  ['Rate', 'Voice'],
  ['Pitch', 'Voice'],
  [/How the Orchestrator speaks/, 'Voice'],
  ['New chats’ teams', 'Project page'], // # This project › How agents work in 0.1.10
  [/^This machine/, 'Project page'],
  [/^Docker container/, 'Project page'],
  ['Image', 'Project page'],
  ['Allow network access', 'Project page'],
  ['Secret variables commands may see', 'Project page'],
  [/Merge here/, 'Project page'],
  [/Open a pull request/, 'Project page'],
  ['Measure command', 'Project page'],
  ['Continue gives this many more steps', 'Project page'], // # Limits and money › More limits in 0.1.10
  ['Also look in the memory of other', 'Project page'],
]

test('each setting is set in one place, the one it moved to: walking every section with its More open, then the Project page, each field is found exactly once', async () => {
  render(<Opened />)
  const seen = new Map<string | RegExp, string[]>(WHERE.map(([label]) => [label, []]))
  const look = (where: string, root = within(screen.getByRole('region', { name: 'Settings' }))) => {
    for (const [label] of WHERE) {
      const found = root
        .queryAllByLabelText(label)
        .filter(field => field.matches('input, select, textarea') && !field.closest('[hidden]'))
      if (found.length) seen.get(label)!.push(`${where} ×${found.length}`)
    }
  }
  for (const [, section] of APP_SECTIONS) {
    await userEvent.click(nav().getByRole('button', { name: new RegExp(`^${section}`) }))
    // (the rows read from their own endpoints: enabled once read)
    if (section === 'How agents work') await vi.waitFor(() => expect(screen.getByLabelText('Answer in')).toBeEnabled())
    for (const more of Array.from(document.querySelectorAll<HTMLElement>('.set-more-button[aria-expanded="false"]')))
      if (!more.closest('[hidden]')) await userEvent.click(more)
    look(section)
  }
  act(() => useApp.getState().askSettings('project'))
  look('Project page', within(screen.getByRole('dialog', { name: 'Project · demo' })))
  for (const [label, where] of WHERE) expect(seen.get(label), String(label)).toEqual([`${where} ×1`])
})

/** What a hint, a note or a comment names as "Settings › …" in the app's own words, read from the source. */
const sources = import.meta.glob(['../**/*.{ts,tsx}', '!../**/*.test.{ts,tsx}', '!../api/generated.ts'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>

test('every “Settings › …” the app’s words point to is a section there is, by its name - none a level (0.1.11), even where the words wrap', () => {
  const names = APP_SECTIONS.map(([, name]) => name)
  // (A path broken over two lines - in a note or a comment - is read as one.)
  const named = Object.entries(sources).flatMap(([file, text]) =>
    [...text.replace(/\s*\n\s*(?:\*|\/\/)?\s*/g, ' ').matchAll(/Settings › ([^'"`]{1,60})/g)].map(
      m => [file, m[1]] as const,
    ),
  )
  expect(named.length).toBeGreaterThan(20)
  for (const [file, rest] of named)
    expect(
      names.some(name => rest.startsWith(name)),
      `${file}: Settings › ${rest}`,
    ).toBe(true)
  // Nor by a level's name or an old section's in its other form.
  const old = Object.values(APP_OLD_NAMES).flat()
  for (const [file, text] of Object.entries(sources))
    expect(text.replace(/\s+/g, ' '), file).not.toMatch(
      new RegExp(`Settings › (This chat|This project|The app|${old.map(one => `${one}\\b`).join('|')})`),
    )
  // (Nor a level's name leading a path of its own: "The app › …".)
  for (const [file, text] of Object.entries(sources))
    expect(text, file).not.toMatch(/\b(The app|This project|This chat) ›/)
})
