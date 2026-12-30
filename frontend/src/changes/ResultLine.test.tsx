import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import { ApiError, api } from '../api/client'
import type { Merge, MergeFile } from '../api/types'
import { MessageList } from '../chat/MessageList'
import { useApp } from '../state/store'
import { agent, assistantMessage, convState, run, toolCall, userMessage } from '../test-fixtures'
import { broughtBy, outAgain, putAsk, wentIn, whose } from './cameIn'

/** Work that came into the project: one plain line under the answer that brought it in, with Open and Undo. */

const SHA = '0123456789abcdef0123456789abcdef01234567'
const file = (path: string, over: Partial<MergeFile> = {}): MergeFile => ({
  path,
  kind: 'new',
  state: 'applied',
  diff: null,
  additions: 7,
  deletions: 0,
  note: null,
  ...over,
})
const merge = (over: Partial<Merge> = {}): Merge => ({
  id: 'g1',
  run_id: 'r1',
  agent_id: 'coder',
  status: 'applied',
  files: [file('README.md')],
  kept_in: null,
  branch: { name: 'koloni/coder', into: 'main', conflicts: [], dirty: [], note: null },
  taken: { waits: false, by: 'orchestrator', said: null, run: 'r2' },
  commit: { state: 'committed', message: 'Add a readme', sha: SHA, holds: null },
  created_at: '2026-12-29T10:00:00Z',
  decided_at: '2026-12-29T10:05:00Z',
  ...over,
})
const landed = { ...assistantMessage('l1', 'r1', 'In the project: README.md (+7 −0).'), role: 'landed' as const }

/** The answer that opened Coder (r1), and the one Coder's report woke, which took its work in (r2). */
const chat = (merges: Merge[], over: Parameters<typeof convState>[0] = {}) =>
  convState({
    runs: [run('r1', 'completed'), run('r2', 'completed', { woken_by: 'r1' })],
    agents: [
      agent('r1', 'completed', { id: 'lead' }),
      agent('r1', 'completed', {
        id: 'coder',
        parent_agent_id: 'lead',
        role_name: 'Coder',
        depth: 1,
        tool_call_id: 's1',
        copy: { state: 'own' },
      }),
      agent('r2', 'completed', { id: 'lead2' }),
    ],
    messages: [
      userMessage('r1', 'write a readme'),
      { ...assistantMessage('m1', 'r1', 'Coder is on it.'), agent_id: 'lead' },
      { ...landed, agent_id: null },
      { ...assistantMessage('m2', 'r2', 'The readme is ready.'), agent_id: 'lead2' },
    ],
    toolCalls: [
      toolCall('s1', 'r1', 'spawn_agent', 'succeeded', '{"role":"Coder"}', { agent_id: 'lead', message_id: 'm1' }),
    ],
    merges,
    ...over,
  })
const handlers = { onRemoveQueued: vi.fn(), onOpenChange: vi.fn(), onDecide: vi.fn() }
const show = (conv: ReturnType<typeof chat>) => {
  useApp.setState({ conv })
  const { container } = render(<MessageList {...handlers} state={conv} />)
  return (runId: string) => within(container.querySelector<HTMLElement>(`article[data-run="${runId}"]`)!)
}
const line = () => screen.getByRole('group', { name: 'What Coder made' })
beforeEach(() => void vi.restoreAllMocks())

test('the answer that took the work in ends with where it is and whose - said there alone, once', async () => {
  const openFiles = vi.fn()
  useApp.setState({ openFiles })
  const turn = show(chat([merge()]))
  expect(turn('r2').getByRole('group', { name: 'What Coder made' })).toHaveTextContent(
    'README.md went into your folder. Coder wrote it: 1 new file, 7 lines.',
  )
  expect(turn('r1').queryByRole('group', { name: 'What Coder made' })).toBeNull()
  expect(screen.queryByText(/In the project: README\.md/)).toBeNull()
  // (the commit, and by whom, are under Details)
  const more = line().querySelector('details')!
  expect(more).not.toHaveAttribute('open')
  expect(more).toHaveTextContent('Taken in by the Orchestrator')
  expect(more).toHaveTextContent('Committed 1 file of Coder')
  await userEvent.click(within(line()).getByRole('button', { name: 'Open' }))
  expect(openFiles).toHaveBeenCalledWith('README.md')
})

test("KOLONİ's own line stays where it says more than that: another change of the answer's in the project", () => {
  const conv = chat([merge()])
  const change = { id: 'f', run_id: 'r1', agent_id: 'lead', path: 'b.txt', kind: 'create', status: 'applied' }
  show({ ...conv, fileChanges: [change as never] })
  expect(screen.getByText(/In the project: README\.md/)).toBeInTheDocument()
})

test("the user's own click: the line is under the request's newest answer when they clicked", () => {
  const waits = { waits: true, by: null, said: null }
  const conv = chat([merge({ taken: waits, decided_at: '2026-12-29T11:00:00Z' })])
  conv.runs = conv.runs.map((one, i) => ({ ...one, created_at: `2026-12-29T1${i * 2}:00:00Z` }))
  const turn = show(conv)
  expect(turn('r1').getByRole('group', { name: 'What Coder made' })).toBeInTheDocument()
})

