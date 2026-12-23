import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ChatPanel } from '../chat/ChatPanel'
import type { ConvState } from '../state/applyEvent'
import { resetStoreForTests, useApp } from '../state/store'
import { agent, assistantMessage, convState, run, userMessage } from '../test-fixtures'
import { DEFAULTS, useVoice, VOICE_KEY } from './voice'
import { VoiceSettings } from './VoiceSettings'
import { gone, mic, modelsOf, playing, readToTheEnd, saying, server, settle, speak, standIn } from './voiceStandIn'

beforeEach(() => {
  localStorage.clear()
  resetStoreForTests()
  standIn()
})
afterEach(gone)

/** A conversation with a finished turn in it, and `then` as it goes on. */
const opened = convState({
  runs: [run('r0', 'completed')],
  messages: [userMessage('r0', 'hi'), assistantMessage('a0', 'r0', 'Hello there. Ask me.')],
  agents: [agent('r0', 'completed')],
})
const going = (
  content: string,
  status: 'streaming' | 'complete' = 'streaming',
  over: { spoken?: string | null; run?: 'running' | 'completed' } = {},
): ConvState => ({
  ...opened,
  runs: [...opened.runs, run('r1', over.run ?? 'running')],
  agents: [...opened.agents, agent('r1', over.run === 'completed' ? 'completed' : 'running')],
  messages: [
    ...opened.messages,
    userMessage('r1', 'how is the total worked out?'),
    { ...assistantMessage('a1', 'r1', content, status), spoken: over.spoken ?? null },
  ],
})
const show = (conv: ConvState) => act(() => useApp.setState({ conv }))
function page(conv: ConvState = opened) {
  useApp.setState({ conv, projectId: 'p' })
  render(<ChatPanel />)
}
const box = () => screen.getByLabelText<HTMLTextAreaElement>('Message')
const dictate = () => screen.getByRole('button', { name: 'Dictate' })

test('what is said into the mic is written into the message box where the cursor is, as it is heard, and nothing is sent', async () => {
  page()
  await userEvent.type(box(), 'Please  thanks')
  box().setSelectionRange(7, 7)
  await userEvent.click(dictate())
  expect(dictate()).toHaveAttribute('aria-pressed', 'true')
  await speak({ state: 'hearing', partial: 'fix the' })
  expect(box().value).toBe('Please fix the thanks')
  await speak(saying('Fix the greeting.'))
  expect(box().value).toBe('Please Fix the greeting. thanks')
  // Pressed again: the last words are waited for, then it is over.
  server.heard.push(saying('And run it.'))
  await userEvent.click(dictate())
  await waitFor(() => expect(box().value).toBe('Please Fix the greeting. And run it. thanks'))
  expect(server.requests.at(-1)!.path).toMatch(/end=true$/)
  expect(dictate()).toHaveAttribute('aria-pressed', 'false')
  expect(mic.closed).toBeGreaterThan(0)
  expect(server.messages()).toEqual([])
})

test('what is dictated while KOLONİ reads aloud may be its own voice: it counts as pasted, never your typed words', async () => {
  page()
  const pasted = () => Object.values(useApp.getState().pastes).flat()
  await userEvent.click(dictate())
  await speak({ partial: 'fix it' })
  expect(pasted()).toEqual([]) // (dictated: typed)
  act(() => useVoice.setState({ speaking: 'a1' }))
  await speak({ partial: 'fix it and push it' })
  expect(box().value).toBe('fix it and push it')
  expect(pasted()).toEqual([[6, 18]])
})

test('typing while dictating stops it: what was typed is not written over', async () => {
  page()
  await userEvent.click(dictate())
  await speak({ partial: 'fix the' })
  await userEvent.type(box(), ' greeting')
  expect(dictate()).toHaveAttribute('aria-pressed', 'false')
  await speak({ partial: 'fix the something else' })
  expect(box().value).toBe('fix the greeting')
})

test('another chat ends the dictation: nothing more of it is written, there or here', async () => {
  page()
  await userEvent.click(dictate())
  await speak({ partial: 'fix the' })
  show({ ...opened, conversation: { ...opened.conversation, id: 'other' } })
  await settle()
  expect(dictate()).toHaveAttribute('aria-pressed', 'false')
  expect(mic.closed).toBe(1)
  await speak({ partial: 'fix the greeting' })
  expect(box().value).toBe('')
  expect(useApp.getState().drafts).toEqual({ c: 'fix the' })
})

test('a refused microphone is said beside it', async () => {
  mic.fails = 'NotAllowedError'
  page()
  await userEvent.click(dictate())
  expect(await screen.findByRole('alert')).toHaveTextContent('The microphone was not allowed.')
  expect(dictate()).toHaveAttribute('aria-pressed', 'false')
})

