import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ChatPanel } from '../chat/ChatPanel'
import type { ConvState } from '../state/applyEvent'
import { resetStoreForTests, useApp } from '../state/store'
import { agent, assistantMessage, convState, question, run, userMessage } from '../test-fixtures'
import { read, reader, stopReading, useVoice } from './voice'
import {
  gone,
  mic,
  modelsOf,
  playing,
  rates,
  readToTheEnd,
  saying,
  server,
  settle,
  speak,
  standIn,
} from './voiceStandIn'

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
  // (Into the turn at work, where one is: the page may not know of it yet. None is: it starts its own.)
  expect(server.messages()[0]).toMatchObject({ now: true })
  expect(server.messages()[0]).not.toHaveProperty('goes_on')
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

/** A talk in which an answer is being read. */
async function reading() {
  await talk()
  show(working())
  show(working('completed', 'It passed, and there is more to say.'))
  await settle()
  expect(playing()).toBe(1)
}

test('the reading stands still as a voice begins over it, and “Dur” stops it for good', async () => {
  await reading()
  await speak({ state: 'hearing', holds: true })
  expect(playing()).toBe(0)
  // (What is heard meanwhile was still said over a reading.)
  expect(reader.sounding).toBe(true)
  await speak({ ...saying('Dur.', true, 'stop'), cut: true })
  await speak()
  expect(playing()).toBe(0)
  expect(reader.sounding).toBe(false)
  // The next answer is read as ever.
  act(() => read('a0', 'Hello there.'))
  await settle()
  expect(playing()).toBe(1)
})

test('after a cough the reading goes on from where it stood, and its next text follows', async () => {
  await talk()
  useVoice.setState({ rate: 1.4 })
  act(() => read('a0', 'Hello there. And more.'))
  await settle()
  const asked = server.read().length
  await speak({ state: 'hearing', holds: true })
  await speak({ state: 'writing', holds: true })
  expect(playing()).toBe(0)
  await speak()
  expect(playing()).toBe(1)
  expect(server.read()).toHaveLength(asked) // (the same sound, not a new one)
  expect(rates()).toEqual([1.4])
  await readToTheEnd()
  expect(server.read()).toEqual(['Hello there.', 'And more.'])
  expect(useVoice.getState().speaking).toBeNull()
})

test('a sound told to rest before it began is not a failure, and one that comes meanwhile waits', async () => {
  let fails = (_why: Error) => {}
  await talk()
  const play = Object.getOwnPropertyDescriptor(Audio.prototype, 'play')!.value as (this: HTMLAudioElement) => unknown
  vi.spyOn(Audio.prototype, 'play').mockImplementationOnce(function (this: HTMLAudioElement) {
    void play.call(this)
    return new Promise((_done, fail) => (fails = fail))
  })
  act(() => read('a0', 'Hello there. And more.'))
  await settle()
  await speak({ state: 'hearing', holds: true })
  fails(new DOMException('The play() request was interrupted', 'AbortError'))
  await settle()
  expect(useVoice.getState()).toMatchObject({ failed: null, speaking: 'a0' })
  await speak()
  expect(playing()).toBe(1)
  await readToTheEnd()
  expect(server.read()).toEqual(['Hello there.', 'And more.'])
})

test('a talk that ends or fails while the reading stands still leaves nothing waiting', async () => {
  await reading()
  await speak({ state: 'hearing', holds: true })
  server.refuse['/voice/hear'] = { status: 503, detail: 'the speech process keeps ending' }
  await speak()
  expect(talking()).toBe(false)
  expect(reader.sounding).toBe(false)
  act(() => read('a0', 'Hello there.'))
  await settle()
  expect(playing()).toBe(1)
})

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

const sentWith = (what: string) =>
  server.requests
    .filter(r => r.path.startsWith('/voice/hear'))
    .map(r => new RegExp(`[?&]${what}=([^&]+)`).exec(r.path)![1])

