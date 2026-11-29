import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Project } from '../api/types'
import { showExperimental } from '../test-fixtures'
import { ProjectSettings } from './ProjectSettings'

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
  longest_command: 10,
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
  full_auto_check: 'ask',
  full_auto_judge: true,
  judge_words: false,
  judge_risky: 'refuse',
  disposable_deletes: false,
  memory_links: [],
  git_commit: false,
  finish_way: null,
  auto_notes: false,
  suggest_tasks: true,
  suggest_tier: 'fast',
  day_note_at: null,
  also_in: [],
  read_in: [],
  teams_mode: 'none',
  teams: [],
  hide_secrets: true,
  canary: true,
  lead_work: 'delegates',
  when_away: 'waits',
  away_minutes: 10,
  spawn_approval: 'auto',
  spawn_max_depth: 2,
  spawn_max_agents: 6,
  spawn_max_parallel: 2,
  discussion_budget: null,
  pass_env: null,
  held_env: [],
  koloni: { settings_kept: false, rules_kept: false, rules: null, broken: [], asks: {} },
}
// (0.1.11: where commands run, the project map, its tests and git, what a new chat starts with, whose memory recall
// also looks in, what runs without asking and the folder's own notes are the Project page's: ProjectPage.test.tsx.)
const base = { project, desktopAvailable: true }

/** The page shows one section at a time: its row in the list is chosen first. */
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

test('no test command to fill in for added work: what runs is said - the sub-agent’s own tests (0.1.7); the commit of what is taken is set here, sent only when changed', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { unmount } = render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When the work is done/)
  expect(screen.queryByLabelText('Test before adding')).toBeNull()
  const said = screen.getByText(
    /^Before its work is added, the tests the sub-agent wrote or changed run in its working copy - only those/,
  )
  expect(said).toHaveTextContent(
    /none written: no test before adding, and the card says so\. KOLONİ’s check at the turn’s end still runs every test\./,
  )
  expect(said).toHaveTextContent(
    /they run by themselves in Full auto, or where the part’s test command is yours .*; with KOLONİ’s guess the card waits for your Run the test, and while you are away a guess never runs them./,
  )
  const commit = screen.getByLabelText(/^Save each sub-agent’s work as a git commit/)
  expect(commit).not.toBeChecked()
  // (its first sentence stands under the box; the rest of the note is behind ⓘ beside it, closed)
  const offered = screen.getByText(
    /^One commit per piece of work\. Offered on the card .* top folder of a git repository\.$/,
  )
  expect(within(offered).getByText(/^Always your click: never made by itself\. It commits/)).not.toBeVisible()
  // The box is named as it was - by all of its note, word for word what the page shows - and not by the
  // button that opens it. It says so in its own label: a browser leaves a closed hint out of a name.
  expect(commit).toHaveAccessibleName(
    /^Save each sub-agent’s work as a git commit One commit per piece of work\. Offered on the card .* top folder of a git repository\. Always your click.* Nothing is pushed\.$/,
  )
  // (less the hint's "Learn more →": a link to the guide, no part of the note)
  const shown = offered.closest('label')!.textContent!.replace('Learn more →', '')
  expect(commit.getAttribute('aria-label')!.replace(/\s+/g, '')).toBe(shown.replace(/\s+/g, ''))
  await userEvent.click(commit)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ git_commit: true })
  unmount()
  // What is set is shown; left alone it is not sent.
  onSave.mockClear()
  render(<ProjectSettings {...base} project={{ ...project, git_commit: true }} onSave={onSave} />)
  await choose(/^When the work is done/)
  expect(screen.getByLabelText(/^Save each sub-agent’s work as a git commit/)).toBeChecked()
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
})

test('After a change saves after_change', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  vi.spyOn(api, 'get').mockImplementation(
    async path =>
      (path === '/compaction'
        ? { compact_at: 75 }
        : path.endsWith('/sites')
          ? []
          : path.endsWith('/pull-request')
            ? { why_not: null }
            : { paths: [], more: 0, partial: false }) as never,
  )
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When the work is done/)
  const box = screen.getByLabelText('After a change')
  expect(box).toHaveValue('check')
  expect(
    within(box)
      .getAllByRole('option')
      .map(one => one.textContent),
  ).toEqual(['Test and review', 'Tests only', 'Nothing'])
  // (One line, live: what it runs now, when the Reviewer reads, the Fix rounds.)
  expect(box).toHaveAccessibleDescription(
    'Runs the test command KOLONİ finds (it asks you once), related tests first, the whole suite in the background; a change over 80 lines or 3 files, or one touching sign-in, secrets or commands, is read by a Reviewer (one more model request). A turn you watch waits for the related tests (with none, at most 1 minute for the whole suite; in its own working copy, at most 2 minutes for them all). Failing work goes back up to 2 times, then to a stronger model.',
  )
  await userEvent.selectOptions(box, 'tests')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ after_change: 'tests' })
})

