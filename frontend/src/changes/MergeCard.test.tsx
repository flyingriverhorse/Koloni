import { readFileSync } from 'node:fs'
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { ApiError, api } from '../api/client'
import type { Merge, MergeFile } from '../api/types'
import { MessageList } from '../chat/MessageList'
import { agent, assistantMessage, convState, run, toolCall, userMessage } from '../test-fixtures'
import { useApp } from '../state/store'
import { cardMerges, hasCard } from './copies'
import { MergeCard } from './MergeCard'

/** The card: a branch's Merge, a kept copy's Take in (a file changed since is copied by hand), a check, a commit said. */

const DIFF = '--- a/lines.txt\n+++ b/lines.txt\n@@ -1,3 +1,3 @@\n one\n-two\n+TWO-agent\n three'

const file = (path: string, over: Partial<MergeFile> = {}): MergeFile => ({
  path,
  kind: 'changed',
  state: 'ready',
  diff: DIFF,
  additions: 1,
  deletions: 1,
  note: null,
  ...over,
})

const merge = (over: Partial<Merge> = {}): Merge => ({
  id: 'g1',
  run_id: 'r',
  agent_id: 'coder',
  status: 'pending',
  files: [file('a.txt', { kind: 'new' })],
  kept_in: null,
  check: null,
  commit: null,
  created_at: '2026-10-13T10:00:00Z',
  decided_at: null,
  ...over,
})

const KEPT = 'C:\\runtime\\copies\\coder\\tree'
/** A card kept on disk (from before 0.2.0, or kept by an error or a restart): Take in or Discard. */
const kept = (over: Partial<Merge> = {}) => merge({ status: 'interrupted', kept_in: KEPT, ...over })

/** The card's buttons, in order (its ⓘ is none). */
const pressed = () =>
  screen
    .getAllByRole('button')
    .filter(button => !button.closest('.hint'))
    .map(button => button.textContent)

// --- the files -------------------------------------------------------------------------------

test("a kept card's Take in sends what the card shows and nothing else; a file that moved since is shown again, the refusal says why", async () => {
  const fresh = file('a.txt', { kind: 'new', shown: [null, 'n1'] })
  const before = file('lines.txt', { shown: ['p1', 'a1'] })
  const onDecide = vi
    .fn()
    .mockRejectedValueOnce(
      new ApiError(409, 'lines.txt changed since you looked: nothing was taken in. Check the card again'),
    )
    .mockResolvedValue(undefined)
  const { rerender } = render(<MergeCard merge={kept({ files: [fresh, before] })} name="Coder" onDecide={onDecide} />)
  // No side to choose, no file to pick: the one button takes every file still as shown.
  expect(screen.queryByRole('radio')).not.toBeInTheDocument()
  expect(screen.queryByRole('checkbox')).not.toBeInTheDocument()
  expect(pressed()).toEqual(['Take in', 'Discard'])
  await userEvent.click(screen.getByRole('button', { name: 'Take in' }))
  expect(onDecide).toHaveBeenLastCalledWith('approve', { 'a.txt': [null, 'n1'], 'lines.txt': ['p1', 'a1'] })
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'lines.txt changed since you looked: nothing was taken in. Check the card again',
  )
  // The card as it is now comes as its record: Take in sends that.
  rerender(
    <MergeCard merge={kept({ files: [fresh, { ...before, shown: ['p2', 'a1'] }] })} name="Coder" onDecide={onDecide} />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Take in' }))
  expect(onDecide).toHaveBeenLastCalledWith('approve', { 'a.txt': [null, 'n1'], 'lines.txt': ['p2', 'a1'] })
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('a file your project changed since, on a kept card, says copy it by hand from its folder - Take in leaves it', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const changed = file('lines.txt', { state: 'conflict', shown: ['p1', 'a1'] })
  // (A card from before 0.2.0 may hold a file it had put together line by line: it is not taken either.)
  const together = file('both.txt', { state: 'merged' })
  const { rerender } = render(
    <MergeCard
      merge={kept({ files: [file('a.txt', { kind: 'new' }), changed, together] })}
      name="Coder"
      onDecide={onDecide}
    />,
  )
  expect(
    screen.getByText("Coder's changes did not reach the project — take in what it had changed? · 1 file"),
  ).toBeInTheDocument()
  const byHand = screen.getByRole('group', { name: 'Copy by hand' })
  expect(within(byHand).getByText('lines.txt')).toBeInTheDocument()
  expect(within(byHand).getByText('both.txt')).toBeInTheDocument()
  expect(byHand).toHaveTextContent(
    `Changed in your project since - Take in leaves these: copy what you want by hand from ${KEPT}, before you Discard.`,
  )
  expect(within(screen.getByRole('group', { name: 'Files to take in' })).queryByText('lines.txt')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Take in' }))
  expect(onDecide).toHaveBeenCalledWith('approve', { 'lines.txt': ['p1', 'a1'] })
  // Nothing left to take: only Discard, and the file still said.
  rerender(<MergeCard merge={kept({ files: [changed] })} name="Coder" onDecide={onDecide} />)
  expect(
    screen.getByText("Coder's changes did not reach the project — nothing of it can be taken in from here"),
  ).toBeInTheDocument()
  expect(screen.getByRole('group', { name: 'Copy by hand' })).toHaveTextContent('Take in leaves it:')
  expect(pressed()).toEqual(['Discard'])
})

// --- the check -------------------------------------------------------------------------------

const check = (over: Partial<NonNullable<Merge['check']>> = {}): NonNullable<Merge['check']> => ({
  command: 'python -m pytest -q',
  state: 'not_run',
  exit_code: null,
  output: null,
  note: null,
  stale: false,
  ...over,
})

test('a branch card with no check shows no Check block and nothing running (0.2.0: none runs before a take-in)', () => {
  const branch = { name: 'koloni/fix', into: 'main', conflicts: [], dirty: [], note: null }
  render(<MergeCard merge={merge({ files: [file('lines.txt')], branch })} name="Coder" onDecide={vi.fn()} />)
  expect(screen.queryByRole('group', { name: 'Test' })).not.toBeInTheDocument()
  expect(screen.queryByText(/running|run_checks|tests of its own/)).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Merge' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Discard' })).toBeEnabled()
})

