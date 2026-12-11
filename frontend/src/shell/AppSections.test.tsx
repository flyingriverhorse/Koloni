import { act, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { AppSettings, Project } from '../api/types'
import { useSettings } from '../state/settings'
import { appSettings } from '../test-fixtures'
import { APP_ROWS, renderApp as renderSections } from './appHarness'
import { type Saved } from './AppSections'

/** Settings' sections (0.1.11: one list, every project's and chat's), as Settings shows them: `onSave` hears what each
 *  Save sends to `PATCH /api/settings`. `projectId`: the open chat's folder (its slash commands); null, a chat with no
 *  folder. */
function renderApp(
  onSave = vi.fn(),
  over: Partial<AppSettings> = {},
  projectId: string | null = 'p',
  more?: { section: Saved; n: number },
) {
  const project = projectId ? ({ id: projectId, tests_found: {}, test_commands: {} } as unknown as Project) : null
  return renderSections(onSave, over, { project, more })
}

/** A section chosen, its More open: every field of it in sight. */
async function choose(name: RegExp) {
  await userEvent.click(screen.getByRole('button', { name }))
  for (const more of Array.from(document.querySelectorAll<HTMLElement>('.set-more-button[aria-expanded="false"]')))
    await userEvent.click(more)
}

test('secret files are hidden from commands unless turned off, said where that is so; sent only when changed', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  renderApp(onSave)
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

test('follow-up tasks after each turn are on by default, say what they cost, and come from the tier chosen', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  renderApp(onSave)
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

test('who changes the files is every chat’s, three ways, each said behind ⓘ; sent only when changed (K-devret, tek-ev)', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  renderApp(onSave)
  await choose(/^How agents work/)
  expect(
    screen.getByText('Every chat follows these, the ones made before too - except A new chat starts with, below.'),
  ).toBeInTheDocument()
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
  renderApp(onSave, { when_away: 'waits', away_minutes: 10 })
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
  const { unmount } = renderApp(onSave)
  await choose(/^When you’re asked/)
  expect(screen.queryByLabelText('A harmful-looking command at Full auto')).toBeNull()
  const unmeasured = screen.getByRole('checkbox', { name: `${label} (after its measurement)` })
  expect(unmeasured).not.toBeChecked()
  expect(unmeasured).toBeDisabled()
  unmount()
  renderApp(onSave, { full_auto_check: 'judge', judge_words: true })
  await choose(/^When you’re asked/)
  const words = screen.getByRole('checkbox', { name: label })
  expect(words).toBeChecked()
  await userEvent.click(words)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ judge_words: false })
})

test('Full auto’s judge is on as a project comes, says what it costs, and only its change is sent', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  renderApp(onSave)
  await choose(/^When you’re asked/)
  const judge = screen.getByRole('checkbox', { name: /^Full auto’s judge/ })
  expect(judge).toBeChecked()
  expect(judge.closest('label')).toHaveTextContent(
    'A small model looks at each command the list does not stop. One request of your Judge model (below) for each such command, on your plan or your bill.',
  )
  await userEvent.click(judge)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ full_auto_judge: false })
})