test('S11: Then a stronger model is on, and saves off', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  vi.spyOn(api, 'get').mockImplementation(
    async path =>
      (path === '/compaction'
        ? { compact_at: 75 }
        : path.endsWith('/sites')
          ? []
          : path.endsWith('/pull-request')
            ? { why_not: null }
            : { paths: [], more: 0, partial: false }) as never,
  )
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When the work is done/)
  const box = screen.getByRole('checkbox', { name: /Then a stronger model/ })
  expect(box).toBeChecked()
  await userEvent.click(box)
  expect(screen.getByLabelText('After a change')).toHaveAccessibleDescription(
    expect.stringMatching(/Failing work goes back up to 2 times\.$/),
  )
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ stronger_model: false })
})

test('the old Finish only when the tests pass switch is gone', async () => {
  render(<ProjectSettings {...base} onSave={vi.fn()} />)
  await choose(/^How agents work/)
  expect(screen.queryByRole('checkbox', { name: /Finish only when the tests pass/ })).toBeNull()
})

test('a project moved from the old switch says so once', async () => {
  vi.spyOn(api, 'get').mockImplementation(
    async path =>
      (path === '/compaction'
        ? { compact_at: 75 }
        : path.endsWith('/sites')
          ? []
          : path.endsWith('/pull-request')
            ? { why_not: null }
            : { paths: [], more: 0, partial: false }) as never,
  )
  const moved = { ...project, after_change: 'nothing' as const, after_change_from_off: true }
  render(<ProjectSettings {...base} project={moved} onSave={vi.fn()} />)
  await choose(/^When the work is done/)
  expect(screen.getByTestId('after-change-from-off')).toHaveTextContent(
    'You had turned off “Finish only when the tests pass”, so this is Nothing: KOLONİ runs no tests after a change here.',
  )
  expect(screen.getAllByText(/You had turned off/)).toHaveLength(1)
  // (Chosen otherwise, it says nothing of the old switch.)
  await userEvent.selectOptions(screen.getByLabelText('After a change'), 'check')
  expect(screen.queryByTestId('after-change-from-off')).toBeNull()
})

test('where a search goes is set here, and only what was changed is sent', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { unmount } = render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^Notifications/)
  // (0.1.10: no notification address - the desktop alone.)
  expect(screen.queryByLabelText('Notification address')).not.toBeInTheDocument()
  await choose(/^Memory and web/)
  await userEvent.type(screen.getByLabelText('Search address (SearXNG)'), ' http://localhost:8888 ')
  await userEvent.selectOptions(screen.getByLabelText('Otherwise search with'), 'A CLI first, then the built-in search')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ search_url: 'http://localhost:8888', search_order: 'cli' })
  unmount()
  onSave.mockClear()
  render(
    <ProjectSettings
      {...base}
      project={{ ...project, search_url: 'http://localhost:8888', search_order: 'cli' }}
      onSave={onSave}
    />,
  )
  await choose(/^Memory and web/)
  expect(screen.getByLabelText('Search address (SearXNG)')).toHaveValue('http://localhost:8888')
  await userEvent.clear(screen.getByLabelText('Search address (SearXNG)'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ search_url: '' })
})

test('agy searches only where the box is ticked, which says why it is a risk; it is sent only when changed', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  // (0.1.8: agy is experimental - offered with experimental CLIs shown, or where already ticked.)
  const hidden = render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^Memory and web/)
  expect(screen.queryByLabelText(/^Let agy search too/)).not.toBeInTheDocument()
  hidden.unmount()
  showExperimental()
  const { unmount } = render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^Memory and web/)
  const box = await screen.findByLabelText(/^Let agy search too/)
  expect(box).not.toBeChecked()
  expect(
    screen.getByText(
      'While it searches, agy is not held to its search tool: it may read files on this machine or open pages unasked. Codex and Claude Code are held to it.',
    ),
  ).toBeInTheDocument()
  await userEvent.click(box)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ search_agy: true })
  unmount()
  onSave.mockClear()
  render(<ProjectSettings {...base} project={{ ...project, search_agy: true }} onSave={onSave} />)
  await choose(/^Memory and web/)
  expect(screen.getByLabelText(/^Let agy search too/)).toBeChecked()
  // Left as it is, nothing is sent: there is nothing to save.
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  expect(onSave).not.toHaveBeenCalled()
})

test('the desktop notification is set here, and sent only when changed', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { unmount } = render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^Notifications/)
  const desktop = screen.getByLabelText(/^Show a desktop notification/)
  expect(desktop).not.toBeChecked()
  await userEvent.click(desktop)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ notify_desktop: true })
  unmount()
  // What is set is shown, and taking the box off is sent as that.
  onSave.mockClear()
  render(<ProjectSettings {...base} project={{ ...project, notify_desktop: true }} onSave={onSave} />)
  await choose(/^Notifications/)
  await userEvent.click(screen.getByLabelText(/^Show a desktop notification/))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ notify_desktop: false })
})

test('where the system shows no desktop notification the box is off and says so; one that is on can be taken off', async () => {
  const { unmount } = render(<ProjectSettings {...base} desktopAvailable={false} onSave={vi.fn()} />)
  await choose(/^Notifications/)
  expect(screen.getByLabelText(/^Show a desktop notification/)).toBeDisabled()
  expect(screen.getByText('A desktop notification is not available on this system.')).toBeInTheDocument()
  unmount()
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(
    <ProjectSettings
      {...base}
      desktopAvailable={false}
      project={{ ...project, notify_desktop: true }}
      onSave={onSave}
    />,
  )
  await choose(/^Notifications/)
  await userEvent.click(screen.getByLabelText(/^Show a desktop notification/))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ notify_desktop: false })
})

