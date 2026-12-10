import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { ChatTeam, PlanTab } from '../api/types'
import { useApp } from '../state/store'
import { convState, question, run } from '../test-fixtures'
import { QuestionCard } from './QuestionCard'

const tab = (name: string, over: Partial<PlanTab> = {}): PlanTab => ({
  agent: name.toLowerCase().replace(/\W/g, ''),
  name,
  state: 'written',
  text: `${name}: 1. read the form. 2. fix it.`,
  cut: false,
  score: null,
  recommended: false,
  picked: false,
  ...over,
})

const PLANS = [
  tab('Coder', { score: 71 }),
  tab('Coder 2', { score: 84, recommended: true }),
  tab('Coder 3', { score: 62 }),
]

/** The open chat, its turn holding the Candidates row whose plans these are. */
function holding(plans: PlanTab[]) {
  const row = {
    team_id: 'koloni-candidates',
    recipe_id: null,
    picked_by: 'user',
    why: null,
    state: { run_id: 'r', status: 'running', plans, steps: [], agents: [], passes: [] },
  } as unknown as ChatTeam
  useApp.setState({ conv: convState({ runs: [run('r', 'running', { teams: [row] })] }) })
}

const card = (options: string[]) =>
  question('q', 'r', {
    question: 'Candidates: Try it 3 ways: nothing was changed. Which plan goes on?',
    options,
    leave: true,
  })

test('the plans are tabs, opening on KOLONİ’s pick; the button under it answers with that plan', async () => {
  holding(PLANS)
  const onAnswer = vi.fn().mockResolvedValue(undefined)
  render(
    <QuestionCard question={card(["Coder's plan", "Coder 2's plan", "Coder 3's plan", 'Stop'])} onAnswer={onAnswer} />,
  )
  const tabs = screen.getAllByRole('tab')
  expect(tabs.map(one => one.textContent)).toEqual(['Coder · 71', 'Coder 2 · 84', 'Coder 3 · 62'])
  expect(tabs.map(one => one.getAttribute('aria-selected'))).toEqual(['false', 'true', 'false'])
  expect(tabs.map(one => one.tabIndex)).toEqual([-1, 0, -1])
  expect(screen.getByRole('tabpanel')).toHaveTextContent('Coder 2: 1. read the form.')
  expect(screen.getByText('KOLONİ’s pick')).toBeInTheDocument()
  expect(screen.getByText('Which plan goes on?')).toHaveClass('cmd-approval-kicker')
  // One plan's button, Stop beside the card's other options: no option button per plan.
  expect(screen.queryByRole('button', { name: "Coder's plan" })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('tab', { name: 'Coder 3 · 62' }))
  expect(screen.getByRole('tabpanel')).toHaveTextContent('Coder 3: 1. read the form.')
  await userEvent.click(screen.getByRole('button', { name: 'Go with this plan' }))
  expect(onAnswer).toHaveBeenCalledWith("Coder 3's plan")
  await userEvent.click(screen.getByRole('button', { name: 'Stop' }))
  expect(onAnswer).toHaveBeenLastCalledWith('Stop')
})

test('the arrow keys go from tab to tab, the chosen one alone in the Tab order', async () => {
  holding(PLANS)
  const onAnswer = vi.fn().mockResolvedValue(undefined)
  render(
    <QuestionCard question={card(["Coder's plan", "Coder 2's plan", "Coder 3's plan", 'Stop'])} onAnswer={onAnswer} />,
  )
  screen.getByRole('tab', { name: 'Coder 2 · 84' }).focus()
  await userEvent.keyboard('{ArrowRight}')
  expect(screen.getByRole('tab', { name: 'Coder 3 · 62' })).toHaveFocus()
  expect(screen.getByRole('tab', { name: 'Coder 3 · 62' })).toHaveAttribute('aria-selected', 'true')
  await userEvent.keyboard('{ArrowRight}')
  expect(screen.getByRole('tab', { name: 'Coder · 71' })).toHaveFocus()
  await userEvent.keyboard('{ArrowLeft}')
  expect(screen.getByRole('tab', { name: 'Coder 3 · 62' })).toHaveFocus()
  await userEvent.click(screen.getByRole('button', { name: 'Go with this plan' }))
  expect(onAnswer).toHaveBeenCalledWith("Coder 3's plan")
})

test('a hostile plan and name are shown as text: no HTML, no image fetched', () => {
  const hostile = tab('Coder', {
    text: '<img src=x onerror="alert(1)"><script>alert(2)</script> ![x](https://evil.example/a.png) **bold**',
    name: 'Coder',
  })
  holding([hostile, tab('Coder 2')])
  const { container } = render(
    <QuestionCard question={card(["Coder's plan", "Coder 2's plan", 'Stop'])} onAnswer={vi.fn()} />,
  )
  expect(container.querySelector('script')).toBeNull()
  expect(container.querySelector('img')).toBeNull()
  expect(container.querySelector('[onerror]')).toBeNull()
  expect(screen.getByRole('tabpanel')).toHaveTextContent('bold')
})

test('one that wrote no plan has a tab that says so and no button; a cut plan says it was cut', async () => {
  holding([tab('Coder', { state: 'failed', text: null }), tab('Coder 2', { cut: true })])
  render(<QuestionCard question={card(["Coder 2's plan", 'Stop'])} onAnswer={vi.fn()} />)
  expect(screen.getByRole('tabpanel')).toHaveTextContent('It did not finish: no plan.')
  expect(screen.queryByRole('button', { name: 'Go with this plan' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('tab', { name: 'Coder 2' }))
  expect(screen.getByRole('tabpanel')).toHaveTextContent('Cut at 16 KB: the rest of it was not kept.')
  expect(screen.getByRole('button', { name: 'Go with this plan' })).toBeInTheDocument()
})

test('an old card, or one whose options are not its plans, renders as ever', () => {
  holding(PLANS)
  render(<QuestionCard question={card(["Coder's plan", 'Something else', 'Stop'])} onAnswer={vi.fn()} />)
  expect(screen.queryByRole('tablist')).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Something else' })).toBeInTheDocument()
  useApp.setState({ conv: convState({ runs: [run('r')] }) })
  render(
    <QuestionCard question={question('q2', 'r', { options: ['Coder 2', 'Stop'], leave: true })} onAnswer={vi.fn()} />,
  )
  expect(screen.queryByRole('tablist')).not.toBeInTheDocument()
})
