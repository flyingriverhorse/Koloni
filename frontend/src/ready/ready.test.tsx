import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, onTestFinished, test, vi } from 'vitest'
import type { Decision, DecisionLog, Merge, Work, WorkDone } from '../api/types'
import { Rail } from '../shell/Rail'
import { resetStoreForTests, useApp } from '../state/store'
import { agent, conversation, convState, question, run, waitingChange } from '../test-fixtures'
import { readDecisions } from './decisionLog'
import { DECIDED, WORK_HEAD, readyItems } from './ready'
import { ReadyPage } from './ReadyViews'
import { useReady } from './useReady'
import { Finished } from './Finished'
import { sinceSentence } from './work'

/** The Work page's Agents' work (0.2.4): what waits for you, what happened since, who is at work, what finished. (One card at
 *  a time, a press on a card that changed, a typed answer kept: waits.test.tsx.) */

/** The open chat "c", asking a question; another chat "x" of the folder whose agent asks to run a long command. */
const LONG =
  'npm run build -- --mode production && node scripts/check-every-file-of-the-project.mjs --strict --report reports/today.json && echo done'
const here = convState({
  runs: [run('r', 'waiting_approval')],
  questions: [question('q', 'r', { question: 'Which greeting?', created_at: '2026-10-05T10:05:00Z' })],
})
const other = convState({
  conversation: { ...conversation, id: 'x', title: 'Fix the login' },
  runs: [run('rx', 'waiting_approval', { conversation_id: 'x' })],
  // (0.2.1: a command, a web request, a skill never wait on a card - the decision here is a CLI's change)
  fileChanges: [waitingChange('cmd', 'rx', { path: LONG, created_at: '2026-10-05T09:00:00Z' })],
})

const merge = (over: Partial<Merge> = {}): Merge => ({
  id: 'g',
  run_id: 'rx',
  agent_id: 'coder',
  status: 'pending',
  files: [
    { path: 'a.txt', kind: 'new', state: 'ready', whole: false, diff: '', additions: 1, deletions: 0, note: null },
  ],
  kept_in: null,
  check: null,
  commit: null,
  created_at: '2026-10-05T10:06:00Z',
  decided_at: null,
  branch: { name: 'koloni/coder', into: 'main', conflicts: [], dirty: [], note: null },
  ...over,
})
const done = (id: string, over: Partial<WorkDone> = {}): WorkDone => ({
  agent_id: id,
  run_id: 'rx',
  conversation_id: 'x',
  chat: 'Fix the login',
  name: `Coder ${id}`,
  task: `Task ${id}`,
  status: 'completed',
  ended_at: new Date().toISOString(),
  depth: 1,
  where: 'project',
  merge_id: null,
  by_orchestrator: false,
  commit: null,
  files: [],
  ...over,
})
const NOTHING: Work = { at_work: [], watches: [], finished: [], more: false, waiting_more: 0, landed: null }
const EMPTY: DecisionLog = { rows: [], judge_fine: 0, more: false }
const TABS: Partial<Decision> = {
  id: 'noted:n1',
  at: '2026-10-05T10:06:00Z',
  kind: 'noted',
  who: 'orchestrator',
  what: 'Used tabs',
  conversation_id: 'z',
  link: { kind: 'noted', id: 'n1' },
  undo: 'change',
  seen: false,
}

/** What agent `f` left, and each other one, at its end. */
const reportAt = (url: string) => {
  const of = /\/work\/(.+)\/report$/.exec(url)?.[1]
  return of && { report: of === 'f' ? null : `**Done** ${of}`, cut: of === 'a' }
}

/** The server: the project's work as `work` says it, a finished agent's report, a chat's snapshot, `{}` to the rest; every request kept. */
function server(work: Partial<Work> = {}, more: (url: string) => unknown = () => undefined) {
  const asked: string[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      asked.push(`${init?.method ?? 'GET'} ${url}`)
      const said = more(url) ?? reportAt(url) ?? (url.includes('/work') ? { ...NOTHING, ...work } : {})
      return new Response(JSON.stringify(said), { status: 200 })
    }),
  )
  return asked
}

type PageProps = Partial<Parameters<typeof ReadyPage>[0]>

/** The page as App draws it, from the store. */
function Shown(props: PageProps) {
  const waits = useReady()
  const projectId = useApp(s => s.projectId)
  return (
    <ReadyPage
      projectId={projectId}
      waits={waits}
      openChat={async () => {}}
      onOpen={() => {}}
      onDecisions={noDecisions}
      every={60_000}
      {...props}
    />
  )
}
const noDecisions = async () => EMPTY

function Badge() {
  return <Rail view="ready" onView={vi.fn()} theme="dark" onToggleTheme={vi.fn()} waiting={useReady().count} />
}