test('a limit on a turn’s tokens is set and taken away here, says what it cannot count, and takes nothing but a whole number', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { unmount } = render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^Limits and money/)
  const field = screen.getByLabelText('Stop the work on a message over this many tokens')
  expect(field).toHaveValue('')
  // What the limit does, as it does it - and what it cannot hold.
  const note = screen.getByText(
    /Checked before each model step, and for a CLI session as its messages arrive\. Once over, whatever is still at work is stopped/,
  )
  expect(note).toHaveTextContent(
    /Only what a model reports is counted: a CLI that reports no tokens is not limited by this, and one that reports only at its end can go past it\./,
  )
  expect(note).toHaveTextContent(
    /Agents at work at the same time can each take one more step before the limit is seen\./,
  )
  for (const wrong of ['0', '-5', '1.5', 'many']) {
    await userEvent.clear(field)
    await userEvent.type(field, wrong)
    expect(field).toBeInvalid()
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  }
  await userEvent.clear(field)
  await userEvent.type(field, '200000')
  expect(field).toBeValid()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ turn_token_limit: 200000 })
  unmount()
  // One that is set is shown; left as it is, it is not sent; emptied, it is taken away.
  onSave.mockClear()
  render(<ProjectSettings {...base} project={{ ...project, turn_token_limit: 200000 }} onSave={onSave} />)
  await choose(/^Limits and money/)
  expect(screen.getByLabelText('Stop the work on a message over this many tokens')).toHaveValue('200000')
  // Left as it is, nothing is sent: there is nothing to save.
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  await userEvent.clear(screen.getByLabelText('Stop the work on a message over this many tokens'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ turn_token_limit: null })
})

test('secret files are hidden from commands unless turned off, said where that is so; sent only when changed', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When you’re asked/)
  const hide = screen.getByLabelText(/^Hide secret files from commands/)
  expect(hide).toBeChecked()
  // only where that is so: Docker and Copilot's sandbox; elsewhere the cards ask
  expect(
    screen.getByText(
      'In Docker and in Copilot’s sandbox, commands see secret files (.env, keys) as empty or blocked. Elsewhere, an agent’s read or search of one asks you first. Turn off only if a command must read one.',
    ),
  ).toBeVisible()
  // (0.1.11: the secret variables commands may see are the Project page's)
  expect(screen.queryByLabelText('Secret variables commands may see')).toBeNull()
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  await userEvent.click(hide)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ hide_secrets: false })
})

test('a server older than the page, without the secret fields, does not break it; unchanged, they are not sent', async () => {
  // (K-ayar-cokme: the page crashed on held_env before KOLONİ was restarted)
  const { hide_secrets: _h, pass_env: _p, held_env: _e, lead_work: _w, ...older } = project
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ProjectSettings {...base} project={older as Project} onSave={onSave} />)
  await choose(/^When you’re asked/)
  expect(screen.getByLabelText(/^Hide secret files from commands/)).toBeChecked()
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  await userEvent.clear(screen.getByLabelText('Longest command (minutes)'))
  await userEvent.type(screen.getByLabelText('Longest command (minutes)'), '20')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ longest_command: 20 })
})

test('a successful save keeps the page open, with what another section has not saved yet', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^Memory/)
  await userEvent.click(screen.getByLabelText(/^Note what the work found, by itself/))
  await choose(/^Limits and money/)
  await userEvent.type(screen.getByLabelText('Stop the work on a message over this many tokens'), '5000')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ turn_token_limit: 5000 })
  expect(screen.getByRole('form', { name: 'Project settings' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /^Memory/ })).toHaveTextContent('not saved')
  await choose(/^Memory/)
  expect(screen.getByLabelText(/^Note what the work found, by itself/)).toBeChecked()
})

test('noting what a turn found is switched here, says what it costs and that nothing goes into the core by itself; sent only when changed', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { unmount } = render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^Memory/)
  const box = screen.getByLabelText(/^Note what the work found, by itself/)
  expect(box).not.toBeChecked()
  // what it costs, what it holds up and what it does not do are in sight; how it is made is behind ⓘ, closed
  const said = screen.getByText(
    /^After each message’s work, a fast model writes at most three notes of what it found\./,
  )
  expect(said.closest('.hint')).toBeNull()
  expect(said).toHaveTextContent(
    /one more model request after every message, on your plan or your bill; Usage shows it under that model/,
  )
  expect(said).toHaveTextContent(/Nothing goes into the core by itself: that stays your decision\./)
  expect(said).toHaveTextContent(
    /While it runs \(at most 90 seconds\) it holds a place like any model step, so the next message may wait for one\./,
  )
  const rest = screen.getByText(/^It is the first model you gave the fast tier in the team guide, with no tools\./)
  expect(rest).not.toBeVisible()
  expect(rest).not.toHaveTextContent(/90 seconds/)
  // the box is named by all of its note, and not by the hint's button
  expect(box).toHaveAccessibleName(
    /^Note what the work found, by itself After each message’s work, .* The Memory page shows how the last one went\.$/,
  )
  expect(box.getAttribute('aria-label')!.replace(/\s+/g, '')).toBe(
    said.closest('label')!.textContent!.replace('Learn more →', '').replace(/\s+/g, ''),
  )
  // Left as it is, nothing is sent: there is nothing to save.
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  expect(onSave).not.toHaveBeenCalled()
  await userEvent.click(box)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ auto_notes: true })
  unmount()
  render(<ProjectSettings {...base} project={{ ...project, auto_notes: true }} onSave={onSave} />)
  await choose(/^Memory/)
  await userEvent.click(screen.getByLabelText(/^Note what the work found, by itself/))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ auto_notes: false })
})

