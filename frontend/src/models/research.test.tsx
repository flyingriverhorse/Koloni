import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { ModelsWeb, Provider } from '../api/types'
import { ModelsPage } from './ModelsPage'
import type { ModelsWebCalls } from './modelsApi'
import type { WebSays } from './Research'

const cli = {
  id: 'cc',
  name: 'Claude Code',
  kind: 'claude_cli',
  for_agents: true,
  enabled: true,
  models: [
    { name: 'opus', note: null, tier: 'strongest', agents: true },
    { name: 'haiku', note: 'small things', tier: 'fast', agents: true },
  ],
} as unknown as Provider

const says = (over: Partial<WebSays>): WebSays => ({
  name: 'opus',
  day: '2026-12-26',
  text: 'Strong at large refactors, slow.',
  version: 'Opus 5.6',
  sources: ['https://a.example/one', 'https://b.example/two'],
  yours: false,
  ...over,
})
const told = (over: Partial<ModelsWeb> = {}): ModelsWeb => ({
  says: [],
  models: 2,
  payer: 'Claude Code',
  why_not: null,
  running: null,
  error: null,
  missed: 0,
  rest: 0,
  undo: false,
  ...over,
})
const running = { name: 'opus', at: 1, of: 2, payer: 'Claude Code' }

function open(first: ModelsWeb, over: Partial<ModelsWebCalls> = {}) {
  const calls = {
    read: vi.fn(async () => first),
    research: vi.fn(async () => told({ running })),
    stop: vi.fn(async () => told()),
    undo: vi.fn(async () => told()),
    file: vi.fn(async () => '# mine\n'),
    saveFile: vi.fn(async (text: string) => text),
    ...over,
  }
  const rest = { onCreate: vi.fn(), onSave: vi.fn(), onDelete: vi.fn(), onTest: vi.fn() }
  render(<ModelsPage providers={[cli]} web={calls} {...rest} />)
  return calls
}
const research = () => screen.findByRole('button', { name: 'Research my models' })
const cellOf = (name: string) => screen.getByRole('button', { name }).closest('li')!

afterEach(() => vi.useRealTimers())

test('Research starts on a click alone, says which model is read and who pays, and stops', async () => {
  const calls = open(told())
  expect(await screen.findByText('Not looked up on the web yet.')).toBeInTheDocument()
  expect(await research()).toHaveAttribute('title', expect.stringContaining('a little of Claude Code’s plan'))
  expect(calls.research).not.toHaveBeenCalled()
  await userEvent.click(await research())
  expect(calls.research).toHaveBeenCalledWith(false)
  expect(screen.queryByRole('button', { name: /^or all/ })).not.toBeInTheDocument()
  expect(screen.getByText('Reading about opus, 1 of 2. Claude Code pays.')).toHaveAttribute('role', 'status')
  expect(cellOf('opus')).toHaveTextContent('Reading about it on the web…')
  expect(cellOf('haiku')).toHaveTextContent('You: small things')
  await userEvent.click(screen.getByRole('button', { name: 'Stop' }))
  expect(calls.stop).toHaveBeenCalledTimes(1)
  expect(await research()).toBeEnabled()
})

test('after one that stopped, the button is for the rest, and a quiet one beside it for all of them', async () => {
  const error = 'It looked up 6 of 10 models and stopped: you pressed Stop. What it found is kept.'
  const calls = open(told({ models: 10, rest: 4, error }), {
    research: vi.fn(async () => told({ models: 10, rest: 4 })),
  })
  expect(await screen.findByRole('alert')).toHaveTextContent(error)
  const other = screen.getByRole('button', { name: 'Research the other 4' })
  expect(other).toHaveAttribute('title', expect.stringContaining('the 4 models the last research left are'))
  expect(screen.queryByRole('button', { name: 'Research my models' })).not.toBeInTheDocument()
  await userEvent.click(other)
  expect(calls.research).toHaveBeenLastCalledWith(true)
  await userEvent.click(screen.getByRole('button', { name: 'or all 10' }))
  expect(calls.research).toHaveBeenLastCalledWith(false)
})