test('a command the judge finds risky is refused until you choose Ask me - a choice under More, Refuse and go on the default (0.1.13); it waits while the judge is off', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  renderApp(onSave)
  // (0.1.11: under When you’re asked's More, folded until it is opened)
  await userEvent.click(screen.getByRole('button', { name: /^When you’re asked/ }))
  expect(screen.getByLabelText('When the judge finds a command risky')).not.toBeVisible()
  await choose(/^When you’re asked/)
  const risky = screen.getByRole('combobox', { name: 'When the judge finds a command risky' })
  expect(risky).toHaveValue('refuse')
  expect(cellOf('When the judge finds a command risky')).toBe('the default')
  expect(
    within(risky)
      .getAllByRole('option')
      .map(o => o.textContent),
  ).toEqual(['Refuse and go on', 'Ask me'])
  // (Under More, away from the judge's switch: its help says it holds only while the judge is on)
  const about = within(risky.closest('.set-row') as HTMLElement).getByRole('button', { name: 'About this' })
  expect(about).toHaveAccessibleDescription(
    /^Only while Full auto’s judge is on \(above\)\. Refuse and go on \(the default since 0\.1\.13/,
  )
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
  renderApp(onSave)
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

test('101: the planted test key is on by default under Commands, says what it does not catch, and is sent only when changed', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  vi.spyOn(api, 'get').mockImplementation(
    async path => (path.endsWith('/sites') ? [] : { paths: [], more: 0, partial: false }) as never,
  )
  renderApp(onSave)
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

test('the longest command is empty for no limit, the default, or 1 to 1440 minutes; 0 and 1441 are refused (0.1.11)', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { unmount } = renderApp(onSave)
  await choose(/^When you’re asked/)
  const box = screen.getByLabelText('Longest command (minutes)')
  expect(box).toHaveValue('')
  expect(box).toHaveAttribute('placeholder', 'No limit')
  for (const wrong of ['0', '1441', '2.5']) {
    await userEvent.clear(box)
    await userEvent.type(box, wrong)
    expect(screen.getByText('Empty for no limit, or a whole number from 1 to 1440.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Save' }))
    expect(onSave).not.toHaveBeenCalled()
  }
  await userEvent.clear(box)
  await userEvent.type(box, '1440')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ longest_command: 1440 })
  unmount()
  // A limit set is taken away by emptying the box: 0, no limit, is sent.
  renderApp(onSave, { longest_command: 30 })
  await choose(/^When you’re asked/)
  const set = screen.getByLabelText('Longest command (minutes)')
  expect(set).toHaveValue('30')
  await userEvent.clear(set)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ longest_command: 0 })
})

test('§8: the box for your words works, unlocked, where the Judge model was measured', async () => {
  // (the Judge model measured; nothing else is served here)
  const get = vi
    .spyOn(api, 'get')
    .mockImplementation((path: string) =>
      path === '/judge' ? Promise.resolve({ now: { measured: true } }) : Promise.reject(new Error('not served')),
    )
  const label = 'It also lets a delete or a push run when a line you saved names it'
  renderApp(vi.fn(), { judge_words: true })
  await choose(/^When you’re asked/)
  const words = await screen.findByRole('checkbox', { name: label })
  expect(words).toBeChecked()
  expect(words).toBeEnabled()
  get.mockRestore()
})

test('a field changed elsewhere (the level menu, a card, another page) shows its new value unless typed in: a Save never sends an old one back', async () => {
  const onSave = vi.fn()
  renderApp(onSave)
  await choose(/^When you’re asked/)
  const judge = screen.getByRole('checkbox', { name: /^Full auto’s judge/ })
  const allow = screen.getByRole('checkbox', { name: /^Agents may delete what is disposable without asking/ })
  // (the level menu turns the judge off; a card allows such deletes - each saved, every chat told)
  act(() => useSettings.setState({ settings: { ...appSettings, full_auto_judge: false, disposable_deletes: true } }))
  expect(judge).not.toBeChecked()
  expect(allow).toBeChecked()
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  // A field typed in keeps what was typed, and is the one change sent.
  await userEvent.clear(screen.getByLabelText('Longest command (minutes)'))
  await userEvent.type(screen.getByLabelText('Longest command (minutes)'), '30')
  act(() =>
    useSettings.setState({
      settings: { ...appSettings, full_auto_judge: false, disposable_deletes: true, canary: false },
    }),
  )
  expect(screen.getByLabelText('Longest command (minutes)')).toHaveValue('30')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ longest_command: 30 })
})