// --- slice 35: a page of sections -------------------------------------------------------------

const rows = () => screen.getAllByRole('button').filter(button => button.classList.contains('conv-row'))

test('the list has the six sections of Settings › This project (0.1.10: by job, and fewer; 0.1.11: This folder is the Project page), by name, in a navigable list', () => {
  render(<ProjectSettings {...base} onSave={vi.fn()} />)
  expect(screen.getByRole('navigation', { name: 'Project settings sections' })).toBeInTheDocument()
  expect(rows().map(row => row.textContent)).toEqual([
    'How agents work',
    'When you’re asked',
    'When the work is done',
    'Limits and money',
    'Memory and web',
    'Notifications',
  ])
  // The page opens on the first.
  expect(rows()[0]).toHaveAttribute('aria-current', 'true')
})

test('a chosen section alone is shown, each field under its label as before', async () => {
  render(<ProjectSettings {...base} desktopAvailable onSave={vi.fn()} />)
  const fields: [RegExp, (string | RegExp)[]][] = [
    [
      /^When you’re asked/,
      ['Opening a sub-agent', 'When you’re away', /^It also lets a delete or a push run/, /^Hide secret files/],
    ],
    [/^How agents work/, ['Who changes the files', 'Follow-up tasks from']],
    [/^When the work is done/, ['After a change', /^Save each sub-agent’s work as a git commit/]],
    [/^Memory and web/, [/^Note what the work found, by itself/, 'Search address (SearXNG)', 'Otherwise search with']],
    [/^Notifications/, [/^Show a desktop notification/, 'Send the day’s summary at']],
    [
      /^Limits and money/,
      [
        'At most this many agents at work in this project',
        'Agents at the same time',
        'Continue gives this many more steps',
        'Stop the work on a message over this many tokens',
      ],
    ],
  ]
  for (const [section, labels] of fields) {
    await choose(section)
    expect(screen.getByRole('button', { name: section })).toHaveAttribute('aria-current', 'true')
    for (const label of labels) expect(screen.getByLabelText(label)).toBeInTheDocument()
    // and nothing of any other section
    for (const [other, theirs] of fields)
      if (other !== section) for (const label of theirs) expect(screen.queryByLabelText(label)).toBeNull()
  }
})

test('a section’s Save sends that section alone; a change elsewhere waits where it is, marked as not saved', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { rerender } = render(<ProjectSettings {...base} onSave={onSave} />)
  expect(screen.queryByText('not saved')).toBeNull()
  await choose(/^Limits and money/)
  await userEvent.type(screen.getByLabelText('Stop the work on a message over this many tokens'), '5000')
  await choose(/^Notifications/)
  await userEvent.click(screen.getByLabelText(/^Show a desktop notification/))
  // Both are marked; the list's lines still say what is saved.
  expect(screen.getByRole('button', { name: /^Limits and money/ })).toHaveTextContent('Limits and moneynot saved')
  // (said to a screen reader as the row's state, not as part of its name)
  expect(screen.getByRole('button', { name: /^Limits and money/ })).toHaveAccessibleName('Limits and money')
  expect(screen.getByRole('button', { name: /^Limits and money/ })).toHaveAccessibleDescription('not saved')
  expect(screen.getByRole('button', { name: /^Notifications/ })).toHaveTextContent('not saved')
  expect(screen.getByRole('button', { name: /^When you’re asked/ })).not.toHaveTextContent('not saved')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledTimes(1)
  expect(onSave).toHaveBeenCalledWith({ notify_desktop: true })
  // The project as saved comes back: that section's mark goes, its line says so; the other's change is still there.
  rerender(<ProjectSettings {...base} project={{ ...project, notify_desktop: true }} onSave={onSave} />)
  expect(screen.getByRole('button', { name: /^Notifications/ })).not.toHaveTextContent('not saved')
  expect(screen.getByRole('button', { name: /^Limits and money/ })).toHaveTextContent('not saved')
  await choose(/^Limits and money/)
  expect(screen.getByLabelText('Stop the work on a message over this many tokens')).toHaveValue('5000')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ turn_token_limit: 5000 })
})

test('a value that cannot be sent is marked as not saved, and keeps only its own section from saving', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^Limits and money/)
  await userEvent.type(screen.getByLabelText('At most this many agents at work in this project'), 'lots')
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  expect(screen.getByRole('button', { name: /^Limits and money/ })).toHaveTextContent('not saved')
  await choose(/^Memory/)
  await userEvent.click(screen.getByLabelText(/^Note what the work found, by itself/))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ auto_notes: true })
})