test("an old card's check with no command shows its note alone - no empty command", () => {
  const said =
    '.: its test command (python check.py) cannot run just these files (its runner is not one KOLONİ narrows) - not run'
  render(
    <MergeCard
      merge={kept({ files: [file('lines.txt')], check: check({ command: '', note: said }) })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  const block = screen.getByRole('group', { name: 'Test' })
  expect(within(block).getByText(said)).toBeInTheDocument()
  expect(block.querySelector('pre')).toBeNull()
  expect(block).not.toHaveTextContent('run_checks')
})

test('a stored check not run says why as a warning, and Take in is not held back (B-355)', () => {
  const note = 'not run: declined on its card - a test command that is not yours'
  const { rerender } = render(<MergeCard merge={kept({ check: check({ note }) })} name="Coder" onDecide={vi.fn()} />)
  const block = within(screen.getByRole('group', { name: 'Test' }))
  expect(block.getByText('not run')).toHaveClass('tag-warn')
  expect(block.getByText(note)).not.toHaveClass('muted')
  expect(screen.getByRole('button', { name: 'Take in' })).toBeEnabled()
  // (with no reason given it is the plain tag, as before)
  rerender(<MergeCard merge={kept({ check: check() })} name="Coder" onDecide={vi.fn()} />)
  expect(within(screen.getByRole('group', { name: 'Test' })).getByText('not run')).not.toHaveClass('tag-warn')
})

test('an old card shows its stored check as it was: "passed" only of exit code 0, a failed one its code and the end of what it wrote - and nothing waits on it', async () => {
  const { rerender } = render(
    <MergeCard merge={kept({ check: check({ state: 'running' }) })} name="Coder" onDecide={vi.fn()} />,
  )
  // (a row stored "running" holds nothing back: no check runs any more)
  expect(screen.getByRole('button', { name: 'Take in' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Discard' })).toBeEnabled()
  expect(screen.getByRole('group', { name: 'Test' })).not.toHaveTextContent('wait until the test is over')
  rerender(
    <MergeCard
      merge={kept({ check: check({ state: 'passed', exit_code: 0, output: '2 passed' }) })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  const block = screen.getByRole('group', { name: 'Test' })
  expect(within(block).getByText('python -m pytest -q')).toBeInTheDocument()
  expect(within(block).getByText('passed')).toBeInTheDocument()
  expect(within(block).getByText('exit code 0')).toBeInTheDocument()
  expect(within(block).getByText('2 passed')).toBeInTheDocument()
  expect(block).not.toHaveTextContent('earlier state')
  rerender(
    <MergeCard
      merge={kept({ check: check({ state: 'failed', exit_code: 1, output: 'AssertionError' }) })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  expect(within(screen.getByRole('group', { name: 'Test' })).getByText('failed')).toBeInTheDocument()
  expect(screen.getByText('exit code 1')).toBeInTheDocument()
  expect(screen.getByText('AssertionError')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Take in' })).toBeEnabled()
  // one that never came to an end has no exit code, and says why instead - muted where it ran
  rerender(
    <MergeCard
      merge={kept({ check: check({ state: 'failed', note: 'timed out after 600 seconds and was stopped' }) })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  expect(screen.getByText('timed out after 600 seconds and was stopped')).toHaveClass('muted')
  expect(screen.queryByText(/exit code/)).not.toBeInTheDocument()
})

test('a stored result of an earlier state is said to be that - and nothing runs it again', () => {
  render(
    <MergeCard
      merge={kept({ check: check({ state: 'passed', exit_code: 0, stale: true }) })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  const block = screen.getByRole('group', { name: 'Test' })
  expect(block).toHaveTextContent('This result is of an earlier state: the files have changed since the test ran.')
  expect(block).not.toHaveTextContent('runs it again')
})

test('a file with no diff to show, copied by hand, is not said to have changed in your project', () => {
  const noDiff = file('blob.bin', {
    state: 'conflict',
    diff: null,
    note: 'there is no diff to show of it, and the project holds another file there',
  })
  const changed = file('lines.txt', { state: 'conflict' })
  const { rerender } = render(<MergeCard merge={kept({ files: [noDiff, changed] })} name="Coder" onDecide={vi.fn()} />)
  expect(screen.getByRole('group', { name: 'Copy by hand' })).toHaveTextContent('Differs from your project - Take in')
  expect(screen.getByRole('group', { name: 'Copy by hand' })).not.toHaveTextContent('Changed in your project')
  rerender(<MergeCard merge={kept({ files: [changed] })} name="Coder" onDecide={vi.fn()} />)
  expect(screen.getByRole('group', { name: 'Copy by hand' })).toHaveTextContent('Changed in your project since')
})

// --- the commit it went in as ---------------------------------------------------------------------

const made = {
  state: 'committed' as const,
  message: "Take the Coder's work",
  sha: '0123456789abcdef0123456789abcdef01234567',
  holds: 'a.txt | 1 +\n 1 file changed, 1 insertion(+)',
}
const taken = merge({
  status: 'applied',
  decided_at: '2026-10-13T10:10:00Z',
  files: [
    file('a.txt', { kind: 'new', state: 'applied' }),
    file('lines.txt', { state: 'applied' }),
    file('blob.bin', { state: 'refused', note: 'changed in the project meanwhile' }),
  ],
  commit: made,
})

test('a commit that was made says which one it is - nothing to do; a merge with neither a decision to make nor a commit has no card', () => {
  const { container, rerender } = render(<MergeCard merge={taken} name="Coder" onDecide={vi.fn()} />)
  expect(screen.getByRole('group', { name: "Commit of Coder's changes" })).toHaveTextContent(
    "Committed 2 files of Coder's as 0123456789: Take the Coder's work",
  )
  // what the commit holds, as git says of it
  expect(screen.getByText(/1 file changed, 1 insertion/)).toBeInTheDocument()
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  expect(screen.getByRole('group', { name: "Commit of Coder's changes" })).not.toHaveTextContent('went in whole')
  // what did not go in as the agent's change alone: each said, a sentence of its own
  const notes = [
    'lines.txt went in whole, as the project has it: any edits of your own there went into this commit too',
    '.env was left out of the commit: git ignores it',
  ]
  rerender(<MergeCard merge={merge({ ...taken, commit: { ...made, notes } })} name="Coder" onDecide={vi.fn()} />)
  const said = screen.getByRole('group', { name: "Commit of Coder's changes" })
  expect(within(said).getByText(`${notes[0]}.`)).toBeInTheDocument()
  expect(within(said).getByText('.env was left out of the commit: git ignores it.')).toBeInTheDocument()
  rerender(<MergeCard merge={merge({ ...taken, commit: null })} name="Coder" onDecide={vi.fn()} />)
  expect(container).toBeEmptyDOMElement()
})

test('a merge that brought nothing new names no commit: none was made', () => {
  // (k-metin-geri: the branch's changes were in the project already - HEAD is not the merge's)
  const commit = { state: 'committed' as const, message: 'Merge koloni/two: two', sha: null, holds: null }
  render(<MergeCard merge={merge({ ...taken, commit })} name="Coder" onDecide={vi.fn()} />)
  const said = screen.getByRole('group', { name: "Commit of Coder's changes" })
  expect(said).toHaveTextContent("Nothing new of Coder's: the project held all of it already, so no commit was made.")
  expect(said).not.toHaveTextContent('Committed')
})

test('a commit that is not offered says why, in one line where it would be', () => {
  const why = 'the project folder is a subfolder of a git repository'
  render(
    <MergeCard
      merge={merge({ ...taken, commit: { state: 'not_offered', message: why, sha: null } })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  expect(screen.getByRole('group', { name: "Commit of Coder's changes" })).toHaveTextContent(
    `Not offered as a commit: ${why}.`,
  )
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
})

test('an old card whose commit was offered before 0.2.0 shows one line - commit it with git - and no form', () => {
  // (The server reads a stored "offered" as not offered, with why: `MergeCommitOut`.)
  const why = 'gone in 0.2.0 - commit it with git'
  render(
    <MergeCard
      merge={merge({ ...taken, commit: { state: 'not_offered', message: why, sha: null } })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  expect(screen.getByRole('group', { name: "Commit of Coder's changes" })).toHaveTextContent(
    'The commit this card offered is gone in 0.2.0 - commit it with git.',
  )
  expect(screen.queryByRole('textbox')).not.toBeInTheDocument()
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
})

test('the chat shows the commit under the agent after its changes are in, and what was not taken beside it', () => {
  const state = convState({
    runs: [run('r', 'completed')],
    agents: [
      agent('r', 'completed', { id: 'lead' }),
      agent('r', 'completed', {
        id: 'coder',
        parent_agent_id: 'lead',
        role_name: 'Coder',
        depth: 1,
        task: 'do it',
        tool_call_id: 's1',
        copy: { state: 'own' },
      }),
    ],
    messages: [userMessage('r', 'go'), { ...assistantMessage('m0', 'r', ''), agent_id: 'lead' }],
    toolCalls: [
      toolCall('s1', 'r', 'spawn_agent', 'succeeded', '{"role":"Coder","task":"do it"}', {
        agent_id: 'lead',
        message_id: 'm0',
      }),
    ],
    merges: [taken],
  })
  expect(hasCard(taken)).toBe(true)
  expect(cardMerges(state, 'coder')).toEqual([taken])
  expect(hasCard(merge({ ...taken, commit: null }))).toBe(false)
  const handlers = { onRemoveQueued: vi.fn(), onOpenChange: vi.fn(), onDecide: vi.fn() }
  render(<MessageList {...handlers} state={state} />)
  expect(screen.getByRole('group', { name: "Commit of Coder's changes" })).toHaveTextContent(
    "Committed 2 files of Coder's as 0123456789",
  )
  expect(screen.getByRole('group', { name: "Not all of Coder's work reached the project" })).toHaveTextContent(
    'blob.bin — changed in the project meanwhile',
  )
  cleanup()
})

test('K-dikkat-satiri: one "Worth a look" line names each reason with a few of its files; none on a clean card', () => {
  const env = ['.husky/a', 'a/.husky/b', 'b/.husky/c', 'c/.husky/d'].map(path => file(path))
  const { container, rerender } = render(
    <MergeCard
      merge={merge({
        files: [file('a.txt'), ...env, file('old.py', { kind: 'deleted' }), file('done.sql', { state: 'applied' })],
      })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  expect(screen.getByRole('note', { name: 'Worth a look' })).toHaveTextContent(
    'Worth a look git hook: runs when you commit: .husky/a, a/.husky/b, b/.husky/c +1 more · deleted: old.py',
  )
  expect(container.textContent).not.toMatch(/score|risk/i)
  rerender(
    <MergeCard
      merge={merge({ files: [file('a.txt'), file('done.sql', { state: 'applied' })] })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  expect(screen.queryByRole('note', { name: 'Worth a look' })).toBeNull()
})

test('K-dal-takim: a branch is merged whole - what is in the way is said, and Merge looks again', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const branch = { name: 'koloni/fix', into: 'main', conflicts: ['lines.txt'], dirty: ['notes.txt'], note: null }
  render(<MergeCard merge={merge({ files: [file('lines.txt')], branch })} name="Coder" onDecide={onDecide} />)
  expect(screen.getByText('Merge koloni/fix into main? · 1 file')).toBeInTheDocument()
  const note = screen.getByRole('note', { name: 'Not merged yet' })
  // One line on what happened and one on what to do, in plain words; the rest behind ⓘ (K61).
  const lines = Array.from(note.querySelectorAll('div'), line => line.cloneNode(true) as Element)
  for (const line of lines) line.querySelector('.hint')?.remove()
  expect(lines.map(line => line.textContent!.trim())).toEqual([
    'main and Coder both changed lines.txt, and git cannot put the two together.',
    'Ask the Orchestrator to send Coder on: its next card merges.',
    'Your folder has changes that are not committed: notes.txt',
    'Commit them, then Merge.',
  ])
  expect(note.querySelector('.hint')).toHaveTextContent('commit, stash or unstage them')
  expect(screen.getByText(/where KOLONİ committed them/).closest('.hint')).toHaveTextContent(
    "as one commit by KOLONİ - not the agents' own steps",
  )
  await userEvent.click(screen.getByRole('button', { name: 'Merge' }))
  expect(onDecide).toHaveBeenCalledWith('approve', {})
  cleanup()
  render(
    <MergeCard
      merge={merge({ files: [file('lines.txt')], branch: { ...branch, conflicts: [], dirty: [] } })}
      name="Coder"
      onDecide={onDecide}
    />,
  )
  expect(screen.queryByRole('note', { name: 'Not merged yet' })).not.toBeInTheDocument()
})

test('the card of a way that was not chosen says so first, and that it can be discarded; another round’s, its own, or one sent on later says nothing', () => {
  const branch = { name: 'koloni/coder', into: 'main', conflicts: ['page.html'], dirty: [], note: null }
  const way = (round: number) => ({ waits: true, by: null, said: null, tried: { values: [], round, rounds: 4 } })
  const waiting = merge({ files: [file('page.html')], branch, taken: way(1) })
  const other = merge({ id: 'g2', agent_id: 'coder2', status: 'applied', branch, taken: way(1) })
  const show = (merges: Merge[]) => {
    cleanup()
    const agents = ['Coder', 'Coder 2'].map((name, i) =>
      agent('r', 'completed', { id: i ? 'coder2' : 'coder', name, parent_agent_id: 'lead' }),
    )
    useApp.setState({ conv: convState({ agents, merges }) })
    render(<MergeCard merge={waiting} name="Coder" onDecide={vi.fn()} />)
  }
  const standsOut = () => Array.from(document.querySelectorAll('.btn-primary'), button => button.textContent)
  show([waiting, other])
  expect(standsOut()).toEqual(['Discard'])
  expect(screen.getByRole('note', { name: 'Not chosen' })).toHaveTextContent(
    "Another way was taken in: Coder 2's. This one was not chosen, so you can discard it.",
  )
  expect(screen.getByRole('note', { name: 'Not merged yet' })).toHaveTextContent(
    'If you want it too, ask the Orchestrator to send Coder on: its next card merges.',
  )
  expect(pressed()).toEqual(['Merge', 'Discard'])
  const sent = { ...other, commit: { state: 'pull_request' } } as Merge
  show([waiting, sent])
  expect(screen.getByRole('note', { name: 'Not chosen' })).toHaveTextContent('Another way was sent as a pull request')
  for (const merges of [
    [waiting],
    [waiting, { ...other, taken: way(2) }],
    [waiting, { ...other, status: 'pending' }],
    [waiting, { ...other, agent_id: 'coder' }], // (its own, taken in before it went on)
    [waiting, { ...other, decided_at: '2026-10-13T09:00:00Z' }], // (it was sent on after that)
  ]) {
    show(merges as Merge[])
    expect(screen.queryByRole('note', { name: 'Not chosen' })).toBeNull()
    expect(standsOut()).toEqual(['Merge'])
    expect(screen.getByRole('note', { name: 'Not merged yet' })).toHaveTextContent(
      'Ask the Orchestrator to send Coder on',
    )
  }
  useApp.setState({ conv: null })
})

test('k-al-dal: a finished branch waiting on a kept card is merged from there - Merge, Keep this branch and Discard', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const branch = { name: 'koloni/fix', into: 'main', conflicts: [], dirty: [], note: null }
  const waiting = merge({
    status: 'interrupted',
    kept_in: 'C:\\runtime\\copies\\coder\\tree',
    files: [file('lines.txt')],
    branch,
    taken: { waits: true, by: null, said: null },
  })
  render(<MergeCard merge={waiting} name="Coder" onDecide={onDecide} />)
  expect(screen.getByText('Merge koloni/fix into main? · 1 file')).toBeInTheDocument()
  expect(pressed()).toEqual(['Merge', 'Discard'])
  await userEvent.click(screen.getByRole('checkbox', { name: /Keep this branch/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Merge' }))
  expect(onDecide).toHaveBeenCalledWith('approve', {}, { keep_branch: true })
  cleanup()
  // A branch kept over a crash, not waiting: a kept card - Take in takes its files from the worktree.
  render(<MergeCard merge={{ ...waiting, taken: null }} name="Coder" onDecide={onDecide} />)
  expect(screen.queryByText(/Merge koloni\/fix/)).toBeNull()
  expect(pressed()).toEqual(['Take in', 'Discard'])
})

test('G55: a waiting branch card whose files read "changed in your project since" still offers Merge - git decides - and no Copy by hand', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const branch = { name: 'koloni/fix', into: 'main', conflicts: [], dirty: [], note: null }
  const waiting = merge({
    status: 'interrupted',
    kept_in: KEPT,
    // (as a restart of an older build stored them: compared file by file, as a plain copy's)
    files: [file('lines.txt', { state: 'conflict' }), file('b.txt', { state: 'conflict' })],
    branch,
    taken: { waits: true, by: null, said: null },
  })
  render(<MergeCard merge={waiting} name="Coder" onDecide={onDecide} />)
  expect(screen.getByText('Merge koloni/fix into main? · 2 files')).toBeInTheDocument()
  expect(pressed()).toEqual(['Merge', 'Discard'])
  expect(screen.queryByRole('group', { name: 'Copy by hand' })).toBeNull()
  expect(screen.queryByText(/Take in leaves/)).toBeNull()
  expect(within(screen.getByRole('group', { name: 'Files to take in' })).getByText('lines.txt')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Merge' }))
  expect(onDecide).toHaveBeenCalledWith('approve', {})
})

test('K48: work a merge holds for your uncommitted changes can be put in beside them, and taken out again', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const branch = { name: 'koloni/fix', into: 'main', conflicts: [], dirty: ['lines.txt'], note: null, pr_offered: true }
  const waiting = merge({
    status: 'interrupted',
    kept_in: KEPT,
    files: [file('lines.txt')],
    branch: { ...branch, on_top: '' },
    taken: { waits: true, by: null, said: null },
  })
  const { rerender } = render(<MergeCard merge={waiting} name="Coder" onDecide={onDecide} />)
  expect(pressed()).toEqual(['Merge', 'Put in uncommitted', 'Open pull request', 'Discard'])
  expect(screen.getByRole('note', { name: 'Not merged yet' })).toHaveTextContent('Undo gives yours back')
  await userEvent.click(screen.getByRole('button', { name: 'Put in uncommitted' }))
  expect(onDecide).toHaveBeenCalledWith('approve', {}, { way: 'uncommitted' })

  // A file changed since the agent began: no such button, and which file.
  const why = "lines.txt changed in the project's folder since the agent began"
  rerender(<MergeCard merge={{ ...waiting, branch: { ...branch, on_top: why } }} name="Coder" onDecide={onDecide} />)
  expect(screen.queryByRole('button', { name: 'Put in uncommitted' })).toBeNull()
  expect(screen.getByRole('note', { name: 'Not merged yet' })).toHaveTextContent(why)

  // In: said with Undo, which says why where it cannot.
  const post = vi.spyOn(api, 'post').mockRejectedValue(new ApiError(409, 'lines.txt changed since it was put in'))
  const commit = { state: 'put_in' as const, message: '', sha: null, holds: null, asks: null, notes: ['Kept'] }
  const put = {
    ...waiting,
    status: 'applied' as const,
    kept_in: null,
    files: [file('lines.txt', { state: 'applied' })],
  }
  rerender(<MergeCard merge={{ ...put, commit }} name="Coder" onDecide={onDecide} />)
  expect(screen.getByRole('group', { name: "Coder's changes, put in uncommitted" })).toHaveTextContent(
    "1 file of Coder's put into your folder with no commit.Kept.",
  )
  await userEvent.click(screen.getByRole('button', { name: 'Undo' }))
  expect(post).toHaveBeenCalledWith(`/merges/${waiting.id}/undo`)
  post.mockRestore()
  expect(await screen.findByRole('alert')).toHaveTextContent('lines.txt changed since it was put in')

  // Taken out again: the card says so.
  const out = { ...branch, dirty: [], taken_out: 'you took it back out (Undo)' }
  rerender(<MergeCard merge={{ ...waiting, branch: out }} name="Coder" onDecide={onDecide} />)
  expect(screen.getByRole('note', { name: 'Taken back out' })).toHaveTextContent('Not in your project')
})

test('why a Merge was refused goes from the card once what was in the way is gone', async () => {
  const branch = { name: 'koloni/fix', into: 'main', conflicts: [], dirty: ['lines.txt'], note: null }
  const refused = vi.fn().mockRejectedValue(new Error('your uncommitted changes are in the way'))
  const card = (dirty: string[]) => (
    <MergeCard
      merge={merge({ files: [file('lines.txt')], branch: { ...branch, dirty } })}
      name="Coder"
      onDecide={refused}
    />
  )
  const { rerender } = render(card(['lines.txt']))
  await userEvent.click(screen.getByRole('button', { name: 'Merge' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('in the way')
  rerender(card(['lines.txt'])) // (looked at again, and nothing changed)
  expect(screen.getByRole('alert')).toBeInTheDocument()
  rerender(card([]))
  expect(screen.queryByRole('alert')).toBeNull()
})

test('K60: what is in the way is looked at again as the card comes into view and as the window gets the focus back', () => {
  const watched: ((entries: { isIntersecting: boolean }[]) => void)[] = []
  const off = vi.fn()
  vi.stubGlobal(
    'IntersectionObserver',
    class {
      constructor(on: (typeof watched)[number]) {
        watched.push(on)
      }
      observe() {}
      disconnect = off
    },
  )
  const post = vi.spyOn(api, 'post').mockResolvedValue(undefined)
  const YOURS =
    'the agent changed lines.txt where you had changes not committed when it began: nothing is merged or sent over them until you commit yours'
  const branch = { name: 'koloni/fix', into: 'main', conflicts: [], dirty: ['lines.txt'], note: YOURS }
  const card = (one: object) => (
    <MergeCard
      merge={merge({ files: [file('lines.txt')], branch: { ...branch, ...one } })}
      name="Coder"
      onDecide={vi.fn()}
    />
  )
  const { rerender } = render(card({}))
  expect(screen.queryByText(YOURS)).toBeNull() // (said by the card's own line; when it began: behind ⓘ)
  expect(screen.getByText(/^Merge looks again/).closest('.hint')).toHaveTextContent(
    'Coder changed lines.txt where you had changes not committed when it began.',
  )
  window.dispatchEvent(new Event('focus'))
  expect(post).not.toHaveBeenCalled() // (scrolled away: nobody reads it)
  watched[0]([{ isIntersecting: true }])
  expect(post).toHaveBeenLastCalledWith('/merges/g1/look')
  window.dispatchEvent(new Event('focus'))
  expect(post).toHaveBeenCalledTimes(2)
  rerender(card({ dirty: [], note: null }))
  expect(screen.queryByRole('note', { name: 'Not merged yet' })).toBeNull()
  window.dispatchEvent(new Event('focus'))
  expect(post).toHaveBeenCalledTimes(2)
  expect(off).toHaveBeenCalled()
  post.mockRestore()
  vi.unstubAllGlobals()
})

test("W-1: whose Take in is in a branch's way is said under what is in the way; a branch from your last commit says so, in nobody's way", async () => {
  const taken = "lines.txt: Coder's Take in is in your folder, not committed - commit it on its card first, then Merge"
  const started =
    'koloni/fix started from your last commit, not your folder as it was: git 2.39.3 cannot start a branch from your folder as it is - 2.40 or later can. Your uncommitted changes were not in it.'
  const branch = {
    name: 'koloni/fix',
    into: 'main',
    conflicts: [],
    dirty: ['lines.txt'],
    note: null,
    taken_in: taken,
    started,
  }
  render(<MergeCard merge={merge({ files: [file('lines.txt')], branch })} name="Coder 2" onDecide={vi.fn()} />)
  const note = screen.getByRole('note', { name: 'Not merged yet' })
  expect(note).toHaveTextContent(
    /Your folder has changes that are not committed: lines\.txt.*Commit them, then Merge\./,
  )
  expect(note).toHaveTextContent(taken)
  expect(screen.getByRole('note', { name: 'Where it started' })).toHaveTextContent(started)
  cleanup()
  // Said alone, it stands in nobody's way: no "Not merged yet".
  render(
    <MergeCard
      merge={merge({ files: [file('lines.txt')], branch: { ...branch, dirty: [], taken_in: null } })}
      name="Coder 2"
      onDecide={vi.fn()}
    />,
  )
  expect(screen.getByRole('note', { name: 'Where it started' })).toHaveTextContent(started)
  expect(screen.queryByRole('note', { name: 'Not merged yet' })).not.toBeInTheDocument()
})

test('a long path with no spaces in what a merge waits for, where it started or what it left out breaks anywhere rather than run past the card (340 px)', () => {
  const style = document.createElement('style')
  style.textContent = readFileSync('src/theme/changes.css', 'utf8') // (run from frontend/)
  document.head.append(style)
  const long = 'frontend/src/components/somewhere/very_long_name.tsx'
  const branch = {
    name: 'koloni/fix',
    into: 'main',
    conflicts: [long],
    dirty: [long],
    note: null,
    started: `koloni/fix started from your last commit: ${long}`,
    not_taken: `Not in its branch: ${long}`,
  }
  render(
    <MergeCard
      merge={merge({ files: [{ ...file(long), note: 'asked again' }], branch })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  for (const name of ['Not merged yet', 'Where it started', 'Not in its branch'])
    expect(getComputedStyle(screen.getByRole('note', { name })).overflowWrap, name).toBe('anywhere')
  expect(getComputedStyle(screen.getByText('— asked again', { exact: false })).overflowWrap).toBe('anywhere')
  style.remove()
})

test("W-1: what of yours a branch's snapshot left out is said in one quiet line, in nobody's way", () => {
  const left = "Not in its branch: 2 of your files (.env, token.json) - a secret's name, a link, or unreadable"
  const branch = { name: 'koloni/fix', into: 'main', conflicts: [], dirty: [], note: null, not_taken: left }
  render(<MergeCard merge={merge({ files: [file('lines.txt')], branch })} name="Coder" onDecide={vi.fn()} />)
  expect(screen.getByRole('note', { name: 'Not in its branch' })).toHaveTextContent(left)
  expect(screen.queryByRole('note', { name: 'Not merged yet' })).not.toBeInTheDocument()
})

test("K-dal-takim: a backlog task's whole turn on a branch - the Orchestrator's own card waits for you", async () => {
  const { WaitingCard } = await import('../chat/MessageList')
  const { waitingSummary, waitingOf } = await import('../chat/waiting')
  const branch = { name: 'koloni/second-task', into: 'main', conflicts: [], dirty: [], note: null }
  const state = convState({
    runs: [run('r', 'completed')],
    agents: [agent('r', 'completed', { id: 'lead' })],
    messages: [userMessage('r', 'Second task'), { ...assistantMessage('m0', 'r', 'done'), agent_id: 'lead' }],
    merges: [merge({ agent_id: 'lead', run_id: 'r', files: [file('b.txt', { kind: 'new' })], branch })],
  })
  expect(waitingSummary(waitingOf(state))).toMatch(/1 /)
  const onDecideMerge = vi.fn().mockResolvedValue(undefined)
  const on = {
    onRemoveQueued: vi.fn(),
    onOpenChange: vi.fn(),
    onDecide: vi.fn(),
    onDecideMerge,
  }
  const [row] = waitingOf(state)
  render(<WaitingCard state={state} row={row} on={on as never} onDecidePlan={vi.fn()} />)
  expect(screen.getByText('Merge koloni/second-task into main? · 1 file')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Merge' }))
  expect(onDecideMerge).toHaveBeenCalledWith('g1', 'approve', {})
  cleanup()
})

test('K-dal-takim D2: the branch may be kept - and no agent is offered to resolve a conflict', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  // (`resolve` as an older server still says it: nothing offers it now.)
  const branch = { name: 'koloni/fix', into: 'main', conflicts: ['lines.txt'], dirty: [], note: null, resolve: true }
  render(<MergeCard merge={merge({ files: [file('lines.txt')], branch })} name="Coder" onDecide={onDecide} />)
  expect(pressed()).toEqual(['Merge', 'Discard'])
  expect(screen.queryByText(/resolve/)).toBeNull()
  // What to do instead is said: the Orchestrator sends the agent on.
  expect(screen.getByRole('note', { name: 'Not merged yet' })).toHaveTextContent(
    'KOLONİ brings main into its branch and Coder puts the files together.',
  )
  await userEvent.click(screen.getByRole('checkbox', { name: /Keep this branch after merging/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Merge' }))
  expect(onDecide).toHaveBeenCalledWith('approve', {}, { keep_branch: true })
})

test('0.2.0: a GitHub card has Merge and Open pull request; each sends its body', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const branch = { name: 'koloni/fix', into: 'main', conflicts: [], dirty: [], note: null, pr_offered: true }
  render(<MergeCard merge={merge({ files: [file('lines.txt')], branch })} name="Coder" onDecide={onDecide} />)
  // (no question which way, no radio: the heading is Merge's, the second button the pull request)
  expect(screen.getByText('Merge koloni/fix into main? · 1 file')).toBeInTheDocument()
  expect(screen.queryByRole('radio')).toBeNull()
  expect(pressed()).toEqual(['Merge', 'Open pull request', 'Discard'])
  expect(screen.getByRole('button', { name: 'Open pull request' })).toHaveAttribute(
    'title',
    expect.stringMatching(/^Open pull request pushes what the branch holds now to GitHub .* KOLONİ never merges it\.$/),
  )
  await userEvent.click(screen.getByRole('button', { name: 'Merge' }))
  expect(onDecide).toHaveBeenLastCalledWith('approve', {})
  await userEvent.click(screen.getByRole('checkbox', { name: /Keep this branch after merging or the pull request/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Open pull request' }))
  expect(onDecide).toHaveBeenLastCalledWith('approve', {}, { keep_branch: true, way: 'pull_request' })
})

test('0.2.0: a card with no pr_offered has Merge alone; a refused pull request says why on the card', async () => {
  const branch = { name: 'koloni/fix', into: null, conflicts: [], dirty: [], note: 'git is busy' }
  render(<MergeCard merge={merge({ files: [file('lines.txt')], branch })} name="Coder" onDecide={vi.fn()} />)
  expect(screen.getByText("Merge koloni/fix into the project's branch? · 1 file")).toBeInTheDocument()
  expect(screen.getByRole('note', { name: 'Not merged yet' })).toHaveTextContent('git is busy')
  expect(pressed()).toEqual(['Merge', 'Discard'])
  expect(screen.getByText(/Merge brings what the branch holds now into/)).toHaveTextContent(
    'into your branch as one commit',
  )
  cleanup()
  // (the click's own hold - a name, an ask, gh - comes back as the 409's why, as Merge's does)
  const refused = vi.fn().mockRejectedValue(new Error('a pull request cannot be opened: gh is not logged in'))
  render(
    <MergeCard
      merge={merge({ files: [file('lines.txt')], branch: { ...branch, note: null, pr_offered: true } })}
      name="Coder"
      onDecide={refused}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Open pull request' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('gh is not logged in')
})

test('K-dal-takim D2: a pull request opened says what was pushed and where it is', () => {
  const commit = {
    state: 'pull_request' as const,
    message: 'fix two',
    sha: 'abcdef1234567',
    url: 'https://github.com/owner/repo/pull/7',
    pushed: 'origin/koloni/fix',
  }
  render(
    <MergeCard
      merge={merge({ status: 'applied', files: [file('lines.txt')], commit })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  const step = screen.getByRole('group', { name: "Pull request of Coder's changes" })
  expect(step).toHaveTextContent(
    'Pushed to origin/koloni/fix as one commit (abcdef1234) and opened a pull request, titled “fix two”:',
  )
  expect(within(step).getByRole('link', { name: 'https://github.com/owner/repo/pull/7' })).toHaveAttribute(
    'href',
    'https://github.com/owner/repo/pull/7',
  )
})

test('0.2.1: a pull request keeps its body as sent, and a retry says the title its pushed commit kept', () => {
  const commit = {
    state: 'pull_request' as const,
    message: 'fix two, again',
    sha: 'abcdef1234567',
    url: 'https://github.com/owner/repo/pull/7',
    pushed: 'origin/koloni/fix',
    body: 'What it does.\n\nNo @name here.',
    pushed_title: 'fix two',
  }
  render(
    <MergeCard
      merge={merge({ status: 'applied', files: [file('lines.txt')], commit })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  const step = screen.getByRole('group', { name: "Pull request of Coder's changes" })
  expect(step).toHaveTextContent('Its pushed commit keeps the title “fix two” of the first try.')
  expect(within(step).getByLabelText("The pull request's text, as sent").textContent).toBe(
    'What it does.\n\nNo @name here.',
  )
})

test('0.2.0: work the Orchestrator took in says so, with your words as text', () => {
  const said = '<b>tamam, al</b>'
  const taken = merge({ status: 'applied', taken: { waits: false, by: 'orchestrator', said } })
  expect(hasCard(taken)).toBe(true)
  render(<MergeCard merge={taken} name="Coder" onDecide={vi.fn()} />)
  const note = screen.getByRole('note', { name: 'Taken in' })
  expect(note.textContent).toBe(`Taken in by the Orchestrator · it quoted: ${said}`)
  expect(note.querySelector('q.taken-quote')?.textContent).toBe(said)
  cleanup()
  render(
    <MergeCard
      merge={{ ...taken, taken: { waits: false, by: 'orchestrator', said: null } }}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  expect(screen.getByRole('note', { name: 'Taken in' }).textContent).toContain('on its own judgement')
})

test("0.2.0: a development build's take-in with a reason reads as any take-in - no red words", () => {
  const stored = { waits: false, by: 'orchestrator' as const, said: null, tests: 'failed', although: 'fine' }
  render(
    <MergeCard merge={merge({ status: 'applied', taken: stored as Merge['taken'] })} name="Coder" onDecide={vi.fn()} />,
  )
  const note = screen.getByRole('note', { name: 'Taken in' })
  expect(note.textContent).toBe('Taken in by the Orchestrator · on its own judgement')
  expect(note.querySelector('q')).toBeNull()
})

test('0.2.1: a discard or a pull request of the Orchestrator says which, and where the work is now', () => {
  const branch = { name: 'koloni/fix', into: 'main', conflicts: [], dirty: [], note: null }
  const by = { waits: false, by: 'orchestrator' as const, said: null }
  const discarded = merge({ status: 'discarded', branch, taken: { ...by, left: '/copies/x/tree' } })
  expect(hasCard(discarded)).toBe(true)
  render(<MergeCard merge={discarded} name="Coder" onDecide={vi.fn()} />)
  expect(screen.getByRole('note', { name: 'Taken in' }).textContent).toBe(
    'Discarded by the Orchestrator · its work was left on branch koloni/fix · its folder stays in /copies/x/tree · on its own judgement',
  )
  cleanup()
  const commit = { state: 'pull_request' as const, message: 'm', sha: 'abc', url: 'https://x/pull/7' }
  render(<MergeCard merge={merge({ status: 'applied', branch, commit, taken: by })} name="Coder" onDecide={vi.fn()} />)
  expect(screen.getByRole('note', { name: 'Taken in' }).textContent).toBe(
    'Sent as a pull request by the Orchestrator · on its own judgement',
  )
})

test('D5: a merge’s long first line is shown cut - the commit keeps what was written', () => {
  const long = 'x'.repeat(5000)
  const commit = { state: 'committed' as const, message: `${long}\n\nbody`, sha: '0123456789abcdef', holds: null }
  render(<MergeCard merge={merge({ status: 'applied', commit })} name="Coder" onDecide={vi.fn()} />)
  const step = screen.getByRole('group', { name: "Commit of Coder's changes" })
  expect(step.textContent).toContain(`${'x'.repeat(199)}…`)
  expect(step.textContent).not.toContain('x'.repeat(200))
})
