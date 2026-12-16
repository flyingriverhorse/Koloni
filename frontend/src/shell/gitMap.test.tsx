import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ApiError, api } from '../api/client'
import type { GitStatus as Git, Merge, Run } from '../api/types'
import { MessageList } from '../chat/MessageList'
import { useApp } from '../state/store'
import { agent, conversation, convState, fileChange, run } from '../test-fixtures'
import { MergeCard } from '../changes/MergeCard'
import { useScm } from '../git/scm'
import { SourceControl } from '../git/SourceControl'
import { GitStatus } from './GitStatus'
import { gitLabel, gitRows } from './gitMap'

afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.restoreAllMocks()
  useScm.setState({ open: false, focusAsked: false })
})

const PICKER = { name: 'Switch to a branch' }

const git = (over: Partial<Git> = {}): Git => ({
  branch: 'main',
  changed: 4,
  worktrees: [{ path: 'C:/p', branch: 'main', here: true }],
  branches: [],
  current: null,
  switch_blocked: null,
  reports: [],
  ...over,
})

const merge = (status: Merge['status'], over: Partial<Merge> = {}): Merge => ({
  id: `g-${status}`,
  run_id: 'r',
  agent_id: 'docs',
  status,
  files: [],
  kept_in: null,
  created_at: '2026-10-21T21:00:00Z',
  decided_at: null,
  ...over,
})

test('the top bar says the branch, what is not committed, and the other worktrees', () => {
  expect(gitLabel(git())).toBe('⑂ main · 4 changed')
  expect(gitLabel(git({ changed: 0 }))).toBe('⑂ main')
  expect(
    gitLabel(
      git({ branch: '', changed: 1, worktrees: [...git().worktrees, { path: 'C:/w', branch: 'fix', here: false }] }),
    ),
  ).toBe('⑂ no branch · 1 changed · 1 worktree')
})

test('each copy says how it stands in words, and how it gets back to the project’s branch', () => {
  const state = convState({
    runs: [run('r')],
    agents: [
      agent('r', 'running', { id: 'lead' }),
      agent('r', 'running', {
        id: 'coder',
        parent_agent_id: 'lead',
        name: 'Coder',
        role_name: 'Coder',
        depth: 1,
        provider_name: 'Codex',
        copy: { state: 'own', on_branch: 'koloni/coder-1' },
      }),
      agent('r', 'completed', {
        id: 'docs',
        parent_agent_id: 'lead',
        name: 'Docs writer',
        role_name: 'Writer',
        depth: 1,
        copy: { state: 'own' },
      }),
      agent('r', 'failed', {
        id: 'tester',
        parent_agent_id: 'lead',
        name: 'Tester',
        role_name: 'Tester',
        depth: 1,
        copy: { state: 'own' },
      }),
    ],
    fileChanges: [
      fileChange('c1', 'r', { agent_id: 'coder', path: 'a.ts', status: 'in_copy' }),
      fileChange('c2', 'r', { agent_id: 'coder', path: 'a.ts', status: 'in_copy' }),
      fileChange('c3', 'r', { agent_id: 'coder', path: 'b.ts', status: 'in_copy' }),
    ],
    merges: [merge('pending'), merge('interrupted', { id: 'k', agent_id: 'tester', kept_in: 'C:/kept' })],
  })
  const rows = gitRows(git(), state)
  expect(rows.map(r => [r.section, r.what, r.state, r.small, r.act?.label])).toEqual([
    [
      'copies',
      'Coder',
      'working',
      '2 files so far · works on branch koloni/coder-1 (Codex) · waits on its card when it finishes: the Orchestrator or you take it into main',
      'See changes',
    ],
    [
      'copies',
      'Docs writer',
      'finished, waits for you',
      'works in its own copy · goes into main when you take it in',
      'Take in…',
    ],
    ['copies', 'Tester', 'kept', 'in its copy · nothing was taken · goes in only once it is taken in', 'Look'],
  ])
  // Whatever the chat's level or the turn - a To-do task's, one where a team's recipe ran - it waits on its card when
  // it finishes: KOLONİ takes nothing in by itself.
  const unasked = { ...state, conversation: { ...conversation, permission_mode: 'full_auto' as const } }
  const task = { ...unasked, runs: [run('r', 'running', { task_id: 't' })] }
  const recipe = { ...unasked, runs: [run('r', 'running', { teams: [{} as NonNullable<Run['teams']>[number]] })] }
  for (const one of [unasked, task, recipe])
    expect(gitRows(git(), one)[0].small).toBe(
      '2 files so far · works on branch koloni/coder-1 (Codex) · waits on its card when it finishes: the Orchestrator or you take it into main',
    )
  // A plain copy is a recipe step's candidate's: no card waits for it - the pick decides.
  const candidate = {
    ...state,
    agents: state.agents.map(one => (one.id === 'coder' ? { ...one, copy: { state: 'own' as const } } : one)),
  }
  expect(gitRows(git(), candidate)[0].small).toBe(
    "2 files so far · works in its own copy (Codex) · no card: the pick brings the winner into its lead's branch, the others stay on disk",
  )
})