test('the list and then the fields are reached in turn by the keyboard, each “why” on the way', async () => {
  render(<ProjectSettings {...base} onSave={vi.fn()} />)
  for (const row of rows()) {
    await userEvent.tab()
    expect(row).toHaveFocus()
  }
  // (a field's ⓘ is reached before the field)
  await userEvent.tab()
  expect(screen.getAllByRole('button', { name: 'About this' })[0]).toHaveFocus()
  await userEvent.tab()
  expect(screen.getByLabelText('Who changes the files')).toHaveFocus()
  // A section is chosen from the keyboard too.
  // (the field's ⓘ, then the last row: 0.1.11, This folder is the Project page)
  for (let i = 0; i < 2; i++) await userEvent.tab({ shift: true })
  expect(rows()[5]).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(screen.getByLabelText(/^Show a desktop notification/)).toBeInTheDocument()
})

test('a section whose Save is refused keeps what was said: it is not shown under another one chosen meanwhile', async () => {
  let refuse: (reason: unknown) => void = () => {}
  const onSave = vi.fn(() => new Promise<void>((_, reject) => (refuse = reject)))
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^Memory/)
  await userEvent.click(screen.getByLabelText(/^Note what the work found, by itself/))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  await choose(/^Limits and money/)
  refuse({ detail: 'no fast model in the team guide' })
  await screen.findByLabelText('Stop the work on a message over this many tokens')
  await new Promise(resolve => setTimeout(resolve, 0))
  expect(screen.queryByRole('alert')).toBeNull()
  await choose(/^Memory/)
  expect(screen.getByRole('alert')).toHaveTextContent('no fast model in the team guide')
})

test('a section saved says so beside its Save, until it is changed again', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { rerender } = render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^Memory/)
  expect(screen.getByRole('status')).toHaveTextContent('')
  await userEvent.click(screen.getByLabelText(/^Note what the work found, by itself/))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  // The project as saved comes back.
  rerender(<ProjectSettings {...base} project={{ ...project, auto_notes: true }} onSave={onSave} />)
  expect(screen.getByRole('status')).toHaveTextContent('Saved')
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  await userEvent.click(screen.getByLabelText(/^Note what the work found, by itself/))
  // (Changed again: the status line says what, the bar's Save is back.)
  expect(screen.getByRole('status')).toHaveTextContent('1 change not saved: Note what the work found, by itself')
  expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
})

test('follow-up tasks after each turn are on by default, say what they cost, and come from the tier chosen', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^How agents work/)
  const box = screen.getByRole('checkbox', { name: /^Suggest follow-up tasks after each turn/ })
  expect(box).toBeChecked()
  expect(box.closest('label')).toHaveTextContent('The Scout looks for what is left after each turn that did something')
  await userEvent.selectOptions(screen.getByLabelText('Follow-up tasks from'), 'balanced')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ suggest_tier: 'balanced' })
  await userEvent.click(box)
  expect(screen.queryByLabelText('Follow-up tasks from')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith(expect.objectContaining({ suggest_tasks: false }))
})

test('the day’s summary is sent at a time set here; emptied, it is not sent any more', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { unmount } = render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^Notifications/)
  const at = screen.getByLabelText('Send the day’s summary at')
  expect(at).toHaveValue('')
  await userEvent.type(at, '18:30')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ day_note_at: '18:30' })
  unmount()
  render(<ProjectSettings {...base} project={{ ...project, day_note_at: '18:30' }} onSave={onSave} />)
  await choose(/^Notifications/)
  await userEvent.clear(screen.getByLabelText('Send the day’s summary at'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ day_note_at: null })
})

test('the first save that puts settings into the folder’s .koloni/ says so, once', async () => {
  // (As the store does: the project as saved comes back - and now .koloni/settings.json is there.)
  const kept = { ...project, koloni: { ...project.koloni, settings_kept: true } }
  const onSave = vi
    .fn()
    .mockImplementation(async (values: Partial<Project>) =>
      rerender(<ProjectSettings {...base} project={{ ...kept, ...values }} onSave={onSave} />),
    )
  const { rerender } = render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^Memory and web/)
  await userEvent.selectOptions(screen.getByLabelText('Otherwise search with'), 'cli')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(screen.getByRole('status')).toHaveTextContent(/^Saved in \.koloni\/ in this folder \(kept in git\)$/)
  // Once: kept there already, a save is only saved.
  await userEvent.selectOptions(screen.getByLabelText('Otherwise search with'), 'builtin')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(screen.getByRole('status')).toHaveTextContent(/^Saved$/)
})

test('who changes the files is every chat’s, three ways, each said behind ⓘ; sent only when changed (K-devret, tek-ev)', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^How agents work/)
  expect(screen.getByText('Every chat of this project follows these, the ones made before too.')).toBeInTheDocument()
  const work = screen.getByLabelText('Who changes the files')
  expect(work).toHaveValue('delegates')
  expect(
    screen.getByText(
      /^Orchestrator delegates the work: The Orchestrator plans, asks and checks; sub-agents change the files\. Orchestrator decides: A small change/,
    ),
  ).not.toBeVisible()
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  await userEvent.selectOptions(work, 'Orchestrator decides')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ lead_work: 'decides' })
})

