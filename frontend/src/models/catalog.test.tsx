import { useState } from 'react'
import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Availability, Provider } from '../api/types'
import { ModelsPage } from './ModelsPage'

// Slice 40: the team guide filled from the catalogue, a mark beside each model, and what to
// run when a CLI is missing or signed out.
const codex: Provider = {
  id: 'c1',
  name: 'Codex',
  kind: 'codex_cli',
  base_url: null,
  default_model: null,
  executable: null,
  mode: 'step',
  options: null,
  for_agents: true,
  note: null,
  models: [{ name: 'my-model', note: 'mine', tier: 'fast', agents: true }],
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
const told = (over: Partial<Availability> = {}): Availability => ({
  installed: true,
  install: null,
  signed_in: true,
  sign_in: null,
  models: [],
  ...over,
})

function open(availability: Availability | null, fill = vi.fn(), provider: Provider = codex) {
  const h = {
    onCreate: vi.fn().mockResolvedValue(undefined),
    onSave: vi.fn().mockResolvedValue(undefined),
    onModel: vi.fn().mockResolvedValue(undefined),
    onDelete: vi.fn().mockResolvedValue(undefined),
    onTest: vi.fn(),
    onFill: fill,
    onAvailability: availability
      ? vi.fn().mockResolvedValue(availability)
      : vi.fn().mockRejectedValue(new Error('no answer')),
  }
  render(<ModelsPage providers={[provider]} picked={provider.id} {...h} />)
  return h
}

test('Fill from the catalogue puts the proposal in the list unsaved, says what was left out, and its Save keeps it', async () => {
  const fill = vi.fn().mockResolvedValue({
    models: [
      { name: 'my-model', note: 'mine', tier: 'fast' },
      { name: 'gpt-6-astra', note: 'Most capable', tier: 'strongest' },
    ],
    left_out: 2,
  })
  const h = open(told(), fill)
  await userEvent.click(screen.getByRole('button', { name: 'Fill from the catalogue' }))
  expect(fill).toHaveBeenCalledWith('c1')
  // (shown beside alone: its frame keeps the saved list)
  expect(within(screen.getByRole('region', { name: 'Codex' })).queryByText('gpt-6-astra')).toBeNull()
  expect(screen.getByLabelText('Tier of gpt-6-astra')).toHaveValue('strongest')
  expect(screen.getByText(/not saved yet/)).toHaveTextContent('2 left out')
  // A change made to a proposal waits for it: nothing is saved before its own Save.
  await userEvent.selectOptions(screen.getByLabelText('Tier of gpt-6-astra'), 'balanced')
  expect(h.onSave).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Save these models' }))
  // (a model added joins the provider's way: agents may use its others)
  expect(h.onSave).toHaveBeenCalledWith('c1', {
    changed: [{ name: 'gpt-6-astra', note: 'Most capable', tier: 'balanced' }],
    removed: [],
  })
  expect(await screen.findByText('The proposed models are saved.')).toBeInTheDocument()
  expect(screen.queryByText(/not saved yet/)).not.toBeInTheDocument()
})

test('a proposal’s Save says only what is new in it: a blank filled, a model taken off, one closed to agents elsewhere', async () => {
  const listed = {
    ...codex,
    models: [
      { name: 'my-model', note: 'mine', tier: null, agents: true },
      { name: 'old', note: null, tier: 'fast' as const, agents: false },
      { name: 'same', note: null, tier: 'fast' as const, agents: true },
    ],
  }
  const fill = vi.fn().mockResolvedValue({
    models: [
      { name: 'my-model', note: 'mine', tier: 'fast', agents: true },
      { name: 'old', note: null, tier: 'fast', agents: false },
      { name: 'same', note: null, tier: 'fast', agents: true },
      // (added in another window since this one was read, and closed to agents there)
      { name: 'elsewhere', note: null, tier: 'balanced', agents: false },
    ],
    left_out: 0,
  })
  const h = open(told(), fill, listed)
  await userEvent.click(screen.getByRole('button', { name: 'Fill from the catalogue' }))
  await userEvent.click(screen.getByRole('button', { name: 'Remove old' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save these models' }))
  expect(h.onSave).toHaveBeenCalledWith('c1', {
    changed: [
      { name: 'my-model', tier: 'fast' },
      { name: 'elsewhere', tier: 'balanced', agents: false },
    ],
    removed: ['old'],
  })
})

/** A model's cell in its provider's frame. */
const cell = (name: string) =>
  within(screen.getByRole('region', { name: 'Codex' }))
    .getByRole('button', { name })
    .closest('li')!

test('on each model’s cell: usable, or not usable with its why', async () => {
  open(
    told({
      models: [
        { name: 'my-model', state: 'unusable', why: 'not offered by the provider now', retired: false, hidden: false },
        { name: 'other', state: 'usable', why: null, retired: true, hidden: false },
      ],
    }),
    vi.fn(),
    { ...codex, models: [...codex.models, { name: 'other', note: null, tier: null, agents: true }] },
  )
  await waitFor(() => expect(cell('my-model')).toHaveTextContent('not offered now'))
  // models.dev says it is being retired: marked, and still in the list
  expect(cell('other')).toHaveTextContent('usable, being retired')
  await userEvent.click(within(cell('other')).getByRole('button', { name: 'other' }))
  expect(screen.getByRole('complementary')).toHaveTextContent('Usable now. The Orchestrator may pick it.')
  expect(screen.getByRole('complementary')).toHaveTextContent('Being retired: models.dev says so.')
})

test('a model not known to be usable is marked so, with why', async () => {
  open(
    told({
      models: [
        {
          name: 'my-model',
          state: 'unknown',
          why: 'the provider does not list its models',
          retired: false,
          hidden: false,
        },
      ],
    }),
  )
  await waitFor(() => expect(cell('my-model')).toHaveTextContent('not checked yet'))
  await userEvent.click(within(cell('my-model')).getByRole('button', { name: 'my-model' }))
  expect(screen.getByRole('complementary')).toHaveTextContent('Not checked yet: the provider does not list its models.')
})

test('a CLI that is not installed: its install command to copy and its docs; Check reads it again', async () => {
  const h = open(
    told({
      installed: false,
      signed_in: null,
      install: { command: 'npm install -g @openai/codex', docs: 'https://github.com/openai/codex' },
      models: [{ name: 'my-model', state: 'unusable', why: 'not installed', retired: false, hidden: false }],
    }),
  )
  // (what to run is beside the provider's connection; Check is under its models)
  await userEvent.click(screen.getByRole('tab', { name: 'Connection' }))
  await waitFor(() => expect(setup()).toHaveTextContent('Not installed'))
  expect(setup()).toHaveTextContent('Setup0 of 2 done · 1 not known')
  expect(setup()).toHaveTextContent('npm install -g @openai/codex')
  expect(setup()).toHaveTextContent('then press Check again. Still not found? Give its full path above.')
  // (Its sign-in was not asked: not known, not missing.)
  expect(setup()).toHaveTextContent('Not known if signed inlooked at once it is installed')
  expect(screen.getByRole('link', { name: 'Install docs' })).toHaveAttribute('href', 'https://github.com/openai/codex')
  const copied = vi.fn().mockResolvedValue(undefined)
  vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText: copied } })
  await userEvent.click(screen.getByRole('button', { name: 'Copy the command' }))
  expect(copied).toHaveBeenCalledWith('npm install -g @openai/codex')
  await userEvent.click(screen.getByRole('tab', { name: 'Models' }))
  await userEvent.click(screen.getByRole('button', { name: 'Check' }))
  expect(h.onAvailability).toHaveBeenCalledTimes(2)
})

/** The box on Connection that says what a CLI still needs. */
const setup = () => screen.getByRole('region', { name: 'Setup' })
const onConnection = () => userEvent.click(screen.getByRole('tab', { name: 'Connection' }))

test('Setup: a CLI that is not signed in stands open at its sign-in command, what is done is one line', async () => {
  open(
    told({
      signed_in: false,
      sign_in: { command: 'codex login', docs: 'https://learn.chatgpt.com/docs/auth' },
      models: [{ name: 'my-model', state: 'unusable', why: 'not signed in', retired: false, hidden: false }],
    }),
  )
  await onConnection()
  await waitFor(() => expect(setup()).toHaveTextContent('Setup1 of 2 done'))
  const [installed, signIn] = within(setup()).getAllByRole('listitem')
  expect(installed).toHaveTextContent(/^✓Installedthe codex command$/)
  expect(signIn).toHaveTextContent('!Not signed inRun this in your own terminal: it opens your browser to sign in.')
  expect(signIn).toHaveTextContent('codex login')
  expect(within(signIn).getByRole('link', { name: 'Sign-in docs' })).toHaveAttribute(
    'href',
    'https://learn.chatgpt.com/docs/auth',
  )
  expect(setup()).toHaveTextContent('KOLONİ never runs these itself.')
})

test('Setup: all done is one line, which opens on the steps', async () => {
  open(told({ plan: 'pro' }))
  await onConnection()
  const ready = await screen.findByRole('button', { name: 'Ready' })
  expect(ready).toHaveAttribute('aria-expanded', 'false')
  expect(within(setup()).queryByRole('listitem')).toBeNull()
  await userEvent.click(ready)
  expect(ready).toHaveAttribute('aria-expanded', 'true')
  expect(
    within(setup())
      .getAllByRole('listitem')
      .map(row => row.textContent),
  ).toEqual(['✓Installedthe codex command', '✓Signed inyour own sign-in · pro'])
  await userEvent.click(ready)
  expect(within(setup()).queryByRole('listitem')).toBeNull()
})

test('Setup: what could not be read is not known - nothing is said to be missing', async () => {
  open(null)
  await onConnection()
  await waitFor(() => expect(within(setup()).getByRole('status')).toHaveTextContent('not known yet'))
  expect(setup()).toHaveTextContent('?Not known if installed?Not known if signed in')
  expect(screen.getByRole('button', { name: 'Check again' })).toBeInTheDocument()
})

const ADDED: Provider = { ...codex, id: 'c9', name: 'Codex 2' }

/** The page with nothing on it, as the store keeps it: what is added is on the list once `onCreate` is done. */
function Adding({
  onAvailability,
  added = ADDED,
}: {
  onAvailability: (id: string) => Promise<Availability>
  added?: Provider
}) {
  const [providers, setProviders] = useState<Provider[]>([])
  return (
    <ModelsPage
      providers={providers}
      onCreate={async () => {
        setProviders([added])
        return added.id
      }}
      onSave={vi.fn()}
      onDelete={vi.fn()}
      onTest={vi.fn()}
      onAvailability={onAvailability}
    />
  )
}

test('Setup: while a CLI is added it says what comes next; added, its window goes on at its Setup, read at once', async () => {
  const onAvailability = vi.fn().mockResolvedValue(told({ signed_in: false }))
  render(<Adding onAvailability={onAvailability} />)
  await userEvent.click(screen.getByRole('button', { name: /Add a provider/ }))
  await userEvent.click(screen.getByRole('button', { name: /^Another service/ }))
  expect(screen.queryByRole('region', { name: 'Setup' })).toBeNull() // (a server: not a CLI)
  await userEvent.selectOptions(screen.getByLabelText('Kind'), 'codex_cli')
  expect(setup().textContent).toBe('Next: once you add it, KOLONİ shows here what is still to install or sign in to.')
  await userEvent.type(screen.getByLabelText('Name'), 'Codex 2')
  await userEvent.click(screen.getByRole('button', { name: 'Add provider' }))
  expect(await screen.findByRole('complementary', { name: 'Codex 2' })).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'Connection' })).toHaveAttribute('aria-selected', 'true')
  expect(setup()).toHaveFocus()
  expect(await screen.findByText('Not signed in')).toBeInTheDocument()
  expect(onAvailability).toHaveBeenCalledWith('c9')
})