test('other branches are compared with the project’s, and what an agent said is held against git', () => {
  const rows = gitRows(
    git({
      branches: [
        {
          name: 'fix-login',
          ref: 'refs/heads/fix-login',
          remote: false,
          ahead: 3,
          behind: 0,
          joined: false,
          worktree: 'C:\\w\\fix',
          sha: null,
          subject: null,
          last_at: null,
        },
        {
          name: 'docs',
          ref: 'refs/heads/docs',
          remote: false,
          ahead: 0,
          behind: 2,
          joined: true,
          worktree: null,
          sha: 'd0c5',
          subject: 'docs',
          last_at: null,
        },
        {
          name: 'spike',
          ref: 'refs/remotes/origin/spike',
          remote: true,
          ahead: 1,
          behind: 1,
          joined: false,
          worktree: null,
          sha: null,
          subject: null,
          last_at: null,
        },
      ],
      reports: [
        {
          agent: 'Codex',
          branch: 'fix-login',
          worktree: null,
          commits: 3,
          merge_into: 'main',
          why: 'a fix',
          at: null,
          seen: true,
        },
        {
          agent: 'Coder',
          branch: 'gone',
          worktree: null,
          commits: null,
          merge_into: null,
          why: 'tried',
          at: null,
          seen: false,
        },
      ],
    }),
    null,
  )
  expect(rows.map(r => [r.section, r.what, r.state, r.small])).toEqual([
    [
      'branches',
      'Codex said it made the branch fix-login',
      'not joined',
      'in its own folder C:\\w\\fix · 3 commits ahead of main · said by Codex: goes into main',
    ],
    ['branches', 'Branch docs', 'joined ✓', 'already in main · d0c5 docs'],
    ['branches', 'Remote branch spike', 'not joined', '1 commit ahead of main · 1 behind · nobody said where it goes'],
    ['said', 'Coder said it made the branch gone', 'not seen in git', 'tried'],
  ])
})

test('KOLONİ’s line on a turn’s git is said in the chat, with Show git', async () => {
  const onShowGit = vi.fn()
  const state = convState({
    runs: [run('r', 'completed')],
    messages: [
      {
        id: 'g',
        conversation_id: 'c',
        run_id: 'r',
        agent_id: null,
        role: 'git',
        content: 'Codex switched the project to branch fix-login during this answer (it was on main). Not reported.',
        from_agent_id: null,
        delivered_at: null,
        discussion_id: null,
        created_at: '2026-10-21T21:52:00Z',
        status: 'complete',
      } as never,
    ],
  })
  render(
    <MessageList
      state={state}
      onRemoveQueued={() => {}}
      onOpenChange={() => {}}
      onDecide={async () => {}}
      onDecideCommand={async () => {}}
      onShowGit={onShowGit}
    />,
  )
  expect(screen.getByRole('note')).toHaveTextContent(
    'Codex switched the project to branch fix-login during this answer (it was on main). Not reported.Show git',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Show git' }))
  expect(onShowGit).toHaveBeenCalled()
})

test('B-186: the top bar reads git again as a change reaches the project after its turn - a take in, an Undo', async () => {
  const read = vi.spyOn(api, 'get').mockResolvedValue(git())
  const state = convState({
    runs: [run('r', 'completed')],
    fileChanges: [fileChange('f1', 'r', { status: 'proposed' })],
    merges: [merge('pending')],
  })
  useApp.setState({ conv: state })
  render(<GitStatus projectId="p" />)
  await screen.findByRole('button', { name: /main · 4 changed/ })
  const before = read.mock.calls.length
  // (a change written in a copy has not reached the project: nothing is read for it)
  act(() =>
    useApp.setState({
      conv: {
        ...state,
        fileChanges: [fileChange('f1', 'r', { status: 'in_copy' }), fileChange('f2', 'r', { status: 'proposed' })],
      },
    }),
  )
  await new Promise(resolve => setTimeout(resolve, 50))
  expect(read.mock.calls.length).toBe(before)
  act(() => useApp.setState({ conv: { ...state, merges: [merge('applied')] } }))
  await waitFor(() => expect(read.mock.calls.length).toBe(before + 1))
  act(() =>
    useApp.setState({
      conv: { ...state, merges: [merge('applied')], fileChanges: [fileChange('f1', 'r', { status: 'reverted' })] },
    }),
  )
  await waitFor(() => expect(read.mock.calls.length).toBe(before + 2))
  read.mockRestore()
})

test('the open picker reads git again a few seconds after each answer - not while the page is out of sight; a closed one does not', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  const read = vi.spyOn(api, 'get').mockResolvedValue(git())
  useApp.setState({ conv: null })
  render(<GitStatus projectId="p" />)
  const button = await screen.findByRole('button', { name: /main · 4 changed/ })
  await act(() => vi.advanceTimersByTimeAsync(9000))
  expect(read).toHaveBeenCalledTimes(1)
  act(() => button.click())
  await waitFor(() => expect(read).toHaveBeenCalledTimes(2))
  await act(() => vi.advanceTimersByTimeAsync(3000))
  expect(read).toHaveBeenCalledTimes(3)
  act(() => button.click())
  // (the one already asked for is the last)
  await act(() => vi.advanceTimersByTimeAsync(9000))
  expect(read).toHaveBeenCalledTimes(4)
  // Open while the page is out of sight (another tab in front): read as it opens, then nothing; in sight again, read.
  const sight = vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('hidden')
  await act(async () => button.click())
  await waitFor(() => expect(read).toHaveBeenCalledTimes(5))
  await act(() => vi.advanceTimersByTimeAsync(10_000))
  expect(read).toHaveBeenCalledTimes(5)
  sight.mockReturnValue('visible')
  await act(() => vi.advanceTimersByTimeAsync(3000))
  expect(read).toHaveBeenCalledTimes(6)
  read.mockRestore()
})