beforeEach(() => {
  resetStoreForTests()
  localStorage.clear()
  server()
  useApp.setState({ projectId: 'p', conv: here, readyChats: { x: other }, cardsShown: true })
})
afterEach(() => vi.unstubAllGlobals())

test('what stops you, oldest first: each chat’s cards that can be answered now', () => {
  expect(readyItems([here, other]).map(item => item.key)).toEqual(['cmd', 'q'])
})

test('the page: Work, two tabs; what waits for you, the oldest shown, a question answered right there', async () => {
  const answerQuestion = vi.fn(async () => {})
  useApp.setState({ answerQuestion })
  render(<Shown todoOpen={4} />)
  expect(screen.getAllByRole('tab').map(tab => tab.textContent)).toEqual(['Agents’ work', 'To-do · 4'])
  expect(screen.getByText('2 wait for you')).toBeInTheDocument()
  const waits = screen.getByRole('region', { name: 'Waits for you now' })
  expect(within(waits).getAllByRole('group', { name: / · “/ })).toHaveLength(1)
  expect(within(waits).getByRole('group', { name: 'File change: The agent asks · “Fix the login”' })).toBeVisible()
  await userEvent.click(within(waits).getByRole('button', { name: 'Question: Which greeting?' }))
  await userEvent.type(within(waits).getByLabelText('Your answer'), 'hello{Enter}')
  expect(answerQuestion).toHaveBeenCalledWith('q', 'hello')
})

test('nothing waits, nobody works: each part says so in plain words', async () => {
  useApp.setState({ conv: convState(), readyChats: {} })
  render(<Shown />)
  expect(await screen.findByText('No agent is at work')).toBeInTheDocument()
  expect(screen.getByText('Nothing waits for you')).toBeInTheDocument()
  expect(screen.getByText('No agent finished in the last 7 days.')).toBeInTheDocument()
  expect(await screen.findByText('Nothing was decided for you this week.')).toBeInTheDocument()
  expect(screen.queryByText(/Since you last looked|wait for you$/)).toBeNull()
})

test('a chat’s row says who asks as the screen calls them: the Orchestrator, not its record’s Lead', () => {
  useApp.setState({ readyChats: { x: { ...other, agents: [agent('rx', 'waiting')] } } })
  render(<Shown />)
  expect(screen.getByRole('group', { name: 'File change: Orchestrator asks · “Fix the login”' })).toBeInTheDocument()
})

test('KOLONİ’s own card about an agent is for it: the agent asks nothing', () => {
  const card = question('qx', 'rx', {
    leave: true,
    question: 'Researcher came to its limit of 5 steps',
    options: ['Continue (+25 steps)', 'Stop here'],
  })
  useApp.setState({
    readyChats: { x: { ...other, fileChanges: [], agents: [agent('rx', 'waiting')], questions: [card] } },
  })
  render(<Shown />)
  expect(
    screen.getByRole('group', { name: 'Question: KOLONİ asks · for Orchestrator · “Fix the login”' }),
  ).toBeInTheDocument()
})

test('N11: the Orchestrator’s kept copy says “Orchestrator” on its card as over it, never its record’s “Lead”', async () => {
  // (live, 27 Nov 2026: "for Orchestrator" over it, "Lead's changes did not reach the project" on it)
  const kept = merge({ agent_id: 'rx', status: 'kept', kept_in: 'C:/copies/c', branch: null })
  useApp.setState({
    readyChats: {
      x: {
        ...other,
        fileChanges: [],
        runs: [run('rx', 'completed')],
        agents: [agent('rx', 'completed')],
        merges: [kept],
      },
    },
  })
  render(<Shown />)
  // (Not among what finished, as an older server or a plain chat has it: its card is drawn here.)
  await screen.findByText('No agent finished in the last 7 days.')
  await userEvent.click(screen.getByRole('button', { name: 'Ready to take in: Finished work' }))
  const row = screen.getByRole('group', { name: 'Ready to take in: Finished work · by Orchestrator · “Fix the login”' })
  expect(
    within(row).getByText("Orchestrator's changes did not reach the project — take in what it had changed? · 1 file"),
  ).toBeInTheDocument()
  expect(row).not.toHaveTextContent(/Lead/)
})