test('Undo is of that work alone; refused, the line says why, with Show Changes', async () => {
  const why = 'Not undone: changes in README.md are not committed yet: commit them or set them aside first'
  const post = vi.spyOn(api, 'post').mockRejectedValueOnce(new ApiError(409, why))
  show(chat([merge()]))
  await userEvent.click(within(line()).getByRole('button', { name: 'Undo' }))
  expect(post).toHaveBeenCalledWith('/merges/g1/undo')
  expect(await screen.findByRole('alert')).toHaveTextContent(why)
  expect(line()).toHaveTextContent('README.md went into your folder')
  expect(within(line()).getByRole('button', { name: 'Show Changes' })).toBeInTheDocument()
})

test('undone: the line says what became of the files, and has no button', () => {
  show(chat([merge({ commit: { ...merge().commit!, undone: true } })]))
  expect(line()).toHaveTextContent('Undone: README.md was taken out of your folder again.')
  expect(line()).not.toHaveTextContent('README.md went into your folder')
  expect(within(line()).queryByRole('button')).toBeNull()
})

test('taken back by the Orchestrator since: the line does not say it is there', () => {
  const result = `Reverted ${SHA.slice(0, 12)}: its revert is commit abcdef012345.`
  const conv = chat([merge()])
  conv.toolCalls.push(toolCall('g', 'r2', 'git', 'succeeded', '{"action":"revert"}', { result, agent_id: 'lead2' }))
  show(conv)
  expect(line()).toHaveTextContent('Undone: README.md was taken out of your folder again.')
  expect(within(line()).queryByRole('button', { name: /Undo|Open/ })).toBeNull()
})

test('several files: Open lists them, a deleted one is not among them', async () => {
  const openFiles = vi.fn()
  useApp.setState({ openFiles })
  const gone = file('old.md', { kind: 'deleted', additions: 0, deletions: 3 })
  show(chat([merge({ files: [file('a.md'), file('b.md'), gone] })]))
  expect(line()).toHaveTextContent(
    'The changes to 3 files went into your folder. Coder changed them: 2 new files, 1 deleted file, 14 lines added, 3 lines removed.',
  )
  await userEvent.click(within(line()).getByRole('button', { name: 'Open' }))
  expect(within(line()).getAllByRole('listitem')).toHaveLength(2)
  await userEvent.click(within(line()).getByRole('button', { name: 'b.md' }))
  expect(openFiles).toHaveBeenCalledWith('b.md')
})

test('a pull request, or a merge that brought nothing, is never said to be in the folder', () => {
  const pr = { state: 'pull_request' as const, message: 'm', sha: SHA, url: 'https://x/pull/7' }
  const empty = { state: 'committed' as const, message: 'm', sha: null }
  show(chat([merge({ commit: pr }), merge({ id: 'g2', commit: empty })]))
  expect(screen.queryByText(/went into your folder/)).toBeNull()
})

test('the words: what is asked, where it is, whose it is - lines not known are left out', () => {
  const changed = file('a.py', { kind: 'changed', additions: 3, deletions: 1 })
  const gone = file('old.py', { kind: 'deleted', additions: 0, deletions: 9 })
  expect(putAsk([file('README.md')])).toBe('Put README.md into your folder?')
  expect(putAsk([changed, file('b.py')])).toBe('Put 2 files into your folder?')
  expect(putAsk([changed, gone])).toBe('Put the changes to 2 files into your folder?')
  expect(putAsk([gone])).toBe('Delete old.py from your folder?')
  expect(outAgain([changed])).toBe('Undone: a.py was put back as it was before.')
  expect(outAgain([file('a.md'), file('b.md')])).toBe('Undone: 2 files were taken out of your folder again.')
  expect(outAgain([changed, gone])).toBe('Undone: 2 files were put back as they were before.')
  expect(wentIn([gone])).toBe('old.py was deleted from your folder.')
  expect(whose([changed], 'Coder')).toBe('Coder changed it: 1 changed file, 3 lines added, 1 line removed.')
  expect(whose([file('x.png', { additions: null, deletions: null })], 'Artist')).toBe('Artist wrote it: 1 new file.')
})

test("the chat's first agent at work in its own copy says once where its work goes", () => {
  const conv = chat([], { runs: [run('r1', 'running')], messages: [] })
  conv.messages = [userMessage('r1', 'x'), { ...assistantMessage('m1', 'r1', ''), agent_id: 'lead' }]
  conv.toolCalls.push(toolCall('s2', 'r1', 'spawn_agent', 'running', '{}', { agent_id: 'lead', message_id: 'm1' }))
  const coder = conv.agents[1]
  conv.agents = [
    conv.agents[0],
    { ...coder, status: 'running' },
    { ...coder, id: 'c2', tool_call_id: 's2', status: 'running' },
  ]
  const { rerender } = render(<MessageList {...handlers} state={conv} />)
  expect(screen.getAllByText(/^An agent works on a copy of its own\./)).toHaveLength(1)
  rerender(<MessageList {...handlers} state={{ ...conv, agents: [conv.agents[0], coder, conv.agents[2]] }} />)
  expect(screen.queryByText(/^An agent works on a copy of its own\./)).toBeNull()
})

test('its answer is older than those on the page: the line is under the newest, not nowhere', () => {
  const { runs } = chat([])
  expect(broughtBy({ runs }, merge({ run_id: 'old', taken: null, decided_at: null }))).toBe('r2')
})
