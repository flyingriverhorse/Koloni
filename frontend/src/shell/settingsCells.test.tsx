import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import { renderApp } from './appHarness'

// 0.1.10: the sections in the honeycomb cells (This project's then; one list, every project's and chat's, since 0.1.11) -
// each read in a sentence, its rows' cells, More, the save bar, and the places named before.

afterEach(() => vi.restoreAllMocks())

/** A section chosen, its More open: every field of it in sight. */
async function choose(name: RegExp) {
  await userEvent.click(screen.getByRole('button', { name }))
  await openMores()
}
/** Every More of the section shown, opened. */
async function openMores() {
  for (const more of Array.from(document.querySelectorAll<HTMLElement>('.set-more-button[aria-expanded="false"]')))
    await userEvent.click(more)
}

/** The cell of the row a field is on: where its value comes from, by its name. */
const cellOf = (label: string | RegExp) =>
  screen.getByLabelText(label).closest('.set-row, .set-line')!.querySelector('.cell')!.getAttribute('aria-label')
const said = () => document.querySelector('.set-said')!.textContent

test('each row’s cell says where its value comes from - yours, the default, or changed and not saved - and the legend says what they mean', async () => {
  renderApp(vi.fn(), { spawn_max_parallel: 4 })
  await choose(/^Limits and money/)
  expect(cellOf('Agents at the same time')).toBe('yours')
  expect(cellOf('Sub-agent levels')).toBe('the default')
  expect(cellOf('Monthly budget')).toBe('the default')
  await userEvent.type(screen.getByLabelText('Monthly budget'), '50')
  expect(cellOf('Monthly budget')).toBe('changed, not saved')
  expect(said()).toMatch(/^This month may cost at most 50: at 80% you are told/)
  // (one that cannot be sent is changed too)
  await userEvent.clear(screen.getByLabelText('Sub-agent levels'))
  expect(cellOf('Sub-agent levels')).toBe('changed, not saved')
  const legend = document.querySelector<HTMLElement>('.set-legend')!
  expect(legend).toHaveTextContent('yours')
  expect(legend).toHaveTextContent('the default')
  expect(legend).toHaveTextContent('changed, not saved')
  // (the legend's cells have their words beside them: a screen reader is not told twice)
  expect(within(legend).queryAllByRole('img')).toHaveLength(0)
})

test('a place named before 0.1.10 lands in the section that holds it now, with what it named open', async () => {
  vi.spyOn(api, 'get').mockImplementation(async () => [] as never)
  // (0.1.11: Runs without asking, New chats start with and where commands run are the Project page's places; Slash
  // commands and Commands and secrets The app's: AppSections.test.tsx)
  renderApp(vi.fn(), {}, { more: { section: 'limits', n: 4 } })
  expect(screen.getByLabelText('At most this many agents at work')).toBeVisible()
  vi.restoreAllMocks()
})

test('a More that cannot fold says why on it', async () => {
  renderApp(vi.fn())
  await choose(/^Limits and money/)
  await userEvent.clear(screen.getByLabelText('Sub-agent levels'))
  expect(screen.getByRole('button', { name: /^More limits/ })).toHaveAccessibleName(
    /open while a value in it cannot be saved$/,
  )
})

test('a row kept by its own endpoint has no cell until its value is read: none is said to come from anywhere before', async () => {
  vi.spyOn(api, 'get').mockImplementation(() => new Promise(() => {}))
  renderApp(vi.fn())
  await choose(/^How agents work/)
  // (Answer in, Summarise a long context at and the Advisor model, New preferences from your words, experimental
  // features: The app's Agents before 0.1.11)
  for (const label of [
    'Answer in',
    'Summarise a long context at (%)',
    'Advisor model',
    'New preferences from your words',
    /^Show experimental features/,
  ])
    expect(
      screen.getByLabelText(label).closest('.set-row, .set-line')!.querySelector('.cell'),
      String(label),
    ).toBeNull()
  // (the section's own rows, read with the settings, have theirs)
  expect(cellOf('Who changes the files')).toBe('the default')
  await choose(/^Limits and money/)
  for (const label of [
    'Stuck after this many minutes with no progress',
    'A background agent runs at most (hours)',
    'KOLONİ’s test runs at once',
    'Test processes per run',
  ])
    expect(screen.getByLabelText(label).closest('.set-row')!.querySelector('.cell'), label).toBeNull()
  // (and More says nothing of them yet)
  expect(screen.getByRole('button', { name: /^More limits/ })).toHaveAccessibleName(
    'More limits · 11 settings, all at their defaults',
  )
})