test('a section of where the work is reads git again as it opens - and no more while it stays open', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  const read = vi
    .spyOn(api, 'get')
    .mockImplementation(
      async (path: string) => (path.endsWith('/git') ? git({ branches: [branch('feature')] }) : null) as never,
    )
  const reads = () => read.mock.calls.filter(([path]) => String(path).endsWith('/git')).length
  useApp.setState({ conv: null })
  useScm.setState({ open: true })
  render(
    <>
      <GitStatus projectId="p" />
      <SourceControl projectId="p" />
    </>,
  )
  const others = await screen.findByRole('group', { name: 'Branches' })
  await act(() => vi.advanceTimersByTimeAsync(500))
  const before = reads()
  act(() => (others.querySelector('summary') as HTMLElement).click())
  await waitFor(() => expect(reads()).toBe(before + 1))
  expect(others).toHaveAttribute('open')
  await act(() => vi.advanceTimersByTimeAsync(10_000))
  expect(reads()).toBe(before + 1)
  read.mockRestore()
})

test('what is open keeps what it shows through a read with no answer; with nothing read yet, or nothing open, there is no git', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  const read = vi.spyOn(api, 'get').mockResolvedValueOnce(null).mockResolvedValue(git())
  useApp.setState({ conv: null })
  render(<GitStatus projectId="p" />)
  await waitFor(() => expect(read).toHaveBeenCalledTimes(1))
  expect(screen.queryByRole('button', { name: /main/ })).toBeNull()
  expect(useScm.getState().git).toBeNull()
  // Show git, in the chat: the Source Control bar opens, and git is read again for it.
  act(() => useApp.setState({ gitAsked: useApp.getState().gitAsked + 1 }))
  const button = await screen.findByRole('button', { name: /main · 4 changed/ })
  expect(useScm.getState().open).toBe(true)
  expect(read).toHaveBeenCalledTimes(2)
  act(() => button.click())
  const picker = await screen.findByRole('dialog', PICKER)
  await waitFor(() => expect(read).toHaveBeenCalledTimes(3))
  // (git slower than its 5 s, then the server not reached)
  read.mockResolvedValueOnce(null).mockRejectedValueOnce(new Error('offline'))
  for (const _ of [1, 2]) await act(() => vi.advanceTimersByTimeAsync(3500))
  expect(read).toHaveBeenCalledTimes(5)
  expect(picker).toBeInTheDocument()
  expect(useApp.getState().gitBranch).toBe('main')
  // The picker closed, the bar still open: its strip and sections keep what was read too.
  act(() => button.click())
  await act(() => vi.advanceTimersByTimeAsync(3500)) // (the one already asked for)
  const before = read.mock.calls.length
  read.mockResolvedValue(null)
  act(() => useScm.getState().readAgain())
  await waitFor(() => expect(read).toHaveBeenCalledTimes(before + 1))
  await act(() => vi.advanceTimersByTimeAsync(50))
  expect(useScm.getState().git?.branch).toBe('main')
  // Nothing open: no answer, no git.
  act(() => useScm.getState().setOpen(false))
  act(() => useScm.getState().readAgain())
  await waitFor(() => expect(useScm.getState().git).toBeNull())
  expect(screen.queryByRole('button', { name: /main/ })).toBeNull()
  read.mockRestore()
})

test('a read on its way as the branch is switched does not put the old branch back', async () => {
  let answer: (seen: Git) => void = () => {}
  const read = vi.spyOn(api, 'get').mockResolvedValueOnce(git({ branches: [branch('feature')] }))
  const post = vi.spyOn(api, 'post').mockResolvedValue(git({ branch: 'feature', changed: 0 }))
  useApp.setState({ conv: null })
  render(<GitStatus projectId="p" />)
  const button = await screen.findByRole('button', { name: /main · 4 changed/ })
  // (the read as it opens is still on its way as the switch is answered: main, from before it)
  read.mockImplementationOnce(() => new Promise(resolve => (answer = resolve as (seen: Git) => void)))
  read.mockResolvedValue(git({ branch: 'feature', changed: 0 }))
  await userEvent.click(button)
  await userEvent.click(screen.getByRole('option', { name: /feature/ }))
  expect(await screen.findByRole('button', { name: '⑂ feature' })).toBeInTheDocument()
  act(() => answer(git({ branches: [branch('feature')] })))
  await waitFor(() => expect(read.mock.calls.length).toBeGreaterThanOrEqual(3))
  expect(screen.getByRole('button', { name: '⑂ feature' })).toBeInTheDocument()
  expect(useApp.getState().gitBranch).toBe('feature')
  read.mockRestore()
  post.mockRestore()
})

