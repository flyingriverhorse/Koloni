import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { Availability, FillAll, FilledProvider, Provider } from '../api/types'
import { FillTiers } from './FillTiers'
import { dayOf } from './levels'
import { ModelsPage, stateOf } from './ModelsPage'

// Slice 60d: with no model given a tier, every role runs on the conversation's model; a box says so on
// Agents (on Models since 81a: a button) and opens one preview of every provider's tiers, saved only on Save.

const provider = (over: Partial<Provider>): Provider => ({
  id: 'p1',
  name: 'Local',
  kind: 'openai_compat',
  base_url: 'http://127.0.0.1:8080/v1',
  default_model: null,
  executable: null,
  mode: null,
  options: null,
  for_agents: true,
  note: null,
  models: [],
  only_listed: false,
  max_running: null,
  plan: false,
  step_down_at: null,
  day_limit: null,
  month_limit: null,
  has_key: false,
  position: 0,
  created_at: 't',
  updated_at: 't',
  ...over,
})
const NOTES = { strongest: 'Among its strongest', balanced: 'Strength and speed balanced', fast: 'Fast and cheap' }
const proposal: FilledProvider[] = [
  {
    id: 'p1',
    name: 'Local',
    kind: 'openai_compat',
    catalogued: false,
    for_agents: false,
    models: [{ name: 'qwen', note: null, tier: null, agents: true }],
  },
  {
    id: 'p2',
    name: 'Claude Code',
    kind: 'claude_cli',
    catalogued: true,
    for_agents: true,
    models: [
      { name: 'opus', note: NOTES.strongest, tier: 'strongest', agents: true },
      { name: 'haiku', note: NOTES.fast, tier: 'fast', agents: true },
      { name: 'sonnet', note: 'mine', tier: 'balanced', agents: true },
    ],
  },
]

test('the box opens a preview; Save sends what is shown, as it was changed; Cancel sends nothing', async () => {
  const onFillAll = vi.fn().mockResolvedValue({ providers: proposal, notes: NOTES })
  const onSaveFillAll = vi.fn().mockResolvedValue(undefined)
  const { rerender } = render(
    <FillTiers providers={[provider({})]} onFillAll={onFillAll} onSaveFillAll={onSaveFillAll} />,
  )
  expect(screen.getByRole('region', { name: 'No model has a tier' })).toHaveTextContent(
    'No model has a tier yet, so the Orchestrator cannot pick one: every role runs on the conversation’s model. Fill the tiers',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Fill the tiers' }))
  const preview = await screen.findByRole('region', { name: 'Tiers from the catalogue' })
  expect(screen.getByRole('heading', { name: 'Tiers from the catalogue' })).toHaveFocus()
  expect(within(preview).getByLabelText('Agents may use this provider: Claude Code')).toBeChecked()
  expect(within(preview).getByLabelText('Tier of opus on Claude Code')).toHaveValue('strongest')
  // Cancel: nothing is sent, and the box is back, with the keyboard on its button.
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(onSaveFillAll).not.toHaveBeenCalled()
  expect(screen.getByRole('button', { name: 'Fill the tiers' })).toHaveFocus()
  await userEvent.click(screen.getByRole('button', { name: 'Fill the tiers' }))
  // A tier given to the server the catalogue does not know ticks it; the catalogue's note follows a
  // changed tier, the user's own does not.
  await userEvent.selectOptions(await screen.findByLabelText('Tier of qwen on Local'), 'balanced')
  expect(screen.getByLabelText('Agents may use this provider: Local')).toBeChecked()
  await userEvent.selectOptions(screen.getByLabelText('Tier of haiku on Claude Code'), 'strongest')
  await userEvent.selectOptions(screen.getByLabelText('Tier of sonnet on Claude Code'), 'fast')
  await userEvent.click(screen.getByLabelText('Agents may use this provider: Claude Code'))
  await userEvent.click(screen.getByRole('button', { name: 'Save these tiers' }))
  expect(onSaveFillAll).toHaveBeenCalledWith([
    { ...proposal[0], for_agents: true, models: [{ name: 'qwen', note: null, tier: 'balanced', agents: true }] },
    {
      ...proposal[1],
      for_agents: false,
      models: [
        proposal[1].models[0],
        { name: 'haiku', note: NOTES.strongest, tier: 'strongest', agents: true },
        { name: 'sonnet', note: 'mine', tier: 'fast', agents: true },
      ],
    },
  ])
  // Once a model has a tier the box is gone, and what Save did is said where it was.
  rerender(
    <FillTiers
      providers={[provider({ models: [{ name: 'qwen', note: null, tier: 'fast', agents: true }] })]}
      onFillAll={onFillAll}
      onSaveFillAll={onSaveFillAll}
    />,
  )
  expect(screen.queryByRole('region', { name: 'No model has a tier' })).not.toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'Tiers from the catalogue' })).not.toBeInTheDocument()
  expect(screen.getByRole('status')).toHaveTextContent(/^The tiers are saved/)
})