test('the sections say they are every chat’s; a plain chat lists no slash commands, a project’s chat does', async () => {
  const { unmount } = renderApp(vi.fn(), {}, null)
  await choose(/^How agents work/)
  // (its More: the four rows that were The app's Agents' - and no slash commands, with no folder to keep them for)
  expect(screen.getByRole('button', { name: /^More ·/ })).toHaveAccessibleName(
    'More · 4 settings, all at their defaults',
  )
  expect(screen.queryByRole('heading', { name: 'Slash commands' })).toBeNull()
  await choose(/^When you’re asked/)
  await userEvent.selectOptions(screen.getByLabelText('Opening a sub-agent'), 'never')
  expect(screen.getByText('Sub-agents open on their own, in every chat.')).toBeVisible()
  unmount()
  vi.spyOn(api, 'get').mockResolvedValue([] as never)
  renderApp(vi.fn())
  await userEvent.click(screen.getByRole('button', { name: /^How agents work/ }))
  expect(screen.getByRole('button', { name: /^More · 5 settings/ })).toBeInTheDocument()
})

test('a field of the four sections that were This project’s, changed elsewhere, shows its new value unless typed in: a Save never sends an old one back', async () => {
  const onSave = vi.fn()
  renderApp(onSave)
  const elsewhere = (over: Partial<AppSettings>) =>
    act(() => useSettings.setState({ settings: { ...useSettings.getState().settings!, ...over } }))
  // When the work is done: typed in After a change; Fix rounds, the commit and Pages are changed elsewhere.
  await choose(/^When the work is done/)
  await userEvent.selectOptions(screen.getByLabelText('After a change'), 'tests')
  elsewhere({ fix_rounds: 3, git_commit: true, after_change: 'nothing', check_kinds: { ui: true } })
  expect(screen.getByLabelText('After a change')).toHaveValue('tests')
  expect(screen.getByLabelText('Fix rounds')).toHaveValue('3')
  expect(screen.getByRole('checkbox', { name: /^Save each sub-agent’s work as a git commit/ })).toBeChecked()
  expect(screen.getByRole('checkbox', { name: 'Pages' })).toBeChecked()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ after_change: 'tests' })
  // Limits and money: typed in the budget; the token limit and the agents at work changed elsewhere.
  await choose(/^Limits and money/)
  await userEvent.type(screen.getByLabelText('Monthly budget'), '50')
  elsewhere({ turn_token_limit: 9000, max_agents: 4, monthly_budget: 20 })
  expect(screen.getByLabelText('Monthly budget')).toHaveValue('50')
  expect(screen.getByLabelText('Stop the work on a message over this many tokens')).toHaveValue('9000')
  expect(screen.getByLabelText('At most this many agents at work')).toHaveValue('4')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ monthly_budget: 50 })
  // Memory and web: typed in the address; noting by itself and the order changed elsewhere.
  await choose(/^Memory and web/)
  await userEvent.type(screen.getByLabelText('Search address (SearXNG)'), 'http://localhost:8888')
  elsewhere({ auto_notes: true, search_order: 'cli', search_url: 'http://other:1' })
  expect(screen.getByLabelText('Search address (SearXNG)')).toHaveValue('http://localhost:8888')
  expect(screen.getByLabelText(/^Note what the work found, by itself/)).toBeChecked()
  expect(screen.getByLabelText('Otherwise search with')).toHaveValue('cli')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ search_url: 'http://localhost:8888' })
  // Notifications: typed in the time; the desktop changed elsewhere.
  await choose(/^Notifications/)
  await userEvent.type(screen.getByLabelText('Send the day’s summary at'), '18:30')
  elsewhere({ notify_desktop: true, day_note_at: '07:00' })
  expect(screen.getByLabelText(/^Show a desktop notification/)).toBeChecked()
  expect(screen.getByLabelText('Send the day’s summary at')).toHaveValue('18:30')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ day_note_at: '18:30' })
})