test('a switch is a branch read after another one: not the first read, nor the same branch again after a read that failed', async () => {
  // (Seen 20 Nov: the first read as the page loaded made the Workspace anew - the file just picked in it gone.)
  const read = vi
    .spyOn(api, 'get')
    .mockResolvedValueOnce(git())
    .mockRejectedValueOnce(new Error('offline'))
    .mockResolvedValueOnce(git())
    .mockResolvedValue(git({ branch: 'feature' }))
  useApp.setState({ conv: null })
  const from = useApp.getState().gitSwitches
  render(<GitStatus projectId="p" />)
  await screen.findByRole('button', { name: /main/ })
  // (read again as each turn ends)
  const ended = async (n: number) => {
    act(() => useApp.setState({ conv: convState({ runs: [run(`r${n}`, 'completed', { ended_at: 't' })] }) }))
    await waitFor(() => expect(read).toHaveBeenCalledTimes(n))
  }
  await ended(2)
  await waitFor(() => expect(useApp.getState().gitBranch).toBeNull())
  await ended(3)
  await waitFor(() => expect(useApp.getState().gitBranch).toBe('main'))
  expect(useApp.getState().gitSwitches).toBe(from)
  await ended(4)
  await waitFor(() => expect(useApp.getState().gitBranch).toBe('feature'))
  expect(useApp.getState().gitSwitches).toBe(from + 1)
  read.mockRestore()
})

test('another project’s first branch read is no switch: its Workspace is new already', async () => {
  const read = vi
    .spyOn(api, 'get')
    .mockResolvedValueOnce(git())
    .mockResolvedValue(git({ branch: 'dev' }))
  useApp.setState({ conv: null })
  const from = useApp.getState().gitSwitches
  const { rerender } = render(<GitStatus projectId="a" />)
  await waitFor(() => expect(useApp.getState().gitBranch).toBe('main'))
  rerender(<GitStatus projectId="b" />)
  await waitFor(() => expect(useApp.getState().gitBranch).toBe('dev'))
  expect(useApp.getState().gitSwitches).toBe(from)
  read.mockRestore()
})

const branch = (name: string, over: Partial<Git['branches'][number]> = {}): Git['branches'][number] => ({
  name,
  ref: `refs/heads/${name}`,
  remote: false,
  ahead: 1,
  behind: 0,
  joined: false,
  worktree: null,
  sha: 'a1b2c3d',
  subject: 'fix the login',
  last_at: null,
  ...over,
})

test('the branch picker: New branch and the local branches, the one the project is on marked; a click switches, and a row that cannot be switched to says why', async () => {
  const branches = [
    branch('feature'),
    branch('origin/feature', { ref: 'refs/remotes/origin/feature', remote: true }),
    branch('side', { worktree: 'C:/w/side' }),
  ]
  const read = vi
    .spyOn(api, 'get')
    .mockResolvedValue(git({ branches, current: branch('main', { ahead: 0, subject: 'as it was' }) }))
  // (switched, the project is on feature: what git is read as after it, too)
  const post = vi.spyOn(api, 'post').mockImplementation(async () => {
    read.mockResolvedValue(git({ branch: 'feature', changed: 0, branches: [branch('main')] }))
    return git({ branch: 'feature', changed: 0, branches: [branch('main')] })
  })
  useApp.setState({ conv: null })
  render(<GitStatus projectId="p" />)
  const button = await screen.findByRole('button', { name: /main · 4 changed/ })
  expect(button).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(button)
  expect(button).toHaveAttribute('aria-expanded', 'true')
  const picker = screen.getByRole('dialog', PICKER)
  expect(within(picker).getByRole('combobox', PICKER)).toHaveFocus()
  expect(within(picker).getByRole('combobox', PICKER)).toHaveAttribute('placeholder', 'Switch to a branch…')
  // (a remote's branch is not in it: nothing switches to one; each row its branch and a short note)
  const options = () => within(screen.getByRole('listbox', { name: 'Branches' })).getAllByRole('option')
  expect(options().map(one => one.textContent)).toEqual([
    '+ New branch…',
    'maina1b2c3d · 4 changed',
    'feature1 ahead · a1b2c3d',
    'sideopen in its own folder',
  ])
  const [, here, feature, side] = options()
  expect(here).toHaveAttribute('aria-current', 'true')
  expect(feature).not.toHaveAttribute('aria-current')
  expect(feature).toHaveAttribute('title', 'the project goes onto feature')
  // (one open in another worktree: git switches to it only there)
  expect(side).toHaveAttribute('aria-disabled', 'true')
  expect(side).toHaveAttribute('title', 'open in its own folder C:/w/side: git switches to it only there')
  // Nothing else is in it: no button, no other list - the old map's rows are in the Source Control bar.
  expect(within(picker).queryAllByRole('button')).toEqual([])
  expect(screen.queryByText('Where the work is')).toBeNull()
  await userEvent.click(side)
  expect(post).not.toHaveBeenCalled()
  await userEvent.click(feature)
  expect(post).toHaveBeenCalledWith('/projects/p/git/switch', { name: 'feature', new: false })
  // (switched: the picker closes, the focus back on its button)
  const now = await screen.findByRole('button', { name: '⑂ feature' })
  await waitFor(() => expect(screen.queryByRole('dialog', PICKER)).toBeNull())
  expect(now).toHaveFocus()
  expect(useApp.getState().gitBranch).toBe('feature')
  // The branch the project is on: a click only closes.
  await userEvent.click(now)
  await userEvent.click(screen.getByRole('option', { name: /^feature/ }))
  expect(screen.queryByRole('dialog', PICKER)).toBeNull()
  expect(post).toHaveBeenCalledTimes(1)
  const why = 'Coder is at work — wait for the answer to end'
  read.mockResolvedValue(git({ branch: 'feature', branches: [branch('main')], switch_blocked: why }))
  // (read again as it opens)
  await userEvent.click(screen.getByRole('button', { name: /⑂ feature/ }))
  expect(await screen.findByText(`Can't switch branches now: ${why}.`)).toBeInTheDocument()
  // (said with the field, too: a screen reader reads why beside it)
  expect(screen.getByRole('combobox', PICKER)).toHaveAccessibleDescription(`Can't switch branches now: ${why}.`)
  for (const name of [/New branch/, /^main/]) {
    const row = screen.getByRole('option', { name })
    expect(row).toHaveAttribute('aria-disabled', 'true')
    expect(row).toHaveAttribute('title', why)
    await userEvent.click(row)
  }
  expect(screen.queryByRole('textbox', { name: 'New branch name' })).toBeNull()
  expect(post).toHaveBeenCalledTimes(1)
  read.mockRestore()
  post.mockRestore()
})

