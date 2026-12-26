import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Provider } from '../api/types'
import { ProviderOptions } from './ModelNameInput'
import { ModelsPage } from './ModelsPage'

// A provider, or a model of it, switched off without being deleted: nobody uses it; it stays on the page, greyed.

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
  models: [
    { name: 'big', note: null, tier: 'strongest', agents: true },
    { name: 'dear', note: null, tier: 'strongest', agents: true, enabled: false },
  ],
  only_listed: false,
  max_running: null,
  plan: false,
  step_down_at: null,
  day_limit: null,
  month_limit: null,
  has_key: true,
  position: 0,
  created_at: 't',
  updated_at: 't',
  ...over,
})
const handlers = () => ({
  onCreate: vi.fn().mockResolvedValue(undefined),
  onSave: vi.fn().mockResolvedValue(undefined),
  onModel: vi.fn().mockResolvedValue(undefined),
  onDelete: vi.fn().mockResolvedValue(undefined),
  onTest: vi.fn().mockResolvedValue({ ok: true, model_id: 'qwen', tools_supported: true, error: null }),
})

/** A model's cell in its provider's frame. */
const cell = (name: string) =>
  within(screen.getByRole('region', { name: 'Local' }))
    .getByRole('button', { name })
    .closest('li')!

test('a model is switched off and on beside "Agents may use"; one off is quiet and says so', async () => {
  const h = handlers()
  render(<ModelsPage providers={[provider({})]} {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Settings of Local' }))
  const dialog = screen.getByRole('complementary', { name: 'Local' })
  const dear = within(dialog).getByRole('switch', { name: 'dear on' })
  expect(dear).not.toBeChecked()
  expect(within(dear.closest('li')!).getByText('switched off')).toBeInTheDocument()
  expect(cell('dear')).toHaveClass('mp-cell-quiet')
  expect(cell('dear')).toHaveTextContent('switched off')
  expect(cell('big')).not.toHaveClass('mp-cell-quiet')
  // (that model alone is sent: no other row, and nothing else of it)
  await userEvent.click(within(dialog).getByRole('switch', { name: 'big on' }))
  expect(h.onModel).toHaveBeenLastCalledWith('p1', { name: 'big', enabled: false })
  await userEvent.click(within(dialog).getByRole('switch', { name: 'dear on' }))
  expect(h.onModel).toHaveBeenLastCalledWith('p1', { name: 'dear', enabled: true })
  expect(h.onSave).not.toHaveBeenCalled()
})

test('B-396: a model KOLONİ switched off as its CLI refused it says why; On sends no why back', async () => {
  const h = handlers()
  const why = 'Not on your plan: Copilot refused it'
  render(
    <ModelsPage
      providers={[
        provider({
          models: [
            { name: 'dear', note: null, tier: 'balanced', agents: true, enabled: false, off_why: why },
            { name: 'kept', note: null, tier: 'fast', agents: true, enabled: false, off_why: why },
          ],
        }),
      ]}
      {...h}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Settings of Local' }))
  const dear = within(screen.getByRole('complementary', { name: 'Local' })).getByRole('switch', { name: 'dear on' })
  expect(within(dear.closest('li')!).getByText(why)).toBeInTheDocument()
  expect(cell('dear')).toHaveTextContent('not on your plan')
  await userEvent.click(dear)
  // (No other row goes with it: one KOLONİ switched on since is kept on.)
  expect(h.onModel).toHaveBeenLastCalledWith('p1', { name: 'dear', enabled: true })
  // Opened, its why stands at the top.
  await userEvent.click(within(cell('kept')).getByRole('button', { name: 'kept' }))
  expect(within(screen.getByRole('complementary', { name: 'kept' })).getByText(why)).toBeInTheDocument()
})

test('Check reads the rows again: a model that was "Not on your plan" may be back', async () => {
  const onAvailability = vi.fn().mockResolvedValue({ installed: true, models: [] })
  const onProviders = vi.fn().mockResolvedValue(undefined)
  render(
    <ModelsPage providers={[provider({})]} {...handlers()} onAvailability={onAvailability} onProviders={onProviders} />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Settings of Local' }))
  expect(onProviders).toHaveBeenCalledTimes(1) // (as the page opened)
  await userEvent.click(
    within(screen.getByRole('complementary', { name: 'Local' })).getByRole('button', { name: 'Check' }),
  )
  expect(onAvailability).toHaveBeenLastCalledWith('p1', false, true)
  await waitFor(() => expect(onProviders).toHaveBeenCalledTimes(2))
})

test('a long reason stands on a line of its own under the name: the name is never squeezed to a letter a line', async () => {
  const why =
    'your Copilot plan has no premium requests or AI credits left: its named models are off until Copilot lists them again'
  const name = 'gpt-6.2-astra'
  render(
    <ModelsPage
      providers={[
        provider({ models: [{ name, note: null, tier: 'strongest', agents: true, enabled: false, off_why: why }] }),
      ]}
      {...handlers()}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Settings of Local' }))
  const row = within(screen.getByRole('complementary', { name: 'Local' }))
    .getByRole('switch', { name: `${name} on` })
    .closest('li')!
  // (jsdom lays nothing out: the reason is an element of its own beside the name, not a part of it)
  const named = within(row).getByRole('button', { name })
  expect(named).toHaveAttribute('title', name)
  expect(named).not.toContainElement(within(row).getByText(why))
})

test('a provider is switched off and on from its frame, without opening beside; one off is greyed and says so', async () => {
  const h = handlers()
  const { rerender } = render(<ModelsPage providers={[provider({})]} {...h} />)
  const beside = screen.getByRole('complementary')
  expect(beside).toHaveAccessibleName('big')
  const on = screen.getByRole('switch', { name: 'Local on' })
  expect(on).toBeChecked()
  await userEvent.click(on)
  expect(h.onSave).toHaveBeenLastCalledWith('p1', { enabled: false })
  expect(beside).toHaveAccessibleName('big')
  rerender(<ModelsPage providers={[provider({ enabled: false, updated_at: 't2' })]} {...h} />)
  const card = document.getElementById('provider-p1')!
  expect(card).toHaveClass('mp-off')
  expect(card).toHaveTextContent('Off: nothing new starts here')
  expect(cell('big')).toHaveTextContent('provider off')
  expect(screen.getByRole('switch', { name: 'Local on' })).not.toBeChecked()
  await userEvent.click(screen.getByRole('switch', { name: 'Local on' }))
  expect(h.onSave).toHaveBeenLastCalledWith('p1', { enabled: true })
  expect(beside).toHaveAccessibleName('big')
})

test('a switch that is refused says which and why, on that provider’s frame alone', async () => {
  const h = handlers()
  h.onSave.mockRejectedValue(new Error('the server broke'))
  render(<ModelsPage providers={[provider({}), provider({ id: 'p2', name: 'Fast' })]} {...h} />)
  await userEvent.click(screen.getByRole('switch', { name: 'Local on' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Local could not be switched: the server broke')
  expect(within(screen.getByRole('region', { name: 'Local' })).getByRole('alert')).toBeInTheDocument()
  expect(within(screen.getByRole('region', { name: 'Fast' })).queryByRole('alert')).toBeNull()
})

test('a picker shows a provider switched off and does not let it be picked', () => {
  render(
    <select aria-label="Provider" defaultValue="p1">
      <ProviderOptions providers={[provider({ enabled: false }), provider({ id: 'p2', name: 'Fast' })]} />
    </select>,
  )
  expect(screen.getByRole('option', { name: 'Local — off' })).toBeDisabled()
  expect(screen.getByRole('option', { name: 'Fast' })).toBeEnabled()
})

test('a CLI switched off offers no “Read now”: Claude Code’s would be a model turn', async () => {
  const onLimits = vi
    .fn()
    .mockResolvedValue({ unknown: 'not read yet', read_at: null, source: null, plan: null, windows: [], credits: null })
  const cli = { kind: 'claude_cli' as const, base_url: null, models: [] }
  render(
    <ModelsPage
      providers={[
        provider({ ...cli, id: 'on', name: 'On' }),
        provider({ ...cli, id: 'off', name: 'Off', enabled: false }),
      ]}
      {...handlers()}
      onLimits={onLimits}
    />,
  )
  expect(await screen.findByRole('button', { name: 'Read On’s plan now' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Read Off’s plan now' })).toBeNull()
})

test('a word the chat wrote since the page was read is not sent back as it was; one changed here is', async () => {
  const h = handlers()
  const models = [{ name: 'big', note: 'for typos', tier: 'strongest' as const, agents: true }]
  render(<ModelsPage providers={[provider({ models })]} {...h} />)
  await userEvent.click(screen.getByRole('switch', { name: 'big on' }))
  expect(h.onModel.mock.lastCall![1]).not.toHaveProperty('note')
  const word = screen.getByLabelText('Your word on big')
  await userEvent.click(word) // left as it was: nothing is sent
  await userEvent.tab()
  expect(h.onModel).toHaveBeenCalledTimes(1)
  await userEvent.clear(word)
  await userEvent.type(word, 'for big jobs')
  await userEvent.tab()
  expect(h.onModel).toHaveBeenLastCalledWith('p1', { name: 'big', note: 'for big jobs' })
})
