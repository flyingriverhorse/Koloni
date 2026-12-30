import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, onTestFinished, test, vi } from 'vitest'
import { ApiError, api as client } from '../api/client'
import type { Effort, Health, ModelFacts, Provider } from '../api/types'
import { useApp } from '../state/store'
import { ModelPicker, runsOn } from './ModelPicker'
import { ModelsPage } from './ModelsPage'

const provider = (over: Partial<Provider>): Provider => ({
  id: 'p1',
  name: 'Local',
  kind: 'openai_compat',
  base_url: 'http://127.0.0.1:8080/v1',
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
  has_key: false,
  position: 0,
  created_at: 't',
  updated_at: 't',
  ...over,
})
const claude = provider({
  id: 'p2',
  name: 'Claude Code',
  kind: 'claude_cli',
  base_url: null,
  default_model: 'sonnet',
  position: 1,
})
const api = provider({
  id: 'p3',
  name: 'Claude API',
  kind: 'anthropic',
  base_url: 'https://api.anthropic.com',
  options: null,
  has_key: true,
  position: 2,
})

/** What the facts endpoint says of a model that takes `efforts` and nothing more. */
const facts = (efforts: Effort[] | null, more: Partial<ModelFacts> = {}): ModelFacts => ({
  efforts,
  context_window: null,
  max_output: null,
  price: null,
  tier: null,
  deprecated: null,
  sources: {},
  catalogue_date: null,
  failed: false,
  inputs: [],
  ...more,
})

const handlers = () => ({
  onCreate: vi.fn().mockResolvedValue(undefined),
  onSave: vi.fn().mockResolvedValue(undefined),
  onDelete: vi.fn().mockResolvedValue(undefined),
  onTest: vi.fn().mockResolvedValue({ ok: true, model_id: 'qwen', tools_supported: true, error: null }),
})

/** Opens a provider's settings beside, and one of their tabs. */
async function open(name: string, tab?: 'Connection' | 'Limits') {
  await userEvent.click(screen.getByRole('button', { name: `Settings of ${name}` }))
  if (tab) await userEvent.click(screen.getByRole('tab', { name: tab }))
}

test('the first provider is the default and shows its address', async () => {
  render(<ModelsPage providers={[provider({}), claude]} {...handlers()} />)
  expect(screen.getByRole('region', { name: 'Local' })).toHaveTextContent('This computer, default')
  await open('Local', 'Connection')
  expect(screen.getByLabelText('Address')).toHaveValue('http://127.0.0.1:8080/v1')
  expect(screen.queryByLabelText('Path to the command')).not.toBeInTheDocument()
})

test('a CLI provider has a path instead of an address and key, and says what it costs', async () => {
  render(<ModelsPage providers={[provider({}), claude]} {...handlers()} />)
  await open('Claude Code', 'Connection')
  expect(screen.getByLabelText('Path to the command')).toBeInTheDocument()
  expect(screen.queryByLabelText('Address')).not.toBeInTheDocument()
  expect(screen.queryByLabelText('API key')).not.toBeInTheDocument()
  expect(screen.getByText(/Its own tools are switched off/)).toBeInTheDocument()
  expect(screen.getByText(/no key is needed, and its use counts against your plan/)).toBeInTheDocument()
})

test('a stored key is never shown; typing replaces it and leaving it empty keeps it', async () => {
  const h = handlers()
  render(<ModelsPage providers={[provider({}), api]} {...h} />)
  await open('Claude API', 'Connection')
  const key = screen.getByLabelText('API key')
  expect(key).toHaveValue('')
  expect(key).toHaveAttribute('type', 'password')
  expect(screen.getByText(/A key is saved/)).toBeInTheDocument()
  expect(screen.getByText(/kept in plain text/)).toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Default model'), 'claude-sonnet-5-5')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(h.onSave).toHaveBeenCalledWith('p3', {
    name: 'Claude API',
    base_url: 'https://api.anthropic.com',
    default_model: 'claude-sonnet-5-5',
  })
  await userEvent.type(key, 'sk-new')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(h.onSave).toHaveBeenLastCalledWith('p3', expect.objectContaining({ api_key: 'sk-new' }))
  await userEvent.click(screen.getByRole('button', { name: 'Remove key' }))
  expect(h.onSave).toHaveBeenLastCalledWith('p3', { api_key: '' })
})

