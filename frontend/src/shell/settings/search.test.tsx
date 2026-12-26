// Find a setting, in the plain words a person would use (26 Dec 2026).
import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { useApp } from '../../state/store'
import { openSettings } from '../../test-settings'
import { nowOf } from './now'
import { goTo, search } from './search'
import { valuesOf } from './values'

afterEach(() => vi.restoreAllMocks())

/** Each question, and what stands first. */
const QUESTIONS: [string, string][] = [
  ['how many agents at once', 'Agents at the same time'],
  ['stop spending', 'Monthly budget'],
  ['tier', 'A model’s tier'],
  ['effort', 'How hard it thinks'],
  ['dark', 'Theme'],
  ['temperature', 'Temperature'],
  ['how much can I spend in a month', 'Monthly budget'],
  ['what did I spend', 'Monthly budget'],
  ['which language does it answer in', 'Answer in'],
  ['who checks the commands', 'A judge looks at commands'],
  ['run commands without asking me', 'Permission level'],
  ['make a plan before the work', 'Before the work starts'],
  ['turn off notifications', 'Show a desktop notification'],
  ['my microphone', 'Microphone'],
  ['make it talk faster', 'Rate'],
  ['how do I back up my chats, export', 'Export everything'],
  ['import a backup', 'Restore from a file'],
  ['add an API key', 'Providers and API keys'],
  ['delete this project', 'Delete project'],
  ['web search with google', 'Otherwise search with'],
  ['an agent is stuck', 'Stuck after'],
  ['limit the tokens of a message', 'Tokens one message’s work may take'],
  ['when is the context summarised', 'Summarise a long context at'],
  ['price of a model', 'Prices'],
  ['MCP servers', 'Tool servers (MCP)'],
  ['ask another model for advice', 'Advisor model'],
  ['remember what I say', 'New preferences from your words'],
  ['stopping commands that run too long', 'Longest command'],
  ['environment variables', 'Commands and secrets'],
  ['daily limit of a provider', 'A provider’s limits'],
  ['judge', 'A judge looks at commands'],
  ['export', 'Export everything'],
  ['where are my files kept', 'Where your files are kept'],
  ['delete old backups', 'Delete old backups'],
]

const find = (question: string, project = true) => {
  const now = nowOf()
  return search(question, { values: valuesOf(now), now, around: { desktop: true, spend: null } }, { project })
}
const nameOf = ({ setting, elsewhere }: ReturnType<typeof find>['best'][number]) => (setting ?? elsewhere).name

test.each(QUESTIONS)('“%s” finds %s first', (question, first) => {
  expect(find(question).best.map(nameOf)[0]).toBe(first)
})

test('most of the words first, the fewer after; nothing of a project where there is none, and nothing for no word of it', () => {
  const { best, rest } = find('agents at once')
  expect(best.map(nameOf)).toContain('Agents at work, all chats together')
  expect(rest.map(nameOf)).toContain('Sub-agents per request')
  expect(find('delete project', false).best.map(nameOf)).not.toContain('Delete project')
  expect(find('zebra')).toEqual({ best: [], rest: [] })
})

test('the page: what is found best, the rest folded; what is elsewhere has its page’s name and the way there', async () => {
  const onPage = vi.fn()
  await openSettings({}, { onPage })
  const box = screen.getByRole('searchbox', { name: 'Find a setting' })
  await userEvent.type(box, 'how many agents at once')
  const rows = () =>
    Array.from(document.querySelectorAll<HTMLElement>('.st-middle [data-setting]'), one => one.dataset.setting)
  expect(rows()[0]).toBe('spawn_max_parallel')
  expect(rows()).not.toContain('spawn_max_agents')
  await userEvent.click(screen.getByRole('button', { name: /^With fewer of the words/ }))
  expect(rows()).toContain('spawn_max_agents')

  await userEvent.clear(box)
  await userEvent.type(box, 'tier')
  expect(screen.getByRole('heading', { name: 'It is not a setting here' })).toBeVisible()
  expect(screen.getByText('Open a provider: its Models tab has a tier for each model.')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Go to Models: A model’s tier' }))
  expect(onPage).toHaveBeenCalledWith('models')

  // (what is folded in Your data: open)
  await userEvent.clear(box)
  await userEvent.type(box, 'always blocked')
  await userEvent.click(screen.getByRole('button', { name: 'Go to Your data: Always blocked' }))
  expect(screen.getByRole('heading', { name: 'Your data' })).toBeVisible()
  expect(screen.getByRole('button', { name: /never open/ })).toHaveAttribute('aria-expanded', 'true')

  await userEvent.type(box, 'zebra')
  expect(screen.getByRole('heading', { name: 'Nothing is found for “zebra”' })).toBeVisible()
  await userEvent.click(
    within(screen.getByRole('region', { name: 'Found settings' })).getByRole('button', { name: 'Go to Voice: Voice' }),
  )
  expect(screen.getByRole('heading', { name: 'Voice' })).toBeVisible()
})

test('the ways: the theme’s button takes the focus, a project’s place is asked for', () => {
  render(
    <nav className="rail">
      <button aria-label="Theme: switch to dark" />
    </nav>,
  )
  act(() => goTo('theme', vi.fn()))
  expect(screen.getByRole('button', { name: /^Theme/ })).toHaveFocus()
  act(() => goTo('run-on', vi.fn()))
  expect(useApp.getState().settingsAsked?.section).toBe('run-on')
})
