import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { ComponentProps } from 'react'
import { ComputerAccess } from './ComputerAccess'
import { useComputerAccess } from './useComputerAccess'

/** With what the page asks of macOS. */
function Asked(props: Omit<ComponentProps<typeof ComputerAccess>, 'access'>) {
  return <ComputerAccess access={useComputerAccess(true)} {...props} />
}

afterEach(() => vi.restoreAllMocks())

test('on a Mac the tools are tagged Experimental, and a permission not given is said with a button to its settings', async () => {
  const why = 'it cannot take a picture of a window: macOS has not given Terminal the permission'
  const get = vi
    .spyOn(api, 'get')
    .mockResolvedValue({ experimental: true, lacks: [{ permission: 'screen', why }] } as never)
  const post = vi.spyOn(api, 'post').mockResolvedValue(undefined as never)
  render(<Asked />)
  expect(await screen.findByText('Experimental')).toBeInTheDocument()
  expect(screen.getByText(`On this Mac ${why}.`)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Open Accessibility settings' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Open Screen Recording settings' }))
  expect(post).toHaveBeenCalledWith('/builtin-tools/computer/settings/screen')
  // Given meanwhile, and come back to: asked again.
  get.mockResolvedValue({ experimental: true, lacks: [] } as never)
  window.dispatchEvent(new Event('focus'))
  await waitFor(() => expect(screen.queryByRole('button')).toBeNull())
  expect(screen.getByText('Experimental')).toBeInTheDocument()
})

test('where agents work is offered but where macOS lets them press nowhere', async () => {
  const lacks = [{ permission: 'accessibility', why: 'it cannot press' }]
  const get = vi.spyOn(api, 'get').mockResolvedValue({ experimental: true, lacks } as never)
  const shown = render(<Asked>the choice</Asked>)
  expect(await screen.findByText(/can be chosen once macOS allows Accessibility/)).toBeInTheDocument()
  expect(screen.queryByText('the choice')).toBeNull()
  shown.unmount()
  for (const experimental of [true, false]) {
    get.mockResolvedValue({ experimental, lacks: [] } as never)
    const { unmount, container } = render(<Asked>the choice</Asked>)
    await waitFor(() => expect(container).toHaveTextContent('the choice'))
    unmount()
  }
})

test('what macOS could not be asked is said; on another system nothing is shown', async () => {
  const get = vi.spyOn(api, 'get').mockResolvedValue({ experimental: true, lacks: null } as never)
  const { unmount } = render(<Asked />)
  expect(await screen.findByText(/could not ask macOS/)).toBeInTheDocument()
  unmount()
  get.mockResolvedValue({ experimental: false, lacks: [] } as never)
  const { container } = render(<Asked />)
  await waitFor(() => expect(get).toHaveBeenCalledTimes(2))
  expect(container).toBeEmptyDOMElement()
})
