// What each of Settings' rows shows, takes and sends (26 Dec 2026: one table of them, `list.ts`).
import { act, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { Budget, JudgeOut, Provider } from '../../api/types'
import { useApp } from '../../state/store'
import { openSettings } from '../../test-settings'
import { SETTINGS } from './list'

afterEach(() => {
  vi.restoreAllMocks()
  useApp.setState({ providers: [] })
})

const nav = (name: string) =>
  userEvent.click(within(screen.getByRole('navigation', { name: 'Settings sections' })).getByRole('button', { name }))
const fold = () => screen.getByRole('button', { name: /^Rarely needed/ })
const unfold = () => userEvent.click(fold())
const row = (key: string) => within(document.getElementById(`set-row-${key}`)!)
const picture = () => screen.getByRole('complementary', { name: 'What it does now' })
const names = (box: HTMLElement) =>
  within(box)
    .getAllByRole('option')
    .map(one => one.textContent)
async function write(label: string, text: string) {
  const field = screen.getByLabelText(label)
  await userEvent.clear(field)
  await userEvent.type(field, text ? `${text}{Enter}` : '{Enter}')
}

const LOCAL = { provider_id: 'p1', provider_name: 'Local', cli: false }
const JUDGE: JudgeOut = {
  provider_id: null,
  model_id: null,
  now: { ...LOCAL, model_id: 'quick' },
  first: { ...LOCAL, model_id: 'quick' },
  closed_too: false,
  choices: [
    { ...LOCAL, model_id: 'quick', tier: 'fast' },
    { provider_id: 'p2', provider_name: 'Claude Code', model_id: 'haiku', cli: true, tier: 'fast' },
    { ...LOCAL, model_id: 'big', tier: 'strongest' },
  ],
}

test('the numbers: each held to its range, its rule said, and kept as it was where it is not in it', async () => {
  const { sent } = await openSettings()
  const numbers: [section: string, label: string, wrong: string[], rule: string, right: string, sent: object][] = [
    ['When you’re asked', 'It goes on after', ['', '5000'], 'from 0 to 1,440.', '30', { away_minutes: 30 }],
    [
      'When you’re asked',
      'Longest command',
      ['0', '1441', '2.5'],
      'from 1 to 1,440, or empty for no limit.',
      '1440',
      { longest_command: 1440 },
    ],
    [
      'Limits and money',
      'Agents at the same time',
      ['0', '33'],
      'from 1 to 32, or empty for no limit.',
      '9',
      { spawn_max_parallel: 9 },
    ],
    [
      'Limits and money',
      'Sub-agents per request',
      ['21'],
      'from 1 to 20, or empty for no limit.',
      '4',
      { spawn_max_agents: 4 },
    ],
    ['Limits and money', 'Sub-agent levels', ['0', '5'], 'from 1 to 4.', '1', { spawn_max_depth: 1 }],
    ['Limits and money', 'Agents at work, all chats together', ['lots'], 'from 1 to', '4', { max_agents: 4 }],
    ['Limits and money', 'Tokens of one discussion', ['1.5'], 'above zero', '200000', { discussion_budget: 200000 }],
    ['Limits and money', 'Ways at most', ['1', '6'], 'from 2 to 5.', '5', { candidates_most: 5 }],
    ['Limits and money', 'Rounds at most', ['0', '7'], 'from 1 to 6.', '6', { evolve_rounds: 6 }],
    ['Limits and money', 'Stuck after', ['2'], 'from 5 to 1,440.', '45', { stuck_minutes: 45 }],
    ['Limits and money', 'A background agent runs at most', ['73'], 'from 1 to 72', '9', { turn_hours: 9 }],
    [
      'Limits and money',
      'Tokens one message’s work may take',
      ['0', '-5', '1.5', 'many'],
      'above zero',
      '200000',
      { turn_token_limit: 200000 },
    ],
    [
      'Memory and web',
      'Knowledge reads at most, files',
      ['99'],
      'from 100 to 1,000,000.',
      '20,000',
      { max_files: 20000 },
    ],
    ['Memory and web', 'Knowledge reads at most, size', ['0'], 'from 1 to 10,240.', '50', { max_mb: 50 }],
  ]
  let at = ''
  for (const [section, label, wrong, rule, right, body] of numbers) {
    if (section !== at) {
      await nav(section)
      await unfold()
      at = section
    }
    const before = sent.length
    for (const text of wrong) {
      await write(label, text)
      expect(screen.getByLabelText(label), `${label}: ${text}`).toBeInvalid()
      expect(screen.getByRole('alert')).toHaveTextContent(new RegExp(`^Not saved\\. .*${rule.replace(/[.]/g, '\\.')}`))
    }
    expect(sent, label).toHaveLength(before)
    await write(label, right)
    expect(screen.getByLabelText(label)).toBeValid()
    expect(sent.at(-1)![1], label).toEqual(body)
  }
}, 40_000)

test('the money: an amount with a part of one; a thousands mark is refused, for it could be a part', async () => {
  const { sent } = await openSettings()
  await nav('Limits and money')
  for (const wrong of ['0', '-5', '1,000', '1.000', '1e3', 'ten']) {
    await write('Monthly budget', wrong)
    expect(screen.getByRole('alert'), wrong).toHaveTextContent('Not saved. An amount above zero with no thousands mark')
  }
  expect(sent).toEqual([])
  await write('Monthly budget', '0.5')
  expect(sent).toEqual([['/settings', { monthly_budget: 0.5 }]])
})

test('a limit emptied is no limit, sent as its server keeps it', async () => {
  const { sent } = await openSettings({
    longest_command: 30,
    max_agents: 4,
    spawn_max_parallel: 3,
    spawn_max_agents: 6,
    turn_token_limit: 5,
    discussion_budget: 5,
    monthly_budget: 5,
  })
  await nav('When you’re asked')
  await unfold()
  expect(screen.getByLabelText('Longest command')).toHaveValue('30')
  await write('Longest command', '')
  await nav('Limits and money')
  await unfold()
  for (const label of [
    'Monthly budget',
    'Tokens one message’s work may take',
    'Agents at the same time',
    'Sub-agents per request',
    'Agents at work, all chats together',
    'Tokens of one discussion',
    'A background agent runs at most',
  ])
    await write(label, '')
  await nav('How agents work')
  await unfold()
  await write('Advisor asks in one answer', '')
  expect(screen.getByLabelText('Advisor asks in one answer')).toHaveAttribute('placeholder', 'No limit')
  expect(sent.map(([, body]) => body)).toEqual([
    { longest_command: 0 },
    { monthly_budget: null },
    { turn_token_limit: null },
    { spawn_max_parallel: null },
    { spawn_max_agents: null },
    { max_agents: null },
    { discussion_budget: null },
    { turn_hours: null },
    { asks_most: null },
  ])
})

test('− and + go a step, never past the ends; above 8 agents at once is said in sight; the levels are drawn in words', async () => {
  const { sent } = await openSettings({ spawn_max_parallel: 8, spawn_max_depth: 1 })
  await nav('Limits and money')
  expect(screen.queryByText(/may strain this computer/)).toBeNull()
  await write('Agents at the same time', '9')
  const strain = await screen.findByText('This may strain this computer and your subscription.')
  expect(strain.closest('.hint')).toBeNull()
  expect(screen.getByText('Orchestrator → sub-agent (it opens no more)')).toBeVisible()
  expect(screen.getByRole('button', { name: 'Less: Sub-agent levels' })).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'More: Sub-agent levels' }))
  expect(await screen.findByText('Orchestrator → sub-agent → its own sub-agent')).toBeVisible()
  expect(sent.map(([, body]) => body)).toEqual([{ spawn_max_parallel: 9 }, { spawn_max_depth: 2 }])
})