test('the picker by keyboard: typing filters, the arrows move, Enter switches; Esc closes it, the focus back on its button', async () => {
  const branches = [branch('feature'), branch('fix-login'), branch('docs')]
  const read = vi.spyOn(api, 'get').mockResolvedValue(git({ branches }))
  const post = vi.spyOn(api, 'post').mockImplementation(async () => {
    read.mockResolvedValue(git({ branch: 'fix-login', branches }))
    return git({ branch: 'fix-login', branches })
  })
  useApp.setState({ conv: null })
  render(<GitStatus projectId="p" />)
  const button = await screen.findByRole('button', { name: /main · 4 changed/ })
  button.focus()
  await userEvent.keyboard('{Enter}')
  const field = screen.getByRole('combobox', PICKER)
  expect(field).toHaveFocus()
  const chosen = () => screen.getByRole('option', { selected: true })
  // (the row the arrows are on is the one the field points at)
  expect(chosen()).toHaveTextContent('+ New branch…')
  expect(field).toHaveAttribute('aria-activedescendant', chosen().id)
  expect(field).toHaveAttribute('aria-controls', screen.getByRole('listbox', { name: 'Branches' }).id)
  await userEvent.keyboard('f')
  expect(screen.getAllByRole('option').map(one => one.textContent)).toEqual([
    'feature1 ahead · a1b2c3d',
    'fix-login1 ahead · a1b2c3d',
  ])
  expect(chosen()).toHaveTextContent('feature')
  await userEvent.keyboard('{ArrowDown}')
  expect(chosen()).toHaveTextContent('fix-login')
  expect(field).toHaveAttribute('aria-activedescendant', chosen().id)
  await userEvent.keyboard('{ArrowDown}') // (round to the first)
  expect(chosen()).toHaveTextContent('feature')
  await userEvent.keyboard('{ArrowUp}')
  expect(chosen()).toHaveTextContent('fix-login')
  expect(field).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(post).toHaveBeenCalledWith('/projects/p/git/switch', { name: 'fix-login', new: false })
  await waitFor(() => expect(screen.queryByRole('dialog', PICKER)).toBeNull())
  // What fits no branch lists none, and Enter does nothing.
  const now = screen.getByRole('button', { name: /fix-login/ })
  expect(now).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  await userEvent.keyboard('zzz{Enter}')
  expect(screen.queryAllByRole('option')).toEqual([])
  expect(post).toHaveBeenCalledTimes(1)
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog', PICKER)).toBeNull()
  expect(now).toHaveFocus()
  // A click elsewhere closes it too.
  await userEvent.click(now)
  expect(screen.getByRole('dialog', PICKER)).toBeInTheDocument()
  await userEvent.click(document.body)
  expect(screen.queryByRole('dialog', PICKER)).toBeNull()
  read.mockRestore()
  post.mockRestore()
})

test('K-dallar: a Take in card says its copy was made on another branch than the project is on now', () => {
  const card = () =>
    render(
      <MergeCard merge={merge('pending', { agent_id: 'coder', files: [] })} name="Coder" onDecide={async () => {}} />,
    )
  useApp.setState({
    conv: convState({ agents: [agent('r', 'completed', { id: 'coder', copy: { state: 'own', branch: 'main' } })] }),
    gitBranch: 'main',
  })
  card()
  expect(screen.queryByText(/made on/)).toBeNull()
  cleanup()
  useApp.setState({ gitBranch: 'feature-x' })
  card()
  expect(screen.getByRole('note')).toHaveTextContent('made on main, the project is now on feature-x')
})