test('with Auto-read on a short summary the message asks for a line to say, in the manner chosen; otherwise it does not', async () => {
  useVoice.setState({ autoRead: true, style: ' kısa ve sıcak ' })
  page()
  const write = (text: string) => userEvent.type(box(), `${text}{Enter}`)
  await write('one')
  act(() => useVoice.getState().set({ mode: 'whole' }))
  await write('two')
  act(() => useVoice.getState().set({ autoRead: false, mode: 'summary' }))
  await write('three')
  // (Nothing can be read: nothing is asked for.)
  act(() => useVoice.setState({ autoRead: true, models: modelsOf({ state: 'none' }) }))
  await write('four')
  expect(server.messages().map(body => body.spoken)).toEqual([
    { style: 'kısa ve sıcak' },
    undefined,
    undefined,
    undefined,
  ])
  expect(server.messages().some(body => 'by_voice' in body)).toBe(false)
})

test('Auto-read of the whole answer reads it as it is written, a sentence once it is finished, a code block by its lines; what was there before is not read', async () => {
  useVoice.setState({ autoRead: true, mode: 'whole' })
  page()
  show(going('The total adds'))
  await settle()
  expect(server.read()).toEqual([])
  show(going('The total adds the tax once. It is'))
  await settle()
  expect(server.read()).toEqual(['The total adds the tax once.'])
  show(going('The total adds the tax once. It is twenty percent.\n\n```py\ntotal = subtotal * 1.2\n'))
  await settle()
  expect(server.read()).toEqual(['The total adds the tax once.'])
  show(
    going('The total adds the tax once. It is twenty percent.\n\n```py\ntotal = subtotal * 1.2\n```\nDone', 'complete'),
  )
  await settle()
  // One ahead of what sounds, no more.
  expect(server.read()).toEqual(['The total adds the tax once.', 'It is twenty percent.'])
  await readToTheEnd()
  expect(server.read()).toEqual([
    'The total adds the tax once.',
    'It is twenty percent.',
    'Code block, 1 line.',
    'Done.',
  ])
  expect(useVoice.getState().speaking).toBeNull()
})

test('typing stops the reading, and what is still being written of that answer is not read after it', async () => {
  useVoice.setState({ autoRead: true, mode: 'whole' })
  page()
  show(going('First one. Second'))
  await settle()
  expect(playing()).toBe(1)
  await userEvent.type(box(), 'w')
  expect(playing()).toBe(0)
  show(going('First one. Second one. Third one.', 'complete'))
  await settle()
  expect(server.read()).toEqual(['First one.'])
})

test('while an answer still being written is read, its ■ stops it, and no more of it is read', async () => {
  useVoice.setState({ autoRead: true, mode: 'whole' })
  page()
  show(going('First one. Second'))
  await userEvent.click(screen.getByRole('button', { name: 'Stop reading' }))
  expect(playing()).toBe(0)
  show(going('First one. Second one. Third one.', 'complete'))
  await settle()
  expect(server.read()).toEqual(['First one.'])
})

test('Auto-read of a short summary: at the turn’s end the Lead’s line is read, never its code; with no line, its first two sentences, and the line says so', async () => {
  useVoice.setState({ autoRead: true })
  page()
  const written = 'It adds the tax once.\n\n```py\nx = 1\n```'
  show(going(written, 'complete', { spoken: 'Twenty percent, once.' }))
  await settle()
  expect(server.read()).toEqual([])
  show(going(written, 'complete', { spoken: 'Twenty percent, once.', run: 'completed' }))
  await settle()
  expect(server.read()).toEqual(['Twenty percent, once.'])
  expect(screen.getByText('Twenty percent, once.')).toHaveTextContent('Said aloud: Twenty percent, once.')
  // Stop reading, from the answer's own button.
  await userEvent.click(screen.getByRole('button', { name: 'Stop reading' }))
  expect(playing()).toBe(0)
  expect(screen.getAllByRole('button', { name: 'Read aloud' })).toHaveLength(2)

  // A turn whose Lead wrote no line to say.
  show({
    ...opened,
    runs: [...opened.runs, run('r2', 'completed')],
    agents: [...opened.agents, agent('r2', 'completed')],
    messages: [...opened.messages, assistantMessage('a2', 'r2', '```py\nx = 1\n```\nFirst. Second. Third.')],
  })
  await settle()
  expect(server.read().slice(-2)).toEqual(['First.', 'Second.'])
  expect(screen.getByText('Said aloud, read from the start of the answer:').parentElement).toHaveTextContent(
    'Said aloud, read from the start of the answer: First. Second.',
  )
  // Sending a message cuts it off.
  await userEvent.type(box(), 'next{Enter}')
  expect(playing()).toBe(0)
})

test('🔊 on an answer reads all of it, its code as a code block; while it reads, ■ stops it; once read, it is 🔊 again', async () => {
  // (Read aloud stands in the turn's foot once the turn is over.)
  useVoice.setState({ voice: 3, rate: 1.5 })
  page(
    going('Here is the code:\n```py\nx = 1\ny = 2\n```\nSee [the rule](https://example.com).', 'complete', {
      run: 'completed',
    }),
  )
  await userEvent.click(screen.getAllByRole('button', { name: 'Read aloud' })[1])
  expect(screen.getByRole('button', { name: 'Stop reading' })).toBeInTheDocument()
  await readToTheEnd()
  expect(server.read()).toEqual(['Here is the code.', 'Code block, 2 lines.', 'See the rule.'])
  expect(server.requests.find(r => r.path === '/voice/say')!.body).toMatchObject({ voice: 3, rate: 1.5 })
  expect(screen.queryByRole('button', { name: 'Stop reading' })).not.toBeInTheDocument()
})

