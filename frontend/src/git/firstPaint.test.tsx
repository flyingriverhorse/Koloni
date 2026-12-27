import { act, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { gitState, gitTop } from '../test-fixtures'
import { ScmButton, SourceControl } from './SourceControl'
import { forget, take, useScm } from './scm'

/** Every request of the page held until the test answers it, by its path. */
function held() {
  const waiting: Record<string, (value: unknown) => void> = {}
  const get = vi
    .spyOn(api, 'get')
    .mockImplementation(path => new Promise(resolve => (waiting[path] = resolve)) as never)
  const post = vi.spyOn(api, 'post').mockResolvedValue({} as never)
  const answer = (path: string, value: unknown) => act(async () => waiting[path](value))
  return { get, post, answer }
}

/** The small window, and the button of the canvas's row which opens it. */
const Scm = ({ projectId }: { projectId: string }) => (
  <>
    <ScmButton projectId={projectId} />
    <SourceControl projectId={projectId} />
  </>
)
const button = () => screen.getByRole('button', { name: /^Changes: Source Control/ })

afterEach(() => {
  vi.restoreAllMocks()
  forget()
})

it('at the page’s first paint the button and the window left open are drawn before git answers - nothing in the window acts until its own read is in', async () => {
  useScm.getState().setOpen(true)
  const { get, post, answer } = held()
  render(<Scm projectId="p1" />)
  // The button, with no count (none read yet), and the window's frame, reading.
  expect(button()).toHaveAccessibleName('Changes: Source Control')
  expect(button()).toHaveAttribute('aria-pressed', 'true')
  const small = within(screen.getByRole('complementary', { name: 'Source control' }))
  const buttons = () => small.getAllByRole('button').map(one => one.getAttribute('aria-label') ?? one.textContent)
  expect(small.getByText('Reading git…')).toBeInTheDocument()
  // Its own read asked at once - not after the top bar's.
  expect(get).toHaveBeenCalledWith('/projects/p1/git/state')
  expect(buttons()).toEqual(['Close Source control'])

  // The top bar answers first: the count is in; the window still has nothing to press, and no key does anything.
  act(() => take('p1', gitTop()))
  expect(button()).toHaveAccessibleName('Changes: Source Control, 4 changed')
  expect(small.getByText('Reading git…')).toBeInTheDocument()
  expect(buttons()).toEqual(['Close Source control'])
  fireEvent.keyDown(screen.getByRole('complementary'), { key: 'Enter', ctrlKey: true })
  expect(post).not.toHaveBeenCalled()
  expect(small.queryByRole('listitem')).toBeNull()

  // Its own read in: the files and the commit.
  await answer('/projects/p1/git/state', gitState())
  expect(small.queryByText('Reading git…')).toBeNull()
  expect(small.getAllByRole('listitem')).toHaveLength(4)
  expect(small.getByRole('textbox', { name: 'Commit message' })).toBeInTheDocument()
})