test('who answers while you are away is every chat’s, said in sight to use your plan on a CLI; sent only when changed (K-cli-vekil, tek-ev)', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When you’re asked/)
  const away = screen.getByLabelText('When you’re away')
  expect(away).toHaveValue('waits')
  // (its why: the minutes, and at once while you're away - ☾ Away on a chat's line)
  expect(document.body).toHaveTextContent(
    /Once a card has waited this many minutes - at once while you’re away \(☾ Away on a chat’s line\)/,
  )
  expect(screen.queryByText('An Orchestrator on a CLI uses one request of your plan for each answer.')).toBeNull()
  await userEvent.selectOptions(away, 'The Orchestrator answers what it safely can')
  const plan = screen.getByText('An Orchestrator on a CLI uses one request of your plan for each answer.')
  expect(plan).toBeVisible()
  expect(plan.closest('.hint')).toBeNull()
  await userEvent.clear(screen.getByLabelText('Minutes before the Orchestrator answers'))
  await userEvent.type(screen.getByLabelText('Minutes before the Orchestrator answers'), '5000')
  expect(screen.getByText('0 (at once) to 1440 minutes.')).toBeInTheDocument()
  await userEvent.clear(screen.getByLabelText('Minutes before the Orchestrator answers'))
  await userEvent.type(screen.getByLabelText('Minutes before the Orchestrator answers'), '30')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ when_away: 'lead', away_minutes: 30 })
})

test('§8: under the judge, its box for your words - closed until its measurement, ticked and closable where Check what I said first was on', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const label = 'It also lets a delete or a push run when a line you saved names it'
  const { unmount } = render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When you’re asked/)
  expect(screen.queryByLabelText('A harmful-looking command at Full auto')).toBeNull()
  const unmeasured = screen.getByRole('checkbox', { name: `${label} (after its measurement)` })
  expect(unmeasured).not.toBeChecked()
  expect(unmeasured).toBeDisabled()
  unmount()
  render(
    <ProjectSettings {...base} project={{ ...project, full_auto_check: 'judge', judge_words: true }} onSave={onSave} />,
  )
  await choose(/^When you’re asked/)
  const words = screen.getByRole('checkbox', { name: label })
  expect(words).toBeChecked()
  await userEvent.click(words)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ judge_words: false })
})

test('Full auto’s judge is on as a project comes, says what it costs, and only its change is sent', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When you’re asked/)
  const judge = screen.getByRole('checkbox', { name: /^Full auto’s judge/ })
  expect(judge).toBeChecked()
  expect(judge.closest('label')).toHaveTextContent(
    'A small model looks at each command the list does not stop. One request of your Judge model (Settings › The app › Agents) for each such command, on your plan or your bill.',
  )
  await userEvent.click(judge)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ full_auto_judge: false })
})

test('a command the judge finds risky is refused until you choose Ask me; the choice waits while the judge is off', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When you’re asked/)
  const risky = screen.getByRole('combobox', { name: 'When the judge finds a command risky' })
  expect(risky).toHaveValue('refuse')
  expect(
    within(risky)
      .getAllByRole('option')
      .map(o => o.textContent),
  ).toEqual(['Refuse and go on', 'Ask me'])
  const judge = screen.getByRole('checkbox', { name: /^Full auto’s judge/ })
  await userEvent.click(judge)
  expect(risky).toBeDisabled()
  await userEvent.click(judge)
  expect(risky).toBeEnabled()
  await userEvent.selectOptions(risky, 'ask')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ judge_risky: 'ask' })
})

test('disposable deletes are off until you allow them, and sent only when changed', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When you’re asked/)
  const allow = screen.getByRole('checkbox', { name: /^Agents may delete what is disposable without asking/ })
  expect(allow).not.toBeChecked()
  expect(allow.closest('label')).toHaveTextContent(
    'clean worktrees and merged branches you no longer use, build and cache folders',
  )
  await userEvent.click(allow)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ disposable_deletes: true })
})

// --- 22c: another project's memory --------------------------------------------------------------

test('101: the planted test key is on by default under Commands, says what it does not catch, and is sent only when changed', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  vi.spyOn(api, 'get').mockImplementation(
    async path => (path.endsWith('/sites') ? [] : { paths: [], more: 0, partial: false }) as never,
  )
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When you’re asked/)
  const box = screen.getByRole('checkbox', { name: /^Planted test key \(canary\)/ })
  expect(box).toBeChecked()
  expect(box).toHaveAccessibleName(
    /A command, web request, browser or MCP call that would send it out is refused and the work stops/,
  )
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  await userEvent.click(box)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  // (0.1.11: where commands run is the Project page's, and no longer sent with it)
  expect(onSave).toHaveBeenLastCalledWith({ canary: false })
})

test('After a change names the test command you set for a part, then what KOLONİ saved for another folder', async () => {
  vi.spyOn(api, 'get').mockImplementation(
    async path =>
      (path === '/compaction'
        ? { compact_at: 75 }
        : path.endsWith('/sites')
          ? []
          : path.endsWith('/pull-request')
            ? { why_not: null }
            : { paths: [], more: 0, partial: false }) as never,
  )
  const saved = (command: string) => ({ command, from: 'guess', at: '2026-11-22T16:00:00' })
  // (the root part set to no test; web's save is not run - yours is; a dot folder keeps its dot)
  const parts = {
    ...project,
    test_commands: { './': '', 'web/': 'npm test', '.tools/': 'make check' },
    tests_found: { '.': saved('python -m pytest -q'), WEB: saved('npm run all') },
  }
  render(<ProjectSettings {...base} project={parts} onSave={vi.fn()} />)
  await choose(/^When the work is done/)
  expect(screen.getByLabelText('After a change')).toHaveAccessibleDescription(
    /^Runs npm test in web\/, make check in \.tools\/, python -m pytest -q in \.\/ \(found by KOLONİ\), related tests first/,
  )
})