test('a server added leaves the form: its frame stands on the page', async () => {
  const added: Provider = { ...ADDED, kind: 'openai_compat', base_url: 'http://127.0.0.1:8080/v1', mode: null }
  render(<Adding added={added} onAvailability={vi.fn().mockResolvedValue(told({ installed: null }))} />)
  await userEvent.click(screen.getByRole('button', { name: /Add a provider/ }))
  await userEvent.click(screen.getByRole('button', { name: /^Another service/ }))
  await userEvent.type(screen.getByLabelText('Name'), 'Codex 2')
  await userEvent.click(screen.getByRole('button', { name: 'Add provider' }))
  expect(await screen.findByRole('region', { name: 'Codex 2' })).toBeInTheDocument()
  await waitFor(() => expect(screen.getByRole('complementary')).toHaveAccessibleName('my-model'))
})

test('Setup: a Check again that fails says why, and can be pressed again', async () => {
  const h = open(told({ signed_in: false }))
  await onConnection()
  await screen.findByText('Not signed in')
  h.onAvailability.mockRejectedValue(new Error('the server is gone'))
  await userEvent.click(screen.getByRole('button', { name: 'Check again' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('the server is gone')
  expect(screen.getByRole('button', { name: 'Check again' })).toHaveTextContent('Check again')
  expect(within(setup()).getByRole('status')).toHaveTextContent('not known yet')
})

test('Setup: agy’s sign-in is one KOLONİ cannot tell; on a model server of your own there is none to do', async () => {
  open(told({ signed_in: null }), vi.fn(), { ...codex, kind: 'agy_cli', mode: 'session' })
  await onConnection()
  await waitFor(() => expect(within(setup()).getByRole('status')).toHaveTextContent('1 of 2 done · 1 not known'))
  expect(setup()).toHaveTextContent('?Not known if signed inKOLONİ cannot tell: agy has its own sign-in')
  cleanup()
  open(told({ signed_in: null }), vi.fn(), { ...codex, base_url: 'http://127.0.0.1:8080/v1' })
  await onConnection()
  await screen.findByRole('button', { name: 'Ready' })
  expect(within(setup()).getByRole('status')).toHaveTextContent('1 of 1 done')
  // (An address is saved without its last slash: typed with one, it is still the saved one.)
  await userEvent.type(screen.getByLabelText('Model server address'), '/')
  expect(within(setup()).getByRole('status')).toHaveTextContent('1 of 1 done')
})

test('Setup: a path or a sign-in changed and not saved is not known, whatever the saved one is', async () => {
  open(told())
  await onConnection()
  await screen.findByRole('button', { name: 'Ready' })
  await userEvent.selectOptions(screen.getByLabelText('Sign-in'), 'koloni')
  expect(within(setup()).getByRole('status')).toHaveTextContent('1 of 2 done · 1 not known')
  expect(setup()).toHaveTextContent('?Not known if signed inlooked at once you save')
  await userEvent.type(screen.getByLabelText('Path to the command'), 'C:/codex.exe')
  expect(within(setup()).getByRole('status')).toHaveTextContent('not known yet')
})

const notInstalled = () =>
  told({
    installed: false,
    signed_in: null,
    install: { command: 'npm install -g @openai/codex', docs: 'https://github.com/openai/codex' },
  })

test('a copy the browser refuses says so, and how to copy it instead', async () => {
  open(notInstalled())
  await userEvent.click(screen.getByRole('tab', { name: 'Connection' }))
  vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText: vi.fn().mockRejectedValue(new Error('denied')) } })
  await userEvent.click(await screen.findByRole('button', { name: 'Copy the command' }))
  expect(await screen.findByText('Copy failed — select the text')).toBeInTheDocument()
})

