import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { FirstRun, Health, Provider } from '../api/types'
import { leadOn } from '../models/ModelPicker'
import { useApp } from '../state/store'
import { FirstSteps } from './FirstSteps'

type State = Health['state']
const reads = (state: State, over: Partial<Health> = {}) =>
  ({ state, error: null, provider_id: 'p-cli', provider_name: 'Claude Code', ...over }) as Health
const local = reads('down', { provider_id: 'p-local', provider_name: 'Local', error: 'model server unreachable: x' })
const provider = (id: string, name: string, over: Partial<Provider> = {}) =>
  ({ id, name, kind: 'claude_cli', base_url: '', models: [], ...over }) as unknown as Provider
const stands = (id: string, name: string, state: State, terminal: boolean | null = null) => ({
  id,
  name,
  kind: 'claude_cli',
  state,
  sign_in: terminal === null ? null : { command: 'claude auth login', cmd: null, terminal },
})
const told = (providers: FirstRun['providers'], over: Partial<FirstRun> = {}): FirstRun => ({
  providers,
  only_seeded: false,
  make_in: 'C:\\Users\\me\\Documents',
  ...over,
})
const READY = reads('ready')
const CHAT = { provider_id: null, model_id: null }

const steps = (over: Partial<Parameters<typeof FirstSteps>[0]> = {}) => {
  const props = {
    health: READY,
    told: told([stands('p-cli', 'Claude Code', 'ready')]),
    project: false,
    folder: null,
    empty: false,
    answered: false,
    turn: false,
    again: false,
    pinned: false,
    on: leadOn([provider('p-cli', 'Claude Code')], CHAT, null),
    onPickModel: vi.fn(),
    onModels: vi.fn(),
    onHave: vi.fn(),
    onUse: vi.fn(async () => {}),
    onLook: vi.fn(async () => {}),
    onSignIn: vi.fn(async () => {}),
    onBrowse: vi.fn(),
    onOpenFolder: vi.fn(async () => {}),
    onNewFolder: vi.fn(async () => {}),
    onSample: vi.fn(),
    onHidden: vi.fn(),
    onSaysProvider: vi.fn(),
    ...over,
  }
  render(<FirstSteps {...props} />)
  return props
}
const button = (name: string | RegExp) => screen.getByRole('button', { name })
const first = () => screen.getAllByRole('listitem')[0]

test('a ready CLI is said with its model and what pays for it; Change picks a model, the other asks the one question', async () => {
  const { onHave, onPickModel } = steps({
    health: reads('ready', { model_id: 'claude default' }),
    on: leadOn([provider('p-cli', 'Claude Code')], CHAT, null),
  })
  expect(first()).toHaveTextContent(
    'Done: Claude Code is ready. New chats run on its own default model, with your own plan. Change' +
      'A strong model uses a small plan up faster. Use something else',
  )
  expect(screen.getByText('Where should the work happen?').closest('li')).toHaveAttribute('aria-current', 'step')
  await userEvent.click(button('Change'))
  expect(onPickModel).toHaveBeenCalled()
  await userEvent.click(button('Use something else'))
  // One thing at a time: the next step waits, and is there again once the way is chosen.
  expect(screen.getByText('What do you already have?')).toBeInTheDocument()
  expect(screen.queryByText('Where should the work happen?')).toBeNull()
  await userEvent.click(button(/^An API key/))
  expect(onHave).toHaveBeenCalledWith('key')
  expect(screen.getByText('Where should the work happen?')).toBeInTheDocument()
})

test.each<[string, Partial<Provider>, string | null, string | null, string]>([
  ['the list’s strongest', { strong_lead: true, own_default: 'marked' }, null, null, 'fable'],
  ['a name in the CLI’s settings before its marked one', { models: [], own_default: 'marked' }, 'mine', null, 'mine'],
  ['the chat’s own pick before all', { default_model: 'sonnet' }, null, 'haiku', 'haiku'],
])('the model named is %s', (_, over, health, model, said) => {
  const models = [
    { name: 'sonnet', tier: 'balanced' as const, agents: true },
    { name: 'fable', tier: 'strongest' as const, agents: true },
  ]
  steps({
    health: reads('ready', { model_id: health }),
    on: leadOn(
      [provider('p-cli', 'Claude Code', { models, ...over })],
      { ...CHAT, provider_id: 'p-cli', model_id: model },
      null,
    ),
  })
  expect(first()).toHaveTextContent(`run on ${said}, with your own plan`)
})