test('in the wait the words stand there, not sent; Send or Enter with an empty box sends them at once, once', async () => {
  useVoice.setState({ pause: 2.5 })
  await talk()
  const send = () => screen.getByRole('button', { name: 'Send' })
  expect(send()).toBeDisabled()
  await speak({ state: 'waiting', partial: 'run the test and' })
  expect(line()).toHaveTextContent('Go on, or it is sent in a moment')
  expect(line()).toHaveTextContent('run the test and')
  expect(line()).not.toHaveTextContent('You said')
  expect(server.messages()).toEqual([])
  await userEvent.click(send())
  await speak(saying('Run the test and.'))
  await userEvent.type(screen.getByLabelText('Message'), '{Enter}') // (nothing waits any more)
  await speak()
  await speak({ state: 'hearing', partial: 'then' })
  await userEvent.type(screen.getByLabelText('Message'), '{Enter}')
  await speak(saying('Then.'))
  expect(sentWith('now')).toEqual(['false', 'true', 'false', 'false', 'true'])
  expect(new Set(sentWith('pause'))).toEqual(new Set(['2.5']))
  expect(server.messages().map(body => body.content)).toEqual(['Run the test and.', 'Then.'])
})

const pressEnd = () => userEvent.click(within(line()).getByRole('button', { name: 'End' }))
/** The server's answer to the next sound comes only once this is called. */
function heardLate() {
  let answer = () => {}
  const usual = fetch
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    if (url.includes('/voice/hear')) await new Promise<void>(resolve => (answer = resolve))
    return usual(url, init)
  })
  return () => answer()
}

test('End closes the microphone at once; the last words, not written down yet, are, and are sent', async () => {
  await talk()
  await speak({ state: 'hearing', partial: 'run the' })
  const answer = heardLate()
  await pressEnd()
  expect(mic.closed).toBe(1)
  expect(line()).toHaveTextContent('Writing down the last words')
  expect(within(line()).queryByRole('button', { name: 'Mute' })).toBeNull()
  expect(screen.getByRole('button', { name: 'Send' })).toBeDisabled()
  server.heard.push({ said: [...saying('Run the test.').said!, ...saying('Then list the files.').said!] })
  answer()
  await settle()
  expect(sentWith('end')).toEqual(['false', 'true'])
  expect(server.messages()).toEqual([
    expect.objectContaining({ content: 'Run the test.', by_voice: true, now: true }),
    expect.objectContaining({ content: 'Then list the files.', by_voice: true, now: true }),
  ])
  expect(screen.getByLabelText('Message')).toHaveValue('')
  expect(talking()).toBe(false)
  // Its answer is not read: the talk is over.
  show(working())
  show(working('completed', 'It passed.'))
  await settle()
  expect(server.read()).toEqual([])
})

test('after End, a word to stop still stops the answer', async () => {
  await talk(working())
  server.heard.push(saying('Dur.', false, 'stop'))
  await pressEnd()
  await settle()
  expect(server.requests.filter(r => r.path === '/runs/r1/cancel')).toHaveLength(1)
  expect(talking()).toBe(false)
})

test('End again does not wait: the words that wait are put in the box', async () => {
  await talk()
  await speak({ state: 'waiting', partial: 'run the test and' })
  heardLate()
  await pressEnd()
  await pressEnd()
  await settle()
  expect(talking()).toBe(false)
  expect(screen.getByLabelText('Message')).toHaveValue('run the test and')
  expect(server.messages()).toEqual([])
})

test('End again while what it left goes, one after the other: what has not gone yet is put in the box', async () => {
  await talk()
  let answer = () => {}
  const usual = fetch
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    if (url.endsWith('/messages')) await new Promise<void>(resolve => (answer = resolve))
    return usual(url, init)
  })
  server.heard.push({ said: [...saying('Run it.').said!, ...saying('Then push.').said!] })
  await pressEnd()
  await settle()
  expect(line()).toHaveTextContent('Sending the last words')
  await pressEnd()
  expect(screen.queryByRole('group', { name: 'Talk' })).toBeNull()
  answer()
  await settle()
  expect(server.messages().map(body => body.content)).toEqual(['Run it.'])
  expect(screen.getByLabelText('Message')).toHaveValue('Then push.')
})

