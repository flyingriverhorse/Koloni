// Settings' When the work is done, Limits and money, Memory and web and Notifications (0.1.11: This project's sections
// until then; How agents work and When you’re asked: AppSections.test.tsx).
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { api } from '../api/client'
import { showExperimental } from '../test-fixtures'
import { renderApp } from './appHarness'

// (0.1.11: where commands run, the project map, its tests and git, what a new chat starts with, whose memory recall
// also looks in, Continue's steps, what runs without asking and the folder's own notes are the Project page's:
// ProjectPage.test.tsx.)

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
  const { unmount } = renderApp(onSave)
  await choose(/^When the work is done/)
  expect(screen.queryByLabelText('Test before adding')).toBeNull()
  const said = screen.getByText(
    /^Before its work is added, the tests the sub-agent wrote or changed run in its working copy - only those/,
  )
  expect(said).toHaveTextContent(
    /none written: no test before adding, and the card says so\. Every test runs when the Orchestrator calls run_checks\./,
  )
  expect(said).toHaveTextContent(
    /run as every test line is: your command \(set on the map\) and your CI’s approved lines at every level; one the Orchestrator named through Full auto’s judge at Full auto, on its own card below it, and while you are away only where it is ordinary work - where one is held, the card says why\./,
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
  renderApp(onSave, { git_commit: true })
  await choose(/^When the work is done/)
  expect(screen.getByLabelText(/^Save each sub-agent’s work as a git commit/)).toBeChecked()
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
})

test('0.2.0: After a change is gone - When the work is done holds the note and the commit; the moved rows are in their new sections', async () => {
  renderApp(vi.fn())
  await choose(/^When the work is done/)
  expect(screen.queryByLabelText('After a change')).toBeNull()
  expect(screen.queryByRole('group', { name: 'Check by kind of work' })).toBeNull()
  expect(screen.queryByLabelText('KOLONİ’s test runs at once')).toBeNull()
  expect(screen.queryByRole('button', { name: /^More ·/ })).toBeNull()
  expect(screen.getByLabelText(/^Save each sub-agent’s work as a git commit/)).toBeInTheDocument()
  await choose(/^How agents work/)
  expect(screen.getByRole('group', { name: 'Check by kind of work' })).toBeInTheDocument()
  await choose(/^Limits and money/)
  expect(screen.getByLabelText('KOLONİ’s test runs at once')).toBeInTheDocument()
  expect(screen.getByLabelText('Test processes per run')).toBeInTheDocument()
})

test('0.1.14: Then a stronger model is gone - When the work is done has no such box', async () => {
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
  renderApp(vi.fn())
  await choose(/^When the work is done/)
  expect(screen.queryByLabelText('Fix rounds')).toBeNull() // (0.2.0: gone with the end check)
  expect(screen.queryByRole('checkbox', { name: /stronger model/ })).toBeNull()
})

test('the old Finish only when the tests pass switch is gone', async () => {
  renderApp(vi.fn())
  await choose(/^When the work is done/)
  expect(screen.queryByRole('checkbox', { name: /Finish only when the tests pass/ })).toBeNull()
})

test('where a search goes is set here, and only what was changed is sent', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { unmount } = renderApp(onSave)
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
  renderApp(onSave, { search_url: 'http://localhost:8888', search_order: 'cli' })
  await choose(/^Memory and web/)
  expect(screen.getByLabelText('Search address (SearXNG)')).toHaveValue('http://localhost:8888')
  await userEvent.clear(screen.getByLabelText('Search address (SearXNG)'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ search_url: '' })
})

test('agy searches only where the box is ticked, which says why it is a risk; it is sent only when changed', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  // (0.1.8: agy is experimental - offered with experimental CLIs shown, or where already ticked.)
  const hidden = renderApp(onSave)
  await choose(/^Memory and web/)
  expect(screen.queryByLabelText(/^Let agy search too/)).not.toBeInTheDocument()
  hidden.unmount()
  showExperimental()
  const { unmount } = renderApp(onSave)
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
  renderApp(onSave, { search_agy: true })
  await choose(/^Memory and web/)
  expect(screen.getByLabelText(/^Let agy search too/)).toBeChecked()
  // Left as it is, nothing is sent: there is nothing to save.
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  expect(onSave).not.toHaveBeenCalled()
})

test('the desktop notification is set here, and sent only when changed', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { unmount } = renderApp(onSave)
  await choose(/^Notifications/)
  const desktop = screen.getByLabelText(/^Show a desktop notification/)
  expect(desktop).not.toBeChecked()
  await userEvent.click(desktop)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ notify_desktop: true })
  unmount()
  // What is set is shown, and taking the box off is sent as that.
  onSave.mockClear()
  renderApp(onSave, { notify_desktop: true })
  await choose(/^Notifications/)
  await userEvent.click(screen.getByLabelText(/^Show a desktop notification/))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ notify_desktop: false })
})