test('a new Claude Code, Codex or Copilot starts Native, or at a session on a model server of your own', async () => {
  render(<ModelsPage providers={[provider({})]} {...handlers()} />)
  await userEvent.click(screen.getByRole('button', { name: /Add a provider/ }))
  await userEvent.click(screen.getByRole('button', { name: /^Another service/ }))
  for (const kind of ['copilot_cli', 'claude_cli', 'codex_cli']) {
    await userEvent.selectOptions(screen.getByLabelText('Kind'), kind)
    expect(screen.getByLabelText('How it runs')).toHaveValue('native')
    expect(screen.getByRole('option', { name: /^Native: .*\(recommended\)/ })).toBeInTheDocument()
  }
  await userEvent.type(screen.getByLabelText('Model server address'), 'http://127.0.0.1:8080/v1')
  expect(screen.getByLabelText('How it runs')).toHaveValue('session')
  await userEvent.selectOptions(screen.getByLabelText('Kind'), 'copilot_cli')
  expect(screen.getByLabelText('How it runs')).toHaveValue('session')
})

test('a new provider is created with the fields of its kind', async () => {
  const h = handlers()
  render(<ModelsPage providers={[provider({})]} {...h} />)
  await userEvent.click(screen.getByRole('button', { name: /Add a provider/ }))
  await userEvent.click(screen.getByRole('button', { name: /^Another service/ }))
  expect(screen.getByRole('button', { name: 'Add provider' })).toBeDisabled()
  await userEvent.type(screen.getByLabelText('Name'), 'Codex')
  await userEvent.selectOptions(screen.getByLabelText('Kind'), 'codex_cli')
  expect(screen.queryByLabelText('Address')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Add provider' }))
  expect(h.onCreate).toHaveBeenCalledWith({
    name: 'Codex',
    kind: 'codex_cli',
    default_model: '',
    executable: '',
    mode: 'native', // (0.2.1: a new Claude Code or Codex starts Native)
    for_agents: true, // (0.2.2: a new CLI account is agents' too)
  })
})

test('Test says what the provider answered, or why it could not be reached', async () => {
  const h = handlers()
  render(<ModelsPage providers={[provider({})]} {...h} />)
  await open('Local', 'Connection')
  await userEvent.click(screen.getByRole('button', { name: 'Test' }))
  expect(await screen.findByText(/Reachable/)).toHaveTextContent('qwen')
  h.onTest.mockResolvedValue({
    ok: false,
    model_id: null,
    tools_supported: null,
    error: 'model server unreachable: refused',
  })
  await userEvent.click(screen.getByRole('button', { name: 'Test' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('refused')
})

test('the last provider cannot be deleted, and a failed save says why', async () => {
  const h = handlers()
  const { rerender } = render(<ModelsPage providers={[provider({})]} {...h} />)
  await open('Local', 'Connection')
  expect(screen.getByRole('button', { name: 'Delete provider' })).toBeDisabled()
  rerender(<ModelsPage providers={[provider({}), claude]} {...h} />)
  h.onSave.mockRejectedValue(new ApiError(409, 'there is already a provider named Claude Code'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('already a provider')
  await userEvent.click(screen.getByRole('button', { name: 'Delete provider' }))
  expect(h.onDelete).toHaveBeenCalledWith('p1')
})

test('the picker shows the current choice and saves a new one', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { rerender } = render(
    <ModelPicker providers={[provider({}), claude]} providerId={null} modelId={null} onSave={onSave} />,
  )
  // nothing chosen: the first provider is what a turn would use
  expect(screen.getByRole('button', { name: /Model: Local/ })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /Model: Local/ }))
  await userEvent.selectOptions(screen.getByLabelText('Provider'), 'p2')
  expect(screen.getByLabelText('Model name')).toHaveAttribute('placeholder', 'sonnet')
  await userEvent.type(screen.getByLabelText('Model name'), 'opus')
  await userEvent.click(screen.getByRole('button', { name: 'Use this model' }))
  expect(onSave).toHaveBeenCalledWith({ provider_id: 'p2', model_id: 'opus' })

  rerender(<ModelPicker providers={[provider({}), claude]} providerId="p2" modelId="opus" onSave={onSave} />)
  expect(screen.getByRole('button', { name: /Model: Claude Code · opus/ })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /Model: Claude Code/ }))
  await userEvent.selectOptions(screen.getByLabelText('Provider'), '')
  await userEvent.click(screen.getByRole('button', { name: 'Use this model' }))
  expect(onSave).toHaveBeenLastCalledWith({ provider_id: null, model_id: null })
})

test('K-31: a click elsewhere keeps a pick not saved unless the user lets it go; unchanged, it just closes', async () => {
  // B-337: KOLONİ's own question, never the browser's.
  const confirm = vi.spyOn(window, 'confirm')
  render(<ModelPicker providers={[provider({}), claude]} providerId={null} modelId={null} onSave={vi.fn()} />)
  const form = () => screen.queryByRole('form', { name: 'Model for this conversation' })
  const asked = () => screen.queryByRole('alertdialog', { name: 'Close without saving what you changed?' })
  await userEvent.click(screen.getByRole('button', { name: /Model: Local/ }))
  await userEvent.click(document.body)
  expect(asked()).toBeNull()
  expect(form()).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: /Model: Local/ }))
  await userEvent.selectOptions(screen.getByLabelText('Provider'), 'p2')
  await userEvent.click(document.body)
  expect(asked()).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Close without saving' })).toHaveFocus()
  await userEvent.keyboard('{Escape}')
  expect(asked()).toBeNull()
  expect(screen.getByLabelText('Provider')).toHaveValue('p2')
  await userEvent.click(document.body)
  await userEvent.keyboard('{Enter}')
  expect(form()).toBeNull()
  expect(confirm).not.toHaveBeenCalled()
  confirm.mockRestore()
})