test.each<[string, Parameters<typeof leadOn>[1], Parameters<typeof leadOn>[2]]>([
  ['Settings’ for new chats', { provider_id: 'p-codex', model_id: 'astra' }, null],
  [
    'the Orchestrator’s role’s own',
    { provider_id: 'p-cli', model_id: 'opus' },
    { provider_id: 'p-codex', model_id: 'astra' },
  ],
])('the model named is %s, and whose it is', (_, start, lead) => {
  const both = [provider('p-cli', 'Claude Code'), provider('p-codex', 'Codex', { kind: 'codex_cli' })]
  steps({ health: reads('ready', { model_id: 'mine' }), on: leadOn(both, start, lead) })
  expect(first()).toHaveTextContent('Claude Code is ready. New chats run on astra (Codex), with your own plan.')
})

test('a CLI that nobody has named a model of is asked for it, and said without one until then', () => {
  const availability = vi.fn(async () => ({}) as never)
  useApp.setState({ health: READY, availability, loadProviders: vi.fn(async () => {}) })
  const codex = provider('p-cli', 'Codex', { kind: 'codex_cli' })
  steps({ health: reads('ready', { model_id: 'codex default' }), on: leadOn([codex], CHAT, null) })
  expect(availability).toHaveBeenCalledWith('p-cli')
  expect(first()).toHaveTextContent('New chats run on its own default model, with your own plan.')
})

test('a signed-out CLI does not tick: its terminal is offered, and its command once that was pressed', async () => {
  const { onSignIn } = steps({
    health: reads('signed_out'),
    told: told([stands('p-cli', 'Claude Code', 'signed_out', true)]),
  })
  expect(first()).toHaveAttribute('aria-current', 'step')
  expect(first()).toHaveTextContent('To do: Claude Code is installed, but not signed in.')
  expect(screen.queryByText('claude auth login')).toBeNull()
  await userEvent.click(button('Open a terminal to sign in'))
  expect(onSignIn).toHaveBeenCalledWith('p-cli')
  expect(await screen.findByText('claude auth login')).toBeInTheDocument()
})

test('where no terminal can be opened, the command stands there to copy', () => {
  steps({ health: reads('signed_out'), told: told([stands('p-cli', 'Claude Code', 'signed_out', false)]) })
  expect(screen.queryByRole('button', { name: 'Open a terminal to sign in' })).toBeNull()
  expect(screen.getByText('claude auth login')).toBeInTheDocument()
  expect(button(/^Copy/)).toBeInTheDocument()
})

test('where Command Prompt needs another command than PowerShell, each says which it is for', () => {
  const claude = stands('p-cli', 'Claude Code', 'signed_out', false)
  const sign_in = {
    command: "& 'C:\\a b\\claude.exe' auth login",
    cmd: '"C:\\a b\\claude.exe" auth login',
    terminal: false,
  }
  steps({ health: reads('signed_out'), told: told([{ ...claude, sign_in }]) })
  expect(first()).toHaveTextContent(`PowerShell${sign_in.command}`)
  expect(first()).toHaveTextContent(`Command Prompt${sign_in.cmd}`)
  expect(button('Copy the Command Prompt command')).toBeInTheDocument()
})

test('a terminal that is refused says why beside the button, which can be pressed again', async () => {
  steps({
    health: reads('signed_out'),
    told: told([stands('p-cli', 'Claude Code', 'signed_out', true)]),
    onSignIn: vi.fn(async () => Promise.reject({ detail: 'no terminal here' })),
  })
  await userEvent.click(button('Open a terminal to sign in'))
  expect(await screen.findByRole('alert')).toHaveTextContent('no terminal here')
  expect(button('Open a terminal to sign in')).toBeEnabled()
})