test('After a change names a command the Orchestrator named as its, and its word that there are no tests', async () => {
  vi.spyOn(api, 'get').mockImplementation(
    async path =>
      (path === '/compaction'
        ? { compact_at: 75 }
        : path.endsWith('/sites')
          ? []
          : path.endsWith('/pull-request')
            ? { why_not: null }
            : { paths: [], more: 0, partial: false }) as never,
  )
  const named = (command: string) => ({ command, from: 'orchestrator', at: '2026-11-29T10:00:00' })
  const { unmount } = render(
    <ProjectSettings {...base} project={{ ...project, tests_found: { '.': named('make test') } }} onSave={vi.fn()} />,
  )
  await choose(/^When the work is done/)
  expect(screen.getByLabelText('After a change')).toHaveAccessibleDescription(
    /^Runs make test in \.\/ \(named by the Orchestrator\), related tests first/,
  )
  unmount()
  render(<ProjectSettings {...base} project={{ ...project, tests_found: { '.': named('') } }} onSave={vi.fn()} />)
  await choose(/^When the work is done/)
  expect(screen.getByLabelText('After a change')).toHaveAccessibleDescription(
    /^Runs no tests: the Orchestrator says the project has none \(Forget it, on the Project page, takes that back\); a change over/,
  )
  expect(screen.getByLabelText('After a change')).not.toHaveAccessibleDescription(/related tests|whole suite|waits/)
})

test('Fix rounds: 1 to 10 beside After a change, saved as fix_rounds', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  vi.spyOn(api, 'get').mockImplementation(
    async path =>
      (path === '/compaction'
        ? { compact_at: 75 }
        : path.endsWith('/sites')
          ? []
          : path.endsWith('/pull-request')
            ? { why_not: null }
            : { paths: [], more: 0, partial: false }) as never,
  )
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When the work is done/)
  const box = screen.getByLabelText('Fix rounds')
  expect(box).toHaveValue('2')
  expect(
    within(box)
      .getAllByRole('option')
      .map(one => one.textContent),
  ).toEqual(['Until it passes', '1', '2', '3', '4', '5', '6', '7', '8', '9', '10'])
  expect(box).toHaveAccessibleDescription(/failing tests or the Reviewer’s blocking findings go back/)
  await userEvent.selectOptions(box, '10')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ fix_rounds: 10 })
})

test('k-canli-016: Fix rounds Until it passes - a project’s null - is chosen and saved as "until"', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  vi.spyOn(api, 'get').mockImplementation(
    async path =>
      (path === '/compaction'
        ? { compact_at: 75 }
        : path.endsWith('/sites')
          ? []
          : path.endsWith('/pull-request')
            ? { why_not: null }
            : { paths: [], more: 0, partial: false }) as never,
  )
  const { unmount } = render(
    <ProjectSettings {...base} project={{ ...base.project, fix_rounds: null }} onSave={onSave} />,
  )
  await choose(/^When the work is done/)
  expect(screen.getByLabelText('Fix rounds')).toHaveValue('until')
  expect(screen.getByLabelText('After a change')).toHaveAccessibleDescription(
    expect.stringMatching(
      /Failing work goes back until it passes, while each round makes progress, then to a stronger model\.$/,
    ),
  )
  unmount()
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When the work is done/)
  await userEvent.selectOptions(screen.getByLabelText('Fix rounds'), 'until')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ fix_rounds: 'until' })
})

test('Check by kind of work: on by default but Pages and A test for the change; unticking Slides saves check_kinds.slides false (S5a, 0.1.10)', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  vi.spyOn(api, 'get').mockImplementation(
    async path =>
      (path === '/compaction'
        ? { compact_at: 75 }
        : path.endsWith('/sites')
          ? []
          : path.endsWith('/pull-request')
            ? { why_not: null }
            : { paths: [], more: 0, partial: false }) as never,
  )
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When the work is done/)
  const group = screen.getByRole('group', { name: 'Check by kind of work' })
  expect(
    within(group)
      .getAllByRole('checkbox')
      .map(box => (box as HTMLInputElement).checked),
  ).toEqual([true, true, true, true, false, true, true, true, false])
  expect(
    within(group)
      .getAllByRole('checkbox')
      .map(box => box.closest('label')?.textContent?.trim()),
  ).toEqual([
    'Documents',
    'Slides',
    'Diagrams',
    'Data',
    'Pages',
    'Config',
    'Scripts',
    'Code style and types',
    'A test for the change',
  ])
  expect(group).toHaveAccessibleDescription(/without a model/)
  await userEvent.click(within(group).getByRole('checkbox', { name: 'Slides' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ check_kinds: { slides: false } })
})

