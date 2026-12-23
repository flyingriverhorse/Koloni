import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ChatPanel } from '../chat/ChatPanel'
import type { ConvState } from '../state/applyEvent'
import { resetStoreForTests, useApp } from '../state/store'
import { agent, assistantMessage, convState, question, run, userMessage } from '../test-fixtures'
import { reader, useVoice } from './voice'
import { gone, mic, modelsOf, playing, readToTheEnd, saying, server, settle, speak, standIn } from './voiceStandIn'

beforeEach(() => {
  localStorage.clear()
  resetStoreForTests()
  standIn()
})
afterEach(gone)

const opened = convState({
  runs: [run('r0', 'completed')],
  messages: [userMessage('r0', 'hi'), assistantMessage('a0', 'r0', 'Hello there.')],
  agents: [agent('r0', 'completed')],
})
const working = (status: 'running' | 'completed' = 'running', spoken: string | null = null): ConvState => ({
  ...opened,
  runs: [...opened.runs, run('r1', status)],
  agents: [...opened.agents, agent('r1', status)],
  messages: [
    ...opened.messages,
    { ...userMessage('r1', 'run the test'), by_voice: true },
    ...(status === 'completed' ? [{ ...assistantMessage('a1', 'r1', 'It passed.'), spoken }] : []),
  ],
})
const show = (conv: ConvState) => act(() => useApp.setState({ conv }))

const button = () => screen.getByRole('button', { name: 'Talk' })
const line = () => screen.getByRole('group', { name: 'Talk' })
const talking = () => screen.queryByRole('group', { name: 'Talk' }) !== null
async function talk(conv: ConvState = opened) {
  useApp.setState({ conv, projectId: 'p' })
  render(<ChatPanel />)
  await userEvent.click(button())
  await settle()
}

test('what is said goes as a message, marked as spoken, and the draft in the box stays; its short line is read when the work ends', async () => {
  useApp.getState().setDraft('c', 'half a thought', true)
  await talk()
  await speak({ state: 'hearing', partial: 'run the' })
  expect(line()).toHaveTextContent('Hearing you')
  expect(line()).toHaveTextContent('run the')
  await speak(saying('Run the test.'))
  expect(within(line()).getByRole('status')).toHaveTextContent('You said: “Run the test.”')
  expect(server.messages()).toEqual([
    expect.objectContaining({ content: 'Run the test.', by_voice: true, pasted: [], spoken: { style: '' } }),
  ])
  expect(server.messages()[0]).not.toHaveProperty('now')
  expect(screen.getByLabelText('Message')).toHaveValue('half a thought')

  // Auto-read is off, and the answer is read all the same: the user talks.
  show(working())
  expect(screen.getByText('Spoken')).toBeInTheDocument()
  show(working('completed', 'It passed.'))
  await settle()
  expect(server.read()).toEqual(['It passed.'])
  expect(line()).toHaveTextContent('Reading the answer')
  // It listens on, and says that it reads meanwhile.
  await speak()
  expect(server.requests.at(-1)!.path).toContain('reading=true')
})

test('while an answer is being made, what is said goes into it', async () => {
  await talk(working())
  await speak(saying('Use blue.'))
  expect(server.messages()).toEqual([expect.objectContaining({ content: 'Use blue.', now: true })])
})

test('cutting in stops the reading at once; what began over KOLONİ’s voice counts as pasted', async () => {
  await talk()
  show(working())
  show(working('completed', 'It passed, and there is more to say.'))
  await settle()
  expect(playing()).toBe(1)
  await speak({ state: 'hearing', cut: true })
  expect(playing()).toBe(0)
  await speak(saying('Wait, ünlü.', true))
  expect(server.messages()).toEqual([expect.objectContaining({ content: 'Wait, ünlü.', pasted: [[0, 11]] })])
})

test('a word alone that means stop stops the answer and is not sent; the talk goes on', async () => {
  await talk(working())
  await speak(saying('Dur.', false, 'stop'))
  expect(server.requests.filter(r => r.path === '/runs/r1/cancel')).toHaveLength(1)
  expect(server.messages()).toEqual([])
  expect(talking()).toBe(true)
  // One that means wait does nothing to the answer, nor is it sent.
  await speak(saying('Bekle.', false, 'hush'))
  expect(server.requests.filter(r => r.path === '/runs/r1/cancel')).toHaveLength(1)
  expect(server.messages()).toEqual([])
  // In a sentence it is a word as any other.
  await speak(saying('Stop the server first.'))
  expect(server.messages()).toHaveLength(1)
})