test('with no provider the picker says so; its title says when the Orchestrator’s model follows the message; a refused save says why', async () => {
  const onSave = vi.fn().mockRejectedValue(new ApiError(400, 'no such model'))
  const { rerender } = render(<ModelPicker providers={[]} providerId={null} modelId={null} onSave={onSave} />)
  const button = screen.getByRole('button', { name: 'Model: no provider' })
  expect(button).toHaveAttribute(
    'title',
    "no provider: this conversation's model - the Orchestrator runs on it; agents run on their roles’ models",
  )
  await userEvent.click(button)
  expect(screen.getByRole('option', { name: 'Default (none)' })).toBeInTheDocument()
  expect(screen.queryByLabelText('Model name')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Use this model' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('no such model')
  // The Lead role's own model, named: its levels are of that model.
  const onFacts = vi.fn().mockResolvedValue(facts(['low']))
  rerender(
    <ModelPicker
      providers={[provider({}), claude]}
      providerId={null}
      modelId={null}
      onSave={onSave}
      onFacts={onFacts}
      lead={{ provider_id: 'p2', model_id: 'opus' }}
    />,
  )
  expect(screen.getByRole('button', { name: 'Model: Local' })).toHaveAttribute(
    'title',
    "Local: this conversation's model - the Orchestrator runs on it; agents run on their roles’ models",
  )
  expect(screen.getByRole('option', { name: 'Default (Local)' })).toBeInTheDocument()
  await waitFor(() => expect(onFacts).toHaveBeenLastCalledWith('p2', 'opus'))
})

test('B-193: a CLI given no model shows the one KOLONİ names for it, else that its own default runs', () => {
  // (the fixture of tests/test_tiers.py's B-193 test: the same rule on both sides)
  const listed = [
    { name: 'claude-fable', tier: 'strongest' as const, agents: true },
    { name: 'claude-sonnet', tier: 'balanced' as const, agents: true },
    { name: 'claude-haiku', tier: 'fast' as const, agents: true },
  ]
  const cli = provider({ id: 'p2', name: 'Claude Code', kind: 'claude_cli', base_url: null, models: listed })
  const { rerender } = render(<ModelPicker providers={[cli]} providerId={null} modelId={null} onSave={vi.fn()} />)
  expect(screen.getByRole('button', { name: 'Model: Claude Code · claude-sonnet' })).toBeInTheDocument()
  rerender(
    <ModelPicker
      providers={[{ ...cli, models: [listed[0], listed[2]] }]}
      providerId={null}
      modelId={null}
      onSave={vi.fn()}
    />,
  )
  expect(screen.getByRole('button', { name: 'Model: Claude Code · claude-haiku' })).toBeInTheDocument()
  rerender(<ModelPicker providers={[{ ...cli, models: [] }]} providerId={null} modelId={null} onSave={vi.fn()} />)
  expect(screen.getByRole('button', { name: 'Model: Claude Code’s own default (unknown model)' })).toBeInTheDocument()
  // (a server's own default is its own: not said so)
  rerender(<ModelPicker providers={[provider({})]} providerId={null} modelId={null} onSave={vi.fn()} />)
  expect(screen.getByRole('button', { name: 'Model: Local' })).toBeInTheDocument()
})

test('on a new install a chat with no model named runs the list’s strongest one, as the server does', () => {
  // (the fixture of tests/test_tiers.py's test of `lead_model`: the same rule on both sides)
  const listed = [
    { name: 'claude-sonnet', tier: 'balanced' as const, agents: true },
    { name: 'claude-old', tier: 'strongest' as const, agents: true, enabled: false },
    { name: 'claude-fable', tier: 'strongest' as const, agents: false },
  ]
  const cli = provider({ name: 'Claude Code', kind: 'claude_cli', base_url: null, models: listed, strong_lead: true })
  expect(runsOn(cli)).toBe('claude-fable')
  expect(runsOn({ ...cli, strong_lead: false })).toBe('claude-sonnet')
  expect(runsOn({ ...cli, default_model: 'mine' })).toBe('mine')
  expect(runsOn({ ...cli, models: listed.slice(0, 2) })).toBe('claude-sonnet')
  expect(runsOn({ ...cli, kind: 'openai_compat' })).toBeNull()
  render(
    <ModelPicker
      providers={[{ ...cli, name: 'Codex', kind: 'codex_cli', models: [], own_default: 'gpt-6.3' }]}
      providerId={null}
      modelId={null}
      onSave={vi.fn()}
    />,
  )
  // (Its name first, as any model's: a narrow line cuts the end.)
  expect(screen.getByRole('button', { name: 'Model: Codex’s own default (gpt-6.3)' })).toHaveTextContent(
    /^gpt-6\.3 · Codex$/,
  )
})

test('a CLI’s own default nobody knows is read once, again after a restart, and only of a CLI that marks one', async () => {
  const availability = vi.fn(async () => ({}) as never)
  const loadProviders = vi.fn(async () => {})
  const cli = provider({ id: 'p-own', name: 'Codex', kind: 'codex_cli', base_url: null })
  const before = useApp.getState()
  onTestFinished(() => useApp.setState(before, true))
  useApp.setState({ availability, loadProviders, health: null })
  const picker = (over: Partial<Provider> = {}) => (
    <ModelPicker providers={[{ ...cli, ...over }]} providerId={null} modelId={null} onSave={vi.fn()} />
  )
  const { rerender } = render(picker())
  expect(availability).not.toHaveBeenCalled() // (how it stands is not read yet)
  act(() => useApp.setState({ health: { state: 'ready', provider_id: 'p-own' } as Health }))
  await waitFor(() => expect(loadProviders).toHaveBeenCalledTimes(1))
  render(picker()) // (another chat's button: still not known)
  expect(availability).toHaveBeenCalledTimes(1)
  rerender(picker({ own_default: 'astra' }))
  rerender(picker())
  expect(availability).toHaveBeenCalledTimes(2)
  const never: Partial<Provider>[] = [
    { id: 'p-claude', kind: 'claude_cli' },
    { id: 'p-copilot', kind: 'copilot_cli' },
    { id: 'p-agy', kind: 'agy_cli' },
    { id: 'p-served', base_url: 'http://127.0.0.1:1/v1' },
    { id: 'p-named', default_model: 'mine' },
  ]
  never.forEach(one => render(picker(one)))
  expect(availability).toHaveBeenCalledTimes(2)
})

test('a small model picked for the chat has one quiet line beside it, and is saved all the same', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const models = [
    { name: 'haiku', tier: 'fast' as const, agents: true },
    { name: 'opus', tier: 'strongest' as const, agents: true },
  ]
  const cli = provider({ kind: 'claude_cli', base_url: null, models })
  render(<ModelPicker providers={[cli]} providerId={cli.id} modelId="opus" onSave={onSave} />)
  await userEvent.click(screen.getByRole('button', { name: /^Model: / }))
  expect(screen.queryByText(/Small models may skip steps/)).toBeNull()
  await userEvent.clear(screen.getByLabelText('Model name'))
  await userEvent.type(screen.getByLabelText('Model name'), 'haiku')
  expect(
    screen.getByText('Small models may skip steps as the Orchestrator. They do well as agents it opens.'),
  ).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Use this model' }))
  expect(onSave).toHaveBeenCalledWith({ provider_id: cli.id, model_id: 'haiku' })
})