test('Check by kind of work: Pages and A test for the change, off unless ticked, save true; ticked, they show so (S5b, 0.1.10)', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  vi.spyOn(api, 'get').mockImplementation(
    async path =>
      (path === '/compaction'
        ? { compact_at: 75 }
        : path.endsWith('/sites')
          ? []
          : path.endsWith('/pull-request')
            ? { why_not: null }
            : { paths: [], more: 0, partial: false }) as never,
  )
  const { unmount } = render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When the work is done/)
  const group = screen.getByRole('group', { name: 'Check by kind of work' })
  expect(group).toHaveAccessibleDescription(/375, 768 and 1280 px/)
  expect(group).toHaveAccessibleDescription(/under Tests only too/)
  await userEvent.click(within(group).getByRole('checkbox', { name: 'Pages' }))
  await userEvent.click(within(group).getByRole('checkbox', { name: 'A test for the change' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ check_kinds: { ui: true, test: true } })
  unmount()
  render(<ProjectSettings {...base} project={{ ...project, check_kinds: { ui: true, test: true } }} onSave={onSave} />)
  await choose(/^When the work is done/)
  const again = screen.getByRole('group', { name: 'Check by kind of work' })
  expect(within(again).getByRole('checkbox', { name: 'Pages' })).toBeChecked()
  expect(within(again).getByRole('checkbox', { name: 'A test for the change' })).toBeChecked()
})

test('Check by kind of work: Config is on, said, and unticking it saves check_kinds.config false (0.1.7)', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  vi.spyOn(api, 'get').mockImplementation(
    async path =>
      (path === '/compaction'
        ? { compact_at: 75 }
        : path.endsWith('/sites')
          ? []
          : path.endsWith('/pull-request')
            ? { why_not: null }
            : { paths: [], more: 0, partial: false }) as never,
  )
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When the work is done/)
  const group = screen.getByRole('group', { name: 'Check by kind of work' })
  expect(group).toHaveAccessibleDescription(/JSON, YAML and TOML files that parse/)
  expect(within(group).getByRole('checkbox', { name: 'Config' })).toBeChecked()
  await userEvent.click(within(group).getByRole('checkbox', { name: 'Config' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ check_kinds: { config: false } })
})

test('Check by kind of work: Scripts is on, said, and unticking it saves check_kinds.scripts false (0.1.7)', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  vi.spyOn(api, 'get').mockImplementation(
    async path =>
      (path === '/compaction'
        ? { compact_at: 75 }
        : path.endsWith('/sites')
          ? []
          : path.endsWith('/pull-request')
            ? { why_not: null }
            : { paths: [], more: 0, partial: false }) as never,
  )
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When the work is done/)
  const group = screen.getByRole('group', { name: 'Check by kind of work' })
  expect(group).toHaveAccessibleDescription(
    /shell and PowerShell scripts that parse \(read by their own shell, never run\)/,
  )
  expect(within(group).getByRole('checkbox', { name: 'Scripts' })).toBeChecked()
  await userEvent.click(within(group).getByRole('checkbox', { name: 'Scripts' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ check_kinds: { scripts: false } })
})

test('Check by kind of work: Code style and types is on, said, and unticking it saves check_kinds.style false (0.1.7)', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  vi.spyOn(api, 'get').mockImplementation(
    async path =>
      (path === '/compaction'
        ? { compact_at: 75 }
        : path.endsWith('/sites')
          ? []
          : path.endsWith('/pull-request')
            ? { why_not: null }
            : { paths: [], more: 0, partial: false }) as never,
  )
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When the work is done/)
  const group = screen.getByRole('group', { name: 'Check by kind of work' })
  expect(group).toHaveAccessibleDescription(/ruff, eslint, tsc and mypy where it has them/)
  expect(within(group).getByRole('checkbox', { name: 'Code style and types' })).toBeChecked()
  await userEvent.click(within(group).getByRole('checkbox', { name: 'Code style and types' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ check_kinds: { style: false } })
})

test('the longest command is a whole number of minutes from 10 to 60, sent only when changed (0.1.8)', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ProjectSettings {...base} onSave={onSave} />)
  await choose(/^When you’re asked/)
  const box = screen.getByLabelText('Longest command (minutes)')
  expect(box).toHaveValue('10')
  await userEvent.clear(box)
  await userEvent.type(box, '61')
  expect(screen.getByText('A whole number from 10 to 60.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).not.toHaveBeenCalled()
  await userEvent.clear(box)
  await userEvent.type(box, '30')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ longest_command: 30 })
})

test('§8: the box for your words works, unlocked, where the Judge model was measured', async () => {
  // (the Judge model measured; nothing else is served here)
  const get = vi
    .spyOn(api, 'get')
    .mockImplementation((path: string) =>
      path === '/judge' ? Promise.resolve({ now: { measured: true } }) : Promise.reject(new Error('not served')),
    )
  const label = 'It also lets a delete or a push run when a line you saved names it'
  render(<ProjectSettings {...base} project={{ ...project, judge_words: true }} onSave={vi.fn()} />)
  await choose(/^When you’re asked/)
  const words = await screen.findByRole('checkbox', { name: label })
  expect(words).toBeChecked()
  expect(words).toBeEnabled()
  get.mockRestore()
})
