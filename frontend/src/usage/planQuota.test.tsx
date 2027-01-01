import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, onTestFinished, test, vi } from 'vitest'
import { dayAndTime } from '../agents/failure'
import type { Limits, Project, Provider } from '../api/types'
import { readingOf } from '../models/cards'
import { ModelsPage } from '../models/ModelsPage'
import { limitName, limitWord, stepsDown } from './limitsText'
import { PlanUse } from './PlanUse'
import { UsagePage } from './UsagePage'

// K-agy-kota: agy's /quota and Copilot's getQuota, read without a turn, on the plan meter, the Models card and Usage.

const provider = (id: string, name: string, kind: Provider['kind']): Provider => ({
  id,
  name,
  kind,
  base_url: null,
  default_model: null,
  executable: null,
  mode: null,
  options: null,
  for_agents: false,
  note: null,
  models: [],
  only_listed: false,
  max_running: null,
  plan: false,
  step_down_at: null,
  day_limit: null,
  month_limit: null,
  has_key: kind === 'copilot_cli',
  position: 0,
  created_at: 't',
  updated_at: 't',
})
const RESETS = '2026-10-31T15:03:17Z'
const reading = (windows: Limits['windows']): Limits => ({
  unknown: null,
  read_at: null,
  source: null,
  plan: null,
  windows,
  credits: null,
})
const justRead = (limits: Limits): Limits => ({ ...limits, read_at: new Date().toISOString() })
// As the backend shows what was measured: agy's two groups a week each, Copilot's premium requests with no length.
const agyRead = reading([
  { name: 'Gemini Models', minutes: 10080, used_percent: 7.84, resets_at: '2026-10-31T08:44:11Z', stale: false },
  { name: 'Claude and GPT models', minutes: 10080, used_percent: 0, resets_at: RESETS, stale: false },
])
const copilotRead = reading([
  { name: 'premium requests', minutes: null, used_percent: 90.2, resets_at: '2026-11-01T00:00:00Z', stale: false },
])
const agy = provider('a', 'agy', 'agy_cli')
const copilot = provider('g', 'Copilot', 'copilot_cli')
const told: Record<string, Limits> = { a: justRead(agyRead), g: justRead(copilotRead) }
const page = (providers: Provider[], onLimits: (id: string, afresh: boolean) => Promise<Limits>) => (
  <UsagePage
    project={{ id: 'p', name: 'demo' } as Project}
    projects={[]}
    providers={providers}
    onLoad={vi.fn().mockResolvedValue({ by_model: [], by_conversation: [], by_start: [], by_day: [] })}
    onOpen={vi.fn()}
    onLimits={onLimits}
  />
)

test('the plan meter shows agy and Copilot by their short names, each window named', async () => {
  render(
    <PlanUse providers={[agy, copilot]} onLimits={id => Promise.resolve(told[id])} every={60000} onOpen={() => {}} />,
  )
  const button = await screen.findByRole('button', {
    name: 'Left on your plans: agy 92% left of Gemini Models this week; Copilot 10% left of premium requests',
  })
  expect(button).toHaveTextContent('agy92%Copilot10%')
})

test('their cards say what is left of each window, by the name its CLI gives it', () => {
  expect(readingOf(agy, { limits: agyRead })).toEqual({
    share: 0.92,
    value: '92%',
    label: 'left of Gemini Models this week',
    more: `Claude and GPT models this week 100% left · resets ${dayAndTime(RESETS)}`,
  })
  expect(readingOf(copilot, { limits: copilotRead })).toEqual({
    share: 0.1,
    value: '10%',
    label: 'left of premium requests',
    more: undefined,
  })
})