test('one at work is read again until it ends, then what it found stands on the cells', async () => {
  const answers = [told({ running }), told({ says: [says({})], undo: true, missed: 1 })]
  open(answers[0], { read: vi.fn(async () => (answers.length > 1 ? answers.shift()! : answers[0])) })
  await screen.findByText(/^Reading about opus/)
  await screen.findByText(/^Looked up on the web on 26 Dec\./, undefined, { timeout: 5000 })
  expect(screen.getByText(/The search gave no answer for 1: theirs stayed\./)).toBeInTheDocument()
  expect(cellOf('opus')).toHaveTextContent('Web: Strong at large refactors, slow.')
  // Your own word stays first.
  expect(cellOf('haiku')).toHaveTextContent('You: small things')
})

test('where no plan can pay it cannot start, and why stands beside it', async () => {
  const why = 'Research needs a plan. A key paid per token is never used for it.'
  open(told({ payer: null, why_not: why }))
  expect(await research()).toBeDisabled()
  expect(screen.getByText(why)).toBeInTheDocument()
})

test('a model says what the web says, from which pages and when; what a page wrote is text alone', async () => {
  open(told({ says: [says({ text: 'Good <b>now</b> [click](https://evil.example)', version: null })] }))
  const part = within(await screen.findByRole('region', { name: 'From the web' }))
  expect(await part.findByText('Good <b>now</b> [click](https://evil.example)')).toBeInTheDocument()
  expect(part.getAllByRole('link').map(a => [a.textContent, a.getAttribute('href')])).toEqual([
    ['a.example', 'https://a.example/one'],
    ['b.example', 'https://b.example/two'],
  ])
  expect(part.getByRole('link', { name: 'a.example' })).toHaveAttribute('rel', 'noreferrer')
  expect(part.getByText('Looked up on 26 Dec, version not known.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'haiku' }))
  expect(screen.getByRole('region', { name: 'From the web' })).toHaveTextContent('Not looked up yet.')
})

test('an address that is none is shown, not opened, and the page stays', async () => {
  open(told({ says: [says({ sources: ['https://[', 'https://a.example/ok'] })] }))
  const part = within(await screen.findByRole('region', { name: 'From the web' }))
  expect(await part.findByText('https://[')).toBeInTheDocument()
  expect(part.getAllByRole('link').map(a => a.textContent)).toEqual(['a.example'])
})

test('nothing found is said as that, with no source', async () => {
  open(told({ says: [says({ text: null, version: null, sources: [] })] }))
  const part = await screen.findByRole('region', { name: 'From the web' })
  await waitFor(() => expect(part).toHaveTextContent('Nothing found.Looked up on 26 Dec.'))
  expect(cellOf('opus')).toHaveTextContent('Say what it is good for')
})

test('Undo asks first; how the last one stopped is said', async () => {
  const calls = open(told({ says: [says({})], undo: true, error: 'It looked up 1 of 2 models and stopped: x.' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('It looked up 1 of 2 models and stopped: x.')
  await userEvent.click(screen.getByRole('button', { name: 'Undo' }))
  expect(calls.undo).not.toHaveBeenCalled()
  await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Undo it' }))
  expect(calls.undo).toHaveBeenCalledTimes(1)
  await waitFor(() => expect(screen.queryByRole('button', { name: 'Undo' })).not.toBeInTheDocument())
})

test('the whole file is read and edited beside; one changed meanwhile is not written over, and typing is not lost', async () => {
  const saveFile = vi
    .fn()
    .mockRejectedValueOnce({ detail: 'it changed since you opened it: open it again' })
    .mockImplementation(async (text: string) => text)
  open(told(), { saveFile })
  await userEvent.click(await screen.findByRole('button', { name: 'Read or edit it all' }))
  const box = await screen.findByLabelText('models.md')
  await waitFor(() => expect(box).toHaveValue('# mine\n'))
  await userEvent.type(box, 'more')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('it changed since you opened it')
  expect(box).toHaveValue('# mine\nmore')
  await userEvent.click(screen.getByRole('button', { name: 'haiku' }))
  expect(screen.getByRole('alertdialog')).toHaveTextContent('Leave without saving')
  await userEvent.click(screen.getByRole('button', { name: 'Keep editing' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(saveFile).toHaveBeenLastCalledWith('# mine\nmore', '# mine\n')
  expect(await screen.findByText('Saved.')).toBeInTheDocument()
})