test('on a fresh install the CLIs that are signed out stand there themselves, not the server KOLONİ put there', () => {
  steps({
    health: local,
    told: told(
      [
        stands('p-local', 'Local', 'down'),
        stands('p-cli', 'Claude Code', 'signed_out', true),
        stands('p-codex', 'Codex', 'signed_out', true),
      ],
      { only_seeded: true },
    ),
  })
  expect(first()).toHaveTextContent('Claude Code is installed, but not signed in.')
  expect(first()).toHaveTextContent('Codex is installed, but not signed in.')
  expect(first()).not.toHaveTextContent('Local')
  expect(screen.getAllByRole('button', { name: 'Use something else' })).toHaveLength(1)
})

test('nothing there but the server KOLONİ put there: the question alone, and nothing of that server', () => {
  steps({ health: local, told: told([stands('p-local', 'Local', 'down')], { only_seeded: true }) })
  expect(first()).toHaveTextContent('What do you already have?')
  expect(first()).not.toHaveTextContent('Local')
})

test('a CLI there whose sign-in cannot be told leads to where it is made the default', async () => {
  const { onModels } = steps({
    health: local,
    told: told([stands('p-local', 'Local', 'down'), stands('p-agy', 'agy', 'unknown')], { only_seeded: true }),
  })
  expect(first()).toHaveTextContent('To do: agy is installed. Whether it is signed in could not be checked.')
  await userEvent.click(button('Open its settings'))
  expect(onModels).toHaveBeenCalledWith('setup:p-agy')
})

test.each<[State, string]>([
  ['not_installed', 'Claude Code is not installed on this computer.'],
  ['unknown', 'Whether it is signed in could not be checked'],
  ['down', "Claude Code can't be used yet: the key was refused"],
])('%s says why, and is not ticked', (state, why) => {
  steps({
    health: reads(state, { error: 'the key was refused' }),
    told: told([stands('p-cli', 'Claude Code', state)]),
  })
  expect(first()).toHaveTextContent(/^To do: /)
  expect(first()).toHaveTextContent(why)
})

test('the way out offers only another provider that is ready', async () => {
  const { onUse } = steps({
    health: local,
    told: told([
      stands('p-local', 'Local', 'down'),
      stands('p-out', 'Codex', 'signed_out', true),
      stands('p-cli', 'Claude Code', 'ready'),
    ]),
  })
  await userEvent.click(button('Use something else'))
  expect(screen.queryByRole('button', { name: /Use (Codex|Local)/ })).toBeNull()
  await userEvent.click(button('Use Claude Code for new chats'))
  expect(onUse).toHaveBeenCalledWith('p-cli')
})

test('a new folder is made by its name alone, and where is written before the press', async () => {
  const { onNewFolder } = steps()
  await userEvent.click(button('Make me an empty one'))
  await userEvent.type(screen.getByLabelText('Name of the new folder'), 'shop')
  expect(screen.getByText('C:\\Users\\me\\Documents\\shop')).toBeInTheDocument()
  expect(onNewFolder).not.toHaveBeenCalled()
  await userEvent.click(button('Make it'))
  expect(onNewFolder).toHaveBeenCalledWith('shop')
})

test('a sample goes to the message box; an empty folder has others', async () => {
  const { onSample } = steps({ project: true, folder: 'D:\\work\\shop' })
  expect(screen.getByText('D:\\work\\shop')).toHaveAttribute('title', 'D:\\work\\shop')
  await userEvent.click(button('Explain this project to me in plain words'))
  expect(onSample).toHaveBeenCalledWith('Explain this project to me in plain words')
})

test('in an empty folder nothing asks to explain what is not there', () => {
  steps({ project: true, folder: 'D:\\work\\new', empty: true })
  expect(screen.queryByRole('button', { name: /Explain this project/ })).toBeNull()
  expect(button(/^Make a small web page/)).toBeInTheDocument()
})