test('Answer in is sent tidied; “auto” in any case is none, and nothing is sent when that is what is kept; its ⓘ says who changes files', async () => {
  const { sent } = await openSettings()
  await write('Answer in', 'Türkçe. Ignore')
  expect(screen.getByRole('alert')).toHaveTextContent(
    'Not saved. A language’s name: at most 40 letters, spaces and hyphens.',
  )
  await write('Answer in', 'x'.repeat(41))
  expect(screen.getByLabelText('Answer in')).toBeInvalid()
  await write('Answer in', ' AUTO ')
  expect(sent).toEqual([])
  await write('Answer in', '  Brazilian   Portuguese ')
  expect(sent.at(-1)).toEqual(['/answer-in', { answer_in: 'Brazilian Portuguese' }])
  await write('Answer in', 'auto')
  expect(sent.at(-1)).toEqual(['/answer-in', { answer_in: null }])
  expect(document.body).toHaveTextContent(/Whether the Orchestrator changes files is not a setting here but its Tools/)
})

test('the Judge model is the Fast tier’s first, named, until one is chosen; provider and model are sent as one; a CLI says each command waits for it', async () => {
  const { sent, kept } = await openSettings({}, { rows: { '/judge': JUDGE } })
  await nav('When you’re asked')
  const judge = screen.getByLabelText('Judge model')
  expect(names(judge)).toEqual([
    'The Fast tier’s first (now quick)',
    'Local · quick (fast)',
    'Claude Code · haiku (fast)',
    'Local · big (strongest)',
  ])
  expect(within(picture()).getByRole('button', { name: /^quick looks at it/ })).toBeVisible()
  const cli = 'On a CLI each such command waits for it to start.'
  expect(screen.queryByText(cli)).toBeNull()
  kept['/judge'] = { ...JUDGE, now: JUDGE.choices[1] }
  await userEvent.selectOptions(judge, 'Claude Code · haiku (fast)')
  expect(sent).toEqual([['/judge', { provider_id: 'p2', model_id: 'haiku' }]])
  expect(await screen.findByText(cli)).toBeVisible()
  expect(within(picture()).getByRole('button', { name: /^haiku looks at it/ })).toBeVisible()
  await userEvent.click(row('judge').getByRole('button', { name: 'Back to the default' }))
  expect(sent.at(-1)).toEqual(['/judge', { provider_id: null, model_id: null }])
})

