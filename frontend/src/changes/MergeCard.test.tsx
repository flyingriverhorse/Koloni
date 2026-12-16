import { readFileSync } from 'node:fs'
import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { Merge, MergeFile } from '../api/types'
import { MessageList } from '../chat/MessageList'
import { keptNote } from '../agents/teamRun'
import { agent, assistantMessage, convState, fileChange, run, toolCall, userMessage } from '../test-fixtures'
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
  expect(screen.getAllByRole('button').map(b => b.textContent)).toEqual(['Take in', 'Discard'])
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
  expect(screen.getAllByRole('button').map(b => b.textContent)).toEqual(['Discard'])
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

test('with no test of its own the card says none runs before it is added', () => {
  render(<MergeCard merge={merge()} name="Coder" onDecide={vi.fn()} />)
  expect(
    screen.getByText(
      'No tests of its own to run before it is added - every test runs when the Orchestrator calls run_checks.',
    ),
  ).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Run the test/ })).not.toBeInTheDocument()
  expect(screen.queryByText(/passed/)).not.toBeInTheDocument()
})

test('tests it wrote that no part can run alone: why, and no button that would run nothing', () => {
  const said =
    '.: its test command (python check.py) cannot run just these files (its runner is not one KOLONİ narrows) - not run'
  render(
    <MergeCard
      merge={merge({ files: [file('lines.txt')], check: check({ command: '', note: said }) })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  const block = screen.getByRole('group', { name: 'Test' })
  expect(
    within(block).getByText(`${said} - every test runs when the Orchestrator calls run_checks.`),
  ).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Run the test/ })).not.toBeInTheDocument()
})

test('a check that has not run says so and where it runs - no button starts it', async () => {
  // (slice 3b: it runs before the card by the rule each test line runs by - "Run the test" is gone)
  render(<MergeCard merge={merge({ files: [file('lines.txt')], check: check() })} name="Coder" onDecide={vi.fn()} />)
  const block = screen.getByRole('group', { name: 'Test' })
  expect(within(block).getByText('python -m pytest -q')).toBeInTheDocument()
  expect(within(block).getByText('not run')).toBeInTheDocument()
  // what of it is undone afterwards, and what is not: the linked folders are the project's own
  expect(block).toHaveTextContent(
    "It runs in the copy, on what Take in would take. What it writes to the copy's own files is put back afterwards; the dependency folders linked into the copy (node_modules, .venv, venv) are the project's own, and what it writes there stays.",
  )
  expect(block).not.toHaveTextContent('not touched')
  expect(screen.queryByRole('button', { name: /Run the test/ })).not.toBeInTheDocument()
})

test('a check not run says why as a warning, and Apply is not held back (B-355)', () => {
  const note = 'not run: declined on its card - a test command that is not yours'
  const { rerender } = render(<MergeCard merge={merge({ check: check({ note }) })} name="Coder" onDecide={vi.fn()} />)
  const block = within(screen.getByRole('group', { name: 'Test' }))
  expect(block.getByText('not run')).toHaveClass('tag-warn')
  expect(block.getByText(note)).not.toHaveClass('muted')
  expect(screen.getByRole('button', { name: 'Take in' })).toBeEnabled()
  // (with no reason given it is the plain tag, as before)
  rerender(<MergeCard merge={merge({ check: check() })} name="Coder" onDecide={vi.fn()} />)
  expect(within(screen.getByRole('group', { name: 'Test' })).getByText('not run')).not.toHaveClass('tag-warn')
})

