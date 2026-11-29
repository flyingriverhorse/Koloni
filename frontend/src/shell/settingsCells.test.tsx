import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Project } from '../api/types'
import { ProjectSettings } from './ProjectSettings'
import { AppAgents } from './sections/AppAgents'

// 0.1.10: This project's sections in the honeycomb cells - each read in a sentence, its rows' cells, More, the save bar,
// and the places named before.

afterEach(() => vi.restoreAllMocks())

const project: Project = {
  id: 'p',
  name: 'demo',
  root_path: 'C:/demo',
  created_at: 't',
  exec_location: 'host',
  docker_image: null,
  docker_network: false,
  search_url: null,
  search_order: 'builtin',
  search_agy: false,
  notify_desktop: false,
  turn_token_limit: null,
  max_agents: null,
  continue_steps: 25,
  monthly_budget: null,
  measure_command: null,
  after_change: 'check',
  fix_rounds: 2,
  stronger_model: true,
  check_kinds: {},
  review_lines: 80,
  review_files: 3,
  after_change_from_off: false,
  tests_found: {},
  tests_look: null,
  test_commands: {},
  memory_links: [],
  git_commit: false,
  finish_way: null,
  auto_notes: false,
  day_note_at: null,
  also_in: [],
  read_in: [],
  teams_mode: 'none',
  teams: [],
  spawn_max_depth: 2,
  spawn_max_agents: 6,
  spawn_max_parallel: 2,
  discussion_budget: null,
  pass_env: null,
  held_env: [],
  koloni: { settings_kept: false, rules_kept: false, rules: null, broken: [], asks: {} },
}
// (Opened on Commands, the first section before tek-ev: the tests of it need no click to reach it.)
const base = {
  project,
  desktopAvailable: true,
}

/** A section chosen, its More open: every field of it in sight. */
async function choose(name: RegExp) {
  await userEvent.click(screen.getByRole('button', { name }))
  await openMores()
}
/** Every More of the section shown, opened. */
async function openMores() {
  for (const more of Array.from(document.querySelectorAll<HTMLElement>('.set-more-button[aria-expanded="false"]')))
    await userEvent.click(more)
}

/** The cell of the row a field is on: where its value comes from, by its name. */
const cellOf = (label: string | RegExp) =>
  screen.getByLabelText(label).closest('.set-row, .set-line')!.querySelector('.cell')!.getAttribute('aria-label')
const said = () => document.querySelector('.set-said')!.textContent

test('each row’s cell says where its value comes from - set here, the default, or changed and not saved - and the legend says what they mean', async () => {
  render(
    <ProjectSettings {...base} project={{ ...project, spawn_max_parallel: 4 }} picked={undefined} onSave={vi.fn()} />,
  )
  await choose(/^Limits and money/)
  expect(cellOf('Agents at the same time')).toBe('set here')
  expect(cellOf('Sub-agent levels')).toBe('the default')
  expect(cellOf('Monthly budget')).toBe('the default')
  await userEvent.type(screen.getByLabelText('Monthly budget'), '50')
  expect(cellOf('Monthly budget')).toBe('changed, not saved')
  expect(said()).toMatch(/^This month may cost at most 50: at 80% you are told/)
  // (one that cannot be sent is changed too)
  await userEvent.clear(screen.getByLabelText('Sub-agent levels'))
  expect(cellOf('Sub-agent levels')).toBe('changed, not saved')
  const legend = document.querySelector<HTMLElement>('.set-legend')!
  expect(legend).toHaveTextContent('set here')
  expect(legend).toHaveTextContent('the default')
  expect(legend).toHaveTextContent('changed, not saved')
  // (the legend's cells have their words beside them: a screen reader is not told twice)
  expect(within(legend).queryAllByRole('img')).toHaveLength(0)
})

test('a place named before 0.1.10 lands in the section that holds it now, with what it named open', async () => {
  vi.spyOn(api, 'get').mockImplementation(async () => [] as never)
  // (0.1.11: Runs without asking, New chats start with and where commands run are the Project page's places; Slash
  // commands and Commands and secrets The app's: AppSections.test.tsx)
  render(<ProjectSettings {...base} picked={{ section: 'more-limits', n: 4 }} onSave={vi.fn()} />)
  expect(screen.getByLabelText('Continue gives this many more steps')).toBeVisible()
  vi.restoreAllMocks()
})

test('a More that cannot fold says why on it', async () => {
  render(<ProjectSettings {...base} picked={undefined} onSave={vi.fn()} />)
  await choose(/^Limits and money/)
  await userEvent.clear(screen.getByLabelText('Sub-agent levels'))
  expect(screen.getByRole('button', { name: /^More limits/ })).toHaveAccessibleName(
    /open while a value in it cannot be saved$/,
  )
})

test('The app’s rows have no cell until their value is read: none is said to come from anywhere before', async () => {
  vi.spyOn(api, 'get').mockImplementation(() => new Promise(() => {}))
  render(<AppAgents />)
  await userEvent.click(screen.getByRole('button', { name: /^More limits/ }))
  expect(document.querySelectorAll('.set-row .cell, .set-line .cell')).toHaveLength(0)
  expect(document.querySelectorAll('.set-row, .set-line').length).toBeGreaterThan(8)
})