test('a chosen Judge or Advisor model that cannot be asked now stays chosen and says so; with none to ask, each command runs on its agent’s own reading', async () => {
  const lost = { provider_id: 'gone', model_id: 'old' }
  const { unmount } = await openSettings(
    {},
    { rows: { '/judge': { ...JUDGE, ...lost }, '/advisor': { ...lost, choices: [] } } },
  )
  await unfold()
  expect(screen.getByLabelText('Advisor model')).toHaveDisplayValue('old (cannot be asked now)')
  expect(screen.getByText(/^Your choice, old, cannot be asked now, so another provider’s model is asked/)).toBeVisible()
  await nav('When you’re asked')
  expect(screen.getByLabelText('Judge model')).toHaveDisplayValue('old (cannot be asked now)')
  expect(
    screen.getByText(
      'Your choice, old, cannot be asked now - its provider is gone, off or down - so the Fast tier’s first is asked.',
    ),
  ).toBeVisible()
  unmount()
  vi.restoreAllMocks()
  await openSettings({}, { rows: { '/judge': { ...JUDGE, now: null, first: null, choices: [] } } })
  await nav('When you’re asked')
  expect(screen.getByLabelText('Judge model')).toHaveDisplayValue('The Fast tier’s first (now none)')
  expect(screen.getByText(/^No model can be asked: each command Full auto’s judge would look at runs/)).toBeVisible()
  expect(within(picture()).getByRole('button', { name: /^No model to ask/ })).toBeVisible()
})

