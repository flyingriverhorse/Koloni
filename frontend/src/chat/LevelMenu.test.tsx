import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { LevelMenu } from './LevelMenu'

test('the level is two comb cells and its name; a click opens each level with a line on what it does, and Plan first', async () => {
  const onMode = vi.fn()
  const onPlanFirst = vi.fn()
  render(<LevelMenu mode="auto_edit" onMode={onMode} planFirst={false} onPlanFirst={onPlanFirst} />)
  const button = screen.getByRole('button', { name: 'Permission level: Auto-edit files' })
  expect(button).toHaveTextContent(/^Auto-edit$/)
  expect(button).toHaveAttribute('data-level', 'auto_edit')
  // (One of its two cells filled: drawn, not read out.)
  expect(button.querySelectorAll('[data-cell="on"]')).toHaveLength(1)
  expect(button.querySelectorAll('[data-cell]')).toHaveLength(2)
  expect(button.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
  await userEvent.click(button)
  expect(button).toHaveAttribute('aria-expanded', 'true')
  const menu = screen.getByRole('dialog', { name: 'Permission level' })
  expect(menu).toHaveFocus()
  expect(within(menu).getByRole('menuitemradio', { name: 'Auto-edit files' })).toBeChecked()
  expect(within(menu).getAllByRole('menuitemradio')).toHaveLength(2)
  expect(within(menu).getByRole('menuitemradio', { name: 'Auto-edit files' })).toHaveAccessibleDescription(
    'Writes files at once (revertible); commands still ask',
  )
  expect(within(menu).getByRole('menuitemradio', { name: 'Full auto' })).toHaveAccessibleDescription(
    'Changes and commands run; harmful ones ask, risky ones as Settings says',
  )
  await userEvent.click(within(menu).getByRole('menuitemradio', { name: 'Full auto' }))
  expect(onMode).toHaveBeenCalledWith('full_auto')
  await userEvent.click(within(menu).getByRole('switch', { name: 'Plan first' }))
  expect(onPlanFirst).toHaveBeenCalledWith(true)
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog', { name: 'Permission level' })).toBeNull()
  expect(button).toHaveFocus()
})

test('where commands run on this machine without asking, the level carries a warning mark, says so in its title, to a screen reader and in its menu', async () => {
  const said = 'Commands run on this machine without asking.'
  const { rerender } = render(<LevelMenu mode="full_auto" onMode={vi.fn()} planFirst={false} warn />)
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
  rerender(<LevelMenu mode="full_auto" onMode={vi.fn()} planFirst={false} />)
  expect(button.querySelector('.composer-level-warn')).toBeNull()
  expect(screen.queryByRole('note')).toBeNull()
  expect(button).toHaveAccessibleDescription(/^Full auto: /) // (its title alone)
  expect(button.title.startsWith('Full auto: ')).toBe(true)
  await userEvent.click(button)
  expect(screen.queryByText(said)).toBeNull()
})

test('with Plan first on, the level says so on its button - "Auto-edit · plan", named "Plan first on" -; off, nothing more', () => {
  const { rerender } = render(<LevelMenu mode="auto_edit" onMode={vi.fn()} planFirst onPlanFirst={vi.fn()} />)
  expect(screen.getByRole('button', { name: 'Permission level: Auto-edit files, Plan first on' })).toHaveTextContent(
    /^Auto-edit · plan$/,
  )
  rerender(<LevelMenu mode="auto_edit" onMode={vi.fn()} planFirst={false} onPlanFirst={vi.fn()} />)
  expect(screen.getByRole('button', { name: 'Permission level: Auto-edit files' })).toHaveTextContent(/^Auto-edit$/)
})

test('without a conversation to set it on, the menu has no Plan first', async () => {
  render(<LevelMenu mode="auto_edit" onMode={vi.fn()} planFirst={false} />)
  await userEvent.click(screen.getByRole('button', { name: 'Permission level: Auto-edit files' }))
  expect(screen.queryByRole('switch', { name: 'Plan first' })).toBeNull()
})

test('the arrows move between the levels only; a level is chosen by a click, Enter or Space', async () => {
  const onMode = vi.fn()
  render(<LevelMenu mode="auto_edit" onMode={onMode} planFirst={false} />)
  await userEvent.click(screen.getByRole('button', { name: 'Permission level: Auto-edit files' }))
  const menu = screen.getByRole('dialog', { name: 'Permission level' })
  within(menu).getByRole('menuitemradio', { name: 'Auto-edit files' }).focus()
  await userEvent.keyboard('{ArrowUp}')
  // (No jump round to Full auto, nor any level chosen by moving.)
  expect(within(menu).getByRole('menuitemradio', { name: 'Auto-edit files' })).toHaveFocus()
  await userEvent.keyboard('{ArrowDown}{ArrowDown}')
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
    'Before a command runs at Full auto, a small model looks at it first: one the list doesn’t stop is refused if it looks risky'
  // (0.1.11: the app's, so turning it here turns it in every project - said)
  const every = ' On or off, in every project.'
  const { unmount } = render(
    <LevelMenu mode="full_auto" onMode={vi.fn()} planFirst={false} judge onJudge={onJudge} judgeRisky="refuse" />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Permission level: Full auto' }))
  const judge = screen.getByRole('switch', { name: 'Full auto’s judge' })
  expect(judge).toBeChecked()
  expect(judge).toHaveAccessibleDescription(`${risk}.${every}`)
  expect(screen.getAllByRole('switch')).toHaveLength(1)
  expect(screen.queryByRole('switch', { name: 'Check what I said first' })).toBeNull()
  await userEvent.click(judge)
  expect(onJudge).toHaveBeenCalledWith(false)
  unmount()
  // (Ask me: the default - also while Settings are not read yet)
  const { unmount: asks } = render(
    <LevelMenu mode="full_auto" onMode={vi.fn()} planFirst={false} judge onJudge={vi.fn()} />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Permission level: Full auto' }))
  expect(screen.getByRole('switch', { name: 'Full auto’s judge' })).toHaveAccessibleDescription(
    `Before a command runs at Full auto, a small model looks at it first: one the list doesn’t stop waits for you if it looks risky.${every}`,
  )
  asks()
  render(<LevelMenu mode="full_auto" onMode={vi.fn()} planFirst={false} judge={false} />)
  await userEvent.click(screen.getByRole('button', { name: 'Permission level: Full auto' }))
  expect(screen.queryByRole('switch', { name: 'Full auto’s judge' })).toBeNull()
})

test('no Test and review changes switch (0.2.0: whether to run the checks is the Orchestrator’s): Plan first is the menu’s last row', async () => {
  render(<LevelMenu mode="full_auto" onMode={vi.fn()} planFirst={false} onPlanFirst={vi.fn()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Permission level: Full auto' }))
  expect(screen.getAllByRole('switch').map(one => one.closest('label')?.textContent)).toEqual([
    expect.stringMatching(/^Plan first/),
  ])
  expect(screen.queryByText(/no checks/)).toBeNull()
})