test('work on its branch that waits: one card, above, with its task and its report - not under Finished too; the rail counts it once', async () => {
  const coder = agent('rx', 'completed', { id: 'coder', role_name: 'Coder', name: 'Coder 2', parent_agent_id: 'rx' })
  const chat = {
    ...other,
    runs: [run('rx', 'completed')],
    fileChanges: [],
    agents: [agent('rx', 'completed'), coder],
    merges: [merge()],
  }
  useApp.setState({ conv: null, readyChats: { x: chat } })
  const stands = done('coder', { name: 'Coder 2', where: 'branch', merge_id: 'g' })
  let finished = [stands, done('b')]
  server({}, url => (url.endsWith('/work') ? { ...NOTHING, finished } : undefined))
  const decideMerge = vi.fn(async () => {
    finished = [{ ...stands, where: 'project' }, done('b')]
    useApp.setState({ readyChats: { x: { ...chat, merges: [merge({ status: 'applied' })] } } })
  })
  useApp.setState({ decideMerge, loadReadyChats: vi.fn(async () => {}) })
  render(
    <>
      <Badge />
      <Shown />
    </>,
  )
  const list = await screen.findByRole('region', { name: 'Finished' })
  expect(screen.getByRole('button', { name: 'Work' })).toHaveAccessibleDescription('1 waiting')
  const card = screen.getByRole('group', { name: 'Ready to take in: Finished work · by Coder 2 · “Fix the login”' })
  expect(within(card).getByRole('heading', { name: 'Task coder' })).toBeInTheDocument()
  expect((await within(card).findByText('Done')).tagName).toBe('STRONG')
  expect(within(card).getByText('The Orchestrator may take it in too.')).toBeInTheDocument()
  expect(within(list).queryByRole('listitem', { name: 'Coder 2: Task coder' })).toBeNull()
  expect(screen.getAllByRole('button', { name: 'Merge' })).toHaveLength(1)
  await userEvent.click(within(card).getByRole('button', { name: 'Merge' }))
  expect(decideMerge).toHaveBeenCalledWith('g', 'approve', {})
  // Taken in: where it is, from its record, and its row under Finished, closed, with nothing to merge.
  expect(await screen.findByText('Task coder: in the project now.')).toBeInTheDocument()
  const row = within(list).getByRole('listitem', { name: 'Coder 2: Task coder' })
  await userEvent.click(within(row).getByRole('button', { name: /in the project$/, expanded: false }))
  expect(within(row).queryByRole('button', { name: /Merge|Discard/ })).toBeNull()
})

test('a finished row opens to its report, how it went in and its files; five, then Show all', async () => {
  const onOpen = vi.fn()
  const files = [
    { path: 'a.py', additions: 80, deletions: 12 },
    { path: 'b.py', additions: 4, deletions: 0 },
  ]
  const commit = { state: 'committed', message: 'Cart total', sha: '3f2a91c0ffee' } as WorkDone['commit']
  const first = done('a', { files, commit, by_orchestrator: true })
  const broke = done('f', { status: 'failed', where: null })
  const asked = server({ finished: [first, broke, ...['1', '2', '3', '4'].map(id => done(id))] })
  render(<Shown onOpen={onOpen} />)
  const list = await screen.findByRole('region', { name: 'Finished' })
  const row = within(list).getByRole('listitem', { name: 'Coder a: Task a' })
  const head = within(row).getByRole('button', { name: /in the project$/ })
  expect(head).toHaveAttribute('aria-expanded', 'false')
  // (Its report is asked for as it opens, no other's.)
  expect(asked.filter(one => one.endsWith('/report'))).toEqual([])
  await userEvent.click(head)
  // (In the look of every report: without it its headings had the browser's own size, larger than the page's.)
  expect((await within(row).findByText('Done')).closest('.wk-report')).toHaveClass('markdown')
  expect(asked.filter(one => one.endsWith('/report'))).toEqual(['GET /api/projects/p/work/a/report'])
  expect(within(row).getByText('Taken in by the Orchestrator')).toBeInTheDocument()
  expect(within(row).getByText('3f2a91c0ff')).toBeInTheDocument()
  expect(within(row).getByText('The rest is in its window.')).toBeInTheDocument()
  // (How many, and how much of them: folded, each by its name.)
  expect(within(row).getByText(/^2 files/)).toHaveTextContent('2 files +84 −12')
  await userEvent.click(within(row).getByText(/^2 files/))
  expect(within(within(row).getByRole('list', { name: 'Its files' })).getAllByRole('listitem')[0]).toHaveTextContent(
    'a.py +80 −12',
  )
  await userEvent.click(within(row).getByRole('button', { name: 'Open its window' }))
  expect(onOpen).toHaveBeenCalledWith('x', { runId: 'rx', agentId: 'a' })
  // One that broke off with nothing on record says how it ended, and no more than is known.
  const failed = within(list).getByRole('listitem', { name: 'Coder f: Task f' })
  await userEvent.click(within(failed).getByRole('button', { name: /failed$/ }))
  expect(await within(failed).findByText('It left no report.')).toBeInTheDocument()
  expect(within(list).queryByRole('listitem', { name: 'Coder 4: Task 4' })).toBeNull()
  await userEvent.click(within(list).getByRole('button', { name: 'Show all 6' }))
  expect(within(list).getByRole('listitem', { name: 'Coder 4: Task 4' })).toBeInTheDocument()
})

