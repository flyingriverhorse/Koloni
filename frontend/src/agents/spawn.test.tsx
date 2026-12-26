import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { Agent } from '../api/types'
import { agent } from '../test-fixtures'
import { DecisionCard } from './DecisionCard'
import { SpawnRow } from './SpawnRow'

const coder = agent('r', 'queued', {
  id: 'kid',
  parent_agent_id: 'r',
  role_name: 'Coder',
  task: 'Fix the greeting in hello.py\nThen run the tests.',
  tools: ['read_file', 'edit_file', 'run_command'],
  depth: 1,
  started_at: null,
})

test('a spawn row names the role, the first line of the task and the status', async () => {
  const onSelect = vi.fn()
  render(<SpawnRow agent={{ ...coder, status: 'running' }} onSelect={onSelect} />)
  const row = screen.getByRole('button', { name: /Coder/ })
  expect(row).toHaveTextContent('Fix the greeting in hello.py')
  expect(row).not.toHaveTextContent('Then run the tests.')
  expect(row).toHaveTextContent('working')
  // (said by the one label a state has everywhere: its word, in its colour)
  expect(within(row).getByText('working')).toHaveClass('status')
  expect(within(row).getByText('working').style.color).toBe('var(--accent)')
  await userEvent.click(row)
  expect(onSelect).toHaveBeenCalledWith('kid')
})

test('a spawn row says which model it was given, its level and why', () => {
  const on: Agent = { ...coder, provider_name: 'Codex', model_id: 'gpt-6-sol', effort: 'high' }
  const { rerender } = render(<SpawnRow agent={{ ...on, chosen_why: 'A hard bug.' }} onSelect={() => {}} />)
  expect(screen.getByText('Codex · gpt-6-sol · High: A hard bug.')).toBeInTheDocument()
  rerender(<SpawnRow agent={{ ...on, chosen_why: null }} onSelect={() => {}} />)
  expect(screen.getByText('Codex · gpt-6-sol · High')).toBeInTheDocument()
})

test('a spawn row says how the sub-agent ended', () => {
  const { rerender } = render(<SpawnRow agent={{ ...coder, status: 'completed' }} onSelect={() => {}} />)
  expect(screen.getByRole('button')).toHaveTextContent('done')
  rerender(<SpawnRow agent={{ ...coder, status: 'rejected' }} onSelect={() => {}} />)
  expect(screen.getByRole('button')).toHaveTextContent('rejected')
})

test('a two-answer card locks while deciding and shows why a decision failed', async () => {
  let fail: (err: unknown) => void = () => {}
  const onDecide = vi.fn(() => new Promise<void>((_, reject) => (fail = reject)))
  render(
    <DecisionCard kicker="Take it in?" approve="Take in" onDecide={onDecide}>
      its files
    </DecisionCard>,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Take in' }))
  expect(onDecide).toHaveBeenCalledWith('approve')
  expect(screen.getByRole('button', { name: 'Take in' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Reject' })).toBeDisabled()
  fail(new ApiError(409, 'this card is no longer waiting for a decision'))
  expect(await screen.findByRole('alert')).toHaveTextContent('no longer waiting')
  expect(screen.getByRole('button', { name: 'Take in' })).toBeEnabled()
})

test('K29: a job its opener named is said by that name, not by the first line of its brief', () => {
  render(<SpawnRow agent={{ ...coder, task: 'You are in C:/shop.', job: 'Add titleCase' }} onSelect={() => {}} />)
  expect(screen.getByRole('button')).toHaveTextContent(/^Coder Add titleCase/)
  expect(screen.getByRole('button')).not.toHaveTextContent('C:/shop')
})

test('B-363: a spawn row shows the task’s own words, not the folder line it opens with, nor KOLONİ’s opening', () => {
  const brief = 'Project folder: ./ (git repo, branch main; do not switch)\n\nWrite docs/setup.md for new users.'
  const { rerender } = render(<SpawnRow agent={{ ...coder, task: brief }} onSelect={() => {}} />)
  expect(screen.getByRole('button')).toHaveTextContent('Write docs/setup.md for new users.')
  expect(screen.getByRole('button')).not.toHaveTextContent('Project folder')
  rerender(
    <SpawnRow agent={{ ...coder, task: 'Project folder: ./ (git repo). Write docs/setup.md.' }} onSelect={() => {}} />,
  )
  expect(screen.getByRole('button')).toHaveTextContent('Write docs/setup.md.')
  expect(screen.getByRole('button')).not.toHaveTextContent('Project folder')
  rerender(
    <SpawnRow
      agent={{ ...coder, task: 'KOLONİ opened you at the same time as Docs lead, beside your team’s, for …' }}
      onSelect={() => {}}
    />,
  )
  expect(screen.getByRole('button')).not.toHaveTextContent('KOLONİ opened you')
  expect(screen.getByRole('button')).toHaveTextContent(/^Coder/)
})

test('a spawn row marks an agent on a provider paid per token, and says which in its title', () => {
  const paid = 'Fast is paid per token, Local is not'
  const { rerender } = render(<SpawnRow agent={{ ...coder, status: 'running', paid }} onSelect={() => {}} />)
  expect(screen.getByText('paid per token')).toHaveAttribute('title', paid)
  rerender(<SpawnRow agent={{ ...coder, status: 'running', paid: null }} onSelect={() => {}} />)
  expect(screen.queryByText('paid per token')).toBeNull()
})
