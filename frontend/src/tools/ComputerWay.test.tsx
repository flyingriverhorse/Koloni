import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { api } from '../api/client'
import { ComputerWay } from './ComputerWay'

test('where agents work is the agent’s choice till you pick another, which the server keeps', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ way: 'own' })
  const put = vi.spyOn(api, 'put').mockResolvedValueOnce({ way: 'front' }).mockRejectedValueOnce(new Error('no'))
  render(<ComputerWay />)
  const front = screen.getByRole('radio', { name: 'In front' })
  expect(front).toBeDisabled() // (not known yet)
  await vi.waitFor(() => expect(screen.getByRole('radio', { name: 'Its choice' })).toBeChecked())
  await userEvent.click(front)
  expect(put).toHaveBeenCalledWith('/builtin-tools/computer/way', { way: 'front' })
  await vi.waitFor(() => expect(front).toBeChecked())
  await userEvent.click(screen.getByRole('radio', { name: 'Behind you' }))
  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(front).toBeChecked()
})