test('the Lead’s reasoning level is chosen with the model, of the levels its model takes, and sent only when it changed', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const onFacts = vi.fn().mockResolvedValue(facts(['medium', 'high']))
  render(
    <ModelPicker
      providers={[provider({ default_model: 'qwen' })]}
      providerId={null}
      modelId={null}
      leadEffort="high"
      onSave={onSave}
      onFacts={onFacts}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: /Model: Local/ }))
  expect(await screen.findByText(/Its model takes: Medium, High\./)).toBeInTheDocument()
  expect(onFacts).toHaveBeenLastCalledWith('p1', 'qwen') // the default provider's default model
  expect(screen.getAllByRole('option', { name: /Medium|High|Low|Max/ }).map(o => o.textContent)).toEqual([
    'Medium',
    'High',
  ])
  expect(screen.getByLabelText('Thinking')).toHaveValue('high')
  await userEvent.click(screen.getByRole('button', { name: 'Use this model' }))
  expect(onSave).toHaveBeenLastCalledWith({ provider_id: null, model_id: null })
  await userEvent.click(screen.getByRole('button', { name: /Model: Local/ }))
  await userEvent.selectOptions(screen.getByLabelText('Thinking'), 'Default')
  await userEvent.click(screen.getByRole('button', { name: 'Use this model' }))
  expect(onSave).toHaveBeenLastCalledWith({ provider_id: null, model_id: null, lead_effort: null })
})