test('where the last words could not be written down, those heard so far are in the box, with why', async () => {
  await talk()
  await speak({ state: 'waiting', partial: 'run the test and' })
  server.refuse['/voice/hear'] = { status: 503, detail: 'the speech process keeps ending' }
  await pressEnd()
  await settle()
  expect(talking()).toBe(false)
  expect(screen.getByLabelText('Message')).toHaveValue('run the test and')
  expect(screen.getByRole('alert')).toHaveTextContent('the speech process keeps ending')
  expect(server.messages()).toEqual([])
})

test('what End left to send stays in its own chat when the user opens another', async () => {
  await talk()
  let answer = () => {}
  const usual = fetch
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    if (url.endsWith('/messages')) await new Promise<void>(resolve => (answer = resolve))
    return usual(url, init)
  })
  server.heard.push({ said: [...saying('Run it.').said!, ...saying('Then push.').said!] })
  await pressEnd()
  await settle()
  expect(useVoice.getState().talking).toBe(false)
  show({ ...opened, conversation: { ...opened.conversation, id: 'other' } })
  await settle()
  expect(talking()).toBe(false)
  answer()
  await settle()
  expect(server.messages().map(body => body.content)).toEqual(['Run it.'])
  expect(useApp.getState().drafts).toEqual({ c: 'Then push.' })
})

test.each([
  ['another chat is opened', true],
  ['the user stays', false],
])('Talk pressed again while what End left is on its way, then %s: the rest goes nowhere else', async (_, goes) => {
  await talk()
  let answer = () => {}
  const usual = fetch
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    if (url.endsWith('/messages') && !server.messages().length) await new Promise<void>(resolve => (answer = resolve))
    return usual(url, init)
  })
  server.heard.push({ said: [...saying('Run it.').said!, ...saying('Then push.').said!] })
  await pressEnd()
  await settle()
  await userEvent.click(button())
  await settle()
  if (goes) show({ ...opened, conversation: { ...opened.conversation, id: 'other' } })
  answer()
  await settle()
  expect(server.messages().map(body => body.content)).toEqual(goes ? ['Run it.'] : ['Run it.', 'Then push.'])
  expect(talking()).toBe(!goes) // (its line is the new talk's)
  expect(useApp.getState().drafts).toEqual(goes ? { c: 'Then push.' } : {})
})

// (Another page in the chat's place, as Chats or Work is: the panel goes, and with it what tells it of another chat.)
test.each([
  ['Work, and stays with this chat: it goes there', false, false],
  ['Chats, and opens another chat: it waits in the box of its own', true, false],
  ['Chats, Talk pressed again before, and opens another chat: it waits in the box of its own', true, true],
])('what End left to send, where the user goes to %s', async (_, goes, again) => {
  await talk()
  let answer = () => {}
  const usual = fetch
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    if (url.endsWith('/messages') && !server.messages().length) await new Promise<void>(resolve => (answer = resolve))
    return usual(url, init)
  })
  server.heard.push({ said: [...saying('Run it.').said!, ...saying('Then push.').said!] })
  await pressEnd()
  await settle()
  if (again) {
    await userEvent.click(button())
    await settle()
  }
  cleanup()
  if (goes) show({ ...opened, conversation: { ...opened.conversation, id: 'other' } })
  answer()
  await settle()
  const sent = server.requests.filter(one => one.path.endsWith('/messages')).map(one => one.path)
  expect(sent).toEqual(Array(goes ? 1 : 2).fill('/conversations/c/messages'))
  // Back in the chat, its box holds what was not sent.
  show(opened)
  render(<ChatPanel />)
  await settle()
  expect(screen.getByLabelText('Message')).toHaveValue(goes ? 'Then push.' : '')
})

test('left before its first message made the chat, what End left to send goes into no other', async () => {
  let answer = () => {}
  const send = vi.fn(async () => {
    await new Promise<void>(resolve => (answer = resolve))
    return null
  })
  useApp.setState({ conv: null, projectId: 'p', send })
  render(<ChatPanel />)
  await userEvent.click(button())
  await settle()
  server.heard.push({ said: [...saying('Run it.').said!, ...saying('Then push.').said!] })
  await pressEnd()
  await settle()
  cleanup()
  show({ ...opened, conversation: { ...opened.conversation, id: 'other' } })
  answer()
  await settle()
  expect(send).toHaveBeenCalledTimes(1)
  expect(useApp.getState().drafts).toEqual({ 'new in p': 'Then push.' })
})