test('a finished row you opened stays open and in sight as newer ones finish', async () => {
  server()
  const rows = ['1', '2', '3', '4', '5'].map(id => done(id))
  const finished = (list: WorkDone[]) => (
    <Finished
      projectId="p"
      work={{ finished: list, more: false, waiting_more: 0 }}
      cardOf={() => null}
      waits={() => false}
      onOpen={() => {}}
    />
  )
  const { rerender } = render(finished(rows))
  await userEvent.click(screen.getByRole('button', { name: /Coder 5/ }))
  rerender(finished([done('6'), done('7'), ...rows]))
  expect(screen.getAllByRole('listitem').map(row => row.getAttribute('aria-label'))).toEqual(
    ['6', '7', '1', '2', '3', '5'].map(id => `Coder ${id}: Task ${id}`),
  )
  expect(screen.getByRole('button', { name: /Coder 5/ })).toHaveAttribute('aria-expanded', 'true')
  await userEvent.click(screen.getByRole('button', { name: 'Show all 7' }))
  expect(screen.getAllByRole('listitem')).toHaveLength(7)
  expect(screen.queryByRole('button', { name: /^Show all/ })).not.toBeInTheDocument()
})

test('at work now: agents and GitHub’s checks, each with Open, and Stop where it can be stopped', async () => {
  const onOpen = vi.fn()
  const one: Work['at_work'][number] = {
    id: 'co',
    run_id: 'rx',
    conversation_id: 'x',
    chat: 'Fix the login',
    name: 'Coder',
    depth: 1,
    task: 'Payment form',
    status: 'running',
    model_id: 'claude-haiku-5-5',
    started_at: new Date(Date.now() - 4 * 60_000).toISOString(),
    stoppable: true,
  }
  const lead = { ...one, id: 'le', run_id: 'ry', name: 'Lead', depth: 0, task: null, started_at: null, model_id: null }
  const watch = {
    id: 'w',
    conversation_id: 'x',
    chat: 'Fix the login',
    run_id: 'rx',
    what: '#12',
    status: 'watching' as const,
    done: 31,
    total: 49,
    created_at: 't',
  }
  const asked = server({
    at_work: [
      one,
      lead,
      { ...one, id: 'no', name: 'Look', task: 'Look around', stoppable: false },
      { ...one, id: 'as', name: 'Asks', status: 'waiting_approval' },
    ],
    watches: [watch],
  })
  render(<Shown onOpen={onOpen} />)
  const now = await screen.findByRole('region', { name: 'At work now' })
  await within(now).findByText('Payment form')
  // (One that waits for you is not at work: its card is what the page shows.)
  const [coder, orchestrator, look, github, ...more] = within(now).getAllByRole('listitem')
  expect(more).toEqual([])
  expect(coder).toHaveTextContent('Payment form4 minCoder, on claude-haiku-5-5workingStop')
  // (a long task is cut to one line: its tooltip and its name say all of it)
  expect(within(coder).getByTitle('Payment form')).toHaveAccessibleName(
    'Open Coder: Payment form. working, 4 min, claude-haiku-5-5',
  )
  // What is not known is not said: no model, no time, no progress.
  expect(orchestrator).toHaveTextContent('“Fix the login”OrchestratorworkingStop')
  expect(within(look).queryByRole('button', { name: /^Stop/ })).toBeNull()
  expect(github).toHaveTextContent('Checks of #1231 of 49GitHubStop')
  await userEvent.click(within(coder).getByRole('button', { name: /^Open Coder: / }))
  expect(onOpen).toHaveBeenLastCalledWith('x', { runId: 'rx', agentId: 'co' })
  await userEvent.click(within(coder).getByRole('button', { name: 'Stop Coder' }))
  await userEvent.click(within(orchestrator).getByRole('button', { name: 'Stop Orchestrator' }))
  await userEvent.click(within(github).getByRole('button', { name: 'Stop watching GitHub’s checks of #12' }))
  expect(asked.filter(one => one.startsWith('POST'))).toEqual([
    'POST /api/agents/co/stop',
    'POST /api/runs/ry/cancel',
    'POST /api/ci-watches/w/stop',
  ])
})