test('"Copied" goes back to "Copy" after a few seconds', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  try {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
    open(notInstalled())
    await user.click(screen.getByRole('tab', { name: 'Connection' }))
    vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText: vi.fn().mockResolvedValue(undefined) } })
    const copy = await screen.findByRole('button', { name: 'Copy the command' })
    await user.click(copy)
    expect(copy).toHaveTextContent('Copied')
    await act(() => vi.advanceTimersByTimeAsync(4000))
    expect(copy).toHaveTextContent('Copy')
  } finally {
    vi.useRealTimers()
  }
})

test('a word being typed is saved as the box is left, so a fill never proposes over an edit not saved', async () => {
  const fill = vi.fn().mockResolvedValue({ models: [{ name: 'my-model', note: 'mine!', tier: 'fast' }], left_out: 0 })
  const h = open(told(), fill)
  await userEvent.click(within(cell('my-model')).getByRole('button', { name: 'my-model' }))
  await userEvent.type(screen.getByLabelText('Your word on my-model'), '!')
  await userEvent.click(screen.getByRole('button', { name: 'Settings of Codex' }))
  expect(h.onModel).toHaveBeenCalledWith('c1', { name: 'my-model', note: 'mine!' })
  await userEvent.click(screen.getByRole('button', { name: 'Fill from the catalogue' }))
  expect(fill).toHaveBeenCalledWith('c1')
})