test.each(['stop', 'hush'] as const)(
  'a word alone (%s) stops the reading, also where the server did not cut it',
  async order => {
    await talk()
    show(working())
    show(working('completed', 'It passed, and there is more to say.'))
    await settle()
    expect(playing()).toBe(1)
    await speak(saying('Dur.', true, order))
    expect(playing()).toBe(0)
    expect(useVoice.getState().speaking).toBeNull()
    expect(server.messages()).toEqual([])
  },
)

test('“Dur” drops what was said before it and has not gone, and stops the turn that is just being made of it', async () => {
  await talk()
  let answer = () => {}
  const usual = fetch
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const res = await usual(url, init)
    if (!url.endsWith('/messages')) return res
    await new Promise<void>(resolve => (answer = resolve))
    return res
  })
  await speak({ said: [...saying('Run it.').said!, ...saying('Then push.').said!] })
  await speak(saying('Dur.', false, 'stop'))
  const cancelled = () => server.requests.filter(r => r.path.endsWith('/cancel')).map(r => r.path)
  expect(cancelled()).toEqual([])
  answer()
  await settle()
  expect(cancelled()).toEqual(['/runs/new/cancel'])
  expect(server.messages().map(body => body.content)).toEqual(['Run it.'])
  expect(screen.getByLabelText('Message')).toHaveValue('')
  // What is said after it goes.
  await speak(saying('Now this.'))
  answer()
  await settle()
  expect(server.messages().map(body => body.content)).toEqual(['Run it.', 'Now this.'])
  expect(cancelled()).toHaveLength(1)
})

test('words that cut the reading and sound like it after all are put in the box, with why; the talk goes on', async () => {
  await talk()
  await speak({ said: [{ text: 'the tests pass', over: true, order: '', unsure: true }] })
  expect(screen.getByLabelText('Message')).toHaveValue('the tests pass')
  expect(screen.getByRole('alert')).toHaveTextContent('send it if you said it')
  expect(server.messages()).toEqual([])
  expect(talking()).toBe(true)
})

test('“Stop” alone while the Orchestrator’s question waits is the answer to it, not a Stop; said over the reading it is neither', async () => {
  const asked = working()
  const lead = asked.agents.find(one => one.run_id === 'r1')!
  await talk({ ...asked, questions: [question('q1', 'r1', { agent_id: lead.id })] })
  await speak(saying('Stop.', true, 'stop'))
  expect(line()).toHaveTextContent('The Orchestrator asked you something')
  expect(server.messages()).toEqual([])
  await speak(saying('Stop.', false, 'stop'))
  expect(server.messages()).toEqual([
    expect.objectContaining({ content: 'Stop.', now: true, by_voice: true, pasted: [] }),
  ])
  expect(server.requests.some(r => r.path === '/runs/r1/cancel')).toBe(false)
})

test('a word that means the end of the talk ends it and nothing is sent', async () => {
  await talk()
  await speak(saying('Sesi kapat.', false, 'end'))
  expect(talking()).toBe(false)
  expect(mic.closed).toBe(1)
  expect(server.messages()).toEqual([])
})

test('Mute sends silence in the microphone’s place; End closes it', async () => {
  await talk()
  await userEvent.click(within(line()).getByRole('button', { name: 'Mute' }))
  expect(line()).toHaveTextContent('Muted')
  // (Silence the user asked for is no fault of the microphone.)
  await speak({}, 0, 9)
  expect(line()).not.toHaveTextContent('Nothing comes')
  await userEvent.click(within(line()).getByRole('button', { name: 'Mute' }))
  await userEvent.click(within(line()).getByRole('button', { name: 'End' }))
  expect(talking()).toBe(false)
  expect(mic.closed).toBe(1)
  expect(useVoice.getState().talking).toBe(false)
})

test('a microphone that gives plain silence is said so, with the others to choose from; the one chosen is opened at once', async () => {
  await talk()
  await speak({}, 0, 7)
  expect(line()).not.toHaveTextContent('Nothing comes')
  await speak({}, 0, 2)
  expect(line()).toHaveTextContent('Nothing comes from this microphone. Choose another')
  expect(mic.opened).toEqual(['']) // (none is changed by itself)
  await screen.findByRole('option', { name: 'Desk microphone' })
  await userEvent.selectOptions(within(line()).getByRole('combobox', { name: 'Microphone' }), 'Desk microphone')
  await settle()
  expect(mic.opened).toEqual(['', 'desk'])
  expect(mic.closed).toBe(1)
  await speak()
  expect(line()).not.toHaveTextContent('Nothing comes')
  // Heard once, it is the right one, however long the user is quiet then.
  await speak({}, 0, 9)
  expect(line()).not.toHaveTextContent('Nothing comes')
})