test('since you last looked: nothing at the first visit; then from the moment the page was left', async () => {
  const asked = server({ landed: 1, at_work: [] })
  const first = render(<Shown />)
  await screen.findByText('No agent is at work')
  expect(screen.queryByText(/Since you last looked/)).toBeNull()
  expect(asked).toContain('GET /api/projects/p/work')
  first.unmount()
  const left = localStorage.getItem('koloni-work-seen-p')!
  expect(Date.now() - new Date(left).getTime()).toBeLessThan(60_000)
  render(<Shown />)
  const said = (await screen.findByText(/^Since you last looked, \d/)).closest('p')
  expect(said).toHaveTextContent('1 piece of work went into the project.')
  expect(asked).toContain(`GET /api/projects/p/work?since=${encodeURIComponent(left)}`)
  // To-do shown meanwhile: since its own tab was left, not since the look before.
  localStorage.setItem('koloni-work-seen-p', '2026-10-01T00:00:00.000Z')
  act(() => useApp.setState({ readyTab: 'todo' }))
  const again = localStorage.getItem('koloni-work-seen-p')!
  act(() => useApp.setState({ readyTab: 'ready' }))
  await waitFor(() => expect(asked).toContain(`GET /api/projects/p/work?since=${encodeURIComponent(again)}`))
  expect(again).not.toBe('2026-10-01T00:00:00.000Z')
})

test('the sentence’s place is there before it is read, and says nothing yet; what could not be read is said, under who is at work', async () => {
  localStorage.setItem('koloni-work-seen-p', '2026-10-01T22:00:00.000Z')
  server({ landed: 2 })
  let read = (_: typeof EMPTY) => {}
  const later = () => new Promise<typeof EMPTY>(done => (read = done))
  const { container, unmount } = render(<Shown onDecisions={(_, unseen) => (unseen ? later() : noDecisions())} />)
  const said = () => container.querySelector('.wk-since-said')
  expect(said()).toBeEmptyDOMElement()
  await screen.findByText('No agent is at work')
  expect(said()).toBeEmptyDOMElement() // (the work alone does not say it)
  await act(async () => read(EMPTY))
  expect(said()).toHaveTextContent('2 pieces of work went into the project.')
  unmount()
  localStorage.setItem('koloni-work-seen-p', '2026-10-01T22:00:00.000Z')
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => Promise.reject(new Error('down'))),
  )
  const failed = render(<Shown />)
  const alert = await screen.findByText(/^The work could not be read/)
  expect(alert.closest('.wk-cols')).not.toBeNull()
  expect(failed.container.querySelector('.wk-since-said')).toHaveTextContent('What happened could not be read.')
})

test('a look ends as the window goes out of sight or Settings lies over it, not as it is closed later', async () => {
  const hidden = vi.spyOn(document, 'hidden', 'get')
  onTestFinished(() => hidden.mockRestore())
  const hide = (is: boolean) => {
    hidden.mockReturnValue(is)
    document.dispatchEvent(new Event('visibilitychange'))
  }
  const seen = () => localStorage.getItem('koloni-work-seen-p')
  const { rerender, unmount } = render(<Shown />)
  await screen.findByText('No agent is at work')
  act(() => hide(true))
  expect(seen()).not.toBeNull()
  localStorage.setItem('koloni-work-seen-p', '2026-10-01T22:00:00.000Z')
  act(() => void window.dispatchEvent(new Event('pagehide')))
  expect(seen()).toBe('2026-10-01T22:00:00.000Z')
  act(() => hide(false))
  rerender(<Shown covered />)
  expect(seen()).not.toBe('2026-10-01T22:00:00.000Z')
  localStorage.setItem('koloni-work-seen-p', '2026-10-01T22:00:00.000Z')
  unmount()
  expect(seen()).toBe('2026-10-01T22:00:00.000Z')
})

test('a last look that lies ahead - the clock was set back - is none', async () => {
  localStorage.setItem('koloni-work-seen-p', new Date(Date.now() + 86_400_000).toISOString())
  const asked = server({ landed: 0 })
  render(<Shown />)
  await screen.findByText('No agent is at work')
  expect(asked).toContain('GET /api/projects/p/work')
  expect(screen.queryByText(/Since you last looked/)).toBeNull()
})