// Slice 40b: a provider not added yet is filled from the catalogue too, before Add.
test('a new provider is filled from the catalogue once its kind and address say which, unsaved until Add', async () => {
  const fillNew = vi
    .fn()
    .mockResolvedValue({ models: [{ name: 'gpt-6-astra', note: 'Most capable', tier: 'strongest' }], left_out: 0 })
  const h = {
    onCreate: vi.fn().mockResolvedValue(undefined),
    onSave: vi.fn(),
    onDelete: vi.fn(),
    onTest: vi.fn(),
    onFill: vi.fn(),
    onFillNew: fillNew,
  }
  render(<ModelsPage providers={[]} picked="new" {...h} />)
  await userEvent.click(screen.getByRole('button', { name: /^Another service/ }))
  // An OpenAI-compatible server's catalogue is the service's at its address: none until there is one.
  expect(screen.queryByRole('button', { name: 'Fill from the catalogue' })).not.toBeInTheDocument()
  await userEvent.selectOptions(screen.getByLabelText('Kind'), 'codex_cli')
  expect(screen.getByRole('button', { name: 'Fill from the catalogue' })).toBeInTheDocument()
  await userEvent.selectOptions(screen.getByLabelText('Kind'), 'openai_compat')
  await userEvent.type(screen.getByLabelText('Address'), 'https://api.openai.com/v1')
  await userEvent.click(screen.getByRole('button', { name: 'Fill from the catalogue' }))
  expect(fillNew).toHaveBeenCalledWith({ kind: 'openai_compat', base_url: 'https://api.openai.com/v1', models: [] })
  expect(screen.getByText('gpt-6-astra')).toBeInTheDocument()
  expect(screen.getByLabelText('Tier of gpt-6-astra')).toHaveValue('strongest')
  expect(h.onCreate).not.toHaveBeenCalled()
  await userEvent.type(screen.getByLabelText('Name'), 'OpenAI')
  await userEvent.click(screen.getByRole('button', { name: 'Add provider' }))
  // (not for agents until the user says so: no model of a new provider is yet)
  expect(h.onCreate.mock.calls[0][0].models).toEqual([
    { name: 'gpt-6-astra', note: 'Most capable', tier: 'strongest', agents: false },
  ])
})