test('where the system shows no desktop notification the box is off and says so; one that is on can be taken off', async () => {
  const { unmount } = renderApp(vi.fn(), {}, { desktopAvailable: false })
  await choose(/^Notifications/)
  expect(screen.getByLabelText(/^Show a desktop notification/)).toBeDisabled()
  // (said under the box and, since 0.1.14 with no summary sentence after it, as the part's whole line)
  expect(screen.getAllByText('A desktop notification is not available on this system.')).toHaveLength(2)
  unmount()
  const onSave = vi.fn().mockResolvedValue(undefined)
  renderApp(onSave, { notify_desktop: true }, { desktopAvailable: false })
  await choose(/^Notifications/)
  await userEvent.click(screen.getByLabelText(/^Show a desktop notification/))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ notify_desktop: false })
})

test('a limit on a turn’s tokens is set and taken away here, says what it cannot count, and takes nothing but a whole number', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { unmount } = renderApp(onSave)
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
  renderApp(onSave, { turn_token_limit: 200000 })
  await choose(/^Limits and money/)
  expect(screen.getByLabelText('Stop the work on a message over this many tokens')).toHaveValue('200000')
  // Left as it is, nothing is sent: there is nothing to save.
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  await userEvent.clear(screen.getByLabelText('Stop the work on a message over this many tokens'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ turn_token_limit: null })
})

test('a successful save keeps the page open, with what another section has not saved yet', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  renderApp(onSave)
  await choose(/^Memory/)
  await userEvent.selectOptions(screen.getByLabelText('Otherwise search with'), 'cli')
  await choose(/^Limits and money/)
  await userEvent.type(screen.getByLabelText('Stop the work on a message over this many tokens'), '5000')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ turn_token_limit: 5000 })
  expect(screen.getByRole('form', { name: 'Limits and money' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /^Memory/ })).toHaveTextContent('not saved')
  await choose(/^Memory/)
  expect(screen.getByLabelText('Otherwise search with')).toHaveValue('cli')
})

// --- slice 35: a page of sections -------------------------------------------------------------

const rows = () => screen.getAllByRole('button').filter(button => button.classList.contains('conv-row'))

test('the list is Settings’ sections, in their order - one list, no levels (0.1.11) - by name, in a navigable list', () => {
  renderApp(vi.fn())
  expect(screen.getByRole('navigation', { name: 'Settings sections' })).toBeInTheDocument()
  expect(rows().map(row => row.textContent)).toEqual([
    'How agents work',
    'When you’re asked',
    'When the work is done',
    'Limits and money',
    'Memory and web',
    'Notifications',
    'Voice',
    'Your data',
  ])
  // It opens on the first.
  expect(rows()[0]).toHaveAttribute('aria-current', 'true')
})

test('a chosen section alone is shown, each field under its label as before', async () => {
  renderApp(vi.fn())
  // (How agents work and When you’re asked: AppSections.test.tsx; Continue's steps: the Project page)
  const fields: [RegExp, (string | RegExp)[]][] = [
    [/^When the work is done/, [/^Save each sub-agent’s work as a git commit/]],
    [/^Memory and web/, ['Search address (SearXNG)', 'Otherwise search with']],
    [/^Notifications/, [/^Show a desktop notification/]],
    [
      /^Limits and money/,
      [
        'At most this many agents at work',
        'Agents at the same time',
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
  renderApp(onSave)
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
  expect(screen.getByRole('button', { name: /^When the work is done/ })).not.toHaveTextContent('not saved')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledTimes(1)
  expect(onSave).toHaveBeenCalledWith({ notify_desktop: true })
  // The settings as saved come back: that section's mark goes, its line says so; the other's change is still there.
  expect(screen.getByRole('button', { name: /^Notifications/ })).not.toHaveTextContent('not saved')
  expect(screen.getByRole('button', { name: /^Limits and money/ })).toHaveTextContent('not saved')
  await choose(/^Limits and money/)
  expect(screen.getByLabelText('Stop the work on a message over this many tokens')).toHaveValue('5000')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ turn_token_limit: 5000 })
})

test('a value that cannot be sent is marked as not saved, and keeps only its own section from saving', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  renderApp(onSave)
  await choose(/^Limits and money/)
  await userEvent.type(screen.getByLabelText('At most this many agents at work'), 'lots')
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  expect(screen.getByRole('button', { name: /^Limits and money/ })).toHaveTextContent('not saved')
  await choose(/^Memory/)
  await userEvent.selectOptions(screen.getByLabelText('Otherwise search with'), 'cli')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ search_order: 'cli' })
})