test('Copilot’s chat requests and premium are said apart; premium of none is none, not full', async () => {
  // As the backend shows getQuota on 24 Nov 2026: chat 200 of 200 left, premium 0 of 0.
  const both = reading([
    {
      name: 'chat requests',
      minutes: null,
      used_percent: 0,
      resets_at: null,
      stale: false,
      limit: 200,
      remaining: 200,
    },
    {
      name: 'premium requests',
      minutes: null,
      used_percent: null,
      resets_at: null,
      stale: false,
      limit: 0,
      remaining: 0,
    },
  ])
  expect(readingOf(copilot, { limits: both })).toEqual({
    share: 1,
    value: '200',
    label: 'of 200 chat requests left',
    more: 'Premium requests: none on your plan',
  })
  // On Usage a jar for the chat requests, and none - not an empty one - for the premium there are none of.
  render(page([copilot], () => Promise.resolve(justRead(both))))
  await userEvent.click(await screen.findByRole('button', { name: 'Copilot. Chat requests: 100% left' }))
  const read = within(screen.getByRole('region', { name: 'Reading' }))
  expect(read.getByText('200 of 200 left.')).toBeInTheDocument()
  expect(read.getByText('Premium requests: none on your plan.')).toBeInTheDocument()
  expect(read.getAllByRole('meter')).toHaveLength(1)
})

test('Copilot’s AI credits are said in number on its card’s face, with their reset, the bar kept; a step down reads them', () => {
  // As `/api/providers/{id}/limits` answers an account billed by tokens (22 Dec 2026).
  vi.useFakeTimers({ now: new Date('2026-12-22T12:00:00Z'), toFake: ['Date'] }) // (a past reset is not said)
  onTestFinished(() => void vi.useRealTimers())
  const resets_at = '2027-01-01T12:00:00Z'
  const [credits] = reading([
    { name: 'AI credits', minutes: null, used_percent: 6.8, resets_at, stale: false, limit: 1500, remaining: 1398 },
  ]).windows
  expect(readingOf(copilot, { limits: reading([credits]) })).toEqual({
    share: 0.93,
    value: '1,398',
    label: 'of 1,500 AI credits left · resets 1 Jan',
    more: undefined,
  })
  expect(stepsDown(credits)).toBe(true)
  expect([limitName(credits), limitWord(credits)]).toEqual(['AI credits', 'Credits'])
  // How many are left not said: its share, as before.
  expect(readingOf(copilot, { limits: reading([{ ...credits, remaining: null }]) })).toMatchObject({
    value: '93%',
    label: 'left of AI credits',
  })
})

test('their frames and Usage’s Check now read them afresh: neither costs a turn', async () => {
  const onLimits = vi.fn((id: string, afresh: boolean) =>
    Promise.resolve(afresh ? told[id] : { ...reading([]), unknown: 'not read yet' }),
  )
  const { unmount } = render(
    <ModelsPage
      providers={[agy, copilot]}
      onCreate={vi.fn()}
      onSave={vi.fn()}
      onDelete={vi.fn()}
      onTest={vi.fn()}
      onLimits={onLimits}
    />,
  )
  await userEvent.click(await screen.findByRole('button', { name: 'Read agy’s plan now' }))
  await userEvent.click(screen.getByRole('button', { name: 'Read Copilot’s plan now' }))
  await waitFor(() => expect(screen.getByRole('button', { name: /^Limits of Copilot: 10% left/ })).toBeInTheDocument())
  expect(screen.getByRole('button', { name: 'Read agy’s plan now' })).not.toHaveAccessibleDescription()
  unmount()
  onLimits.mockClear()
  render(page([agy, copilot], onLimits))
  await userEvent.click(await screen.findByRole('button', { name: 'Check now' }))
  await waitFor(() => expect(onLimits).toHaveBeenCalledTimes(4))
  expect(onLimits.mock.calls.slice(2)).toEqual([
    ['a', true],
    ['g', true],
  ])
  // Two limits of one plan: a jar each, named by its CLI; the whole of both in the button's name.
  expect(
    await screen.findByRole('button', {
      name: /^agy\. Gemini Models this week: 92% left, Claude and GPT models this week: 100% left/,
    }),
  ).toHaveTextContent('92%Gemini100%Claude')
  expect(screen.getByRole('button', { name: /^Copilot\. Premium requests: 10% left\. Near its limit/ })).toBeVisible()
})