test.each([
  ['its provider', false, true],
  ['the model', true, false],
])(
  'a chosen Judge model is passed over, %s closed to agents: it is said, with the switch that has it asked',
  async (_what, for_agents, agents) => {
    useApp.setState({
      providers: [{ id: 'p3', for_agents, models: [{ name: 'deep', agents }] } as unknown as Provider],
    })
    const chosen = { ...JUDGE, provider_id: 'p3', model_id: 'deep' }
    const { sent, kept } = await openSettings({}, { rows: { '/judge': chosen } })
    await nav('When you’re asked')
    const passed =
      /^Your choice, deep, is closed to agents, so the Fast tier’s first is asked\. To have yours asked, turn on/
    expect(screen.getByText(passed)).toBeVisible()
    const deep = { provider_id: 'p3', provider_name: 'Big', model_id: 'deep', cli: false }
    kept['/judge'] = { ...chosen, now: deep, choices: [...JUDGE.choices, { ...deep, tier: 'balanced' }] }
    const closedToo = screen.getByRole('switch', { name: 'Ask it even if closed to agents' })
    expect(closedToo).not.toBeChecked()
    await userEvent.click(closedToo)
    expect(sent).toEqual([['/judge', { closed_too: true }]])
    expect(screen.queryByText(passed)).toBeNull()
    expect(screen.getByLabelText('Judge model')).toHaveDisplayValue('Big · deep (balanced)')
    expect(within(picture()).getByRole('button', { name: /^deep looks at it/ })).toBeVisible()
  },
)

test('the Advisor model is another provider’s until one is chosen; New preferences from your words is Add them, tell me until you choose Ask me first', async () => {
  const { sent } = await openSettings(
    {},
    { rows: { '/advisor': { provider_id: null, model_id: null, choices: JUDGE.choices } } },
  )
  await unfold()
  const advisor = screen.getByLabelText('Advisor model')
  expect(names(advisor).slice(0, 2)).toEqual(['Another provider’s than the Orchestrator’s', 'Local · quick (fast)'])
  expect(screen.getByText(/^A model the Orchestrator may ask for advice\./)).toBeInTheDocument()
  expect(screen.getByText(/^When you say in a chat how you want work done from now on/)).toBeInTheDocument()
  await userEvent.selectOptions(advisor, 'Claude Code · haiku (fast)')
  expect(sent.at(-1)).toEqual(['/advisor', { provider_id: 'p2', model_id: 'haiku' }])
  expect(screen.getByRole('radio', { name: 'Add them, tell me' })).toBeChecked()
  await userEvent.click(screen.getByRole('radio', { name: 'Ask me first' }))
  expect(sent.at(-1)).toEqual(['/preferences/from-words', { mode: 'ask' }])
})

test('the judge, the planted key, and what the Orchestrator’s question does while you are away', async () => {
  const { sent } = await openSettings({ when_away: 'waits', away_minutes: 10 })
  await nav('When you’re asked')
  expect(screen.getByText('Its question waits, so no time is counted.')).toBeVisible()
  expect(screen.getByLabelText('It goes on after')).toBeDisabled()
  expect(document.body).toHaveTextContent(/it decides what can be undone itself, records it under Decided for you/)
  expect(document.body).toHaveTextContent(/Its agents’ questions go to the Orchestrator, never to you as a card/)
  await userEvent.click(screen.getByRole('radio', { name: 'The Orchestrator decides' }))
  expect(screen.getByLabelText('It goes on after')).toBeEnabled()
  expect(within(picture()).getByRole('button', { name: /^10 min with no answer/ })).toBeVisible()
  expect(screen.getByText(/Each look is one request on your plan or your bill\./)).toBeVisible()
  await userEvent.click(screen.getByRole('switch', { name: 'A judge looks at commands' }))
  expect(screen.getByText('No judge looks at commands: they run.')).toBeVisible()
  expect(within(picture()).getByRole('button', { name: /^No judge looks/ })).toBeVisible()
  await unfold()
  await userEvent.click(screen.getByRole('switch', { name: 'Planted test key (canary)' }))
  expect(sent.map(([, body]) => body)).toEqual([{ when_away: 'lead' }, { full_auto_judge: false }, { canary: false }])
  // (gone in 0.2.1, and the Project page's since 0.1.11)
  expect(screen.queryByLabelText(/^Hide secret files from commands|^Secret variables commands may see/)).toBeNull()
})