test('Check by kind of work follows what is saved box by box: one ticked here stays, another changed elsewhere is taken and never sent back; ticked back, it follows again', async () => {
  const onSave = vi.fn()
  renderApp(onSave)
  await choose(/^When the work is done/)
  const box = (name: string) => screen.getByRole('checkbox', { name })
  const elsewhere = (kinds: Record<string, boolean>) =>
    act(() => useSettings.setState({ settings: { ...useSettings.getState().settings!, check_kinds: kinds } }))
  // Ticked and unticked again: as saved - a change made elsewhere is taken.
  await userEvent.click(box('Config'))
  await userEvent.click(box('Config'))
  elsewhere({ config: false })
  expect(box('Config')).not.toBeChecked()
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  // One ticked here, another changed elsewhere: the first stays as typed, the other is taken - and only the first sent.
  await userEvent.click(box('Pages'))
  elsewhere({ config: false, docs: false })
  expect(box('Pages')).toBeChecked()
  expect(box('Documents')).not.toBeChecked()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ check_kinds: { ui: true } })
  // Saved: Pages follows what is saved again.
  elsewhere({ config: false, docs: false, ui: false })
  expect(box('Pages')).not.toBeChecked()
})

test('one Save sends the section’s settings, then its rows kept by their own endpoints; one refused stops there, said, and the next Save sends only what is left (R12)', async () => {
  const onSave = vi.fn()
  vi.spyOn(api, 'get').mockImplementation(async (path: string) => (APP_ROWS[path] ?? []) as never)
  let refuse = true
  const put = vi.spyOn(api, 'put').mockImplementation(async (path: string, body: unknown) => {
    if (path === '/unattended' && refuse) throw new Error('the server is busy')
    return body as never
  })
  renderApp(onSave)
  await choose(/^Limits and money/)
  await vi.waitFor(() => expect(screen.getByLabelText('Stuck after this many minutes with no progress')).toBeEnabled())
  await userEvent.type(screen.getByLabelText('Stop the work on a message over this many tokens'), '5000')
  await userEvent.clear(screen.getByLabelText('Steps an agent may take'))
  await userEvent.type(screen.getByLabelText('Steps an agent may take'), '40')
  await userEvent.clear(screen.getByLabelText('Stuck after this many minutes with no progress'))
  await userEvent.type(screen.getByLabelText('Stuck after this many minutes with no progress'), '45')
  expect(screen.getByRole('status')).toHaveTextContent(
    '3 changes not saved: Tokens a message’s work may take, Stuck after this many minutes with no progress, Steps an agent may take',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  // The PATCH went, then the first row's own save - refused: said, and what was not reached is still there.
  expect(onSave).toHaveBeenCalledExactlyOnceWith({ turn_token_limit: 5000 })
  expect(await screen.findByRole('alert')).toHaveTextContent('the server is busy')
  expect(put).not.toHaveBeenCalledWith('/steps', expect.anything())
  expect(screen.getByRole('status')).toHaveTextContent(
    '2 changes not saved: Stuck after this many minutes with no progress, Steps an agent may take',
  )
  refuse = false
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  // Only what was left: no PATCH again, the token limit not sent back.
  expect(onSave).toHaveBeenCalledTimes(1)
  expect(put).toHaveBeenLastCalledWith('/steps', { max_steps: 40 })
  expect(put).toHaveBeenCalledWith('/unattended', { stuck_minutes: 45 })
  await vi.waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(/^Saved$/))
})

/** The cell of the row a field is on: where its value comes from, by its name. */
const cellOf = (label: string | RegExp) =>
  screen.getByLabelText(label).closest('.set-row, .set-line')!.querySelector('.cell')!.getAttribute('aria-label')
const said = () => document.querySelector('.set-said')!.textContent

/** The server as these tests need it: the Judge model asked now, measured or not; nothing else. */
function judgeServer(measured: boolean) {
  vi.spyOn(api, 'get').mockImplementation(async (path: string) =>
    path === '/judge'
      ? ({
          provider_id: null,
          model_id: null,
          now: { provider_id: 'x', model_id: 'm', measured },
          choices: [],
        } as never)
      : ([] as never),
  )
}

