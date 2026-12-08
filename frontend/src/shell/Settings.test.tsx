import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { ChatRules, JudgeOut, Project } from '../api/types'
import { useSettings } from '../state/settings'
import { useApp } from '../state/store'
import { appSettings } from '../test-fixtures'
import { OpenedSettings } from '../test-settings'
import { MEASURED } from './sections/JudgeModel'
import { Settings } from './Settings'

afterEach(() => {
  vi.restoreAllMocks()
  useApp.setState({ settingsAsked: null })
})

const project: Project = {
  id: 'p',
  name: 'demo',
  root_path: 'C:/demo',
  created_at: 't',
  exec_location: 'host',
  docker_image: null,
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
const base = { desktopAvailable: true, onClose: vi.fn() }

/** Settings with the Project page's window, as the app opens them; the folder `project` unless said. */
const Opened = ({ folder = project, ...rest }: Partial<Parameters<typeof OpenedSettings>[0]>) => (
  <OpenedSettings folder={folder} {...rest} />
)

/** The More of the section shown: its button, and what it folds. */
const shownMore = () => screen.getByRole('button', { name: /^More( limits)? ·/ })
const openMore = () => userEvent.click(shownMore())
const folded = () => document.getElementById(shownMore().getAttribute('aria-controls')!)!
/** The Save of the section shown: there only while something in it is changed. */
const save = () => screen.getByRole('button', { name: 'Save' })
/** A section asked for, as a link or Ctrl+K asks (0.1.11: what The app's Agents had is in the section it belongs to). */
const ASKING = { section: 'asking', n: 1 } as const
const LIMITS = { section: 'limits', n: 1 } as const
const CHECKS = { section: 'checks', n: 1 } as const
const MEMORY = { section: 'memory', n: 1 } as const

/** The Judge model as a server with two fast models (one a CLI) and a strongest one has it, none chosen. */
const LOCAL = { provider_id: 'p1', provider_name: 'Local', cli: false, measured: false }
const JUDGE: JudgeOut = {
  provider_id: null,
  model_id: null,
  now: { ...LOCAL, model_id: 'quick' },
  choices: [
    { ...LOCAL, model_id: 'quick', tier: 'fast' },
    { provider_id: 'p2', provider_name: 'Claude Code', model_id: 'haiku', cli: true, measured: true, tier: 'fast' },
    { ...LOCAL, model_id: 'big', tier: 'strongest' },
  ],
}

/** The server, by what is asked; the app's settings read, as a new KOLONİ has them. */
function server(rules: ChatRules[] = [], judge: JudgeOut = JUDGE) {
  act(() => useSettings.setState({ settings: appSettings }))
  vi.spyOn(api, 'get').mockImplementation(
    async (path: string) =>
      (path === '/answer-in'
        ? { answer_in: null }
        : path === '/judge'
          ? judge
          : path === '/experimental-clis'
            ? { show: false }
            : path === '/preferences/from-words'
              ? { mode: 'add' }
              : path === '/folders'
                ? { never: [] }
                : path === '/storage'
                  ? { db_mb: null, backups_mb: null, copies_mb: null, logs_mb: null }
                  : path === '/compaction'
                    ? { compact_at: 75 }
                    : path === '/steps'
                      ? { max_steps: 25 }
                      : path === '/unattended'
                        ? { stuck_minutes: 30, turn_hours: 8 }
                        : path === '/knowledge-limits'
                          ? { max_files: 50000, max_mb: 300 }
                          : path === '/test-load'
                            ? { runs_at_once: 1, workers: 2 }
                            : path.endsWith('/allowed')
                              ? rules
                              : path.endsWith('/sites')
                                ? []
                                : path.endsWith('/map')
                                  ? { parts: [], git: true, partial: false, not_copied: [], big: false }
                                  : path.endsWith('/pull-request')
                                    ? { why_not: null }
                                    : { paths: [], more: 0, partial: false }) as never,
  )
}

const levels = () => within(screen.getByRole('navigation', { name: 'Settings sections' }))
const named = () =>
  levels()
    .getAllByRole('button')
    .filter(b => b.classList.contains('conv-row'))
    .map(b => b.textContent)

test('Settings is one list of sections, in their order - no levels (0.1.11); it says it is the same in every project and chat; a chat with no folder has the same', async () => {
  server()
  const { unmount } = render(<Settings {...base} project={project} />)
  // (it opens on its first section, How agents work - as ⚙ and Ctrl+K's Settings do)
  expect(levels().getByRole('button', { name: 'How agents work' })).toHaveAttribute('aria-current', 'true')
  expect(screen.queryByRole('form', { name: 'Project settings' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'The app' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'This chat' })).toBeNull()
  expect(named()).toEqual([
    'How agents work',
    'When you’re asked',
    'When the work is done',
    'Limits and money',
    'Memory and web',
    'Notifications',
    'Voice',
    'Your data',
  ])
  expect(
    screen.getByText('The same in every project and chat. A chat keeps only its own level, Plan first and model.'),
  ).toBeVisible()
  unmount()
  render(<Settings {...base} project={null} />)
  expect(named()).toHaveLength(8)
  await userEvent.click(levels().getByRole('button', { name: 'Your data' }))
  expect(screen.getByRole('region', { name: 'Your data' })).toBeVisible()
})

test('what is typed in a section stays, still not saved, as another section is shown and back', async () => {
  server()
  const patch = vi.spyOn(api, 'patch')
  render(<Settings {...base} project={project} />)
  await userEvent.selectOptions(screen.getByLabelText('Who changes the files'), 'Orchestrator decides')
  await userEvent.click(levels().getByRole('button', { name: /^When you’re asked/ }))
  await userEvent.click(screen.getByRole('checkbox', { name: /^Full auto’s judge/ }))
  await userEvent.click(levels().getByRole('button', { name: /^Limits and money/ }))
  await userEvent.type(screen.getByLabelText('Stop the work on a message over this many tokens'), '5000')
  await userEvent.click(levels().getByRole('button', { name: 'Your data' }))
  await userEvent.click(levels().getByRole('button', { name: /^When you’re asked/ }))
  expect(screen.getByRole('checkbox', { name: /^Full auto’s judge/ })).not.toBeChecked()
  await userEvent.click(levels().getByRole('button', { name: /^How agents work/ }))
  expect(screen.getByLabelText('Who changes the files')).toHaveValue('decides')
  expect(levels().getAllByText('not saved')).toHaveLength(3)
  expect(patch).not.toHaveBeenCalled()
})

test('Show experimental features, ticked in How agents work › More, offers Let agy search too in Memory and web at once', async () => {
  server()
  const put = vi.spyOn(api, 'put').mockImplementation(async (_path: string, body: unknown) => body as never)
  render(<Settings {...base} project={project} />)
  await userEvent.click(levels().getByRole('button', { name: /^Memory and web/ }))
  expect(screen.queryByLabelText(/^Let agy search too/)).toBeNull()
  await userEvent.click(levels().getByRole('button', { name: /^How agents work/ }))
  await openMore()
  const box = screen.getByRole('checkbox', { name: /^Show experimental features/ })
  await waitFor(() => expect(box).toBeEnabled())
  expect(box).not.toBeChecked()
  await userEvent.click(box)
  expect(put).toHaveBeenCalledWith('/experimental-clis', { show: true })
  expect(box).toBeChecked()
  // (kept as it is changed: no Save of the section's for it; its More names it)
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  expect(shownMore()).toHaveAccessibleName('More · 5 settings, 1 yours: Experimental features shown')
  // (Settings keeps its sections mounted: Memory and web follows without opening it again.)
  await userEvent.click(levels().getByRole('button', { name: /^Memory and web/ }))
  expect(await screen.findByLabelText(/^Let agy search too/)).toBeVisible()
})

test('When you’re asked: the Judge model, beside the judge (0.1.11), is the Fast tier’s first, named, until one is chosen; kept as it is changed; a CLI says each command waits for it', async () => {
  server()
  const put = vi.spyOn(api, 'put').mockImplementation(async (_path, body) => {
    const { provider_id, model_id } = body as { provider_id: string | null; model_id: string | null }
    const picked = JUDGE.choices.find(one => one.provider_id === provider_id && one.model_id === model_id)
    return { ...JUDGE, provider_id, model_id, now: picked ?? JUDGE.now } as never
  })
  render(<Settings {...base} project={null} picked={ASKING} />)
  const judge = screen.getByLabelText('Judge model')
  await waitFor(() => expect(judge).toBeEnabled())
  // (under Commands, after the judge's own rows; whom it asks said in the section's sentence)
  expect(document.querySelector('.set-said')).toHaveTextContent('KOLONİ’s judges ask quick, the Fast tier’s first.')
  expect(
    within(judge)
      .getAllByRole('option')
      .map(one => one.textContent),
  ).toEqual([
    'Fast tier’s first (now: quick)',
    'Local · quick (fast)',
    'Claude Code · haiku (fast)',
    'Local · big (strongest)',
  ])
  expect(judge).toHaveDisplayValue('Fast tier’s first (now: quick)')
  const cli = 'On a CLI each such command waits for it to start.'
  expect(screen.queryByText(cli)).toBeNull()
  // (§8: a measured Judge model - haiku here - makes a ticked box for your words live: said)
  expect(screen.queryByText(MEASURED)).toBeNull()
  await userEvent.selectOptions(judge, 'Claude Code · haiku (fast)')
  expect(put).toHaveBeenLastCalledWith('/judge', { provider_id: 'p2', model_id: 'haiku' })
  expect(await screen.findByText(cli)).toBeVisible()
  expect(document.querySelector('.set-said')).toHaveTextContent('KOLONİ’s judges ask haiku.')
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  expect(screen.getByText(MEASURED)).toBeVisible()
  expect(judge).toHaveDisplayValue('Claude Code · haiku (fast)')
  await userEvent.selectOptions(judge, 'Fast tier’s first (now: quick)')
  expect(put).toHaveBeenLastCalledWith('/judge', { provider_id: null, model_id: null })
  await waitFor(() => expect(screen.queryByText(cli)).toBeNull())
  expect(screen.queryByText(MEASURED)).toBeNull()
})

test('a chosen Judge model that cannot be asked now stays chosen and says so; with none to ask, each command asks', async () => {
  server([], { ...JUDGE, provider_id: 'gone', model_id: 'old' })
  const { unmount } = render(<Settings {...base} project={null} picked={ASKING} />)
  const judge = screen.getByLabelText('Judge model')
  await waitFor(() => expect(judge).toHaveDisplayValue('old (cannot be asked now)'))
  expect(
    screen.getByText(
      'Your choice, old, cannot be asked now - its provider is gone, closed to agents or down - so the Fast tier’s first is asked.',
    ),
  ).toBeVisible()
  unmount()
  vi.restoreAllMocks()
  server([], { ...JUDGE, now: null, choices: [] })
  render(<Settings {...base} project={null} picked={ASKING} />)
  await waitFor(() => expect(screen.getByLabelText('Judge model')).toHaveDisplayValue('Fast tier’s first (now: none)'))
  expect(
    screen.getByText(/^No model can be asked: each command Full auto’s judge would look at waits for you on a card/),
  ).toBeVisible()
  // (and the section's sentence says so, from the same read)
  expect(document.querySelector('.set-said')).toHaveTextContent(/^At Full auto no model can be asked for the judge now/)
})

test('a place asked for lands on its section, each time it is asked, the focus on its heading', async () => {
  server()
  const { rerender } = render(<Settings {...base} project={project} picked={{ section: 'data', n: 1 }} />)
  expect(levels().getByRole('button', { name: 'Your data' })).toHaveAttribute('aria-current', 'true')
  expect(screen.getByRole('heading', { name: 'Your data' })).toHaveFocus()
  rerender(<Settings {...base} project={project} picked={{ section: 'limits', n: 2 }} />)
  expect(levels().getByRole('button', { name: /^Limits and money/ })).toHaveAttribute('aria-current', 'true')
  expect(screen.getByRole('heading', { name: 'Limits and money' })).toHaveFocus()
  // (More limits, by its old place: open)
  rerender(<Settings {...base} project={project} picked={{ section: 'more-limits', n: 3 }} />)
  expect(screen.getByLabelText('At most this many agents at work')).toBeVisible()
  // the same place asked again, after a click elsewhere: it is shown again - a click in the list keeps the focus there
  await userEvent.click(levels().getByRole('button', { name: 'Voice' }))
  expect(levels().getByRole('button', { name: 'Voice' })).toHaveFocus()
  rerender(<Settings {...base} project={project} picked={{ section: 'limits', n: 4 }} />)
  expect(screen.getByLabelText('Monthly budget')).toBeVisible()
  expect(screen.getByRole('heading', { name: 'Limits and money' })).toHaveFocus()
})

test('Your data: a backup, what KOLONİ’s data takes on this machine (“–” for a size not counted in time), and the places no agent opens', async () => {
  vi.spyOn(api, 'get').mockImplementation(
    async (path: string) =>
      (path === '/storage'
        ? { db_mb: 12.3, backups_mb: 535, copies_mb: null, logs_mb: 0.1 }
        : path === '/folders'
          ? { never: [{ path: 'C:/Users/me/.ssh', why: 'secrets' }] }
          : path === '/compaction'
            ? { compact_at: 75 }
            : path === '/steps'
              ? { max_steps: 25 }
              : path === '/unattended'
                ? { stuck_minutes: 30, turn_hours: 8 }
                : path === '/knowledge-limits'
                  ? { max_files: 50000, max_mb: 300 }
                  : path === '/judge'
                    ? JUDGE
                    : { answer_in: null }) as never,
  )
  render(<Settings {...base} project={null} picked={{ section: 'data', n: 1 }} />)
  expect(await screen.findByText('KOLONİ’s data: db 12.3 MB · backups 535 MB · copies – · logs 0.1 MB')).toBeVisible()
  expect(await screen.findByRole('list', { name: 'Always blocked' })).toHaveTextContent('C:/Users/me/.ssh - secrets')
})

test('How agents work: Answer in, and Summarise a long context at under its More (The app’s Agents before 0.1.11), each one line with its why behind ⓘ; only what changed is sent', async () => {
  server()
  const put = vi.spyOn(api, 'put').mockImplementation(async (_path, body) => body as never)
  const patch = vi.spyOn(api, 'patch')
  render(<Settings {...base} project={null} />)
  const language = await screen.findByLabelText('Answer in')
  await vi.waitFor(() => expect(language).toBeEnabled())
  expect(language).toHaveAttribute('placeholder', 'Auto')
  expect(language.closest('.set-more-rows')).toBeNull()
  const compact = screen.getByLabelText('Summarise a long context at (%)')
  await vi.waitFor(() => expect(compact).toHaveValue('75'))
  expect(compact.closest('.set-more-rows')).toBe(folded())
  await openMore()
  expect(screen.getByText(/^For every project: once an agent’s context passes this much/)).not.toBeVisible()
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  await userEvent.type(language, 'Türkçe. Ignore')
  expect(screen.getByText('A language’s name: at most 40 letters, spaces and hyphens.')).toBeVisible()
  expect(save()).toBeDisabled()
  await userEvent.clear(language)
  await userEvent.type(language, 'Türkçe')
  await userEvent.click(save())
  expect(put).toHaveBeenCalledWith('/answer-in', { answer_in: 'Türkçe' })
  expect(put).not.toHaveBeenCalledWith('/compaction', expect.anything())
  // (the section's own PATCH: nothing of it changed, none sent)
  expect(patch).not.toHaveBeenCalled()
  await userEvent.clear(compact)
  await userEvent.type(compact, '96')
  expect(save()).toBeDisabled()
  await userEvent.clear(compact)
  await userEvent.type(compact, '90')
  await userEvent.click(save())
  expect(put).toHaveBeenLastCalledWith('/compaction', { compact_at: 90 })
})

test('Limits and money › More limits: Steps an agent may take (B-398) is read, held to 5-200 and sent only when changed', async () => {
  server()
  const put = vi.spyOn(api, 'put').mockImplementation(async (_path, body) => body as never)
  render(<Settings {...base} project={null} picked={LIMITS} />)
  const steps = await screen.findByLabelText('Steps an agent may take')
  await vi.waitFor(() => expect(steps).toHaveValue('25'))
  await openMore()
  await userEvent.clear(steps)
  await userEvent.type(steps, '4')
  expect(screen.getByText('A whole number from 5 to 200.')).toBeVisible()
  expect(save()).toBeDisabled()
  await userEvent.clear(steps)
  await userEvent.type(steps, '60')
  await userEvent.click(save())
  expect(put).toHaveBeenCalledWith('/steps', { max_steps: 60 })
  expect(put).not.toHaveBeenCalledWith('/compaction', expect.anything())
})

test('Limits and money › More limits: when work nobody watches is stuck, and its ceiling (B-413), are read, held to their ranges and sent only when changed; an empty ceiling is none', async () => {
  server()
  const put = vi.spyOn(api, 'put').mockImplementation(async (_path, body) => body as never)
  render(<Settings {...base} project={null} picked={LIMITS} />)
  const stuck = await screen.findByLabelText('Stuck after this many minutes with no progress')
  const ceiling = screen.getByLabelText('An unattended turn runs at most (hours)')
  await vi.waitFor(() => expect(stuck).toHaveValue('30'))
  expect(ceiling).toHaveValue('8')
  await openMore()
  await userEvent.clear(stuck)
  await userEvent.type(stuck, '2')
  expect(screen.getByText('A whole number from 5 to 1440.')).toBeVisible()
  expect(save()).toBeDisabled()
  await userEvent.clear(stuck)
  await userEvent.type(stuck, '45')
  await userEvent.clear(ceiling)
  await userEvent.click(save())
  expect(put).toHaveBeenCalledWith('/unattended', { stuck_minutes: 45 })
  expect(put).toHaveBeenCalledWith('/unattended', { turn_hours: null })
  expect(put).not.toHaveBeenCalledWith('/steps', expect.anything())
})

test('When the work is done › More: KOLONİ’s test runs at once and the test processes each may start save within their ranges (S6)', async () => {
  server()
  const put = vi.spyOn(api, 'put').mockImplementation(async (_path, body) => body as never)
  render(<Settings {...base} project={null} picked={CHECKS} />)
  const runs = await screen.findByLabelText('KOLONİ’s test runs at once')
  const workers = screen.getByLabelText('Test processes per run')
  await vi.waitFor(() => expect(runs).toHaveValue('1'))
  expect(workers).toHaveValue('2')
  await openMore()
  await userEvent.clear(runs)
  await userEvent.type(runs, '5')
  expect(screen.getByText('A whole number from 1 to 4.')).toBeVisible()
  expect(save()).toBeDisabled()
  await userEvent.clear(runs)
  await userEvent.type(runs, '2')
  await userEvent.click(save())
  expect(put).toHaveBeenCalledWith('/test-load', { runs_at_once: 2 })
  expect(put).not.toHaveBeenCalledWith('/test-load', { workers: expect.anything() })
})

test('Memory and web › More: what knowledge from a repository or a folder reads at most is read, held to its range and sent only when changed', async () => {
  server()
  const put = vi.spyOn(api, 'put').mockImplementation(async (_path, body) => body as never)
  render(<Settings {...base} project={null} picked={MEMORY} />)
  const files = await screen.findByLabelText('Knowledge reads at most (files)')
  const mb = screen.getByLabelText('Knowledge reads at most (MB)')
  await vi.waitFor(() => expect(files).toHaveValue('50000'))
  expect(mb).toHaveValue('300')
  await openMore()
  await userEvent.clear(mb)
  await userEvent.type(mb, '0')
  expect(screen.getByText('A whole number from 1 to 10240.')).toBeVisible()
  expect(save()).toBeDisabled()
  await userEvent.clear(mb)
  await userEvent.type(mb, '50')
  await userEvent.click(save())
  expect(put).toHaveBeenCalledWith('/knowledge-limits', { max_mb: 50 })
  expect(put).not.toHaveBeenCalledWith('/knowledge-limits', { max_files: expect.anything() })
})

test('When you’re asked and Limits and money: every chat’s sub-agent settings, one line each, sent only when changed; above 8 at once is said in sight', async () => {
  server()
  act(() => useSettings.setState({ settings: { ...appSettings, discussion_budget: 200000 } }))
  const patch = vi
    .spyOn(api, 'patch')
    .mockImplementation(async (_path, body) => ({ ...useSettings.getState().settings, ...(body as object) }) as never)
  render(<Settings {...base} project={project} />)
  await userEvent.click(levels().getByRole('button', { name: /^When you’re asked/ }))
  expect(screen.getByLabelText('Opening a sub-agent')).toHaveValue('auto')
  // Never asking is said in sight: it holds in every chat (0.1.11: the app's).
  const own = 'Sub-agents open on their own, in every chat.'
  expect(screen.queryByText(own)).toBeNull()
  await userEvent.selectOptions(screen.getByLabelText('Opening a sub-agent'), 'Never ask')
  expect(screen.getByText(own).closest('.hint')).toBeNull()
  await userEvent.selectOptions(screen.getByLabelText('Opening a sub-agent'), 'Always ask')
  await userEvent.click(save())
  expect(patch).toHaveBeenLastCalledWith('/settings', { spawn_approval: 'always' })
  await userEvent.click(levels().getByRole('button', { name: /^Limits and money/ }))
  await openMore()
  const depth = screen.getByLabelText('Sub-agent levels')
  expect(screen.getByText('Orchestrator → sub-agent → its own sub-agent')).toBeVisible()
  await userEvent.clear(depth)
  await userEvent.type(depth, '5')
  expect(save()).toBeDisabled()
  await userEvent.clear(depth)
  await userEvent.type(depth, '1')
  expect(screen.getByText('Orchestrator → sub-agent (it opens no more)')).toBeVisible()
  const parallel = screen.getByLabelText('Agents at the same time')
  await userEvent.clear(parallel)
  await userEvent.type(parallel, '9')
  // (Above 8 it may be saved, and is said - not behind ⓘ.)
  const strain = screen.getByText(/This may strain this machine and your subscription\./)
  expect(strain.closest('.hint')).toBeNull()
  const per = screen.getByLabelText('Sub-agents per request')
  await userEvent.clear(per)
  await userEvent.type(per, '21')
  expect(save()).toBeDisabled()
  await userEvent.clear(per)
  await userEvent.type(per, '4')
  // A discussion has no token limit unless one is given (the user, 6 Nov); emptied, the one kept goes.
  const talk = screen.getByLabelText('A discussion’s tokens, at most')
  expect(talk).toHaveValue('200000')
  await userEvent.clear(talk)
  await userEvent.type(talk, '1.5')
  expect(save()).toBeDisabled()
  await userEvent.clear(talk)
  await userEvent.click(save())
  expect(patch).toHaveBeenLastCalledWith('/settings', {
    spawn_max_parallel: 9,
    spawn_max_depth: 1,
    spawn_max_agents: 4,
    discussion_budget: null,
  })
})

test('Limits and money: the monthly budget and a job’s budget up front, every other limit under More limits - the step limit and the unattended ones too (0.1.11) - closed, and “yours” on it where one is not its default (the user, 26 Nov)', async () => {
  server()
  const { unmount } = render(<Settings {...base} project={project} />)
  await userEvent.click(levels().getByRole('button', { name: /^Limits and money/ }))
  const more = folded()
  expect(shownMore()).toHaveAttribute('aria-expanded', 'false')
  await vi.waitFor(() => expect(screen.getByLabelText('Steps an agent may take')).toBeEnabled())
  expect(shownMore()).toHaveTextContent(/^More limits · 10 settings, all at their defaults$/)
  for (const label of ['Monthly budget', 'Stop the work on a message over this many tokens'])
    expect(screen.getByLabelText(label).closest('.set-more-rows'), label).toBeNull()
  for (const label of [
    'At most this many agents at work',
    'Agents at the same time',
    'Sub-agent levels',
    'Sub-agents per request',
    'A discussion’s tokens, at most',
    'Candidates at most',
    'Evolve rounds',
    'Stuck after this many minutes with no progress',
    'An unattended turn runs at most (hours)',
    'Steps an agent may take',
  ])
    expect(screen.getByLabelText(label).closest('.set-more-rows'), label).toBe(more)
  expect(screen.getByLabelText('Monthly budget')).toBeVisible()
  expect(screen.getByLabelText('Agents at the same time')).not.toBeVisible()
  unmount()
  act(() => useSettings.setState({ settings: { ...appSettings, spawn_max_parallel: 4 } }))
  render(<Settings {...base} project={project} />)
  await userEvent.click(levels().getByRole('button', { name: /^Limits and money/ }))
  expect(shownMore()).toHaveTextContent('More limits · 10 settings, 1 yours: Agents at the same time 4')
})

test('Limits and money › More limits: Candidates at most and Evolve rounds are shown as saved, held to their ranges, sent only when changed, and said on More limits while closed where not their default', async () => {
  server()
  const patch = vi
    .spyOn(api, 'patch')
    .mockImplementation(async (_path, body) => ({ ...useSettings.getState().settings, ...(body as object) }) as never)
  const { unmount } = render(<Settings {...base} project={null} picked={LIMITS} />)
  const most = await screen.findByLabelText('Candidates at most')
  const rounds = screen.getByLabelText('Evolve rounds')
  expect(most).toHaveValue('3')
  expect(rounds).toHaveValue('4')
  await openMore()
  // (below each range too: 2 is the least of both)
  for (const [field, range, kept] of [
    [most, 'A whole number from 2 to 5.', '3'],
    [rounds, 'A whole number from 2 to 6.', '4'],
  ] as const) {
    await userEvent.clear(field)
    await userEvent.type(field, '1')
    expect(screen.getByText(range)).toBeVisible()
    expect(save()).toBeDisabled()
    await userEvent.clear(field)
    await userEvent.type(field, kept)
  }
  await userEvent.clear(most)
  await userEvent.type(most, '6')
  expect(screen.getByText('A whole number from 2 to 5.')).toBeVisible()
  expect(save()).toBeDisabled()
  await userEvent.clear(most)
  await userEvent.type(most, '5')
  await userEvent.clear(rounds)
  await userEvent.type(rounds, '7')
  expect(screen.getByText('A whole number from 2 to 6.')).toBeVisible()
  expect(save()).toBeDisabled()
  await userEvent.clear(rounds)
  await userEvent.type(rounds, '6')
  await userEvent.click(save())
  expect(patch).toHaveBeenLastCalledWith('/settings', { candidates_most: 5, evolve_rounds: 6 })
  unmount()
  act(() => useSettings.setState({ settings: { ...appSettings, candidates_most: 2, evolve_rounds: 5 } }))
  render(<Settings {...base} project={project} />)
  await userEvent.click(levels().getByRole('button', { name: /^Limits and money/ }))
  expect(shownMore()).toHaveTextContent('More limits · 10 settings, 2 yours: Candidates at most 2, Evolve rounds 5')
})

test('a value under More limits that cannot be saved keeps it open - the field that says why stays in sight while Save is off; fixed, it closes again (N7)', async () => {
  server()
  render(<Settings {...base} project={project} />)
  await userEvent.click(levels().getByRole('button', { name: /^Limits and money/ }))
  await openMore()
  expect(shownMore()).toHaveAttribute('aria-expanded', 'true')
  const steps = screen.getByLabelText('Sub-agent levels')
  await userEvent.clear(steps)
  await userEvent.type(steps, '0')
  expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  await openMore() // (closed by the user)
  await waitFor(() => expect(shownMore()).toHaveAttribute('aria-expanded', 'true'))
  expect(steps).toBeVisible()
  expect(screen.getByText(/^1 to 4\.$/)).toBeVisible()
  await userEvent.clear(steps)
  await userEvent.type(steps, '3')
  expect(shownMore()).toHaveAttribute('aria-expanded', 'true') // (fixed: not shut under the cursor)
  expect(screen.getByRole('button', { name: 'Save' })).toBeEnabled()
  await openMore()
  await waitFor(() => expect(shownMore()).toHaveAttribute('aria-expanded', 'false'))
})

test('Limits and money: a step limit that cannot be saved keeps its More limits open (N7)', async () => {
  server()
  render(<Settings {...base} project={null} picked={LIMITS} />)
  const steps = await screen.findByLabelText('Steps an agent may take')
  await vi.waitFor(() => expect(steps).toHaveValue('25'))
  await openMore()
  await userEvent.clear(steps)
  await userEvent.type(steps, '1')
  await openMore()
  await waitFor(() => expect(shownMore()).toHaveAttribute('aria-expanded', 'true'))
  expect(steps).toBeVisible()
})

test('what The app’s Agents had (0.1.11) is in the section it belongs to, the rarely changed under its More: each found once, none gone', async () => {
  server()
  render(<Settings {...base} project={project} />)
  const where: [string, (string | RegExp)[], (string | RegExp)[]][] = [
    [
      'How agents work',
      ['Answer in'],
      [
        'Summarise a long context at (%)',
        'Advisor model',
        'New preferences from your words',
        /^Show experimental features/,
      ],
    ],
    ['When you’re asked', ['Judge model'], []],
    ['When the work is done', [], ['KOLONİ’s test runs at once', 'Test processes per run']],
    [
      'Limits and money',
      [],
      [
        'Stuck after this many minutes with no progress',
        'An unattended turn runs at most (hours)',
        'Steps an agent may take',
      ],
    ],
    ['Memory and web', [], ['Knowledge reads at most (files)', 'Knowledge reads at most (MB)']],
  ]
  for (const [section, shown, underMore] of where) {
    await userEvent.click(levels().getByRole('button', { name: new RegExp(`^${section}`) }))
    for (const label of shown) expect(screen.getByLabelText(label).closest('.set-more-rows'), String(label)).toBeNull()
    for (const label of underMore)
      expect(screen.getByLabelText(label).closest('.set-more-rows'), String(label)).toBe(folded())
  }
  // A limit typed away from its default is a change the bar names; More names what is yours once it is saved.
  await userEvent.click(levels().getByRole('button', { name: /^Limits and money/ }))
  const steps = screen.getByLabelText('Steps an agent may take')
  await vi.waitFor(() => expect(steps).toHaveValue('25'))
  await openMore()
  await userEvent.clear(steps)
  await userEvent.type(steps, '40')
  expect(screen.getByRole('status')).toHaveTextContent('1 change not saved: Steps an agent may take')
  expect(shownMore()).toHaveTextContent('More limits · 10 settings, all at their defaults')
})

test('the step limit’s note opens Continue’s extra steps in the Project page’s window, where the open chat has a folder; a plain chat’s says where they are', async () => {
  server()
  const { unmount } = render(<Opened />)
  await userEvent.click(levels().getByRole('button', { name: /^Limits and money/ }))
  await openMore()
  await userEvent.click(screen.getByRole('button', { name: 'its Project page, under Limits' }))
  // Over Settings, which stays as it is under it.
  expect(screen.getByRole('dialog', { name: 'Project · demo' })).toBeVisible()
  expect(screen.getByLabelText('Continue gives this many more steps')).toBeVisible()
  expect(screen.getByRole('region', { name: 'Settings' })).toBeInTheDocument()
  // ...and back: its own note links to the step limit, Settings' More limits open, the focus on the section's heading.
  await userEvent.click(screen.getByRole('button', { name: 'Settings › Limits and money' }))
  expect(screen.queryByRole('dialog', { name: 'Project · demo' })).toBeNull()
  expect(screen.getByLabelText('Steps an agent may take')).toBeVisible()
  expect(screen.getByRole('heading', { name: 'Limits and money' })).toHaveFocus()
  unmount()
  render(<Opened folder={null} />)
  await userEvent.click(levels().getByRole('button', { name: /^Limits and money/ }))
  await openMore()
  expect(screen.getByLabelText('Steps an agent may take').closest('.set-row')).toHaveTextContent(
    'Continue’s extra steps are each project’s: its Project page, under Limits.',
  )
  expect(screen.queryByRole('button', { name: 'its Project page, under Limits' })).toBeNull()
})

test('0.1.11: what a new chat starts with is on the Project page - Ctrl+K’s old name opens its window there, and How agents work has it no more', async () => {
  server()
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<Opened folder={{ ...project, also_in: ['D:/lib'], read_in: ['D:/notes'] }} onSave={onSave} />)
  act(() => useSettings.setState({ settings: appSettings }))
  await userEvent.click(levels().getByRole('button', { name: /^How agents work/ }))
  expect(screen.getByLabelText('Who changes the files')).toBeVisible()
  expect(screen.queryByLabelText('New chats’ teams')).toBeNull()
  expect(screen.queryByRole('list', { name: 'New chats’ other folders' })).toBeNull()
  act(() => useApp.getState().askSettings('new-chats'))
  expect(screen.getByRole('dialog', { name: 'Project · demo' })).toBeVisible()
  expect(screen.getByLabelText('New chats’ teams')).toHaveValue('none')
  expect(
    within(screen.getByRole('list', { name: 'New chats’ other folders' }))
      .getAllByRole('listitem')
      .map(li => li.textContent),
  ).toEqual(['D:/lib read and write', 'D:/notes read only'])
  await userEvent.selectOptions(screen.getByLabelText('New chats’ teams'), 'Orchestrator decides')
  await userEvent.click(screen.getByRole('button', { name: 'Remove D:/notes from new chats' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ teams_mode: 'lead', teams: [], also_in: ['D:/lib'], read_in: [] })
})

test('the Project page, asked for, opens in a window of its own - modal, titled, the focus in it - and goes with its project; Settings has no line of it', async () => {
  server()
  const { rerender } = render(<Opened />)
  // (The way there is ⚙ beside the folder button, the Chats page and Ctrl+K - not Settings' list.)
  expect(screen.queryByText(/has its own page/)).toBeNull()
  expect(levels().queryByRole('button', { name: /Project page/ })).toBeNull()
  act(() => useApp.getState().askSettings('project'))
  const window = screen.getByRole('dialog', { name: 'Project · demo' })
  expect(window).toHaveAttribute('aria-modal', 'true')
  expect(window).toHaveFocus()
  // Its ✕ closes it, nothing changed: nothing asked.
  await userEvent.click(screen.getByRole('button', { name: 'Close the project page' }))
  expect(screen.queryByRole('dialog', { name: 'Project · demo' })).toBeNull()
  // Esc closes it too; another chat's project, or none (the project deleted): it goes, and is not back with it.
  act(() => useApp.getState().askSettings('project'))
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog', { name: 'Project · demo' })).toBeNull()
  act(() => useApp.getState().askSettings('project'))
  rerender(<Opened folder={{ ...project, id: 'o', name: 'other' }} />)
  expect(screen.queryByRole('dialog', { name: /^Project · / })).toBeNull()
  rerender(<Opened />)
  expect(screen.queryByRole('dialog', { name: /^Project · / })).toBeNull()
  expect(screen.getByRole('region', { name: 'Settings' })).toBeVisible()
})

test.each([
  ['a part’s test command on the map', 'Test command for ./', 'project'],
  ['a site to allow', 'Allow a site', 'rules'],
] as const)(
  'typed and not added yet - %s, a field with a button of its own - closing the window asks first too: ✕, Esc, a click beside it; Keep editing keeps it',
  async (_, label, place) => {
    server()
    render(<Opened />)
    act(() => useApp.getState().askSettings(place))
    await userEvent.type(await screen.findByLabelText(label), 'npm test')
    const asked = () => screen.getByRole('alertdialog', { name: 'Close without saving what you changed?' })
    for (const close of [
      () => userEvent.click(screen.getByRole('button', { name: 'Close the project page' })),
      () => userEvent.keyboard('{Escape}'),
      () => userEvent.pointer({ keys: '[MouseLeft]', target: document.querySelector('.modal-back')! }),
    ]) {
      await close()
      await userEvent.click(within(asked()).getByRole('button', { name: 'Keep editing' }))
      expect(screen.getByLabelText(label)).toHaveValue('npm test')
    }
    expect(screen.getByRole('dialog', { name: 'Project · demo' })).toBeVisible()
  },
)

test('closing the Project page’s window with a change not saved asks first - ✕, Esc and a click beside it alike; Keep editing keeps it', async () => {
  server()
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<Opened onSave={onSave} />)
  act(() => useApp.getState().askSettings('project'))
  await userEvent.type(screen.getByLabelText('Measure command'), 'python measure.py')
  const asked = () => screen.getByRole('alertdialog', { name: 'Close without saving what you changed?' })
  await userEvent.click(screen.getByRole('button', { name: 'Close the project page' }))
  await userEvent.click(within(asked()).getByRole('button', { name: 'Keep editing' }))
  await userEvent.keyboard('{Escape}')
  expect(asked()).toBeInTheDocument()
  // (Esc on the question is its no.)
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('alertdialog')).toBeNull()
  await userEvent.pointer({ keys: '[MouseLeft]', target: document.querySelector('.modal-back')! })
  expect(asked()).toBeInTheDocument()
  await userEvent.click(within(asked()).getByRole('button', { name: 'Keep editing' }))
  expect(screen.getByLabelText('Measure command')).toHaveValue('python measure.py')
  await userEvent.click(screen.getByRole('button', { name: 'Close the project page' }))
  await userEvent.click(within(asked()).getByRole('button', { name: 'Close without saving' }))
  expect(screen.queryByRole('dialog', { name: 'Project · demo' })).toBeNull()
  expect(onSave).not.toHaveBeenCalled()
})