test('K-dallar: New branch from here - a name, then the server makes it where the project stands; not while something holds the project', async () => {
  const read = vi.spyOn(api, 'get').mockResolvedValue(git())
  const post = vi
    .spyOn(api, 'post')
    .mockRejectedValueOnce(
      new ApiError(422, "'a..b' is not a name git takes for a branch", "'a..b' is not a name git takes for a branch"),
    )
    .mockImplementation(async () => {
      read.mockResolvedValue(git({ branch: 'fix/login' }))
      return git({ branch: 'fix/login' })
    })
  useApp.setState({ conv: null })
  render(<GitStatus projectId="p" />)
  await userEvent.click(await screen.findByRole('button', { name: /main · 4 changed/ }))
  // K-git-not: folded behind its row; it opens with the focus in the name, and Esc or an empty blur folds it - not the picker.
  const picker = screen.getByRole('dialog', PICKER)
  const toggle = screen.getByRole('option', { name: '+ New branch…' })
  expect(screen.queryByRole('textbox', { name: 'New branch name' })).toBeNull()
  await userEvent.click(toggle)
  expect(screen.getByRole('textbox', { name: 'New branch name' })).toHaveFocus()
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('textbox', { name: 'New branch name' })).toBeNull()
  expect(picker).toBeInTheDocument()
  expect(screen.getByRole('combobox', PICKER)).toHaveFocus()
  // (Enter on its row, the first: opened from the keyboard)
  await userEvent.keyboard('{Enter}')
  expect(screen.getByRole('textbox', { name: 'New branch name' })).toHaveFocus()
  await userEvent.click(picker)
  expect(screen.queryByRole('textbox', { name: 'New branch name' })).toBeNull()
  await userEvent.click(toggle)
  const made = screen.getByRole('button', { name: 'Create' })
  expect(made).toBeDisabled()
  await userEvent.type(screen.getByRole('textbox', { name: 'New branch name' }), 'a..b')
  await userEvent.click(made)
  expect(await screen.findByRole('alert')).toHaveTextContent('not a name git takes for a branch')
  await userEvent.clear(screen.getByRole('textbox', { name: 'New branch name' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'New branch name' }), ' fix/login {Enter}')
  expect(post).toHaveBeenLastCalledWith('/projects/p/git/switch', { name: 'fix/login', new: true })
  expect(await screen.findByRole('button', { name: /⑂ fix\/login/ })).toBeInTheDocument()
  // (made: the picker closes, and opens again with New branch folded)
  await waitFor(() => expect(screen.queryByRole('dialog', PICKER)).toBeNull())
  await userEvent.click(screen.getByRole('button', { name: /⑂ fix\/login/ }))
  expect(screen.queryByRole('textbox', { name: 'New branch name' })).toBeNull()
  read.mockRestore()
  post.mockRestore()
})

test('K-dal-takim D2: a koloni/ branch says the team working on it', () => {
  const state = convState({
    agents: [
      agent('r', 'completed', { id: 'lead', name: 'Lead', depth: 0 }),
      agent('r', 'running', {
        id: 'tl',
        name: 'Team lead',
        parent_agent_id: 'lead',
        copy: { state: 'own', branch: 'main', on_branch: 'koloni/login' },
      }),
      agent('r', 'running', { id: 'c1', name: 'Coder 1', parent_agent_id: 'tl', copy: { state: 'parent' } }),
      agent('r', 'running', { id: 'c2', name: 'Coder 2', parent_agent_id: 'lead', copy: { state: 'own' } }),
    ],
  })
  const rows = gitRows(git({ branches: [branch('koloni/login'), branch('fix-login')] }), state)
  expect(rows.find(r => r.key === 'b:refs/heads/koloni/login')?.what).toBe(
    'Branch koloni/login · team Team lead, Coder 1',
  )
  expect(rows.find(r => r.key === 'b:refs/heads/fix-login')?.what).toBe('Branch fix-login')
})