test('an answer does not begin to be read over the user, who goes on: the next one covers both, and is read alone', async () => {
  await talk()
  await speak(saying('Run the test.'))
  show(working())
  await speak({ state: 'hearing' })
  show(working('completed', 'It passed.'))
  await settle()
  expect(playing()).toBe(0)
  await speak({ state: 'waiting', partial: 'and list the files' })
  expect(playing()).toBe(0)
  await speak(saying('And list the files.'))
  expect(playing()).toBe(0)
  expect(server.messages().at(-1)).toMatchObject({ content: 'And list the files.', now: true, goes_on: true })
  const both = working('completed', 'It passed.')
  both.runs.push(run('r2', 'completed'))
  both.agents.push(agent('r2', 'completed'))
  both.messages.push({ ...assistantMessage('a2', 'r2', 'Both.'), spoken: 'Passed, and there are two files.' })
  show(both)
  await settle()
  expect(playing()).toBe(1)
  expect(server.read().at(-1)).toBe('Passed, and there are two files.')
  // Read to them, it was heard: what they say next stands alone.
  await speak(saying('Thanks.', true))
  expect(server.messages().at(-1)).not.toHaveProperty('goes_on')
})

test('an answer that only waits for the rest is a quiet line, nothing is read, and the next words go on from it', async () => {
  await talk()
  await speak(saying('Run the test and'))
  const waits = working('completed')
  waits.messages.at(-1)!.content = '...'
  show(waits)
  await settle()
  expect(screen.getByText('Go on: waiting for the rest')).toBeInTheDocument()
  expect(screen.queryByText('...')).toBeNull()
  expect(server.read()).toEqual([])
  expect(line()).toHaveTextContent('Listening')
  // (However long after.)
  vi.spyOn(Date, 'now').mockReturnValue(Date.now() + 90_000)
  await speak(saying('then list the files.'))
  expect(server.messages().at(-1)).toMatchObject({ content: 'then list the files.', now: true, goes_on: true })
  // Its rest came: the line says it waited.
  const rest = working('completed')
  rest.messages.at(-1)!.content = '...'
  rest.runs.push(run('r2', 'running'))
  rest.messages.push({ ...userMessage('r2', 'then list the files.'), by_voice: true })
  show(rest)
  expect(screen.getByText('Waited for the rest')).toBeInTheDocument()
})

test('dots that answer a typed message stand as they were written', async () => {
  const typed = working('completed')
  typed.messages.at(-2)!.by_voice = false
  typed.messages.at(-1)!.content = '...'
  await talk(typed)
  expect(screen.getByText('...')).toBeInTheDocument()
})

test('what is said after the answer was stopped stands alone', async () => {
  await talk()
  await speak(saying('Run the test.'))
  const stopped = working('completed')
  stopped.runs.push(run('new', 'cancelled'))
  show(stopped)
  await speak(saying('List the files.'))
  expect(server.messages()).toHaveLength(2)
  expect(server.messages()[1]).not.toHaveProperty('goes_on')
})

test('a noise holds the reading back only till it is over, and for four seconds at most where no word comes of it', async () => {
  await talk()
  await speak({ state: 'hearing' })
  show(working())
  show(working('completed', 'It passed.'))
  await settle()
  expect(playing()).toBe(0)
  await speak()
  expect(playing()).toBe(1)
  act(() => stopReading())
  const start = Date.now()
  const at = vi.spyOn(Date, 'now')
  await speak({ state: 'hearing' })
  act(() => read('a1', 'Once more.'))
  await settle()
  expect(playing()).toBe(0)
  at.mockReturnValue(start + 5000)
  await speak({ state: 'hearing' })
  expect(playing()).toBe(1)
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
  await pressEnd()
  expect(mic.closed).toBe(1)
  await settle()
  expect(talking()).toBe(false)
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