test('while its chat is at work, work on its branch does not stop you: only under Finished, closed, its card in it', async () => {
  const coder = agent('rx', 'completed', { id: 'coder', role_name: 'Coder', name: 'Coder 2', parent_agent_id: 'rx' })
  const chat = { ...other, fileChanges: [], agents: [agent('rx', 'running'), coder], merges: [merge()] }
  useApp.setState({
    conv: null,
    readyChats: { x: { ...chat, runs: [run('rx', 'running', { conversation_id: 'x' })] } },
  })
  server({ finished: [done('coder', { name: 'Coder 2', where: 'branch', merge_id: 'g' })], waiting_more: 2 })
  render(<Shown />)
  const row = await screen.findByRole('listitem', { name: 'Coder 2: Task coder' })
  expect(screen.getByText('Nothing waits for you')).toBeInTheDocument()
  expect(screen.getByText('And 2 more on their branches, in their chats.')).toBeInTheDocument()
  await userEvent.click(within(row).getByRole('button', { name: /on its branch$/, expanded: false }))
  expect(within(row).getByRole('button', { name: 'Merge' })).toBeInTheDocument()
  // Its files moved between the press and the release: nothing goes in, and it is said.
  const decideMerge = vi.fn(async () => {})
  const moved = merge({ files: [{ ...merge().files[0], additions: 40 }] })
  useApp.setState({ decideMerge })
  fireEvent.pointerDown(within(row).getByRole('button', { name: 'Merge' }))
  act(() =>
    useApp.setState({
      readyChats: { x: { ...chat, merges: [moved], runs: [run('rx', 'running', { conversation_id: 'x' })] } },
    }),
  )
  fireEvent.click(within(row).getByRole('button', { name: 'Merge' }))
  expect(decideMerge).not.toHaveBeenCalled()
  expect(screen.getByRole('alert')).toHaveTextContent('The card changed while you were pressing: nothing was done.')
  // Its answer over and no agent at work: it waits for you.
  act(() =>
    useApp.setState({
      readyChats: { x: { ...chat, runs: [run('rx', 'completed')], agents: [agent('rx', 'completed'), coder] } },
    }),
  )
  expect(
    screen.getByRole('group', { name: 'Ready to take in: Finished work · by Coder 2 · “Fix the login”' }),
  ).toBeInTheDocument()
  expect(screen.getAllByRole('button', { name: 'Merge' })).toHaveLength(1)
})

test('an Orchestrator’s own work: its answer’s last words, and its chat - it has no window', async () => {
  server({ finished: [done('le', { name: 'Lead', depth: 0, task: null })] })
  render(<Shown />)
  const row = await screen.findByRole('listitem', { name: 'Orchestrator: “Fix the login”' })
  await userEvent.click(within(row).getByRole('button', { name: /in the project$/ }))
  expect(await within(row).findByText('Its answer')).toBeInTheDocument()
  expect(within(row).getByRole('button', { name: 'Open chat' })).toBeInTheDocument()
  expect(within(row).queryByRole('button', { name: 'Open its window' })).toBeNull()
})

test('an Orchestrator’s own work says what you asked', async () => {
  server({ finished: [done('le', { name: 'Lead', depth: 0, task: 'Add titleCase' })] })
  render(<Shown />)
  expect(await screen.findByRole('listitem', { name: 'Orchestrator: Add titleCase' })).toBeInTheDocument()
})

test('only To-do looked at is no look at the agents’ work', () => {
  useApp.setState({ readyTab: 'todo' })
  render(<Shown />).unmount()
  expect(localStorage.getItem('koloni-work-seen-p')).toBeNull()
})

test('the sentence: what is known, and no number where it is not', () => {
  expect(sinceSentence(1, 2, 1)).toBe(
    '1 piece of work went into the project, 2 decisions were made, 1 agent is at work.',
  )
  expect(sinceSentence(3, 1, 2)).toBe(
    '3 pieces of work went into the project, 1 decision was made, 2 agents are at work.',
  )
  expect(sinceSentence(0, 0, 0)).toBe('Nothing new.')
  expect(sinceSentence(0, null, 1)).toBe('Decisions were made, 1 agent is at work.')
})

test('asked for an element of it, the page brings it in view with the focus, once', async () => {
  const onAsked = vi.fn()
  render(<Shown asked={DECIDED} onAsked={onAsked} />)
  expect(await screen.findByRole('region', { name: 'Decided for you' })).toHaveFocus()
  expect(onAsked).toHaveBeenCalled()
  // With no project open too: what waits in any chat is there to be asked for.
  onAsked.mockClear()
  act(() => useApp.setState({ conv: null, projectId: null }))
  cleanup()
  render(<Shown asked={WORK_HEAD} onAsked={onAsked} />)
  expect(screen.getByRole('heading', { name: 'Work' })).toHaveFocus()
  expect(onAsked).toHaveBeenCalled()
})