test('what is typed in Settings and in the Project page’s window stays as one is left for the other and back, still not saved', async () => {
  server()
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<Opened onSave={onSave} />)
  await userEvent.click(levels().getByRole('button', { name: /^Limits and money/ }))
  await userEvent.type(screen.getByLabelText('Stop the work on a message over this many tokens'), '5000')
  act(() => useApp.getState().askSettings('project'))
  await userEvent.type(screen.getByLabelText('Measure command'), 'python measure.py')
  // Back to Settings, as Ctrl+K or a link asks for a section of it: the window is kept, hidden; Settings as it was.
  act(() => useApp.getState().askSettings('limits'))
  expect(screen.queryByRole('dialog', { name: 'Project · demo' })).toBeNull()
  expect(screen.getByLabelText('Stop the work on a message over this many tokens')).toHaveValue('5000')
  expect(levels().getByRole('button', { name: /^Limits and money/ })).toHaveAccessibleDescription('not saved')
  // And the window again: its own, there too, and its one Save sends it alone.
  act(() => useApp.getState().askSettings('project'))
  expect(screen.getByLabelText('Measure command')).toHaveValue('python measure.py')
  expect(screen.getAllByRole('status').at(-1)).toHaveTextContent('1 change not saved: Measure command')
  await userEvent.click(
    within(screen.getByRole('dialog', { name: 'Project · demo' })).getByRole('button', { name: 'Save' }),
  )
  expect(onSave).toHaveBeenCalledExactlyOnceWith({ measure_command: 'python measure.py' })
})