test('another chat ends the talk', async () => {
  await talk()
  show({ ...opened, conversation: { ...opened.conversation, id: 'other' } })
  await settle()
  expect(talking()).toBe(false)
  expect(mic.closed).toBe(1)
})

test('what did not go is in the box, after the draft, with why; the talk ends, and what was said after it waits there too', async () => {
  useApp.getState().setDraft('c', 'half a thought', true)
  server.refuse['/messages'] = { status: 409, detail: 'KOLONİ is over this month’s budget' }
  await talk()
  await speak({ said: [...saying('Run it.').said!, ...saying('Then push.').said!] })
  await waitFor(() => expect(screen.getByLabelText('Message')).toHaveValue('half a thought Run it. Then push.'))
  expect(screen.getByRole('alert')).toHaveTextContent('over this month’s budget')
  expect(talking()).toBe(false)
})

test('words still waiting to go when the user opens another chat are kept in the box of the chat they were said in', async () => {
  await talk()
  let answer = () => {}
  const usual = fetch
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    if (url.endsWith('/messages')) await new Promise<void>(resolve => (answer = resolve))
    return usual(url, init)
  })
  await speak({ said: [...saying('Run it.').said!, ...saying('Then push.').said!] })
  show({ ...opened, conversation: { ...opened.conversation, id: 'other' } })
  await settle()
  answer()
  await settle()
  expect(server.messages().map(body => body.content)).toEqual(['Run it.'])
  expect(useApp.getState().drafts).toEqual({ c: 'Then push.' })
})

test('where another page listens, or the speech process fails, the talk ends and says why', async () => {
  await talk()
  server.refuse['/voice/hear'] = { status: 409, detail: 'Another page of KOLONİ listens now.' }
  await speak()
  expect(screen.getByRole('alert')).toHaveTextContent('Another page of KOLONİ listens now.')
  expect(talking()).toBe(false)
})

test('Talk and Dictate take the microphone from each other', async () => {
  await talk()
  await userEvent.click(screen.getByRole('button', { name: 'Dictate' }))
  await settle()
  expect(talking()).toBe(false)
  await userEvent.click(button())
  await settle()
  expect(talking()).toBe(true)
  expect(screen.getByRole('button', { name: 'Dictate' })).toHaveAttribute('aria-pressed', 'false')
})

test('without both models Talk opens their window and no microphone', async () => {
  server.models = modelsOf({}, { state: 'none' })
  useVoice.setState({ models: server.models })
  await talk()
  expect(screen.getByRole('dialog', { name: 'Talk with KOLONİ' })).toBeInTheDocument()
  expect(mic.opened).toEqual([])
})

test('a tab that reads aloud says so to the others till its sound ends; one that said so long ago is not believed', async () => {
  await talk()
  show(working())
  show(working('completed', 'It passed.'))
  await settle()
  expect(parseInt(localStorage.getItem('koloni-reads')!)).toBeGreaterThan(Date.now())
  await readToTheEnd()
  expect(localStorage.getItem('koloni-reads')).toBeNull()

  const readsNow = async (until: number) => {
    localStorage.setItem('koloni-reads', `${until} another tab`)
    await speak()
    return server.requests.at(-1)!.path.includes('reading=true')
  }
  expect(await readsNow(Date.now() + 60_000)).toBe(true)
  expect(await readsNow(Date.now() - 1)).toBe(false)
})

test('each piece of sound says whether KOLONİ read aloud as it was taken, however late it goes', async () => {
  await talk()
  let answer = () => {}
  const usual = fetch
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    if (url.includes('/voice/hear')) await new Promise<void>(resolve => (answer = resolve))
    return usual(url, init)
  })
  const takes = (reading: boolean) => act(() => ((reader.sounding = reading), mic.sound!(1000, 0.5)))
  await takes(false) // (on its way: the next two wait)
  await takes(true)
  await takes(false)
  for (let at = 0; at < 3; at++) {
    answer()
    await settle()
  }
  const heard = server.requests.filter(r => r.path.startsWith('/voice/hear')).map(r => /reading=(\w+)/.exec(r.path)![1])
  expect(heard.slice(-3)).toEqual(['false', 'true', 'false'])
})