test('a new provider at an address with no catalogue is told its models come once it is added', async () => {
  const fillNew = vi.fn().mockResolvedValue({ models: [], left_out: 0 })
  render(
    <ModelsPage
      providers={[]}
      picked="new"
      onCreate={vi.fn()}
      onSave={vi.fn()}
      onDelete={vi.fn()}
      onTest={vi.fn()}
      onFillNew={fillNew}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: /^Another service/ }))
  await userEvent.type(screen.getByLabelText('Address'), 'http://127.0.0.1:8080/v1')
  await userEvent.click(screen.getByRole('button', { name: 'Fill from the catalogue' }))
  expect(fillNew).toHaveBeenCalledWith({ kind: 'openai_compat', base_url: 'http://127.0.0.1:8080/v1', models: [] })
  expect(
    screen.getByText('No catalogue for this address; the models will be listed once it is added.'),
  ).toBeInTheDocument()
  expect(screen.queryByText(/not saved yet/)).not.toBeInTheDocument()
})

const ownFolder: Provider = { ...codex, options: { sign_in: 'koloni' } as Provider['options'] }

test('Setup: a provider with its own sign-in folder says how to log in there; Check again finds it done, and its first model is opened', async () => {
  const login = {
    command: "$env:CODEX_HOME='C:\\koloni\\runtime\\cli-homes\\c1'; codex login",
    cmd: 'set "CODEX_HOME=C:\\koloni\\runtime\\cli-homes\\c1"\ncodex login',
    docs: 'https://learn.chatgpt.com/docs/auth',
  }
  const h = open(told({ signed_in: false, sign_in: login, login }), vi.fn(), ownFolder)
  await onConnection()
  await waitFor(() => expect(setup()).toHaveTextContent('Not signed in'))
  // (The folder stays set in that window.)
  expect(setup()).toHaveTextContent(
    'Run this in a new terminal window (PowerShell or Command Prompt): it opens your browser to sign in, once for this provider. Close that window afterwards',
  )
  expect(setup()).toHaveTextContent(`PowerShell${login.command}`)
  expect(setup()).toHaveTextContent('Command Promptset "CODEX_HOME=C:\\koloni\\runtime\\cli-homes\\c1" codex login')
  const writeText = vi.fn().mockResolvedValue(undefined)
  vi.stubGlobal('navigator', { ...navigator, clipboard: { writeText } })
  await userEvent.click(screen.getByRole('button', { name: 'Copy the PowerShell command' }))
  expect(writeText).toHaveBeenLastCalledWith(login.command)
  expect(await within(setup()).findByText('Copied', { selector: '[role=status]' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Copy the Command Prompt command' }))
  expect(writeText).toHaveBeenLastCalledWith(login.cmd)

  let answer = (_: Availability) => {}
  h.onAvailability.mockReturnValue(new Promise<Availability>(done => (answer = done)))
  const again = screen.getByRole('button', { name: 'Check again' })
  await userEvent.click(again)
  expect(again).toHaveTextContent('Checking…')
  // (Said, so that the count said after it is heard also where it is the same.)
  expect(within(setup()).getAllByRole('status')[0]).toHaveTextContent('checking…')
  expect(again).toBeEnabled() // (`disabled` would lose the focus in a browser)
  await userEvent.click(again)
  expect(h.onAvailability).toHaveBeenCalledTimes(2)
  await act(async () => answer(told({ login })))
  // Signed in just now: what its first model is good for is the next thing to say, and the keyboard is there.
  await waitFor(() => expect(screen.getByRole('heading', { name: 'my-model', level: 2 })).toHaveFocus())
  await userEvent.click(screen.getByRole('button', { name: /^Settings of/ }))
  await onConnection()
  await userEvent.click(await screen.findByRole('button', { name: 'Ready' }))
  expect(setup()).toHaveTextContent('Signed inin this provider’s own folder')
  // Done, its command is folded: for another account, or to sign in again.
  expect(within(setup()).getByText(login.command)).not.toBeVisible()
  await userEvent.click(within(setup()).getByText('To sign in again, or with another account'))
  expect(within(setup()).getByText(login.command)).toBeVisible()
  expect(setup()).toHaveTextContent('Your browser may still be on another account')
})

test('Setup: a sign-in in its own folder that is not known keeps its command, and is not said to be missing', async () => {
  const login = { command: 'CODEX_HOME=/koloni/c1 codex login', docs: 'https://learn.chatgpt.com/docs/auth' }
  open(told({ signed_in: null, login }), vi.fn(), ownFolder)
  await onConnection()
  await waitFor(() => expect(setup()).toHaveTextContent('?Not known if signed incodex did not say'))
  expect(setup()).toHaveTextContent('If it is not: Run this in your own terminal')
  expect(setup()).toHaveTextContent(login.command)
})

/** An answer that is given when the test says so. */
function later() {
  let answer = (_: Availability) => {}
  const promise = new Promise<Availability>(done => (answer = done))
  return { promise, answer: (value: Availability) => act(async () => answer(value)) }
}

/** The page at a provider's Setup, drawn again as the provider is after a save. */
function atSetup(first: Provider, onAvailability: (id: string) => Promise<Availability>) {
  const page = (provider: Provider) => (
    <ModelsPage
      providers={[provider]}
      picked="setup:c1"
      onCreate={vi.fn()}
      onSave={vi.fn()}
      onDelete={vi.fn()}
      onTest={vi.fn()}
      onAvailability={onAvailability}
    />
  )
  const { rerender } = render(page(first))
  return (saved: Partial<Provider>) => rerender(page({ ...first, updated_at: 'later', ...saved }))
}
const said = () => within(setup()).getAllByRole('status')[0].textContent

test('Setup: once saved, the reading from before is not shown as the new one’s', async () => {
  const second = later()
  const save = atSetup(codex, vi.fn().mockResolvedValueOnce(told()).mockReturnValue(second.promise))
  await screen.findByRole('button', { name: 'Ready' })
  await userEvent.selectOptions(screen.getByLabelText('Sign-in'), 'koloni')
  save({ options: ownFolder.options })
  expect(said()).toBe('looking…')
  expect(setup()).not.toHaveTextContent('did not say')
  await second.answer(told({ signed_in: false }))
  expect(said()).toBe('1 of 2 done · 1 not known') // (told of no folder of its own: not that sign-in's)
})

test('Setup: an older reading that answers last is dropped', async () => {
  const [first, second] = [later(), later()]
  const save = atSetup(codex, vi.fn().mockReturnValueOnce(first.promise).mockReturnValue(second.promise))
  await userEvent.type(screen.getByLabelText('Path to the command'), 'C:/wrong.exe')
  save({ executable: 'C:/wrong.exe' })
  await first.answer(told())
  expect(said()).toBe('looking…')
  await second.answer(notInstalled())
  expect(setup()).toHaveTextContent('Not installed')
  cleanup()
  const [third, fourth] = [later(), later()]
  const again = atSetup(codex, vi.fn().mockReturnValueOnce(third.promise).mockReturnValue(fourth.promise))
  await userEvent.type(screen.getByLabelText('Path to the command'), 'C:/wrong.exe')
  again({ executable: 'C:/wrong.exe' })
  await fourth.answer(notInstalled())
  await third.answer(told())
  expect(setup()).toHaveTextContent('Not installed')
  expect(screen.queryByRole('button', { name: 'Ready' })).toBeNull()
})

test('Setup: a model server typed and not saved does not make it Ready', async () => {
  atSetup(codex, vi.fn().mockResolvedValue(told({ signed_in: false })))
  await screen.findByText('Not signed in')
  await userEvent.type(screen.getByLabelText('Model server address'), 'h')
  expect(said()).toBe('1 of 2 done · 1 not known')
  expect(setup()).toHaveTextContent('?Not known if signed inlooked at once you save')
})

test('Setup: a saved path with nothing at it says that, and offers no installer', async () => {
  atSetup({ ...codex, executable: 'C:/wrong.exe' }, vi.fn().mockResolvedValue(notInstalled()))
  await screen.findByText('Not installed')
  expect(setup()).toHaveTextContent('nothing found at the path aboveCorrect the path above and save, or clear it')
  expect(setup()).not.toHaveTextContent('npm install')
  expect(within(setup()).queryByRole('link')).toBeNull()
})

// (An id may hold ":" itself, as a local server's do: only the first two part the address.)
test.each(['my-model', 'qwen3:4b', 'a:b:c'])('a chat’s See in Models opens that model: %s', async name => {
  const none = { onCreate: vi.fn(), onSave: vi.fn(), onDelete: vi.fn(), onTest: vi.fn() }
  const models = ['first', name].map(one => ({ name: one, note: null, tier: null, agents: true }))
  render(<ModelsPage providers={[{ ...codex, models }]} picked={`model:c1:${name}`} {...none} />)
  expect(screen.getByRole('complementary')).toHaveAccessibleName(name)
  expect(within(screen.getByRole('complementary')).getByRole('heading', { name })).toHaveFocus()
  expect(within(cell(name)).getByRole('button', { name })).toHaveAttribute('aria-pressed', 'true')
})

test('an address of a model that is gone opens its provider, one of a provider that is gone the first model', () => {
  const none = { onCreate: vi.fn(), onSave: vi.fn(), onDelete: vi.fn(), onTest: vi.fn() }
  const { unmount } = render(<ModelsPage providers={[codex]} picked="model:c1:gone" {...none} />)
  expect(screen.getByRole('complementary')).toHaveAccessibleName('Codex')
  unmount()
  render(<ModelsPage providers={[codex]} picked="model:c2:my-model" {...none} />)
  expect(screen.getByRole('complementary')).toHaveAccessibleName('my-model')
})

test('Setup: a chat’s Open Setup opens the provider on its Connection, at the box', async () => {
  render(
    <ModelsPage
      providers={[codex]}
      picked="setup:c1"
      onCreate={vi.fn()}
      onSave={vi.fn()}
      onDelete={vi.fn()}
      onTest={vi.fn()}
      onAvailability={vi.fn().mockResolvedValue(told({ signed_in: false }))}
    />,
  )
  expect(screen.getByRole('tab', { name: 'Connection' })).toHaveAttribute('aria-selected', 'true')
  expect(setup()).toHaveFocus()
  expect(await screen.findByText('Not signed in')).toBeInTheDocument()
  // Opened again from its frame, it is as ever: its models, its name focused.
  await userEvent.click(screen.getByRole('button', { name: 'Settings of Codex' }))
  expect(screen.getByRole('tab', { name: 'Models' })).toHaveAttribute('aria-selected', 'true')
  expect(within(screen.getByRole('complementary')).getByRole('heading', { name: 'Codex' })).toHaveFocus()
})