test('the panel has no "Orchestrator model: automatic" (0.2.0): the chat’s model is the Orchestrator’s', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<ModelPicker providers={[provider({})]} providerId={null} modelId={null} onSave={onSave} />)
  await userEvent.click(screen.getByRole('button', { name: 'Model: Local' }))
  expect(screen.queryByLabelText(/Orchestrator model: automatic/)).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Use this model' }))
  expect(onSave).toHaveBeenLastCalledWith({ provider_id: null, model_id: null })
})

test('a CLI test result says the command was found, not that the model was reached', async () => {
  const h = handlers()
  h.onTest.mockResolvedValue({ ok: true, model_id: 'sonnet', tools_supported: true, error: null })
  render(<ModelsPage providers={[claude, provider({})]} {...h} />)
  await open('Claude Code', 'Connection')
  await userEvent.click(screen.getByRole('button', { name: 'Test' }))
  // (the form's own, not the Setup box's)
  const status = await screen.findByText(/command was found/)
  expect(status).toHaveTextContent('The claude command was found')
  expect(status).toHaveTextContent('sign-in is not checked')
  expect(status).not.toHaveTextContent('Reachable')
})

test('any provider but the first can be made the default', async () => {
  const h = { ...handlers(), onMakeDefault: vi.fn().mockResolvedValue(undefined) }
  render(<ModelsPage providers={[provider({}), claude]} {...h} />)
  await open('Local', 'Connection')
  expect(screen.queryByRole('button', { name: 'Make default' })).not.toBeInTheDocument()
  await open('Claude Code', 'Connection')
  await userEvent.click(screen.getByRole('button', { name: 'Make default' }))
  expect(h.onMakeDefault).toHaveBeenCalledWith('p2')
})