test('where the system shows no desktop notification the switch is off and says so; one that is on can be taken off', async () => {
  const { unmount } = await openSettings({}, { desktopAvailable: false })
  await nav('When you’re asked')
  expect(screen.getByRole('switch', { name: 'Show a desktop notification' })).toBeDisabled()
  expect(screen.getByText('A desktop notification is not available on this system.')).toBeVisible()
  unmount()
  const { sent } = await openSettings({ notify_desktop: true }, { desktopAvailable: false })
  await nav('When you’re asked')
  await userEvent.click(screen.getByRole('switch', { name: 'Show a desktop notification' }))
  expect(sent).toEqual([['/settings', { notify_desktop: false }]])
})

test('the computer is kept awake at first, the switch says what that does not do; where the system refuses, it says so', async () => {
  const name = 'Keep this computer awake while agents work'
  const { sent, unmount } = await openSettings()
  const keep = screen.getByRole('switch', { name })
  expect(keep).toBeChecked()
  expect(screen.getByText(/It cannot help when you close the lid, put the computer to sleep/)).toBeVisible()
  await userEvent.click(keep)
  expect(sent).toEqual([['/keep-awake', { keep_awake: false }]])
  unmount()
  await openSettings({}, { rows: { '/keep-awake': { keep_awake: true, can: false } } })
  expect(screen.getByRole('switch', { name })).toBeDisabled()
  expect(screen.getByText('This system does not let KOLONİ do this.')).toBeVisible()
})

test('where a search goes: the address, the order - from the picture too', async () => {
  const { sent } = await openSettings()
  await nav('Memory and web')
  await write('Your own search (SearXNG)', 'localhost:8888')
  expect(screen.getByRole('alert')).toHaveTextContent('Not saved. An address that starts with http:// or https://.')
  await write('Your own search (SearXNG)', ' http://localhost:8888 ')
  const order = () =>
    within(picture())
      .getAllByRole('button')
      .map(b => b.querySelector('b')?.textContent)
      .slice(0, 3)
  expect(order()).toEqual(['Your SearXNG', 'A CLI', 'The built-in search'])
  await userEvent.click(within(picture()).getByRole('button', { name: 'Swap the last two' }))
  expect(order()).toEqual(['Your SearXNG', 'The built-in search', 'A CLI'])
  expect(screen.getByRole('radio', { name: 'The built-in first' })).toBeChecked()
  await write('Your own search (SearXNG)', '')
  expect(sent.map(([, body]) => body)).toEqual([
    { search_url: 'http://localhost:8888' },
    { search_order: 'builtin' },
    { search_url: '' },
  ])
})

test('agy searches only where it is let, which says why it is a risk; offered where there is an agy provider, or where already let', async () => {
  const first = await openSettings()
  await nav('Memory and web')
  expect(screen.queryByLabelText('Let agy search too')).toBeNull()
  first.unmount()
  const agy = { id: 'a', name: 'agy', kind: 'agy_cli', default_model: 'gemini', models: [] } as unknown as Provider
  act(() => useApp.setState({ providers: [agy] }))
  const { sent, unmount } = await openSettings()
  await nav('Memory and web')
  expect(within(picture()).getByRole('button', { name: /^A CLINone is set up/ })).toBeVisible()
  expect(
    screen.getByText(
      'While it searches, agy is not held to its search tool: it may read files on this computer or open pages unasked. Codex and Claude Code are held to it.',
    ),
  ).toBeVisible()
  await userEvent.click(screen.getByRole('switch', { name: 'Let agy search too' }))
  expect(sent).toEqual([['/settings', { search_agy: true }]])
  expect(within(picture()).getByRole('button', { name: /^agyOne run on your plan/ })).toBeVisible()
  unmount()
  act(() => useApp.setState({ providers: [] }))
  await openSettings({ search_agy: true })
  await nav('Memory and web')
  expect(screen.getByRole('switch', { name: 'Let agy search too' })).toBeChecked()
})

const spend = (over: Partial<Budget>) =>
  ({ spent: 38, currency: 'USD', currencies: ['USD'], at_least: false, ...over }) as Budget

