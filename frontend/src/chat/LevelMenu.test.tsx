import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Provider } from '../api/types'
import { LevelMenu } from './LevelMenu'
import { whoLooks } from './levels'

test('the level is comb cells and its name; a click opens the two levels with a line on what each does, and Plan first', async () => {
  const onMode = vi.fn()
  const onPlanFirst = vi.fn()
  render(<LevelMenu mode="full_auto" onMode={onMode} planFirst="off" onPlanFirst={onPlanFirst} />)
  const button = screen.getByRole('button', { name: 'Permission level: Full auto' })
  expect(button).toHaveTextContent(/^Full auto$/)
  expect(button).toHaveAttribute('data-level', 'full_auto')
  // (One of its two cells filled - Full access fills both: drawn, not read out.)
  expect(button.querySelectorAll('[data-cell="on"]')).toHaveLength(1)
  expect(button.querySelectorAll('[data-cell]')).toHaveLength(2)
  expect(button.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
  await userEvent.click(button)
  expect(button).toHaveAttribute('aria-expanded', 'true')
  const menu = screen.getByRole('dialog', { name: 'Permission level' })
  expect(menu).toHaveFocus()
  // (0.2.1: Auto-edit files is gone; Full access above Full auto)
  const names = within(within(menu).getByRole('menu', { name: 'Permission level' }))
    .getAllByRole('menuitemradio')
    .map(one => one.querySelector('.level-name')?.textContent)
  expect(names).toEqual(['Full auto', 'Full access'])
  expect(within(menu).getByRole('menuitemradio', { name: 'Full auto' })).toBeChecked()
  expect(within(menu).getByRole('menuitemradio', { name: 'Full auto' })).toHaveAccessibleDescription(
    'Changes and commands run; a command the judge finds risky is not run - ask again in your own words to have it run',
  )
  await userEvent.click(within(menu).getByRole('menuitemradio', { name: 'Full auto' }))
  expect(onMode).toHaveBeenCalledWith('full_auto')
  // (0.2.2: one choice of three)
  const plans = within(menu).getByRole('menu', { name: 'Before the work starts' })
  const each = within(plans).getAllByRole('menuitemradio')
  expect(each.map(one => one.querySelector('.level-name')?.textContent)).toEqual(['Off', 'Plan first', 'Spec and plan'])
  expect(within(plans).getByRole('menuitemradio', { name: 'Off' })).toBeChecked()
  await userEvent.click(within(plans).getByRole('menuitemradio', { name: 'Plan first' }))
  expect(onPlanFirst).toHaveBeenLastCalledWith('plan')
  await userEvent.click(within(plans).getByRole('menuitemradio', { name: 'Spec and plan' }))
  expect(onPlanFirst).toHaveBeenLastCalledWith('spec')
  // (what each level lets agents do is the guide's: one line)
  const guide = within(menu).getByRole('link', { name: 'What agents may do →' })
  expect(guide).toHaveAttribute('href', '/guide/use/permissions/')
  expect(guide).toHaveAttribute('target', '_blank')
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog', { name: 'Permission level' })).toBeNull()
  expect(button).toHaveFocus()
})

test('where commands run on this machine without asking, the level carries a warning mark, says so in its title, to a screen reader and in its menu', async () => {
  const said = 'Commands run on this machine without asking.'
  const { rerender } = render(<LevelMenu mode="full_auto" onMode={vi.fn()} planFirst="off" warn />)
  const button = screen.getByRole('button', { name: 'Permission level: Full auto' })
  // (its name and its words are the level's own: the mark is drawn, the sentence is its description)
  expect(button).toHaveTextContent(/^Full auto$/)
  expect(button.querySelector('.composer-level-warn')).toHaveAttribute('aria-hidden', 'true')
  expect(button).toHaveAccessibleDescription(said)
  expect(button.title.startsWith(`${said} Full auto: `)).toBe(true)
  // (read out where it stands too, as the line over the box was: a note, not only a hover title)
  expect(screen.getByRole('note')).toHaveTextContent(said)
  expect(screen.getByRole('note')).toHaveClass('visually-hidden')
  await userEvent.click(button)
  const menu = screen.getByRole('dialog', { name: 'Permission level' })
  expect(within(menu).getByText(said)).toHaveClass('level-warn')
  await userEvent.keyboard('{Escape}')
  // Without it: no mark, no note, no word of it.
  rerender(<LevelMenu mode="full_auto" onMode={vi.fn()} planFirst="off" />)
  expect(button.querySelector('.composer-level-warn')).toBeNull()
  expect(screen.queryByRole('note')).toBeNull()
  expect(button).toHaveAccessibleDescription(/^Full auto: /) // (its title alone)
  expect(button.title.startsWith('Full auto: ')).toBe(true)
  await userEvent.click(button)
  expect(screen.queryByText(said)).toBeNull()
})

test('with Plan first on, the level says so on its button - "Full auto · plan", named "Plan first on" -; off, nothing more', () => {
  const { rerender } = render(<LevelMenu mode="full_auto" onMode={vi.fn()} planFirst="plan" onPlanFirst={vi.fn()} />)
  expect(screen.getByRole('button', { name: 'Permission level: Full auto, Plan first on' })).toHaveTextContent(
    /^Full auto · plan$/,
  )
  rerender(<LevelMenu mode="full_auto" onMode={vi.fn()} planFirst="spec" onPlanFirst={vi.fn()} />)
  expect(screen.getByRole('button', { name: 'Permission level: Full auto, Spec and plan on' })).toHaveTextContent(
    /^Full auto · spec$/,
  )
  rerender(<LevelMenu mode="full_auto" onMode={vi.fn()} planFirst="off" onPlanFirst={vi.fn()} />)
  expect(screen.getByRole('button', { name: 'Permission level: Full auto' })).toHaveTextContent(/^Full auto$/)
})

test('without a conversation to set it on, the menu has no Plan first', async () => {
  render(<LevelMenu mode="full_auto" onMode={vi.fn()} planFirst="off" />)
  await userEvent.click(screen.getByRole('button', { name: 'Permission level: Full auto' }))
  expect(screen.queryByRole('menuitemradio', { name: 'Plan first' })).toBeNull()
})

test('the arrows move between the levels only; a level is chosen by a click, Enter or Space', async () => {
  const onMode = vi.fn()
  render(<LevelMenu mode="full_auto" onMode={onMode} planFirst="off" />)
  await userEvent.click(screen.getByRole('button', { name: 'Permission level: Full auto' }))
  const menu = screen.getByRole('dialog', { name: 'Permission level' })
  within(menu).getByRole('menuitemradio', { name: 'Full auto' }).focus()
  // (The arrows move, no further than the first and the last; nothing chosen by moving.)
  await userEvent.keyboard('{ArrowDown}{ArrowDown}')
  expect(within(menu).getByRole('menuitemradio', { name: 'Full access' })).toHaveFocus()
  await userEvent.keyboard('{ArrowUp}{ArrowUp}')
  expect(within(menu).getByRole('menuitemradio', { name: 'Full auto' })).toHaveFocus()
  expect(onMode).not.toHaveBeenCalled()
  await userEvent.keyboard('{Enter}')
  expect(onMode).toHaveBeenCalledWith('full_auto')
})

test('Full auto’s judge: the app’s one switch under the levels (every project’s, said), on as it comes, none without a project', async () => {
  const onJudge = vi.fn()
  // (as Settings says: Refuse and go on where you chose it; Ask me, the default
  // since 0.1.11, below)
  const risk =
    'Before a command runs at Full auto, a small model looks at it first: one that looks risky is refused, and its row says why - ask again in your own words to have it run'
  // (0.1.11: the app's, so turning it here turns it in every project - said)
  const every = ' On or off, in every project.'
  const { unmount } = render(<LevelMenu mode="full_auto" onMode={vi.fn()} planFirst="off" judge onJudge={onJudge} />)
  await userEvent.click(screen.getByRole('button', { name: 'Permission level: Full auto' }))
  const judge = screen.getByRole('switch', { name: 'Full auto’s judge' })
  expect(judge).toBeChecked()
  expect(judge).toHaveAccessibleDescription(`${risk}.${every}`)
  expect(screen.getAllByRole('switch')).toHaveLength(1)
  expect(screen.queryByRole('switch', { name: 'Check what I said first' })).toBeNull()
  await userEvent.click(judge)
  expect(onJudge).toHaveBeenCalledWith(false)
  unmount()
  render(<LevelMenu mode="full_auto" onMode={vi.fn()} planFirst="off" judge={false} />)
  await userEvent.click(screen.getByRole('button', { name: 'Permission level: Full auto' }))
  expect(screen.queryByRole('switch', { name: 'Full auto’s judge' })).toBeNull()
})

test.each([
  ['claude_cli', /^Who looks here: Claude Code’s own check/],
  ['codex_cli', /^Who looks here: Codex’s own sandbox and review.*only after it ran/],
  ['agy_cli', /^Who looks here: agy’s own check/],
  ['copilot_cli', /^Who looks here: Copilot’s own check/],
] as const)(
  'a chat on %s run Native says who looks at Full auto - not at Full access, nor on another model',
  async (kind, said) => {
    const native = { kind, mode: 'native' } as Provider
    expect(whoLooks({ ...native, mode: 'session' })).toBeUndefined()
    expect(whoLooks({ ...native, kind: 'openai_compat' })).toBeUndefined()
    expect(whoLooks()).toBeUndefined()
    const own = whoLooks(native)
    const { rerender } = render(<LevelMenu mode="full_auto" onMode={vi.fn()} planFirst="off" ownCheck={own} />)
    await userEvent.click(screen.getByRole('button', { name: 'Permission level: Full auto' }))
    expect(screen.getByText(said)).toBeVisible()
    rerender(<LevelMenu mode="full_access" onMode={vi.fn()} planFirst="off" ownCheck={own} />)
    expect(screen.queryByText(said)).toBeNull()
    rerender(<LevelMenu mode="full_auto" onMode={vi.fn()} planFirst="off" />)
    expect(screen.queryByText(said)).toBeNull()
  },
)

test('no Test and review changes switch (0.2.0: whether to run the checks is the Orchestrator’s)', async () => {
  render(<LevelMenu mode="full_auto" onMode={vi.fn()} planFirst="off" onPlanFirst={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Permission level: Full auto' }))
  expect(screen.queryByRole('switch')).toBeNull()
  expect(screen.queryByText(/no checks/)).toBeNull()
})
