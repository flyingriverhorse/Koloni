import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { ReadyAdded, Recipe, Recipes } from '../api/types'
import { MoreReadyRecipes } from './MoreReadyRecipes'
import { agentsLine, summary } from './recipeGraph'

afterEach(cleanup)

const step = (id: string, name: string, role: string) => ({
  id,
  name,
  who: { role },
  done_when: 'done' as const,
  if_fails: 'ask' as const,
  ask_me: false,
  group: null,
})
// As the server sends a ready recipe not here: drawn, with no id.
const ready = (name: string, steps: [string, string, string][]): Recipe => ({
  id: '',
  name,
  ready: true,
  project_id: null,
  file: null,
  graph: {
    version: 1,
    steps: steps.map(([id, named, role]) => step(id, named, role)),
    groups: [],
    ends: [{ id: 'end', then: 'report' }],
    arrows: ['start', ...steps.map(([id]) => id)].map((from, i, all) => ({ from, to: all[i + 1] ?? 'end' })),
    loops: [],
  },
  agents: { least: steps.length, most: steps.length },
})
const SPEC = ready('Spec', [
  ['split', 'Break it into tasks', 'Hive keeper'],
  ['spec', 'Write the spec', 'Spec writer'],
])
const RESEARCH = ready('Research', [
  ['find', 'Find it out', 'Researcher'],
  ['sum', 'Sum it up', 'Summarizer'],
])
const listOf = (gone: Recipe[]): Recipes => ({ recipes: [], ready_gone: gone, broken: [], writer: { why: null } })

function draw(add: (names?: string[]) => Promise<ReadyAdded>, gone = [SPEC, RESEARCH]) {
  const reload = vi.fn()
  const shown = render(<MoreReadyRecipes list={listOf(gone)} add={add} reload={reload} disabled={false} />)
  const again = (left: Recipe[]) =>
    shown.rerender(<MoreReadyRecipes list={listOf(left)} add={add} reload={reload} disabled={false} />)
  return { reload, again }
}
const open = () => fireEvent.click(screen.getByText(/^More ready recipes \(\d\)$/))
const rows = () => within(screen.getByRole('list', { name: 'More ready recipes' })).getAllByRole('listitem')

test('nothing is shown when no ready recipe is missing', () => {
  const { container } = render(<MoreReadyRecipes list={listOf([])} add={vi.fn()} reload={vi.fn()} disabled={false} />)
  expect(container).toBeEmptyDOMElement()
})

test('folded with its count; opened, each one with the summary the list gives a recipe, and Add all at the foot', () => {
  draw(vi.fn())
  // (A <summary>: reached by Tab, opened by Enter or Space.)
  const head = screen.getByText('More ready recipes (2)')
  expect(head.tagName).toBe('SUMMARY')
  const fold = head.closest('details') as HTMLElement
  expect(fold).not.toHaveAttribute('open')
  open()
  expect(fold).toHaveAttribute('open')
  expect(rows().map(one => one.textContent)).toEqual([
    `Spec${summary(SPEC.graph)}${agentsLine(SPEC)}Add`,
    `Research${summary(RESEARCH.graph)}${agentsLine(RESEARCH)}Add`,
  ])
  expect(rows()[0]).toHaveTextContent('Break it into tasks → Write the spec → Tell me what was found · 2 agents')
  expect(screen.getByRole('button', { name: 'Add Spec' })).toBeEnabled()
  expect(within(fold).getAllByRole('button').at(-1)).toHaveTextContent('Add all')
})

test('Add on a row waits for its answer, then says what was added; the list read again drops it and counts one less', async () => {
  let answer: (done: ReadyAdded) => void = () => {}
  const add = vi.fn((_names?: string[]) => new Promise<ReadyAdded>(done => (answer = done)))
  const { reload, again } = draw(add)
  open()
  fireEvent.click(screen.getByRole('button', { name: 'Add Spec' }))
  expect(screen.getByRole('button', { name: 'Add Spec' })).toHaveTextContent('Adding…')
  // (One at a time: every Add waits while one is under way.)
  for (const button of screen.getAllByRole('button')) expect(button).toBeDisabled()
  fireEvent.click(screen.getByRole('button', { name: 'Add Research' }))
  expect(add).toHaveBeenCalledTimes(1)
  expect(add).toHaveBeenCalledWith(['Spec'])
  answer({ added: ['Spec'], skipped: {} })
  await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Added: Spec.'))
  expect(reload).toHaveBeenCalledTimes(1)
  again([RESEARCH])
  expect(screen.getByText('More ready recipes (1)')).toBeVisible()
  expect(rows()).toHaveLength(1)
  expect(screen.queryByRole('button', { name: 'Add Spec' })).toBeNull()
  expect(screen.getByRole('button', { name: 'Add Research' })).toBeEnabled()
})

test('Add all asks for each one not here; the last one added leaves what was said and no fold', async () => {
  const add = vi.fn().mockResolvedValue({ added: ['Spec', 'Research'], skipped: {} })
  const { again } = draw(add)
  open()
  fireEvent.click(screen.getByRole('button', { name: 'Add all' }))
  await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Added: Spec, Research.'))
  expect(add).toHaveBeenCalledWith(undefined)
  again([])
  expect(screen.queryByText(/^More ready recipes/)).toBeNull()
  expect(screen.getByRole('status')).toHaveTextContent('Added: Spec, Research.')
})

test('one not added is said with why; an add that fails says the server’s words as an alert', async () => {
  draw(
    vi
      .fn()
      .mockResolvedValue({ added: [], skipped: { Spec: 'Spec is not added: your own recipe “spec” has that name.' } }),
  )
  open()
  fireEvent.click(screen.getByRole('button', { name: 'Add Spec' }))
  await waitFor(() =>
    expect(screen.getByRole('status')).toHaveTextContent('Spec is not added: your own recipe “spec” has that name.'),
  )
  cleanup()
  draw(vi.fn().mockRejectedValue(new ApiError(500, 'the server could not do it', null)))
  open()
  fireEvent.click(screen.getByRole('button', { name: 'Add all' }))
  await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('the server could not do it'))
  expect(screen.queryByRole('status')).toBeNull()
  expect(screen.getByRole('button', { name: 'Add all' })).toBeEnabled()
})