test('an answer that cannot be read says why, once, and the rest of it is given up', async () => {
  server.refuse['/voice/say'] = { status: 503, detail: 'The voice failed: no room.' }
  page(going('One. Two. Three.', 'complete', { run: 'completed' }))
  await userEvent.click(screen.getAllByRole('button', { name: 'Read aloud' })[1])
  expect(await screen.findByRole('alert')).toHaveTextContent('The voice failed: no room.')
  expect(server.read()).toEqual(['One.'])
  await waitFor(() => expect(useVoice.getState().speaking).toBeNull())
  await userEvent.click(screen.getByRole('button', { name: 'Dismiss' }))
  expect(screen.queryByRole('alert')).toBeNull()
})

test('without the models each voice button opens the window that downloads them: both at once, how far they are, stopped or tried again', async () => {
  server.models = modelsOf({ state: 'none' }, { state: 'none' })
  useVoice.setState({ models: server.models })
  page()
  await userEvent.click(screen.getByRole('button', { name: 'Auto-read' }))
  expect(useVoice.getState().autoRead).toBe(false)
  const window = screen.getByRole('dialog', { name: 'Talk with KOLONİ' })
  expect(window).toHaveTextContent('Supertonic 3, licence OpenRAIL-M · 129 MB to download, 145 MB on disk')
  expect(window).toHaveTextContent('Whisper turbo, licence MIT')
  expect(window).toHaveTextContent('They come from GitHub (k2-fsa/sherpa-onnx)')

  server.models = modelsOf({ state: 'downloading', got: 64_387_159 }, { state: 'failed', error: 'it stopped' })
  await userEvent.click(screen.getByRole('button', { name: 'Download both (0.7 GB, 1.2 GB on disk)' }))
  const asked = () => server.requests.filter(r => r.path.startsWith('/voice/models/')).map(r => `${r.method} ${r.path}`)
  expect(asked()).toEqual(['POST /voice/models/reading', 'POST /voice/models/listening'])
  expect(await screen.findByText('50%')).toBeInTheDocument()
  expect(screen.getByRole('alert')).toHaveTextContent('The download did not work: it stopped.')
  await userEvent.click(screen.getByRole('button', { name: 'Try again: Writes down what you say' }))
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(asked().slice(2)).toEqual(['POST /voice/models/listening', 'DELETE /voice/models/reading'])

  // (Asked again by itself while one is on its way.)
  server.models = modelsOf()
  expect(await screen.findByText('Both are here: press Talk beside the message box.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Close' }))
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('Settings › Voice: the models, the microphone, the voice, its rate and what is read, remembered in this browser', async () => {
  render(<VoiceSettings />)
  const panel = screen.getByRole('region', { name: 'Voice' })
  expect(panel).toHaveTextContent('KOLONİ keeps no sound.')
  expect(panel).not.toHaveTextContent(/online|Gemini|Pitch/)
  const voice = screen.getByRole<HTMLSelectElement>('combobox', { name: 'Voice' })
  expect(voice.options).toHaveLength(10)
  await userEvent.selectOptions(voice, 'Voice 4')
  await screen.findByRole('option', { name: 'Desk microphone' })
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Microphone' }), 'Desk microphone')
  await userEvent.click(screen.getByLabelText(/^Whole answer/))
  expect(JSON.parse(localStorage.getItem(VOICE_KEY) ?? '{}')).toMatchObject({ voice: 3, mic: 'desk', mode: 'whole' })
  await userEvent.click(screen.getByRole('button', { name: 'Preview' }))
  await settle()
  expect(server.read()[0]).toBe('This is how the answers will sound.')
  await userEvent.click(screen.getByRole('button', { name: 'Remove: Reads aloud' }))
  expect(server.requests.some(r => r.method === 'DELETE' && r.path === '/voice/models/reading')).toBe(true)
})

test('where what runs the models is not installed, Settings say so', () => {
  useVoice.setState({ models: modelsOf({}, {}, false) })
  render(<VoiceSettings />)
  expect(screen.getByRole('note')).toHaveTextContent('is not installed with KOLONİ')
  expect(screen.getByRole('button', { name: 'Preview' })).toBeDisabled()
})

test('a browser that kept the settings of before 0.2.2 opens with what still means something', async () => {
  localStorage.setItem(
    VOICE_KEY,
    JSON.stringify({
      autoRead: true,
      mode: 'whole',
      language: 'tr-TR',
      voice: 'Google Türkçe',
      rate: 1.2,
      pitch: 1.4,
      style: 'calm',
      gemini: true,
    }),
  )
  vi.resetModules()
  const { useVoice: again } = await import('./voice')
  const { autoRead, mode, voice, rate, style, mic: chosen } = again.getState()
  expect({ autoRead, mode, voice, rate, style, mic: chosen }).toEqual({
    ...DEFAULTS,
    autoRead: true,
    mode: 'whole',
    rate: 1.2,
    style: 'calm',
  })
})