const avail = (over: Partial<Availability>): Availability => ({ installed: null, models: [], ...over }) as Availability

test('a provider’s dot says its state in words too', () => {
  const cli = provider({ kind: 'claude_cli', base_url: null })
  expect(stateOf(provider({ kind: 'anthropic', has_key: false }), undefined)).toEqual(['off', 'no key yet'])
  expect(stateOf(cli, avail({ installed: true, signed_in: true }))).toEqual(['ok', 'signed in'])
  expect(stateOf(cli, avail({ installed: true, signed_in: true, plan: 'max' }))).toEqual(['ok', 'signed in · max'])
  expect(stateOf(cli, avail({ installed: false }))).toEqual(['bad', 'not installed'])
  expect(
    stateOf(
      provider({}),
      avail({ models: [{ name: 'qwen', state: 'usable', why: null, retired: false, hidden: false }] }),
    ),
  ).toEqual(['ok', 'running'])
  const refused = avail({
    models: [{ name: 'm', state: 'unknown', why: 'HTTP 401 Unauthorized', retired: false, hidden: false }],
  })
  expect(stateOf(provider({ kind: 'anthropic', has_key: true }), refused)).toEqual(['bad', 'key refused · check it'])
  const down = avail({
    models: [
      { name: 'qwen', state: 'unknown', why: 'model server unreachable: refused', retired: false, hidden: false },
    ],
  })
  expect(stateOf(provider({}), down)).toEqual(['bad', 'not answering'])
  expect(stateOf(provider({}), avail({ models: [] }))).toEqual(['off', 'not known'])
})

test('a server that does not answer is said once, not by each lookup that failed', async () => {
  const onFacts = vi.fn().mockResolvedValue({
    efforts: null,
    context_window: null,
    max_output: null,
    price: null,
    tier: null,
    deprecated: null,
    sources: {},
    catalogue_date: null,
    failed: true,
  })
  const onModels = vi.fn().mockResolvedValue({ models: [], note: 'model server unreachable: connection refused' })
  render(
    <ModelsPage
      providers={[provider({ default_model: 'qwen' })]}
      picked="p1"
      onCreate={vi.fn()}
      onSave={vi.fn()}
      onDelete={vi.fn()}
      onTest={vi.fn()}
      onFacts={onFacts}
      onModels={onModels}
    />,
  )
  expect(await screen.findByText('Local isn’t answering: its models and levels show once it does.')).toBeInTheDocument()
  expect(screen.queryByText(/unreachable/)).not.toBeInTheDocument()
  expect(screen.queryByText(/Could not look up/)).not.toBeInTheDocument()
})

test('only the open provider and a server on this machine are read in full; the others’ dots from what costs nothing', async () => {
  const onAvailability = vi.fn().mockResolvedValue({ installed: true, models: [] })
  const claude = provider({ id: 'p2', name: 'Claude Code', kind: 'claude_cli', base_url: null })
  render(
    <ModelsPage
      providers={[provider({}), claude]}
      onCreate={vi.fn()}
      onSave={vi.fn()}
      onDelete={vi.fn()}
      onTest={vi.fn()}
      onAvailability={onAvailability}
    />,
  )
  await waitFor(() => expect(onAvailability).toHaveBeenCalledTimes(2))
  // (p1 in full, as `free` left out says)
  expect(onAvailability.mock.calls).toEqual(expect.arrayContaining([['p1'], ['p2', true]]))
  const card = screen.getByRole('button', { name: /^Claude Code/ })
  await waitFor(() => expect(card.querySelector('.state-dot')).toHaveClass('state-ok'))
  // opened, it is read in full
  await userEvent.click(card)
  await waitFor(() => expect(onAvailability).toHaveBeenLastCalledWith('p2'))
})

test('a catalogue read on a day is that day, wherever this machine is', () => {
  expect(dayOf('2026-10-21', false)).toBe('21 Oct')
  expect(dayOf('2026-10-21')).toBe('21 Oct')
})