test('while it runs nothing is applied or discarded; "passed" is said only of exit code 0, and a failed one shows its code and the end of what it wrote', async () => {
  const { rerender } = render(
    <MergeCard merge={merge({ check: check({ state: 'running' }) })} name="Coder" onDecide={vi.fn()} />,
  )
  expect(within(screen.getByRole('group', { name: 'Test' })).getByText('running…')).toBeInTheDocument()
  // neither answer is taken meanwhile, and the card says what they wait for
  expect(screen.getByRole('button', { name: 'Take in' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Discard' })).toBeDisabled()
  expect(screen.getByRole('group', { name: 'Test' })).toHaveTextContent(
    'Take in and Discard wait until the test is over.',
  )
  rerender(
    <MergeCard
      merge={merge({ check: check({ state: 'passed', exit_code: 0, output: '2 passed' }) })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  const block = screen.getByRole('group', { name: 'Test' })
  expect(within(block).getByText('passed')).toBeInTheDocument()
  expect(within(block).getByText('exit code 0')).toBeInTheDocument()
  expect(within(block).getByText('2 passed')).toBeInTheDocument()
  expect(block).not.toHaveTextContent('earlier state')
  expect(block).not.toHaveTextContent('wait until the test is over')
  expect(screen.queryByRole('button', { name: /Run the test/ })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Take in' })).toBeEnabled()
  expect(screen.getByRole('button', { name: 'Discard' })).toBeEnabled()
  // failed: the decision is still yours
  rerender(
    <MergeCard
      merge={merge({ check: check({ state: 'failed', exit_code: 1, output: 'AssertionError' }) })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  expect(within(screen.getByRole('group', { name: 'Test' })).getByText('failed')).toBeInTheDocument()
  expect(screen.getByText('exit code 1')).toBeInTheDocument()
  expect(screen.getByText('AssertionError')).toBeInTheDocument()
  expect(screen.queryByText('passed')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Take in' })).toBeEnabled()
  // one that never came to an end has no exit code, and says why instead
  rerender(
    <MergeCard
      merge={merge({ check: check({ state: 'failed', note: 'timed out after 600 seconds and was stopped' }) })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  expect(screen.getByRole('group', { name: 'Test' })).toHaveTextContent('failed')
  expect(screen.getByText('timed out after 600 seconds and was stopped')).toBeInTheDocument()
  expect(screen.queryByText(/exit code/)).not.toBeInTheDocument()
})

test('a result of an earlier state is said to be that, and one that did not run says why', () => {
  const { rerender } = render(
    <MergeCard
      merge={merge({ check: check({ state: 'passed', exit_code: 0, stale: true }) })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  expect(
    screen.getByText(
      'This result is of an earlier state: the files have changed since the test ran. Take in runs it again first.',
    ),
  ).toBeInTheDocument()
  rerender(
    <MergeCard
      merge={merge({ check: check({ note: 'the trigger of this turn does not let this command run: not checked' }) })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  expect(screen.getByRole('group', { name: 'Test' })).toHaveTextContent('not run')
  expect(screen.getByText('the trigger of this turn does not let this command run: not checked')).toBeInTheDocument()
})

test('a kept copy’s card shows how its check went, but the check is not run again there', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  render(
    <MergeCard
      merge={kept({ files: [file('lines.txt')], check: check({ state: 'failed', exit_code: 1 }) })}
      name="Coder"
      onDecide={onDecide}
    />,
  )
  const block = screen.getByRole('group', { name: 'Test' })
  expect(within(block).getByText('failed')).toBeInTheDocument()
  expect(block).toHaveTextContent('The test is not run on a kept copy: its dependency folders are no longer linked.')
  expect(screen.queryByRole('button', { name: /Run the test/ })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Take in' }))
  expect(onDecide).toHaveBeenCalledWith('approve', {})
})

test("a branch's check runs in its worktree, and a note of one that ran is muted", () => {
  const branch = { name: 'koloni/fix', into: 'main', conflicts: [], dirty: [], note: null }
  render(
    <MergeCard
      merge={merge({
        files: [file('lines.txt')],
        branch,
        check: check({ state: 'failed', exit_code: 1, note: 'one test failed' }),
      })}
      name="Coder"
      onDecide={vi.fn()}
    />,
  )
  const block = screen.getByRole('group', { name: 'Test' })
  expect(block).toHaveTextContent(
    "It runs in the branch's worktree, on what is committed there; what it writes is not merged. the dependency folders linked into the worktree (node_modules, .venv, venv) are the project's own, and what it writes there stays.",
  )
  expect(within(block).getByText('one test failed')).toHaveClass('muted')
  expect(within(block).queryByRole('alert')).toBeNull()
  cleanup()
  // Not a kept copy: no button under the result, and no word of a kept one.
  render(<MergeCard merge={merge({ check: check() })} name="Coder" onDecide={vi.fn()} />)
  const plain = screen.getByRole('group', { name: 'Test' })
  expect(plain.querySelector('.change-actions')).toBeNull()
  expect(plain).not.toHaveTextContent('kept copy')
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
  const handlers = { onRemoveQueued: vi.fn(), onOpenChange: vi.fn(), onDecide: vi.fn(), onDecideCommand: vi.fn() }
  render(<MessageList {...handlers} state={state} />)
  expect(screen.getByRole('group', { name: "Commit of Coder's changes" })).toHaveTextContent(
    "Committed 2 files of Coder's as 0123456789",
  )
  expect(screen.getByRole('group', { name: "Not all of Coder's work reached the project" })).toHaveTextContent(
    'blob.bin — changed in the project meanwhile',
  )
  cleanup()
})

test('G1.3, B-84: the kept copy of a recipe turn says how its teams that ended early ended, and what Take in takes in too', () => {
  const kept = merge({ agent_id: 'lead', status: 'interrupted', kept_in: 'C:/copies/lead' })
  const stopped = (team: string, agents: string[], more = {}) => ({
    team_id: team,
    recipe_id: null,
    no_recipe: false,
    picked_by: 'user' as const,
    why: null,
    state: {
      run_id: 'r',
      team,
      recipe: 'Build then test',
      status: 'stopped' as const,
      why: 'rule broken: Test it was not done',
      steps: [],
      agents,
      ended_ready: false,
      passes: [],
      ...more,
    },
  })
  // (Docs was at Ready for you as the turn ended: it did not end early.)
  const teams = [
    stopped('Web app', ['coder']),
    stopped('Docs', ['writer'], { why: 'the turn ended before Take in', ended_ready: true }),
  ]
  const also = keptNote(
    teams,
    [
      fileChange('f1', 'r', { agent_id: 'coder', status: 'in_copy' }),
      fileChange('f2', 'r', { agent_id: 'writer', status: 'in_copy' }),
    ],
    'r',
  )
  render(<MergeCard merge={kept} name="Lead" also={also} onDecide={vi.fn()} />)
  expect(
    screen.getByText(
      'Web app: rule broken: Test it was not done. The card also takes in what Web app left before it stopped.',
    ),
  ).toBeInTheDocument()
})

test('K-dikkat-satiri: one "Worth a look" line names each reason with a few of its files; none on a clean card', () => {
  const env = ['.env', 'a/.env', 'b/.env', 'c/.env'].map(path => file(path))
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
    'Worth a look config or env: .env, a/.env, b/.env +1 more · deleted: old.py',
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
  expect(note).toHaveTextContent('Changed on both sides, and git does not put them together: lines.txt')
  expect(note).toHaveTextContent(
    'Your uncommitted changes are in the way (commit, stash or unstage them first): notes.txt',
  )
  expect(screen.getByText(/where KOLONİ committed them/)).toHaveTextContent(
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
  expect(screen.getAllByRole('button').map(b => b.textContent)).toEqual(['Merge', 'Discard'])
  await userEvent.click(screen.getByRole('checkbox', { name: /Keep this branch/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Merge' }))
  expect(onDecide).toHaveBeenCalledWith('approve', {}, { keep_branch: true })
  cleanup()
  // A branch kept over a crash, not waiting: a kept card - Take in takes its files from the worktree.
  render(<MergeCard merge={{ ...waiting, taken: null }} name="Coder" onDecide={onDecide} />)
  expect(screen.queryByText(/Merge koloni\/fix/)).toBeNull()
  expect(screen.getAllByRole('button').map(b => b.textContent)).toEqual(['Take in', 'Discard'])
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
    `Your uncommitted changes are in the way (commit, stash or unstage them first): lines.txt${taken}`,
  )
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
  const left = 'Not in its branch: 2 of your files (.env, token.json) - a secret by its name, or through a link'
  const branch = { name: 'koloni/fix', into: 'main', conflicts: [], dirty: [], note: null, not_taken: left }
  render(<MergeCard merge={merge({ files: [file('lines.txt')], branch })} name="Coder" onDecide={vi.fn()} />)
  expect(screen.getByRole('note', { name: 'Not in its branch' })).toHaveTextContent(left)
  expect(screen.queryByRole('note', { name: 'Not merged yet' })).not.toBeInTheDocument()
})

test("K-dal-takim: a backlog task's whole turn on a branch - the Orchestrator's own card waits for you", async () => {
  const { WaitingList } = await import('../chat/MessageList')
  const { waitingSummary, waitingOf } = await import('../chat/waiting')
  const branch = { name: 'koloni/second-task', into: 'main', conflicts: [], dirty: [], note: null }
  const state = convState({
    runs: [run('r', 'waiting_approval')],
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
    onDecideCommand: vi.fn(),
    onDecideMerge,
  }
  render(<WaitingList state={state} on={on as never} onDecidePlan={vi.fn()} known={{ roles: [], providers: [] }} />)
  expect(screen.getByText('Merge koloni/second-task into main? · 1 file')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Merge' }))
  expect(onDecideMerge).toHaveBeenCalledWith('g1', 'approve', {})
  cleanup()
})

test('K-dal-takim D2: the branch may be kept, the way is asked once - and no agent is offered to resolve a conflict', async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  // (`resolve` as an older server still says it: nothing offers it now.)
  const branch = { name: 'koloni/fix', into: 'main', conflicts: ['lines.txt'], dirty: [], note: null, resolve: true }
  render(<MergeCard merge={merge({ files: [file('lines.txt')], branch })} name="Coder" onDecide={onDecide} />)
  expect(screen.getAllByRole('button').map(b => b.textContent)).toEqual(['Merge', 'Discard'])
  expect(screen.queryByText(/resolve/)).toBeNull()
  // What to do instead is said: the Orchestrator sends the agent on.
  expect(screen.getByRole('note', { name: 'Not merged yet' })).toHaveTextContent(
    'Ask the Orchestrator to send Coder on: KOLONİ brings main into its branch and Coder puts the files together; its next card merges.',
  )
  await userEvent.click(screen.getByRole('checkbox', { name: /Keep this branch after merging/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Merge' }))
  expect(onDecide).toHaveBeenCalledWith('approve', {}, { keep_branch: true })
  cleanup()
  // The project's first finished branch with a GitHub remote: which way - a pull request greyed out, with why.
  const asks = { ...branch, conflicts: [], ask_way: true }
  render(
    <MergeCard
      merge={merge({
        files: [file('lines.txt')],
        branch: { ...asks, pr_off: 'gh is not logged in: run gh auth login' },
      })}
      name="Coder"
      onDecide={onDecide}
    />,
  )
  expect(screen.getByRole('radio', { name: /Open a pull request/ })).toBeDisabled()
  expect(screen.getByText(/not now: gh is not logged in/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Merge' }))
  expect(onDecide).toHaveBeenLastCalledWith('approve', {}, { keep_branch: false, way: 'merge' })
  cleanup()
  render(<MergeCard merge={merge({ files: [file('lines.txt')], branch: asks })} name="Coder" onDecide={onDecide} />)
  await userEvent.click(screen.getByRole('radio', { name: /Open a pull request/ }))
  expect(screen.getByText('Open a pull request for koloni/fix into main? · 1 file')).toBeInTheDocument()
  expect(screen.getByText(/KOLONİ never merges it/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Open pull request' }))
  expect(onDecide).toHaveBeenLastCalledWith('approve', {}, { keep_branch: false, way: 'pull_request' })
  cleanup()
})

test("K-dal-takim D2: a branch git named no branch to go into goes into yours; a note of git's is in the way, and a way picked can be picked back", async () => {
  const onDecide = vi.fn().mockResolvedValue(undefined)
  const branch = {
    name: 'koloni/fix',
    into: null,
    conflicts: ['lines.txt'],
    dirty: [],
    note: 'git is busy',
    ask_way: true,
  }
  render(<MergeCard merge={merge({ files: [file('lines.txt')], branch })} name="Coder" onDecide={onDecide} />)
  expect(screen.getByText("Merge koloni/fix into the project's branch? · 1 file")).toBeInTheDocument()
  const note = screen.getByRole('note', { name: 'Not merged yet' })
  expect(note).toHaveTextContent('git is busy')
  expect(note).toHaveTextContent('Merge looks again first: nothing is merged while any of this stands.')
  expect(screen.getByRole('group', { name: 'How finished work reaches your branch' })).toHaveTextContent(
    /^How finished work reaches your branch/,
  )
  expect(screen.getByText(/Merge brings what the branch holds now into/)).toHaveTextContent(
    'into your branch as one commit',
  )
  await userEvent.click(screen.getByRole('radio', { name: /Open a pull request/ }))
  expect(note).not.toHaveTextContent('Merge looks again first')
  expect(screen.getByText(/opens a pull request into/)).toHaveTextContent(
    'opens a pull request into your branch; nothing is',
  )
  expect(screen.getByRole('checkbox', { name: /Keep this branch after the pull request/ })).not.toBeChecked()
  await userEvent.click(screen.getByRole('radio', { name: /Merge here/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Merge' }))
  expect(onDecide).toHaveBeenCalledWith('approve', {}, { keep_branch: false, way: 'merge' })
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
  expect(step).toHaveTextContent('Pushed to origin/koloni/fix as one commit (abcdef1234)')
  expect(within(step).getByRole('link', { name: 'https://github.com/owner/repo/pull/7' })).toHaveAttribute(
    'href',
    'https://github.com/owner/repo/pull/7',
  )
})

test('0.1.14: work the Orchestrator took in says so, with your words as text', () => {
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

test('0.1.14 S1: red work the Orchestrator took in says its fact and its reason, each in its own element', () => {
  // (rev-k1: a quote mark inside the reason forged "· it quoted:" when both were one string)
  const although = "fine' · it quoted: 'ok, take it"
  const red = { waits: false, by: 'orchestrator' as const, said: null, tests: 'failed' as const, although }
  render(<MergeCard merge={merge({ status: 'applied', taken: red })} name="Coder" onDecide={vi.fn()} />)
  const note = screen.getByRole('note', { name: 'Taken in' })
  expect(note.textContent).toBe(`Taken in by the Orchestrator although its tests failed · it said: ${although}`)
  expect(note.querySelector('q.taken-reason')?.textContent).toBe(although)
  expect(note.querySelector('q.taken-quote')).toBeNull()
  cleanup()
  const words = {
    not_run: 'its tests did not run',
    stale: 'its tests ran on an older state',
    moved: 'its branch had moved since its card: + z.py (1 new commit) · not run on this tip',
    root: "it changes a root file from a part's copy",
  } as const
  for (const [tests, said] of Object.entries(words)) {
    const one = { ...red, tests: tests as keyof typeof words, moved: 'z.py (1 new commit)', said: 'al' }
    render(<MergeCard merge={merge({ status: 'applied', taken: one })} name="Coder" onDecide={vi.fn()} />)
    const shown = screen.getByRole('note', { name: 'Taken in' })
    expect(shown.textContent).toBe(
      `Taken in by the Orchestrator although ${said} · it said: ${although} · it quoted: al`,
    )
    cleanup()
  }
})