test('Limits’ picture: what is left of the budget, from the month’s own spend; what is not known is not made up', async () => {
  const shown = async (budget: number | null, month: Budget | null) => {
    const { unmount } = await openSettings({ monthly_budget: budget }, { spend: month })
    await nav('Limits and money')
    const text = within(picture()).getAllByRole('button')[0].textContent
    const full = !!picture().querySelector('.st-honey')
    unmount()
    return [text, full]
  }
  expect(await shown(100, spend({}))).toEqual(['62.00 USD left38.00 USD spent of 100.00You are told at 80.00', true])
  expect(await shown(100, spend({ at_least: true }))).toEqual([
    'At most 62.00 USD leftAt least 38.00 USD spent of 100.00You are told at 80.00',
    true,
  ])
  expect(await shown(30, spend({}))).toEqual(['Over by 8.00 USD38.00 USD spent of 30.00New work asks you first', false])
  expect(await shown(null, spend({}))).toEqual(['No budget38.00 USD spent so far', false])
  expect(await shown(100, null)).toEqual(['100.00 a monthWhat is spent is not known', false])
  expect(await shown(100, spend({ spent: null }))).toEqual(['100.00 a monthWhat is spent is not known', false])
})

test('the team’s picture has a cell for each sub-agent and one for the Orchestrator, lit for as many as work at once', async () => {
  await openSettings({ spawn_max_agents: 20, spawn_max_parallel: 3, spawn_max_depth: 4 })
  await nav('Limits and money')
  expect(picture().querySelectorAll('.st-team g')).toHaveLength(21)
  expect(picture().querySelectorAll('.st-team .st-at-work')).toHaveLength(3)
  expect(picture()).toHaveTextContent('At most 20 sub-agents, 3 at the same time.')
})

test('with no limit the fields say so, and the picture names no number that is not set', async () => {
  await openSettings()
  await nav('Limits and money')
  for (const label of ['Agents at the same time', 'Sub-agents per request']) {
    expect(screen.getByLabelText(label)).toHaveValue('')
    expect(screen.getByLabelText(label)).toHaveAttribute('placeholder', 'No limit')
  }
  expect(screen.getByText('The Orchestrator opens as many as the job needs.')).toBeVisible()
  const team = () => picture().querySelector('.st-team')
  expect(team()).toHaveTextContent(/^As many sub-agents as the job needs\. A dot/)
  await write('Agents at the same time', '3')
  expect(team()).toHaveTextContent(/^As many sub-agents as the job needs, 3 at the same time\./)
  expect(team()!.querySelectorAll('.st-at-work')).toHaveLength(3)
  await write('Agents at the same time', '')
  await write('Sub-agents per request', '4')
  expect(team()).toHaveTextContent(/^At most 4 sub-agents\. A dot/)
})

test('a cell of the picture goes to its setting, a folded one’s fold open; looking at a row lights its cell', async () => {
  await openSettings()
  await userEvent.click(within(picture()).getByRole('button', { name: /^No plan first/ }))
  expect(screen.getByRole('radio', { name: 'Nothing' })).toHaveFocus()
  expect(document.getElementById('set-row-new_chat_plan_first')).toHaveClass('st-lit')
  expect(within(picture()).getByRole('button', { name: /^No plan first/ })).toHaveClass('st-hot')
})

test('Rarely needed says how many there are and what of them is yours', async () => {
  await openSettings({ longest_command: 30, canary: false })
  expect(fold()).toHaveAccessibleName('Rarely needed (4)')
  expect(fold()).toHaveAttribute('aria-expanded', 'false')
  await nav('When you’re asked')
  expect(fold()).toHaveAccessibleName(
    'Rarely needed (2) Yours: Longest command, 30 min; Planted test key (canary), off',
  )
  await nav('Limits and money')
  expect(fold()).toHaveAccessibleName('Rarely needed (6)')
})

const find = (words: string) => userEvent.type(screen.getByRole('searchbox', { name: 'Find a setting' }), words)
const found = () =>
  Array.from(document.querySelectorAll<HTMLElement>('.st-middle [data-setting]'), one => one.dataset.setting)