test('the list and then the fields are reached in turn by the keyboard, each “why” on the way', async () => {
  renderApp(vi.fn(), {}, { section: 'checks' })
  for (const row of rows()) {
    await userEvent.tab()
    expect(row).toHaveFocus()
  }
  // (0.2.0: the section's first field is the commit's box)
  await userEvent.tab()
  expect(screen.getByLabelText(/^Save each sub-agent’s work as a git commit/)).toHaveFocus()
  // A section is chosen from the keyboard too.
  // (the last row and back to Notifications)
  for (let i = 0; i < 3; i++) await userEvent.tab({ shift: true })
  expect(rows()[5]).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(screen.getByLabelText(/^Show a desktop notification/)).toBeInTheDocument()
})

test('a section whose Save is refused keeps what was said: it is not shown under another one chosen meanwhile', async () => {
  let refuse: (reason: unknown) => void = () => {}
  const onSave = vi.fn(() => new Promise<void>((_, reject) => (refuse = reject)))
  renderApp(onSave)
  await choose(/^Memory/)
  await userEvent.selectOptions(screen.getByLabelText('Otherwise search with'), 'cli')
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
  renderApp(onSave)
  await choose(/^Memory/)
  expect(screen.getByRole('status')).toHaveTextContent('')
  await userEvent.selectOptions(screen.getByLabelText('Otherwise search with'), 'cli')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  // (The settings as saved come back: the store holds the PATCH's answer.)
  expect(screen.getByRole('status')).toHaveTextContent('Saved')
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  await userEvent.selectOptions(screen.getByLabelText('Otherwise search with'), 'builtin')
  // (Changed again: the status line says what, the bar's Save is back.)
  expect(screen.getByRole('status')).toHaveTextContent('1 change not saved: Otherwise search with')
  expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
})

test('Notifications has no day’s summary time any more (0.1.14)', async () => {
  renderApp(vi.fn(), { notify_desktop: true })
  await choose(/^Notifications/)
  expect(screen.queryByLabelText('Send the day’s summary at')).toBeNull()
})

test('Check by kind of work: on by default but Pages; unticking Documents saves check_kinds.docs false (S5a, 0.1.10; no Slides, Diagrams, Data or A test for the change since 0.1.14)', async () => {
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
  renderApp(onSave)
  await choose(/^How agents work/) // (its More since 0.2.0)
  const group = screen.getByRole('group', { name: 'Check by kind of work' })
  expect(
    within(group)
      .getAllByRole('checkbox')
      .map(box => (box as HTMLInputElement).checked),
  ).toEqual([true, false, true, true, true])
  expect(
    within(group)
      .getAllByRole('checkbox')
      .map(box => box.closest('label')?.textContent?.trim()),
  ).toEqual(['Documents', 'Pages', 'Config', 'Scripts', 'Code style and types'])
  expect(group).toHaveAccessibleDescription(/without a model/)
  await userEvent.click(within(group).getByRole('checkbox', { name: 'Documents' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ check_kinds: { docs: false } })
})

test('Check by kind of work: Pages, off unless ticked, saves true; ticked, it shows so - and a saved A test for the change (gone in 0.1.14) shows no box (S5b, 0.1.10)', async () => {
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
  const { unmount } = renderApp(onSave)
  await choose(/^How agents work/) // (its More since 0.2.0)
  const group = screen.getByRole('group', { name: 'Check by kind of work' })
  expect(group).toHaveAccessibleDescription(/375, 768 and 1280 px/)
  await userEvent.click(within(group).getByRole('checkbox', { name: 'Pages' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ check_kinds: { ui: true } })
  unmount()
  renderApp(onSave, { check_kinds: { ui: true, test: true } })
  await choose(/^How agents work/) // (its More since 0.2.0)
  const again = screen.getByRole('group', { name: 'Check by kind of work' })
  expect(within(again).getByRole('checkbox', { name: 'Pages' })).toBeChecked()
  expect(within(again).queryByRole('checkbox', { name: 'A test for the change' })).toBeNull()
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
  renderApp(onSave)
  await choose(/^How agents work/) // (its More since 0.2.0)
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
  renderApp(onSave)
  await choose(/^How agents work/) // (its More since 0.2.0)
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
  renderApp(onSave)
  await choose(/^How agents work/) // (its More since 0.2.0)
  const group = screen.getByRole('group', { name: 'Check by kind of work' })
  expect(group).toHaveAccessibleDescription(/ruff, eslint, tsc and mypy where it has them/)
  expect(within(group).getByRole('checkbox', { name: 'Code style and types' })).toBeChecked()
  await userEvent.click(within(group).getByRole('checkbox', { name: 'Code style and types' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ check_kinds: { style: false } })
})
