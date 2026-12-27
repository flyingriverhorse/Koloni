import { fireEvent, render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { usePressGuard } from './usePressGuard'

const go = vi.fn()
function Box({ stamp }: { stamp: string }) {
  const guard = usePressGuard(stamp, 0)
  return (
    <div {...guard.on}>
      <input aria-label="Note" />
      <button type="button" data-guarded onClick={go}>
        Go
      </button>
      {guard.refused && <p>refused</p>}
      <i>{guard.settling ? 'settling' : 'still'}</i>
    </div>
  )
}
const press = () => fireEvent.click(screen.getByRole('button', { name: 'Go' }))

test('a card that comes after a moment with none is not pressed by a press meant for the one before', async () => {
  go.mockClear()
  const { rerender } = render(<Box stamp="A" />)
  rerender(<Box stamp="" />)
  expect(await screen.findByText('still')).toBeInTheDocument() // (the empty moment may be a long one)
  rerender(<Box stamp="B" />)
  press()
  expect(go).not.toHaveBeenCalled()
  expect(screen.getByText('refused')).toBeInTheDocument()
  expect(await screen.findByText('still')).toBeInTheDocument()
  press()
  expect(go).toHaveBeenCalledTimes(1)
})

test('the first card that ever comes is pressed at once: nothing stood there before it', () => {
  go.mockClear()
  const { rerender } = render(<Box stamp="" />)
  rerender(<Box stamp="A" />)
  press()
  expect(go).toHaveBeenCalledTimes(1)
})

test('a click with no key or pointer of its own is not held against an older key; a button’s own Enter is', async () => {
  go.mockClear()
  const { rerender } = render(<Box stamp="A" />)
  fireEvent.keyDown(screen.getByLabelText('Note'), { key: 'a' })
  fireEvent.keyDown(screen.getByRole('button', { name: 'Go' }), { key: 'Tab' })
  rerender(<Box stamp="B" />)
  expect(await screen.findByText('still')).toBeInTheDocument()
  press()
  expect(go).toHaveBeenCalledTimes(1)
  fireEvent.keyDown(screen.getByRole('button', { name: 'Go' }), { key: ' ' })
  rerender(<Box stamp="C" />)
  expect(await screen.findByText('still')).toBeInTheDocument()
  press()
  expect(go).toHaveBeenCalledTimes(1)
  expect(screen.getByText('refused')).toBeInTheDocument()
})