test('where the work is, in the Source Control bar: the agents’ copies of this chat, the other branches and what was said - folded with a count and a line, each in words once opened', async () => {
  const said = {
    agent: 'Coder',
    branch: 'gone',
    worktree: null,
    commits: null,
    merge_into: null,
    why: 'tried',
    at: null,
    seen: false,
  }
  const branches = [
    branch('feature'),
    branch('origin/feature', { ref: 'refs/remotes/origin/feature', remote: true }),
    branch('side', { worktree: 'C:/w/side' }),
  ]
  // (the top bar's read of git, and the bar's own: a repository with nothing changed)
  const top = { now: git({ branches, reports: [said], current: branch('main', { ahead: 0 }) }) }
  const own = {
    branch: 'main',
    detached: false,
    upstream: null,
    ahead: null,
    behind: null,
    stashes: 0,
    staged: [],
    changed: [],
    untracked: [],
    conflicted: [],
    under_way: null,
    identity: { name: 'The User', email: 'user@example.com' },
    busy: null,
    discards: [],
  }
  const read = vi
    .spyOn(api, 'get')
    .mockImplementation(async (path: string) => (path.endsWith('/git/state') ? own : top.now) as never)
  const post = vi
    .spyOn(api, 'post')
    .mockRejectedValueOnce(new ApiError(409, 'Coder started meanwhile', 'Coder started meanwhile'))
    .mockImplementation(async () => {
      top.now = git({ branch: 'feature', changed: 0, branches: [branch('main')] })
      return top.now
    })
  useApp.setState({
    conv: convState({
      agents: [agent('r', 'completed', { id: 'docs', name: 'Docs writer', copy: { state: 'own' } })],
      merges: [merge('pending')],
    }),
  })
  useScm.setState({ open: true })
  render(
    <>
      <GitStatus projectId="p" />
      <SourceControl projectId="p" />
    </>,
  )
  const bar = await screen.findByRole('complementary', { name: 'Source control' })
  const section = (name: string) => within(bar).getByRole('group', { name })
  const fold = (name: string) => section(name).querySelector('summary') as HTMLElement
  // Folded until asked for: each its name, its count, and a line of what is in it.
  await within(bar).findByRole('group', { name: 'Branches' })
  expect(
    ['Agents’ copies', 'Branches', 'Said, not seen in git'].map(name => [
      section(name).hasAttribute('open'),
      fold(name).textContent,
    ]),
  ).toEqual([
    [false, 'Agents’ copies1Docs writer · finished, waits for you'],
    [false, 'Branches3feature · origin/feature · side'],
    [false, 'Said, not seen in git1Coder said it made the branch gone'],
  ])
  expect(screen.queryByText('Where the work is')).toBeNull()
  expect(bar.querySelector('.git-dot, .git-legend')).toBeNull()
  // (Take in… is on the copy's card, in the agent's window)
  await userEvent.click(fold('Agents’ copies'))
  expect(section('Agents’ copies')).toHaveTextContent('Docs writer · finished, waits for you')
  await userEvent.click(within(bar).getByRole('button', { name: 'Take in…' }))
  expect(useApp.getState().selectedNodeId).toBe('agent:docs')
  // K-dallar: a branch is looked at read only, a local one switched to.
  const others = section('Branches')
  const asked = read.mock.calls.length
  await userEvent.click(fold('Branches'))
  // (git is read again as a section opens)
  await waitFor(() => expect(read.mock.calls.length).toBeGreaterThan(asked))
  expect(others).toHaveTextContent('Branch feature · not joined1 commit ahead of main')
  expect(within(others).getAllByRole('button', { name: 'Look' })).toHaveLength(3)
  // (a remote's branch: Look only; one open in another worktree: git switches to it only there)
  const switches = within(others).getAllByRole('button', { name: 'Switch to' })
  expect(switches).toHaveLength(2)
  expect(switches[1]).toBeDisabled()
  expect(switches[1]).toHaveAttribute('title', 'open in its own folder C:/w/side: git switches to it only there')
  await userEvent.click(within(others).getAllByRole('button', { name: 'Look' })[0])
  expect(useApp.getState().filesRef).toBe('refs/heads/feature')
  // A switch the server refuses says why where it was clicked; one it makes is the top bar's branch too.
  await userEvent.click(switches[0])
  expect(await within(others).findByRole('alert')).toHaveTextContent('Coder started meanwhile')
  const ownReads = () => read.mock.calls.filter(([path]) => String(path).endsWith('/git/state')).length
  const before = ownReads()
  await userEvent.click(within(others).getAllByRole('button', { name: 'Switch to' })[0])
  expect(post).toHaveBeenLastCalledWith('/projects/p/git/switch', { name: 'feature', new: false })
  expect(await screen.findByRole('button', { name: '⑂ feature' })).toBeInTheDocument()
  expect(useApp.getState().gitBranch).toBe('feature')
  // (on another branch the bar's own lists are others: read again)
  await waitFor(() => expect(ownReads()).toBeGreaterThan(before))
  expect(within(others).queryByRole('alert')).toBeNull()
  // Not while something holds the project: said in the section, and on its button.
  const why = 'Coder is at work — wait for the answer to end'
  top.now = git({ branch: 'feature', branches: [branch('main')], switch_blocked: why })
  act(() => useScm.getState().readAgain())
  expect(await within(others).findByText(`Can't switch branches now: ${why}.`)).toBeInTheDocument()
  expect(within(others).getByRole('button', { name: 'Switch to' })).toBeDisabled()
  expect(within(others).getByRole('button', { name: 'Switch to' })).toHaveAttribute('title', why)
  // ⋯'s Open the Workspace (it was See changes, beside the bar's branch): the Workspace, on the project.
  await userEvent.click(within(bar).getByRole('button', { name: 'Git commands' }))
  await userEvent.click(screen.getByRole('menuitem', { name: 'Open the Workspace' }))
  expect(useApp.getState().filesOpen).toBe(true)
  expect(useApp.getState().filesRef).toBeNull()
  read.mockRestore()
  post.mockRestore()
})