test('as a button: always there, its preview a window; what Save said is read out, and why a fill failed is said beside it', async () => {
  const onFillAll = vi
    .fn()
    .mockRejectedValueOnce(new ApiError(502, 'the catalogue is not answering'))
    .mockResolvedValue({ providers: proposal, notes: NOTES })
  const onSaveFillAll = vi.fn().mockResolvedValue(undefined)
  const tiered = provider({ models: [{ name: 'qwen', note: null, tier: 'fast', agents: true }] })
  const { container, rerender } = render(
    <FillTiers providers={[tiered]} onFillAll={onFillAll} onSaveFillAll={onSaveFillAll} button />,
  )
  const shownAs = () => Array.from(container.children, one => `${one.tagName}.${one.className}`)
  expect(shownAs()).toEqual(['BUTTON.btn btn-small'])
  await userEvent.click(screen.getByRole('button', { name: 'Fill tiers' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('the catalogue is not answering')
  expect(shownAs()).toEqual(['BUTTON.btn btn-small', 'DIV.alert'])
  await userEvent.click(screen.getByRole('button', { name: 'Fill tiers' }))
  const preview = await screen.findByRole('dialog', { name: 'Tiers from the catalogue' })
  expect(shownAs()).toEqual(['DIV.dialog-back'])
  expect(preview.querySelector('section')).toHaveClass('fill-tiers', 'fill-tiers-open', 'fill-tiers-window')
  await userEvent.click(within(preview).getByRole('button', { name: 'Save these tiers' }))
  await waitFor(() => expect(shownAs()).toEqual(['BUTTON.btn btn-small', 'SPAN.visually-hidden']))
  expect(screen.getByRole('status')).toHaveTextContent(
    /^The tiers are saved: each role now runs on the first model of its tier that may be picked for it\.$/,
  )
  // (the focus goes there in an effect, after the button is drawn)
  await waitFor(() => expect(screen.getByRole('button', { name: 'Fill tiers' })).toHaveFocus())
  // not as a button, with a tier there already and nothing saved here: nothing at all; with no way to fill, nothing either
  rerender(<FillTiers key="box" providers={[tiered]} onFillAll={onFillAll} onSaveFillAll={onSaveFillAll} />)
  expect(container).toBeEmptyDOMElement()
  rerender(<FillTiers key="none" providers={[provider({})]} />)
  expect(container).toBeEmptyDOMElement()
})

test('in the box, the preview stands in the page - no window - and the line its Save leaves is a paragraph', async () => {
  const onFillAll = vi.fn().mockResolvedValue({ providers: proposal, notes: NOTES })
  const tiered = provider({ models: [{ name: 'qwen', note: null, tier: 'fast', agents: true }] })
  const { container, rerender } = render(
    <FillTiers providers={[provider({})]} onFillAll={onFillAll} onSaveFillAll={vi.fn().mockResolvedValue(undefined)} />,
  )
  expect(Array.from(container.children, one => `${one.tagName}.${one.className}`)).toEqual([
    'SECTION.muted provider-note fill-tiers',
  ])
  expect(screen.getByRole('button', { name: 'Fill the tiers' })).toHaveClass('link-btn')
  await userEvent.click(screen.getByRole('button', { name: 'Fill the tiers' }))
  await screen.findByRole('region', { name: 'Tiers from the catalogue' })
  expect(Array.from(container.children, one => `${one.tagName}.${one.className}`)).toEqual([
    'SECTION.fill-tiers fill-tiers-open',
  ])
  expect(screen.queryByRole('dialog')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Save these tiers' }))
  // (as the page does once they are saved: a model has a tier now)
  await waitFor(() => expect(screen.queryByRole('region', { name: 'Tiers from the catalogue' })).toBeNull())
  rerender(<FillTiers providers={[tiered]} onFillAll={onFillAll} onSaveFillAll={vi.fn()} />)
  expect(Array.from(container.children, one => `${one.tagName}.${one.className}`)).toEqual([
    'P.muted provider-note fill-tiers',
  ])
})

// CI (e2e 60d, dark): the page drew again just before the preview came; that render's effect ran after the
// preview was asked for and dropped the focus meant for its heading. Real React scheduling: no act().
test('a page render that commits just before the preview comes does not take the focus from its heading', async () => {
  const env = globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }
  env.IS_REACT_ACT_ENVIRONMENT = false
  const div = document.body.appendChild(document.createElement('div'))
  const root = createRoot(div)
  let release: ((value: FillAll) => void) | undefined
  let bump = () => {}
  function Page() {
    const [n, setN] = useState(0)
    bump = () => setN(n + 1)
    const end = performance.now() + 20 // a slow page: the render outlasts the scheduler's 5 ms slice
    while (performance.now() < end);
    return (
      <div data-n={n}>
        <FillTiers
          providers={[provider({})]}
          onFillAll={() => new Promise<FillAll>(resolve => (release = resolve))}
          onSaveFillAll={vi.fn()}
        />
      </div>
    )
  }
  try {
    root.render(<Page />)
    await waitFor(() => expect(within(div).getByRole('button', { name: 'Fill the tiers' })).toBeInTheDocument())
    within(div).getByRole('button', { name: 'Fill the tiers' }).click()
    await waitFor(() => expect(release).toBeDefined())
    // Right after the page's commit, before its effects run, the preview comes.
    const seen = new MutationObserver(() => {
      seen.disconnect()
      release?.({ providers: proposal, notes: NOTES })
    })
    seen.observe(div, { attributes: true, subtree: true })
    bump()
    await waitFor(() => expect(within(div).getByRole('heading', { name: 'Tiers from the catalogue' })).toHaveFocus())
  } finally {
    root.unmount()
    div.remove()
    env.IS_REACT_ACT_ENVIRONMENT = true
  }
})