test('the same decision everywhere: answered on Work, another chat’s card is read again and gone; answered in the chat, it leaves Work', async () => {
  const fetch = vi.fn(
    async (url: string) =>
      new Response(
        JSON.stringify(
          url.includes('/work')
            ? NOTHING
            : url.endsWith('/conversations/x?turns=1')
              ? {
                  conversation: other.conversation,
                  messages: [],
                  runs: other.runs,
                  tool_calls: [],
                  file_changes: [],
                  commands: [{ ...other.commands[0], status: 'approved' }],
                  agents: [],
                  channel_messages: [],
                  questions: [],
                  discussions: [],
                  discussion_posts: [],
                  board_posts: [],
                  last_event_id: 1,
                }
              : {},
        ),
        { status: 200 },
      ),
  )
  vi.stubGlobal('fetch', fetch)
  // (The Board still says "x" waits: it is read again because a decision was made on it.)
  useApp.setState({
    everywhere: {
      backlog_waiting: 0,
      limit: null,
      running: 0,
      conflicts: [],
      conversations: [
        { conversation_id: 'x', title: 'Fix the login', merges_pending: 1, turn: null, agents: [], project_id: 'p' },
      ],
    } as never,
  })
  render(<Shown />)
  await userEvent.click(
    within(screen.getByRole('group', { name: 'File change: The agent asks · “Fix the login”' })).getByRole('button', {
      name: 'Approve',
    }),
  )
  expect(fetch.mock.calls.map(([url]) => String(url))).toEqual(
    expect.arrayContaining([
      expect.stringContaining('/api/file-changes/cmd/approve'),
      // (its newest turn, not the whole chat: every older turn that still waits comes with it)
      expect.stringContaining('/api/conversations/x?turns=1'),
    ]),
  )
  await vi.waitFor(() =>
    expect(screen.queryByRole('group', { name: 'File change: The agent asks · “Fix the login”' })).toBeNull(),
  )
  // The open chat's question, answered there (its event): gone from Work too.
  expect(screen.getByText('Which greeting?')).toBeVisible()
  act(() =>
    useApp.setState({ conv: { ...here, questions: [{ ...here.questions[0], status: 'answered', answer: 'hi' }] } }),
  )
  expect(screen.queryByText('Which greeting?')).toBeNull()
})

test('the rail: Work carries its number, the total, and Memory its own; no Board page (0.1.10)', () => {
  render(<Rail view="canvas" onView={vi.fn()} theme="dark" onToggleTheme={vi.fn()} waiting={5} memoryWaiting={2} />)
  expect(screen.getByRole('button', { name: 'Work' })).toHaveAccessibleDescription('5 waiting')
  expect(screen.getByRole('button', { name: 'Memory' })).toHaveAccessibleDescription('2 waiting')
  expect(screen.queryByRole('button', { name: 'Board' })).toBeNull()
  expect(screen.getAllByText('5')).toHaveLength(1)
})

test('Open chat: a card’s row opens its chat', async () => {
  const openChat = vi.fn(async () => {})
  render(<Shown openChat={openChat} />)
  await userEvent.click(
    within(screen.getByRole('group', { name: 'File change: The agent asks · “Fix the login”' })).getByRole('button', {
      name: 'Open chat',
    }),
  )
  expect(openChat).toHaveBeenCalledWith('x')
})

test('a chat answered here that asks again with the same Board row is read again: the badge says 1, not 0', async () => {
  let asking = waitingChange('cmd', 'rx')
  const snapshot = () => ({
    conversation: other.conversation,
    messages: [],
    runs: other.runs,
    tool_calls: [],
    file_changes: [asking],
    commands: [],
    web_requests: [],
    agents: [],
    channel_messages: [],
    questions: [],
    discussions: [],
    discussion_posts: [],
    board_posts: [],
    last_event_id: 1,
  })
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      if (url.includes('/approve')) asking = { ...asking, status: 'approved' }
      return new Response(
        JSON.stringify(url.endsWith('/conversations/x?turns=1') ? snapshot() : url.includes('/work') ? NOTHING : {}),
        { status: 200 },
      )
    }),
  )
  // (The Board's row says "x" waits - before the decision, and the same again once it asks anew.)
  const row = {
    conversation_id: 'x',
    title: 'Fix the login',
    merges_pending: 0,
    turn: null,
    project_id: 'p',
    agents: [{ id: 'a', status: 'waiting_approval', changes_to_approve: 0, questions: 0 }],
  }
  useApp.setState({
    conv: null,
    readyChats: {},
    everywhere: { backlog_waiting: 0, limit: null, running: 0, conflicts: [], conversations: [row] } as never,
  })
  await act(() => useApp.getState().loadReadyChats())
  render(
    <>
      <Badge />
      <Shown />
    </>,
  )
  const ready = screen.getByRole('button', { name: 'Work' })
  expect(ready).toHaveAccessibleDescription('1 waiting')
  await userEvent.click(screen.getByRole('button', { name: 'Approve' }))
  await vi.waitFor(() => expect(ready).not.toHaveAccessibleDescription())
  // It asks again; the next reading of the Board finds the same row.
  asking = waitingChange('cmd2', 'rx')
  await act(() => useApp.getState().loadReadyChats())
  expect(ready).toHaveAccessibleDescription('1 waiting')
})

