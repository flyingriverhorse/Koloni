import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Provider } from '../api/types'
import { ModelsPage } from './ModelsPage'

const local: Provider = {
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
}
const agy = (mode: Provider['mode']): Provider => ({
  ...local,
  id: 'p2',
  name: 'agy',
  kind: 'agy_cli',
  base_url: null,
  mode,
  position: 1,
})

const handlers = () => ({
  onCreate: vi.fn().mockResolvedValue(undefined),
  onSave: vi.fn().mockResolvedValue(undefined),
  onDelete: vi.fn().mockResolvedValue(undefined),
  onTest: vi.fn().mockResolvedValue({ ok: true, model_id: 'agy default', tools_supported: true, error: null }),
})

test('agy is listed under Experimental, and picking it says Google’s terms', async () => {
  render(<ModelsPage providers={[local]} {...handlers()} />)
  await userEvent.click(screen.getByRole('button', { name: /Add a provider/ }))
  await userEvent.click(screen.getByRole('button', { name: /^Another service/ }))
  const offered = screen.getByRole('option', { name: 'agy (CLI)' })
  expect(offered.closest('optgroup')).toHaveAttribute('label', 'Experimental')
  await userEvent.selectOptions(screen.getByLabelText('Kind'), offered)
  expect(screen.getByText(/Google’s terms forbid using Antigravity/)).toBeInTheDocument()
})

const ways = () =>
  within(screen.getByLabelText('How it runs'))
    .getAllByRole('option')
    .map(o => o.textContent)
const SESSION = "One session per agent, with KOLONİ's tools (recommended)"
const NATIVE = 'Native: its own tools, in the project'
const READS = 'Reads with its own tools; started without leave to write or run'

const connectionOf = async (provider: Provider, h = handlers()) => {
  render(<ModelsPage providers={[local, provider]} {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Settings of agy' }))
  await userEvent.click(screen.getByRole('tab', { name: 'Connection' }))
  return h
}

test('agy is added by its command’s name and runs as a session unless native is chosen', async () => {
  const h = handlers()
  render(<ModelsPage providers={[local]} {...h} />)
  await userEvent.click(screen.getByRole('button', { name: /Add a provider/ }))
  await userEvent.click(screen.getByRole('button', { name: /^Another service/ }))
  await userEvent.type(screen.getByLabelText('Name'), 'agy')
  await userEvent.selectOptions(screen.getByLabelText('Kind'), await screen.findByRole('option', { name: 'agy (CLI)' }))
  expect(screen.getByLabelText('Path to the command')).toHaveAttribute(
    'placeholder',
    'Leave empty to find "agy" on PATH',
  )
  expect(screen.queryByLabelText('Address')).not.toBeInTheDocument()

  expect(ways()).toEqual([SESSION, NATIVE])
  expect(screen.getByLabelText('How it runs')).toHaveValue('session')
  // the two ways side by side, as every other CLI's
  const each = screen.getByRole('group', { name: 'What each way does' })
  expect(each).toHaveTextContent(/One session per agent \(chosen\)/)
  expect(each).toHaveTextContent(/agy’s own check decides .* its file tools are outside the sandbox/)

  await userEvent.click(screen.getByRole('button', { name: 'Add provider' }))
  expect(h.onCreate).toHaveBeenCalledWith({
    name: 'agy',
    kind: 'agy_cli',
    default_model: '',
    executable: '',
    mode: 'session',
    for_agents: true,
  })
})

test.each(['reads', null] as const)(
  'an agy saved to read only (%s) keeps that way, and can be given another',
  async mode => {
    await connectionOf(agy(mode))
    expect(ways()).toEqual([READS, SESSION, NATIVE])
    expect(screen.getByLabelText('How it runs')).toHaveValue('reads')
    const note = screen.getByRole('note')
    expect(note).toHaveTextContent(/agy itself refuses to write a file or run a command/)
    expect(note).toHaveTextContent(/permission rules in your own agy settings can allow more/)
    expect(screen.queryByText(/Its own tools are switched off/)).not.toBeInTheDocument()
    // it runs in neither of the two ways compared
    expect(screen.getByRole('group', { name: 'What each way does' })).not.toHaveTextContent(/\(chosen\)/)
  },
)

test('native agy says that its own check decides, and has a level new chats start at', async () => {
  const h = await connectionOf(agy('native'))
  expect(ways()).toEqual([SESSION, NATIVE])
  expect(screen.getByLabelText('New chats start at')).toBeInTheDocument()
  const note = screen.getByRole('note')
  expect(note).toHaveTextContent(/in a home of KOLONİ's, so your own agy settings, hooks and MCP servers stay out/)
  expect(note).toHaveTextContent(/No card asks you/)
  expect(note).toHaveTextContent(/A sub-agent works in a copy of the project of its own/)
  expect(note).not.toHaveTextContent(/dangerously/)
  await userEvent.selectOptions(screen.getByLabelText('How it runs'), 'session')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(h.onSave).toHaveBeenCalledWith('p2', { name: 'agy', default_model: '', executable: '', mode: 'session' })
})

test('a check of agy only says the command was found', async () => {
  const h = handlers()
  render(<ModelsPage providers={[local, agy('reads')]} {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Settings of agy' }))
  await userEvent.click(screen.getByRole('tab', { name: 'Connection' }))
  await userEvent.click(screen.getByRole('button', { name: 'Test' }))
  expect(await screen.findByText(/The agy command was found\. It was not run/)).toBeInTheDocument()
  expect(screen.getByText(/One short run of the CLI, reading only/)).toBeInTheDocument()
})

test.each([true, false])('agy’s card says Google’s terms forbid it, on or off (enabled: %s)', enabled => {
  render(<ModelsPage providers={[local, { ...agy('reads'), enabled }]} {...handlers()} />)
  expect(document.getElementById('provider-p2')).toHaveTextContent(
    'Google’s terms forbid using Antigravity through another app; your Google account may be suspended.',
  )
  expect(document.getElementById('provider-p1')).not.toHaveTextContent('Antigravity')
})
