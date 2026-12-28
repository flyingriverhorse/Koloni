import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { fileChange } from '../test-fixtures'
import { ChangeActions } from './ChangeActions'

test('an applied change offers only Revert', async () => {
  const onRevert = vi.fn().mockResolvedValue(undefined)
  render(<ChangeActions change={fileChange('f', 'r', { status: 'applied' })} onRevert={onRevert} />)
  expect(screen.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Revert' }))
  expect(onRevert).toHaveBeenCalledOnce()
})

test('a refused revert shows the reason and unlocks the button', async () => {
  const onRevert = vi.fn().mockRejectedValue({ detail: 'hello.py has changed since this edit; revert it by hand' })
  render(<ChangeActions change={fileChange('f', 'r', { status: 'applied' })} onRevert={onRevert} />)
  await userEvent.click(screen.getByRole('button', { name: 'Revert' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('has changed since this edit')
  expect(screen.getByRole('button', { name: 'Revert' })).toBeEnabled()
})

test.each([
  ['proposed', 'Proposed'],
  ['approved', 'Approved — not made yet'],
  ['rejected', 'Rejected'],
  ['reverted', 'Reverted'],
  ['conflict', 'Conflict — file changed on disk'],
  // Also what an approved change becomes when its turn ends before it is made: not "Rejected".
  [
    'discarded',
    'Discarded — never made in the project: its working copy was thrown away, or you approved it and the work ended before it was made',
  ],
] as const)('a %s change has no buttons and says "%s"', (status, label) => {
  render(<ChangeActions change={fileChange('f', 'r', { status })} onRevert={vi.fn()} />)
  expect(screen.queryByRole('button')).not.toBeInTheDocument()
  expect(screen.getByText(label)).toBeInTheDocument()
})