test('a section first reads itself in a sentence, made from its values as they stand; the save bar is there only while something is changed, and says what', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  renderApp(onSave, { when_away: 'waits', away_minutes: 10 })
  await choose(/^When you’re asked/)
  expect(said()).toMatch(/^At Full auto a small model .* one it finds risky is refused and its agent goes another way/)
  expect(said()).toContain('Every card waits for you, while you’re away too.')
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  await userEvent.selectOptions(screen.getByLabelText('When the judge finds a command risky'), 'ask')
  // The sentence changes with it, before anything is saved.
  expect(said()).toContain('one it finds risky waits for you on a card')
  expect(screen.getByText('1 change not saved: When the judge finds a command risky')).toBeInTheDocument()
  expect(cellOf('When the judge finds a command risky')).toBe('changed, not saved')
  expect(screen.getByRole('button', { name: /^When you’re asked/ })).toHaveAccessibleDescription('not saved')
  await userEvent.selectOptions(screen.getByLabelText('When you’re away'), 'lead')
  expect(
    screen.getByText('2 changes not saved: When the judge finds a command risky, When you’re away'),
  ).toBeInTheDocument()
  expect(said()).toContain('When a card has waited 10 minutes - at once while you’re away - the Orchestrator answers')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ judge_risky: 'ask', when_away: 'lead' })
  // Saved: the bar goes, what was saved stays said; the cells say yours.
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  expect(screen.getByRole('status')).toHaveTextContent('Saved')
  expect(cellOf('When the judge finds a command risky')).toBe('yours')
  // (a new KOLONİ's own is lead after 5 minutes: this one waits 10)
  expect(cellOf('When you’re away')).toBe('yours')
  expect(cellOf(/^Full auto’s judge/)).toBe('the default')
  // A value that cannot be saved: the bar says so, its Save off.
  await userEvent.clear(screen.getByLabelText('Minutes before the Orchestrator answers'))
  await userEvent.type(screen.getByLabelText('Minutes before the Orchestrator answers'), 'soon')
  expect(screen.getByText('A value here cannot be saved yet: see the field that says why.')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
})

test('the rarely changed settings are under a section’s More - a button that says how many and how many are yours; none is gone', async () => {
  renderApp()
  await userEvent.click(screen.getByRole('button', { name: /^When you’re asked/ }))
  const more = screen.getByRole('button', { name: /^More ·/ })
  expect(more).toHaveAttribute('aria-expanded', 'false')
  expect(more).toHaveAccessibleName('More · 5 settings, all at their defaults')
  expect(screen.getByLabelText(/^Hide secret files from commands/)).not.toBeVisible()
  await userEvent.click(more)
  expect(more).toHaveAttribute('aria-expanded', 'true')
  for (const label of [
    'When the judge finds a command risky', // (0.1.11)
    /^Agents may delete what is disposable without asking/,
    'Longest command (minutes)',
    /^Hide secret files from commands/,
    /^Planted test key/,
  ])
    expect(screen.getByLabelText(label)).toBeVisible()
  // (0.1.11: where commands run, the secret variables they see and what runs without asking are the Project page's)
  expect(screen.queryByLabelText(/^This machine/)).toBeNull()
  expect(screen.queryByLabelText('Secret variables commands may see')).toBeNull()
  expect(screen.queryByRole('button', { name: 'Show the rules' })).toBeNull()
})

test('Enter in a field of what saves itself - your slash commands, under More - never saves the section', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  renderApp(onSave)
  await choose(/^How agents work/)
  await userEvent.selectOptions(screen.getByLabelText('Who changes the files'), 'itself')
  expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
  await userEvent.type(screen.getByLabelText('Name'), 'tests{Enter}')
  await userEvent.type(screen.getByLabelText('What it does'), 'Write tests{Enter}')
  expect(onSave).not.toHaveBeenCalled()
  // (its own Save still saves it)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ lead_work: 'itself' })
})

