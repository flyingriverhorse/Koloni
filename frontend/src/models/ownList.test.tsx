import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Availability, Provider } from '../api/types'
import { ModelsPage } from './ModelsPage'

// M1: Codex's and Claude Code's own lists - each row by its real name, an alias with the model it runs today, the
// vendor's description as its note where there is none of yours, and the older models folded.
const claude: Provider = {
  id: 'c1',
  name: 'Claude Code',
  kind: 'claude_cli',
  base_url: null,
  default_model: null,
  executable: null,
  mode: 'native',
  options: null,
  for_agents: true,
  note: null,
  models: [
    { name: 'opus', note: null, tier: 'strongest', agents: true },
    { name: 'claude-opus-4-6', note: 'mine', tier: null, agents: true },
  ],
  only_listed: false,
  max_running: null,
  plan: true,
  step_down_at: null,
  day_limit: null,
  month_limit: null,
  has_key: false,
  position: 0,
  created_at: 't',
  updated_at: 't',
}
const listed = { state: 'usable' as const, why: null, retired: false, source: "Claude Code's own list" }
const told: Availability = {
  installed: true,
  install: null,
  signed_in: true,
  sign_in: null,
  models: [
    {
      ...listed,
      name: 'opus',
      resolved: 'claude-opus-5-5',
      hidden: false,
      note: 'For complex work and everyday tasks',
      read_on: '2026-12-10',
    },
    {
      ...listed,
      name: 'claude-opus-4-6',
      hidden: true,
      note: 'Best for everyday, complex tasks',
      read_on: '2026-12-10',
    },
    { ...listed, name: 'claude-sonnet-4-6', hidden: true, note: 'Efficient for routine tasks', read_on: '2026-12-10' },
  ],
}

function open() {
  const h = {
    onCreate: vi.fn().mockResolvedValue(undefined),
    onSave: vi.fn().mockResolvedValue(undefined),
    onDelete: vi.fn().mockResolvedValue(undefined),
    onTest: vi.fn(),
    onAvailability: vi.fn().mockResolvedValue(told),
  }
  render(<ModelsPage providers={[claude]} picked="c1" {...h} />)
  return h
}

test('an alias shows the model it runs today, and its CLI’s description is its note where you wrote none', async () => {
  open()
  // (a screen reader hears what the arrow means)
  const runs = await screen.findByTitle("What opus runs today, as Claude Code's own list says: claude-opus-5-5")
  expect(runs).toHaveTextContent('→ runs today claude-opus-5-5')
  expect(within(runs).getByText('runs today')).toHaveClass('visually-hidden')
  await userEvent.click(screen.getByRole('button', { name: 'What is known of opus' }))
  const note = screen.getByLabelText('Note of opus')
  expect(note).toHaveValue('')
  expect(note).toHaveAttribute('placeholder', 'For complex work and everyday tasks')
  expect(screen.getByText("Claude Code's own list, read 10 Dec")).toBeInTheDocument()
  // your own note: no description beside it
  await userEvent.click(screen.getByRole('button', { name: 'What is known of claude-opus-4-6' }))
  expect(screen.getByLabelText('Note of claude-opus-4-6')).toHaveValue('mine')
  expect(screen.getAllByText(/own list, read/)).toHaveLength(1)
})

test('what its CLI keeps out of its own picker is folded, and added by its name', async () => {
  open()
  const fold = await screen.findByText("More in Claude Code's own list (1): older, or not in its own picker")
  expect(fold.closest('details')).not.toHaveAttribute('open')
  // (one already in your list is not in the fold)
  expect(screen.queryByRole('button', { name: 'claude-opus-4-6' })).not.toBeInTheDocument()
  await userEvent.click(fold)
  await userEvent.click(screen.getByRole('button', { name: 'claude-sonnet-4-6' }))
  expect(screen.getByLabelText('New model’s name')).toHaveValue('claude-sonnet-4-6')
})

test('Check reads the CLI’s own list again', async () => {
  const h = open()
  await screen.findByTitle(/What opus runs today/)
  expect(h.onAvailability).toHaveBeenCalledWith('c1')
  await userEvent.click(screen.getByRole('button', { name: 'Check' }))
  expect(h.onAvailability).toHaveBeenLastCalledWith('c1', false, true)
})