test('6 waiting chats: no chat is read while no page shows its cards - the badge has the Board’s count; shown, the newest turn of each', async () => {
  const asked: string[] = []
  // (Each chat's newest turn alone: its older turn that still waits comes with it, as the server sends it.)
  const page = (id: string) => ({
    conversation: { ...conversation, id, title: `chat ${id}` },
    messages: [],
    runs: [
      run(`old-${id}`, 'completed', { conversation_id: id }),
      run(`new-${id}`, 'completed', { conversation_id: id }),
    ],
    tool_calls: [],
    file_changes: [waitingChange(`cmd-${id}`, `old-${id}`)],
    commands: [],
    web_requests: [],
    agents: [],
    channel_messages: [],
    questions: [],
    discussions: [],
    discussion_posts: [],
    board_posts: [],
    last_event_id: 1,
  })
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      asked.push(url)
      const id = /conversations\/([^/?]+)\?turns=\d+$/.exec(url)?.[1]
      return new Response(JSON.stringify(id ? page(id) : {}), { status: 200 })
    }),
  )
  const row = (id: string) => ({
    conversation_id: id,
    title: `chat ${id}`,
    merges_pending: 1,
    turn: null,
    project_id: 'p',
    agents: [],
  })
  const ids = ['w0', 'w1', 'w2', 'w3', 'w4', 'w5']
  useApp.setState({
    conv: null,
    readyChats: {},
    everywhere: { backlog_waiting: 0, limit: null, running: 0, conflicts: [], conversations: ids.map(row) } as never,
  })
  useApp.setState({ cardsShown: false })
  await act(() => useApp.getState().loadReadyChats())
  expect(asked).toEqual([])
  const { unmount } = render(<Badge />)
  expect(screen.getByRole('button', { name: 'Work' })).toHaveAccessibleDescription('6 waiting')
  unmount()
  useApp.setState({ cardsShown: true })
  await act(() => useApp.getState().loadReadyChats())
  expect(asked.sort()).toEqual(ids.map(id => `/api/conversations/${id}?turns=1`))
  render(<Badge />)
  // (each chat's change to answer)
  expect(screen.getByRole('button', { name: 'Work' })).toHaveAccessibleDescription('6 waiting')
  // The page left: their cards are let go, and the count stays.
  act(() => useApp.setState({ cardsShown: false }))
  await act(() => useApp.getState().loadReadyChats())
  expect(useApp.getState().readyChats).toEqual({})
  expect(screen.getByRole('button', { name: 'Work' })).toHaveAccessibleDescription('6 waiting')
})

test('a chat that waits and is not read has a line with the way to it: the page never says less than the rail', () => {
  const row = { conversation_id: 'w', title: 'Pay page', merges_pending: 2, turn: null, project_id: 'p', agents: [] }
  useApp.setState({ conv: null, readyChats: {}, everywhere: { conversations: [row] } as never })
  render(<Shown />)
  const line = within(screen.getByRole('list', { name: 'What waits in chats not open here' })).getByRole('listitem')
  expect(line).toHaveTextContent('2 things wait in “Pay page”')
  expect(within(line).getByRole('button', { name: 'Open chat “Pay page”' })).toBeInTheDocument()
})

test('Work and the rail show the open project’s; All projects picked on Chats, or no project open, every one’s', async () => {
  // (Beside this project's x: chat z of project q asks a question.)
  const elsewhere = convState({
    conversation: { ...conversation, id: 'z', title: 'Ship it', project_id: 'q' },
    runs: [run('rz', 'waiting_approval', { conversation_id: 'z' })],
    questions: [question('qz', 'rz', { question: 'Which branch?', created_at: '2026-10-05T10:06:00Z' })],
  })
  useApp.setState({ readyChats: { x: other, z: elsewhere } })
  server({}, url =>
    url.startsWith('/api/decisions?')
      ? { rows: [TABS], judge_fine: 0 }
      : url.includes('/decisions?')
        ? EMPTY
        : undefined,
  )
  render(
    <>
      <Badge />
      <Shown onDecisions={(since, unseen) => readDecisions(useApp.getState().projectId, since, unseen)} />
    </>,
  )
  await screen.findByText('No agent is at work')
  expect(screen.queryByText(/Used tabs/)).toBeNull()
  const work = screen.getByRole('button', { name: 'Work' })
  expect(work).toHaveAccessibleDescription('2 waiting')
  expect(screen.getByRole('group', { name: 'File change: The agent asks · “Fix the login”' })).toBeInTheDocument()
  expect(screen.queryByText('Which branch?')).toBeNull()
  act(() => useApp.setState({ everyProject: true }))
  expect(work).toHaveAccessibleDescription('3 waiting')
  expect(screen.getByText('Which branch?')).toBeInTheDocument()
  // No project open (no chat, or a plain one): every project's cards, and no project's work.
  act(() => useApp.setState({ conv: null, projectId: null, everyProject: false }))
  expect(work).toHaveAccessibleDescription('2 waiting')
  expect(screen.getByText('Which branch?')).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: /^Finished/ })).toBeNull()
  // What was decided in the chats with none is there (K35: such a row was on no page).
  expect(await screen.findByRole('region', { name: 'Decided for you' })).toHaveTextContent('Used tabs')
})