test('the box for your words says nothing in the sentence until its measurement has passed', async () => {
  judgeServer(false)
  renderApp(vi.fn(), { judge_words: true })
  await userEvent.click(screen.getByRole('button', { name: /^When you’re asked/ }))
  await new Promise(resolve => setTimeout(resolve, 0))
  expect(said()).not.toContain('It also lets a delete or a push run')
})

test('what More folds that lets more run or shows more is named - on More’s button and in the sentence', async () => {
  judgeServer(true)
  renderApp(vi.fn(), { judge_risky: 'ask', disposable_deletes: true, hide_secrets: false, canary: false })
  await userEvent.click(screen.getByRole('button', { name: /^When you’re asked/ }))
  // (0.1.11: the secret variables commands may see are the Project page's: not said here)
  const folded =
    'agents delete what is disposable without asking, secret files are not hidden from commands, no planted test key'
  // (Ask me, under More - not its default since 0.1.13 - is named on its button; the sentence says it with the judge's)
  expect(screen.getByRole('button', { name: /^More ·/ })).toHaveAccessibleName(
    `More · 5 settings, 4 yours: a command the judge finds risky waits for you on a card, ${folded}`,
  )
  expect(said()).toContain(`Under More: ${folded.replace(/, /g, '; ')}.`)
  expect(said()).toContain('one it finds risky waits for you on a card')
  expect(said()).not.toContain('a command the judge finds risky waits')
})

test('Ask me is named on More’s button only while Full auto’s judge is on - off, no judge looks at commands', async () => {
  judgeServer(true)
  renderApp(vi.fn(), { full_auto_judge: false, judge_risky: 'ask' })
  await userEvent.click(screen.getByRole('button', { name: /^When you’re asked/ }))
  expect(screen.getByRole('button', { name: /^More ·/ })).toHaveAccessibleName(
    'More · 5 settings, all at their defaults',
  )
  expect(said()).toMatch(/^At Full auto no judge looks at commands/)
  expect(said()).not.toContain('on a card')
})

test('after Save the focus is on what says so, not lost with the bar; Enter with nothing changed sends nothing', async () => {
  judgeServer(true)
  const onSave = vi.fn().mockResolvedValue(undefined)
  renderApp(onSave, { when_away: 'waits', away_minutes: 10 })
  await choose(/^When you’re asked/)
  await userEvent.selectOptions(screen.getByLabelText('When the judge finds a command risky'), 'ask')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(screen.getByRole('status')).toHaveTextContent('Saved')
  expect(screen.getByRole('status')).toHaveFocus()
  // (an Enter in a field now: nothing to send)
  screen.getByLabelText('Minutes before the Orchestrator answers').focus()
  await userEvent.keyboard('{Enter}')
  expect(onSave).toHaveBeenCalledTimes(1)
})

test('a place named before 0.1.10 lands in the section that holds it now, with what it named open', async () => {
  vi.spyOn(api, 'get').mockImplementation(async () => [] as never)
  const { unmount } = renderApp(vi.fn(), {}, 'p', { section: 'agents', n: 2 })
  expect(screen.getByRole('button', { name: /^How agents work/ })).toHaveAttribute('aria-current', 'true')
  expect(screen.getByRole('heading', { name: 'Slash commands' })).toBeVisible()
  unmount()
  // (what stayed of Commands and secrets: When you’re asked › More, open)
  renderApp(vi.fn(), {}, 'p', { section: 'asking', n: 3 })
  expect(screen.getByRole('button', { name: /^When you’re asked/ })).toHaveAttribute('aria-current', 'true')
  expect(screen.getByLabelText(/^Planted test key/)).toBeVisible()
})

test('a row that could not be read is named in the alert, by its label', async () => {
  vi.spyOn(api, 'get').mockImplementation(async (path: string) => {
    if (path === '/compaction') throw new Error('down')
    return (APP_ROWS[path] ?? []) as never
  })
  renderApp()
  expect(await screen.findByRole('alert')).toHaveTextContent('Summarise a long context at (%) could not be read: down')
})