test('Claude Code can run as a session or step by step, and says what each means', async () => {
  const h = handlers()
  render(<ModelsPage providers={[{ ...claude, mode: 'session' }, provider({})]} {...h} />)
  await open('Claude Code', 'Connection')
  expect(screen.getByLabelText('How it runs')).toHaveValue('session')
  expect(screen.getByText(/keeps its own loop for the whole of an agent's work/)).toBeInTheDocument()
  await userEvent.selectOptions(screen.getByLabelText('How it runs'), 'step')
  expect(screen.getByText(/Each model step is a separate run of the CLI/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(h.onSave).toHaveBeenCalledWith('p2', expect.objectContaining({ mode: 'step' }))
})

test('each way of running says what it does: Copilot in a home of its own, a sign-in of its own, Claude Code and Codex natively', async () => {
  const copilot = provider({ id: 'p6', name: 'Copilot', kind: 'copilot_cli', base_url: null, mode: 'session' })
  const codex = provider({
    id: 'p5',
    name: 'Codex',
    kind: 'codex_cli',
    base_url: null,
    mode: 'native',
    options: { sign_in: 'koloni' },
  })
  render(<ModelsPage providers={[{ ...claude, mode: 'native' }, copilot, codex]} {...handlers()} />)
  await open('Claude Code', 'Connection')
  expect(screen.getByRole('note')).toHaveTextContent(/^Native: Claude Code works with its own file and shell tools/)
  await open('Copilot', 'Connection')
  expect(screen.getByText(/^Runs the copilot command on this machine, with a home of its own/)).toBeInTheDocument()
  await open('Codex', 'Connection')
  expect(
    screen.getByText(/^Runs the codex command on this machine with this provider's own sign-in/),
  ).toBeInTheDocument()
  expect(screen.getByRole('note')).toHaveTextContent(/^Native: Codex works with its own shell and patch tool/)
})

test.each([
  ['claude_cli', 'Claude Code’s own check decides', 'KOLONİ sees each step first'],
  ['codex_cli', 'Codex’s own sandbox and review decide', 'KOLONİ sees a step only after it ran'],
  ['copilot_cli', 'Copilot’s own check decides', 'KOLONİ sees each step first'],
] as const)('%s: both ways are said under How it runs, the chosen one marked', async (kind, decides, sees) => {
  const cli = provider({ id: 'p5', name: 'One', kind, base_url: null, mode: 'session' })
  render(<ModelsPage providers={[cli, provider({})]} {...handlers()} />)
  await open('One', 'Connection')
  const ways = screen.getByRole('group', { name: 'What each way does' })
  expect(screen.getByLabelText('How it runs')).toHaveAttribute('aria-describedby', ways.id)
  for (const said of ['Works with KOLONİ’s tools', decides, sees]) expect(ways).toHaveTextContent(said)
  expect(within(ways).getByText(/\(chosen\)$/)).toHaveTextContent(/^One session per agent/)
  await userEvent.selectOptions(screen.getByLabelText('How it runs'), 'native')
  expect(within(ways).getByText(/\(chosen\)$/)).toHaveTextContent('Native (chosen)')
})

test('a Qoder provider from before says why it stays off and can only be deleted; none is offered', async () => {
  const h = handlers()
  const why = 'Qoder is no longer supported (0.1.8): KOLONİ does not run it any more.'
  const qoder = provider({ id: 'p4', name: 'Qoder', kind: 'qoder_cli', base_url: null, enabled: false, off_why: why })
  render(<ModelsPage providers={[qoder, provider({})]} {...h} />)
  expect(screen.getByRole('switch', { name: 'Qoder on' })).toBeDisabled()
  expect(screen.getByRole('region', { name: 'Qoder' })).toHaveTextContent(why)
  await open('Qoder')
  expect(screen.getByRole('note')).toHaveTextContent(why)
  expect(screen.queryByLabelText('Path to the command')).not.toBeInTheDocument()
  expect(screen.getAllByRole('switch', { name: 'Qoder on' }).every(one => (one as HTMLInputElement).disabled)).toBe(
    true,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Delete provider' }))
  expect(h.onDelete).toHaveBeenCalledWith('p4')
  await userEvent.click(screen.getByRole('button', { name: /Add a provider/ }))
  await userEvent.click(screen.getByRole('button', { name: /^Another service/ }))
  expect(screen.queryByRole('option', { name: /Qoder/ })).not.toBeInTheDocument()
})

test('Codex runs the ways it safely can: a session, or Native (0.1.10: one run per model step is cut)', async () => {
  const h = handlers()
  const codex = provider({ id: 'p5', name: 'Codex', kind: 'codex_cli', base_url: null, mode: null })
  render(<ModelsPage providers={[codex, provider({})]} {...h} />)
  await open('Codex', 'Connection')
  // A session since 7 Nov 2026 and its default since its live test, said plainly: its patch tool stays, and is refused.
  expect(screen.getByText(/KOLONİ refuses every patch it asks to make/)).toBeInTheDocument()
  expect(screen.getByLabelText('How it runs')).toHaveValue('session')
  const session = screen.getByRole('option', { name: "One session per agent, with KOLONİ's tools" })
  expect(session).toHaveValue('session')
  expect(screen.queryByRole('option', { name: /One run per model step/ })).not.toBeInTheDocument()
  expect(screen.getByRole('option', { name: /^Native/ }).closest('optgroup')).toBeNull()
})

test('a Codex saved step by step shows, and is saved, as a session', async () => {
  const h = handlers()
  const step = provider({ id: 'p7', name: 'Codex steps', kind: 'codex_cli', base_url: null, mode: 'step' })
  render(<ModelsPage providers={[step, provider({})]} {...h} />)
  expect(screen.getByRole('region', { name: 'Codex steps' })).not.toHaveTextContent('Experimental')
  await open('Codex steps', 'Connection')
  expect(screen.getByLabelText('How it runs')).toHaveValue('session')
  await userEvent.type(screen.getByLabelText('Path to the command'), 'x')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(h.onSave).toHaveBeenCalledWith('p7', expect.objectContaining({ mode: 'session' }))
})

test('agy, already set up, keeps its frame tagged Experimental; a Native Copilot has no such tag', () => {
  const agy = provider({ id: 'p6', name: 'agy', kind: 'agy_cli', base_url: null, mode: 'reads' })
  const codex = provider({ id: 'p8', name: 'Codex', kind: 'codex_cli', base_url: null, mode: 'session' })
  const native = provider({ id: 'p9', name: 'Copilot native', kind: 'copilot_cli', base_url: null, mode: 'native' })
  const claude = provider({ id: 'p10', name: 'Claude native', kind: 'claude_cli', base_url: null, mode: 'native' })
  render(<ModelsPage providers={[provider({}), agy, codex, native, claude]} {...handlers()} />)
  const card = (name: string) => screen.getByRole('region', { name })
  expect(card('agy')).toHaveTextContent('Experimental')
  expect(card('Copilot native')).not.toHaveTextContent('Experimental')
  expect(card('Claude native')).not.toHaveTextContent('Experimental')
  expect(card('Codex')).not.toHaveTextContent('Experimental')
  expect(card('Local')).not.toHaveTextContent('Experimental')
})

test('Copilot’s Native is always in How it runs, a usual and recommended way; a saved one keeps its own', async () => {
  const copilot = provider({ id: 'p5', name: 'Copilot', kind: 'copilot_cli', base_url: null, mode: 'session' })
  render(<ModelsPage providers={[copilot, provider({})]} {...handlers()} />)
  await open('Copilot', 'Connection')
  expect(screen.getByLabelText('How it runs')).toHaveValue('session')
  expect(screen.getByRole('option', { name: /^Native: .*\(recommended\)/ }).closest('optgroup')).toBeNull()
})

test('Codex can run natively, on its own sandbox and review: the page says plainly what KOLONİ does not see first', async () => {
  const h = handlers()
  const codex = provider({ id: 'p5', name: 'Codex', kind: 'codex_cli', base_url: null, mode: 'session' })
  render(<ModelsPage providers={[codex, provider({})]} {...h} />)
  await open('Codex', 'Connection')
  expect(screen.getByLabelText('How it runs')).toHaveValue('session')
  await userEvent.selectOptions(screen.getByLabelText('How it runs'), 'native')
  const warning = screen.getByRole('group', { name: 'What each way does' })
  // (0.2.1; before, since slice 89a, it asked KOLONİ before each command and patch at any level.)
  expect(warning).toHaveTextContent('KOLONİ sees a step only after it ran')
  expect(warning).toHaveTextContent('no wall')
  expect(warning).toHaveTextContent('no sandbox and no review, but Codex asks KOLONİ before its commands')
  expect(warning).toHaveTextContent('may run unasked')
  expect(warning).not.toHaveTextContent('at any permission level')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(h.onSave).toHaveBeenCalledWith('p5', expect.objectContaining({ mode: 'native' }))
})

/**
 * The Models page on the store, with a server that answers each save when the test says (the add's came late on CI,
 * 28a) - with an error's words, or by taking what it was sent.
 */
async function onSlowServer() {
  const old = { name: 'old', note: null, tier: null, agents: true }
  const server = {
    held: provider({ for_agents: true, models: [old] }),
    sent: [] as [string, unknown][],
    answers: [] as ((failed?: string) => void)[],
  }
  const patch = vi.spyOn(client, 'patch').mockImplementation(async (path, body) => {
    server.sent.push([path, body])
    const failed = await new Promise<string | undefined>(go => server.answers.push(go))
    if (failed) throw new Error(failed)
    const one = body as Provider['models'][number]
    const models = path.endsWith('/model')
      ? server.held.models.map(m => (m.name === one.name ? { ...m, ...one } : m))
      : [...server.held.models, ...(body as { changed: Provider['models'] }).changed]
    server.held = { ...server.held, models, updated_at: `t${server.sent.length}` }
    return server.held as never
  })
  const get = vi
    .spyOn(client, 'get')
    .mockImplementation(path =>
      path === '/providers' ? Promise.resolve([server.held] as never) : new Promise(() => {}),
    )
  onTestFinished(() => {
    patch.mockRestore()
    get.mockRestore()
  })
  useApp.setState({ providers: [server.held] })
  function Live() {
    return (
      <ModelsPage
        providers={useApp(state => state.providers)}
        {...handlers()}
        onSave={useApp.getState().saveProvider}
        onModel={useApp.getState().saveModel}
      />
    )
  }
  render(<Live />)
  return server
}

test('a model added and one of the others changed at once: the second save waits for the first’s answer, and neither is lost', async () => {
  const server = await onSlowServer()
  await open('Local')
  await userEvent.click(screen.getByRole('button', { name: 'Add a model' }))
  await userEvent.type(screen.getByLabelText('New model’s name'), 'fresh{Enter}')
  await userEvent.selectOptions(screen.getByLabelText('Tier of old'), 'fast')
  expect(server.sent).toEqual([['/providers/p1', { changed: [{ name: 'fresh' }] }]])
  // (shown as chosen while it waits)
  expect(screen.getByLabelText('Tier of old')).toHaveValue('fast')
  server.answers[0]()
  // The change is of its own model alone: the list it is of is not sent again.
  await waitFor(() => expect(server.sent).toHaveLength(2))
  expect(server.sent[1]).toEqual(['/providers/p1/model', { name: 'old', tier: 'fast' }])
  expect(screen.getByLabelText('Tier of old')).toHaveValue('fast')
  server.answers[1]()
  expect(await screen.findByLabelText('Tier of fresh')).toHaveValue('')
  await waitFor(() =>
    expect(server.held.models.map(m => [m.name, m.tier ?? null])).toEqual([
      ['old', 'fast'],
      ['fresh', null],
    ]),
  )
  expect(screen.getByLabelText('Tier of old')).toHaveValue('fast')
})

test('an add that failed says why, its name there to add again; a change beside it is saved', async () => {
  const server = await onSlowServer()
  await open('Local')
  await userEvent.click(screen.getByRole('button', { name: 'Add a model' }))
  await userEvent.type(screen.getByLabelText('New model’s name'), 'fresh{Enter}')
  await userEvent.selectOptions(screen.getByLabelText('Tier of old'), 'fast')
  server.answers[0]('The server is busy.')
  expect(await screen.findByText('The server is busy.')).toBeInTheDocument()
  expect(screen.getByLabelText('New model’s name')).toHaveValue('fresh')
  await waitFor(() => expect(server.sent).toHaveLength(2))
  server.answers[1]()
  await waitFor(() => expect(server.held.models).toEqual([expect.objectContaining({ name: 'old', tier: 'fast' })]))
  expect(screen.getByLabelText('Tier of old')).toHaveValue('fast')
})