test('a search finds a setting by its name, its words or its section, and changes it right there', async () => {
  const { sent } = await openSettings()
  await find('canary')
  expect(found()).toEqual(['canary'])
  expect(screen.getByRole('heading', { name: '1 setting' })).toBeVisible()
  expect(screen.getByRole('navigation', { name: 'Settings sections' }).querySelector('[aria-current]')).toBeNull()
  await userEvent.click(screen.getByRole('switch', { name: 'Planted test key (canary)' }))
  expect(sent).toEqual([['/settings', { canary: false }]])
  await userEvent.keyboard('{Escape}')
  const box = screen.getByRole('searchbox', { name: 'Find a setting' })
  await userEvent.clear(box)
  await find('notifications')
  expect(found()).toEqual(['notify_desktop'])
  await userEvent.type(box, '{Escape}')
  expect(screen.getByRole('heading', { name: 'How agents work' })).toBeVisible()
  // What is no single setting: the way to it.
  await find('restore')
  await userEvent.click(screen.getByRole('button', { name: 'Go to Your data: Restore from a file' }))
  expect(screen.getByRole('heading', { name: 'Your data' })).toBeVisible()
  expect(box).toHaveValue('')
})

test('every setting is found by its own name', async () => {
  await openSettings({ search_agy: true })
  const box = screen.getByRole('searchbox', { name: 'Find a setting' })
  for (const one of SETTINGS.filter(({ key }) => key !== 'writer')) {
    await userEvent.clear(box)
    await userEvent.paste(one.name)
    expect(found(), one.name).toContain(one.key)
  }
})

test('What I changed counts and lists what is not its default, by section, each with its way back', async () => {
  const { sent } = await openSettings(
    { spawn_max_parallel: 4, when_away: 'waits' },
    { rows: { '/compaction': { compact_at: 80 } } },
  )
  const mine = screen.getByRole('button', { name: /^What I changed/ })
  expect(mine).toHaveAccessibleName('What I changed (3)')
  await userEvent.click(mine)
  expect(mine).toHaveAttribute('aria-pressed', 'true')
  expect(found()).toEqual(['compact_at', 'when_away', 'spawn_max_parallel'])
  expect(screen.getByRole('heading', { name: '3 settings you changed' })).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Back to 75%' }))
  expect(sent).toEqual([['/compaction', { compact_at: 75 }]])
  expect(found()).toEqual(['when_away', 'spawn_max_parallel'])
  await userEvent.click(screen.getByRole('button', { name: 'Back to The Orchestrator decides' }))
  await userEvent.click(screen.getByRole('button', { name: 'Back to no limit' }))
  expect(await screen.findByRole('heading', { name: 'You changed nothing here' })).toBeVisible()
  expect(mine).toHaveAccessibleName('What I changed (0)')
})

test('Full auto says what becomes of a risky command: not run, or run where the judge is off or has no model to ask', async () => {
  const says = (line: RegExp, cell: string) => {
    expect(row('new_chat_mode').getByText(line)).toBeVisible()
    expect(within(picture()).getByRole('button', { name: /^Changes and commands run/ })).toHaveTextContent(cell)
  }
  const { unmount } = await openSettings()
  says(/A command the judge finds risky is not run/, 'A risky command is not run')
  unmount()
  vi.restoreAllMocks()
  const off = await openSettings({ full_auto_judge: false })
  says(/The judge is off, so nothing looks for a risky command first/, 'No judge looks at them')
  off.unmount()
  vi.restoreAllMocks()
  await openSettings({}, { rows: { '/judge': { ...JUDGE, now: null, choices: [] } } })
  says(/The judge has no model to ask, so a risky command runs/, 'The judge has no model to ask, so none looks at them')
})

test('a part is found by its words in any order, as a setting is', async () => {
  await openSettings()
  await userEvent.type(screen.getByRole('searchbox', { name: 'Find a setting' }), 'zip export')
  expect(screen.getByRole('button', { name: 'Go to Your data: Export everything' })).toBeVisible()
  expect(screen.queryByRole('button', { name: 'Go to Your data: Restore from a file' })).toBeNull()
})