test('the picker keeps its row by name: read again in another order, Enter switches to the same branch', async () => {
  const read = vi
    .spyOn(api, 'get')
    .mockResolvedValue(git({ branches: [branch('alpha'), branch('beta'), branch('gamma')] }))
  const post = vi.spyOn(api, 'post').mockResolvedValue(git({ branch: 'beta' }))
  useApp.setState({ conv: null })
  render(<GitStatus projectId="p" />)
  await userEvent.click(await screen.findByRole('button', { name: /main · 4 changed/ }))
  const chosen = () => screen.getByRole('option', { selected: true })
  // (New branch, main, alpha, beta: the fourth)
  await userEvent.keyboard('{ArrowDown}{ArrowDown}{ArrowDown}')
  expect(chosen()).toHaveTextContent(/^beta/)
  read.mockResolvedValue(git({ branches: [branch('beta'), branch('gamma'), branch('alpha')] }))
  act(() => useScm.getState().readAgain())
  await waitFor(() => expect(screen.getAllByRole('option')[2]).toHaveTextContent(/^beta/))
  expect(chosen()).toHaveTextContent(/^beta/)
  await userEvent.keyboard('{Enter}')
  expect(post).toHaveBeenCalledWith('/projects/p/git/switch', { name: 'beta', new: false })
})

test('the picker says, with its field, that no branch matches what is typed, and that it lists only the latest 50', async () => {
  const fifty = Array.from({ length: 50 }, (_, n) => branch(`b${n}`))
  const read = vi.spyOn(api, 'get').mockResolvedValue(git({ branches: fifty }))
  useApp.setState({ conv: null })
  render(<GitStatus projectId="p" />)
  await userEvent.click(await screen.findByRole('button', { name: /main · 4 changed/ }))
  const field = screen.getByRole('combobox', PICKER)
  const latest = 'Only the 50 most recent are listed.'
  expect(screen.getByText(latest)).toHaveClass('muted')
  expect(field).toHaveAccessibleDescription(latest)
  expect(screen.queryByText('No branch matches.')).toBeNull()
  await userEvent.type(field, 'zzz')
  expect(screen.getByText('No branch matches.')).toHaveClass('muted')
  expect(field).toHaveAccessibleDescription(`No branch matches. ${latest}`)
  // (fewer than the server lists: all of them are here)
  read.mockResolvedValue(git({ branches: fifty.slice(1) }))
  act(() => useScm.getState().readAgain())
  await waitFor(() => expect(screen.queryByText(latest)).toBeNull())
  expect(field).toHaveAccessibleDescription('No branch matches.')
})

test('another project’s git is not shown under this one until this one’s is read: no strip, no branch, no bar', () => {
  vi.spyOn(api, 'get').mockImplementation(() => new Promise(() => {}) as never)
  useApp.setState({ conv: null })
  useScm.setState({ open: true, git: git(), gitOf: 'A' })
  render(
    <>
      <GitStatus projectId="B" />
      <SourceControl projectId="B" />
    </>,
  )
  expect(screen.queryByRole('button', { name: /main/ })).toBeNull()
  expect(screen.queryByRole('navigation', { name: 'Side bars' })).toBeNull()
  expect(screen.queryByRole('complementary', { name: 'Source control' })).toBeNull()
  expect(screen.queryByRole('group')).toBeNull()
})

test('Show git takes the focus to the bar’s heading - as it opens, and when it was open already', async () => {
  vi.spyOn(api, 'get').mockImplementation(async (path: string) => (path.endsWith('/git') ? git() : null) as never)
  useApp.setState({ conv: null })
  render(
    <>
      <button type="button">elsewhere</button>
      <GitStatus projectId="p" />
      <SourceControl projectId="p" />
    </>,
  )
  await screen.findByRole('button', { name: /main · 4 changed/ })
  const showGit = () => act(() => useApp.getState().showGit())
  showGit()
  const heading = await screen.findByRole('heading', { name: 'Source control' })
  await waitFor(() => expect(heading).toHaveFocus())
  screen.getByRole('button', { name: 'elsewhere' }).focus()
  showGit()
  await waitFor(() => expect(heading).toHaveFocus())
  expect(useScm.getState().focusAsked).toBe(false)
})

test('New branch says where the branch is made; open, Create waits for a name', async () => {
  vi.spyOn(api, 'get').mockResolvedValue(git())
  useApp.setState({ conv: null })
  render(<GitStatus projectId="p" />)
  await userEvent.click(await screen.findByRole('button', { name: /main · 4 changed/ }))
  const toggle = screen.getByRole('option', { name: '+ New branch…' })
  expect(toggle).toHaveAttribute('title', 'a branch made where main stands, and the project onto it')
  await userEvent.click(toggle)
  const create = screen.getByRole('button', { name: 'Create' })
  expect(create.closest('form')).toHaveClass('git-new')
  expect(Array.from(create.closest('form')!.children, one => one.tagName)).toEqual(['INPUT', 'BUTTON'])
  expect(create).toBeDisabled()
  expect(create).not.toHaveAttribute('title')
  await userEvent.type(screen.getByRole('textbox', { name: 'New branch name' }), 'x')
  expect(create).toBeEnabled()
})