test('Project › Runs without asking: the project’s sites first, then each chat’s commands by its title, each removed here; the open chat is there even with none', async () => {
  const rules: ChatRules[] = [
    {
      conversation_id: 'c1',
      title: 'Fix the login',
      commands: [{ id: 'r1', conversation_id: 'c1', prefix: 'npm test', danger: '', created_at: 't' }],
      web: [
        {
          id: 'w1',
          conversation_id: 'c1',
          project_id: null,
          kind: 'host',
          host: 'example.com',
          ask_first: false,
          created_at: 't',
        },
      ],
    },
  ]
  server(rules)
  const remove = vi.spyOn(api, 'delete').mockResolvedValue(undefined as never)
  const post = vi.spyOn(api, 'post').mockResolvedValue(undefined as never)
  render(<Opened chat={{ id: 'c9', title: 'Open one' }} />)
  act(() => useApp.getState().askSettings('rules'))
  const sites = screen.getByRole('region', { name: 'Sites agents open' })
  const chats = screen.getByRole('region', { name: 'Commands and requests by chat' })
  expect(sites.compareDocumentPosition(chats) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  const login = await within(chats).findByRole('group', { name: 'Fix the login' })
  // (counted with the project's sites - none here)
  expect(login).toHaveTextContent('Fix the login · 2 run without asking')
  expect(within(chats).getByRole('group', { name: 'Open one' })).toBeInTheDocument()
  await userEvent.click(within(login).getByRole('button', { name: 'Remove rule npm test' }))
  expect(remove).toHaveBeenCalledWith('/allowed-commands/r1')
  await userEvent.click(within(login).getByRole('button', { name: 'Remove rule GET example.com' }))
  expect(remove).toHaveBeenLastCalledWith('/allowed-web/w1')
  await userEvent.type(screen.getByLabelText('Allow GET to a host in Open one'), 'api.example.com{Enter}')
  expect(post).toHaveBeenCalledWith('/conversations/c9/allowed-web', { host: 'api.example.com' })
  // (no Save in its window: each is saved as it is done - Settings' own sections have theirs)
  expect(
    within(screen.getByRole('dialog', { name: 'Project · demo' })).queryByRole('button', { name: 'Save' }),
  ).toBeNull()
})

test('How agents work: Answer in is sent tidied - spaces between words once; “auto” in any case is Auto, and nothing to save when that is what is kept', async () => {
  server()
  const put = vi.spyOn(api, 'put').mockImplementation(async (_path, body) => body as never)
  render(<Settings {...base} project={null} />)
  const language = await screen.findByLabelText('Answer in')
  await vi.waitFor(() => expect(language).toBeEnabled())
  await userEvent.clear(language)
  await userEvent.type(language, '  Brazilian   Portuguese ')
  expect(language).not.toHaveAttribute('aria-invalid')
  await userEvent.click(save())
  expect(put).toHaveBeenLastCalledWith('/answer-in', { answer_in: 'Brazilian Portuguese' })
  await vi.waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(/^Saved$/))
  await userEvent.clear(language)
  await userEvent.type(language, 'x'.repeat(41))
  expect(language).toHaveAttribute('aria-invalid', 'true')
  expect(save()).toBeDisabled()
  expect(screen.getByRole('status')).toHaveTextContent(/^A value here cannot be saved yet/)
  await userEvent.clear(language)
  await userEvent.type(language, ' AUTO ')
  expect(language).not.toHaveAttribute('aria-invalid')
  await userEvent.click(save())
  expect(put).toHaveBeenLastCalledWith('/answer-in', { answer_in: null })
})
