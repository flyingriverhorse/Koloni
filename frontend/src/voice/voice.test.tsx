import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { ChatPanel } from '../chat/ChatPanel'
import { appendDraft } from '../chat/askAbout'
import type { ConvState } from '../state/applyEvent'
import { resetStoreForTests, useApp } from '../state/store'
import { agent, assistantMessage, convState, run, toolCall, userMessage } from '../test-fixtures'
import { Settings } from '../shell/Settings'
import { DEFAULTS, loadModels, useVoice, VOICE_KEY } from './voice'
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
  withCard,
} from './voiceStandIn'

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
/** Settings › Voice, what few need of it open. */
function openVoice() {
  const opened = render(
    <Settings
      project={null}
      desktopAvailable
      onClose={() => {}}
      onPage={() => {}}
      picked={{ section: 'voice', n: 1 }}
    />,
  )
  fireEvent.click(screen.getByRole('button', { name: /^Rarely needed/ }))
  return opened
}
const box = () => screen.getByLabelText<HTMLTextAreaElement>('Message')
const dictate = () => screen.getByRole('button', { name: 'Dictate' })

test('dictation keeps a request appended between transcriptions', async () => {
  page()
  await userEvent.click(dictate())
  await speak({ state: 'hearing', partial: 'please' })
  act(() => appendDraft('Check this too.', 'c'))
  await speak(saying('Please explain.'))
  expect(box().value).toBe('Please explain.\n\nCheck this too.')
})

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

test('dictated while another tab reads aloud, or a reading was over before the words came, it counts as pasted too', async () => {
  page()
  const pasted = () => Object.values(useApp.getState().pastes).flat()
  await userEvent.click(dictate())
  await speak({ partial: 'fix it' })
  await speak(saying('fix it and push it', true))
  expect(pasted()).toEqual([[6, 18]])
  await userEvent.clear(box())
  await userEvent.click(dictate())
  localStorage.setItem('koloni-reads', `${Date.now() + 60_000} x`)
  await speak({ partial: 'push it' })
  expect(server.requests.at(-1)!.path).toContain('reading=true')
  expect(pasted()).toEqual([[0, 7]])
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

test('while the turn runs the line to say stands in the answer without its label', () => {
  page()
  show(going('It adds the tax.\n\n**Say:** Twenty percent.', 'complete'))
  expect(screen.getByText('Twenty percent.')).toBeInTheDocument()
  expect(screen.queryByText(/Say:/)).toBeNull()
})

test('the whole answer in a chat whose Lead was once asked for a line to say: the label it goes on writing is not read', async () => {
  useVoice.setState({ autoRead: true, mode: 'whole' })
  page()
  const first = going('One.', 'complete', { spoken: 'One.', run: 'completed' })
  show(first)
  await readToTheEnd()
  const next = { ...assistantMessage('a2', 'r1', 'Say: is how it begins.\n\nSay: Okay.', 'complete'), spoken: null }
  show({ ...first, messages: [...first.messages, next] })
  await readToTheEnd()
  expect(server.read()).toEqual(['One.', 'Say: is how it begins.', 'Okay.'])
})

test('dots after an answer are not read', async () => {
  useVoice.setState({ autoRead: true, mode: 'whole' })
  page()
  show(going('It passed.\n\n...', 'complete'))
  await readToTheEnd()
  expect(server.read()).toEqual(['It passed.'])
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
  // One whose answer stands before the step that kept a sentence: the answer, not the remark after it.
  show({
    ...opened,
    runs: [...opened.runs, run('r3', 'completed')],
    agents: [...opened.agents, agent('r3', 'completed')],
    messages: [
      ...opened.messages,
      assistantMessage('a3', 'r3', 'It greets twice. In a.py.'),
      assistantMessage('a4', 'r3', 'I noted that.'),
    ],
    toolCalls: [toolCall('k', 'r3', 'remember', 'succeeded', '{}', { message_id: 'a3' })],
  })
  await settle()
  expect(server.read().slice(-2)).toEqual(['It greets twice.', 'In a.py.'])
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
  await settle()
  expect(rates()).toEqual([1.5])
  await readToTheEnd()
  expect(server.read()).toEqual(['Here is the code.', 'Code block, 2 lines.', 'See the rule.'])
  expect(server.requests.find(r => r.path === '/voice/say')!.body).toEqual({ text: 'Here is the code.', voice: 3 })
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

  // (All of it is here, and it takes half a minute more: said so, with no bar at 100%.)
  server.models = modelsOf({}, { state: 'unpacking', got: 564_434_061 })
  expect(await screen.findByText('Unpacking and checking')).toBeInTheDocument()
  expect(window).not.toHaveTextContent('100%')
  // (Asked again by itself while one is on its way.)
  server.models = modelsOf()
  expect(await screen.findByText('Both are here: press Talk beside the message box.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Close' }))
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('Settings › Voice: the models, the microphone, the voice, its rate and what is read, remembered in this browser', async () => {
  openVoice()
  const panel = screen.getByRole('region', { name: 'Settings' })
  expect(panel).toHaveTextContent('No sound leaves this computer, and KOLONİ keeps none.')
  expect(panel).not.toHaveTextContent(/online|Gemini|Pitch/)
  const voice = screen.getByRole<HTMLSelectElement>('combobox', { name: 'Voice' })
  expect(voice.options).toHaveLength(22)
  await userEvent.selectOptions(voice, 'Voice 4')
  await screen.findByRole('option', { name: 'Desk microphone' })
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Microphone' }), 'Desk microphone')
  await userEvent.click(screen.getByRole('radio', { name: 'The whole answer' }))
  expect(JSON.parse(localStorage.getItem(VOICE_KEY) ?? '{}')).toMatchObject({ voice: 3, mic: 'desk', mode: 'whole' })
  await userEvent.click(screen.getByRole('button', { name: 'Listen' }))
  await settle()
  expect(server.read()).toContain('This is how the answers will sound.')
  await userEvent.click(screen.getByRole('button', { name: 'Remove: Reads aloud' }))
  expect(server.requests.some(r => r.method === 'DELETE' && r.path === '/voice/models/reading')).toBe(true)
})

/** The samples asked for: how each is read. (Its second sentence is asked for once the first sounds.) */
const says = () => server.requests.filter(r => String(r.body?.text).startsWith('This is how')).map(r => r.body)

test('another voice is heard at once, and another rate once the slider is let go: one sample at a time, the last one', async () => {
  openVoice()
  const voice = screen.getByRole('combobox', { name: 'Voice' })
  // (In one go: on a slow machine two of userEvent's are further apart than the rest that has a sample made.)
  fireEvent.change(voice, { target: { value: '1' } })
  fireEvent.change(voice, { target: { value: '4' } })
  await waitFor(() => expect(playing()).toBe(1))
  expect(says()).toEqual([expect.objectContaining({ voice: 4 })])
  expect(rates()).toEqual([1])
  const rate = screen.getByRole<HTMLInputElement>('slider', { name: 'Rate' })
  fireEvent.input(rate, { target: { value: '1.4' } }) // (on the way)
  await act(() => new Promise(resolve => setTimeout(resolve, 250)))
  expect(says()).toHaveLength(1)
  fireEvent(rate, new Event('change', { bubbles: true }))
  await waitFor(() => expect(says()).toHaveLength(2))
  expect(says()[1]).toMatchObject({ voice: 4 })
  await settle()
  expect(rates()).toEqual([1, 1.4])
  expect(playing()).toBe(1)
})

test('after the ten voices come those mixed of two, each told of which; the last one is kept and read with', async () => {
  localStorage.setItem(VOICE_KEY, JSON.stringify({ voice: 21 }))
  vi.resetModules()
  const { useVoice: again } = await import('./voice')
  expect(again.getState().voice).toBe(21)
  openVoice()
  const voice = screen.getByRole('combobox', { name: 'Voice' })
  const names = within(voice)
    .getAllByRole('option')
    .map(one => one.textContent)
  expect(names).toHaveLength(22)
  expect(names.slice(9, 12)).toEqual(['Voice 10', 'Voice 11 (1 and 2)', 'Voice 12 (1 and 4)'])
  expect(names[21]).toBe('Voice 22 (5 and 7)')
  fireEvent.change(voice, { target: { value: '21' } })
  await waitFor(() => expect(says()).toEqual([expect.objectContaining({ voice: 21 })]))
})

test('Settings closed right after a choice read nothing any more; Listen pressed right after one reads it once', async () => {
  const { unmount } = openVoice()
  fireEvent.change(screen.getByRole('combobox', { name: 'Voice' }), { target: { value: '3' } })
  unmount()
  await act(() => new Promise(resolve => setTimeout(resolve, 250)))
  expect(says()).toEqual([])
  openVoice()
  fireEvent.change(screen.getByRole('combobox', { name: 'Voice' }), { target: { value: '4' } })
  fireEvent.click(screen.getByRole('button', { name: 'Listen' }))
  await act(() => new Promise(resolve => setTimeout(resolve, 250)))
  expect(says()).toEqual([expect.objectContaining({ voice: 4 })])
})

test('a sample that cannot be read says why; without the voice on this computer nothing plays and it says what to download', async () => {
  server.refuse['/voice/say'] = { status: 503, detail: 'The voice failed: no room.' }
  openVoice()
  await userEvent.click(screen.getByRole('button', { name: 'Listen' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('The voice failed: no room.')
  act(() => useVoice.setState({ models: modelsOf({ state: 'none' }) }))
  expect(screen.getByText('To hear the voice, download “Reads aloud” above.')).toBeInTheDocument()
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Voice' }), 'Voice 3')
  await act(() => new Promise(resolve => setTimeout(resolve, 250)))
  expect(says()).toHaveLength(1)
})

const trying = () => screen.getByRole('group', { name: 'Try the microphone' })
const tryIt = () => userEvent.click(screen.getByRole('button', { name: 'Try the microphone' }))

test('trying the microphone shows how loud it comes and the words as they are written, and sends nothing to a chat', async () => {
  openVoice()
  await tryIt()
  const meter = () => screen.getByRole<HTMLMeterElement>('meter', { name: 'Microphone level' })
  expect(meter().getAttribute('aria-valuetext')).toBe('hears nothing')
  await speak({ state: 'hearing', partial: 'merhaba' }, 3000)
  expect(meter().getAttribute('aria-valuetext')).toBe('hears you')
  expect(meter().value).toBeGreaterThan(0.5)
  expect(trying()).toHaveTextContent('Hears you“merhaba”')
  await speak(saying('Merhaba, nasılsın?'), 0)
  await speak(saying('Dur.', false, 'stop'), 0)
  expect(meter().value).toBe(0)
  expect(trying()).toHaveTextContent('“Merhaba, nasılsın? Dur.”')
  await userEvent.click(screen.getByRole('button', { name: 'Stop trying' }))
  expect(mic.closed).toBe(1)
  expect(screen.queryByRole('meter')).toBeNull()
  expect(server.requests.filter(r => r.method !== 'GET' && !/^\/voice\/(listen|hear)/.test(r.path))).toEqual([])
})

test('a try ends after 15 seconds without a word, not while the model opens; another microphone takes over in it', async () => {
  openVoice()
  await tryIt()
  await settle()
  const start = Date.now()
  const at = vi.spyOn(Date, 'now')
  at.mockReturnValue(start + 40_000)
  await speak({ open: false })
  expect(trying()).toHaveTextContent('Opening the model')
  at.mockReturnValue(start + 54_000)
  await speak()
  expect(trying()).toHaveTextContent('Hears nothing')
  await screen.findByRole('option', { name: 'Desk microphone' })
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Microphone' }), 'Desk microphone')
  await settle()
  expect(mic.opened).toEqual(['', 'desk'])
  await speak({}, 0, 9)
  expect(trying()).toHaveTextContent('Nothing comes from this microphone. Choose another above')
  at.mockReturnValue(start + 56_000)
  await speak({}, 0)
  expect(screen.getByRole('button', { name: 'Try the microphone' })).toBeInTheDocument()
  expect(mic.closed).toBe(2)
  // (Still said, now that it is over.)
  expect(trying()).toHaveTextContent('Nothing comes from this microphone')
})

test('a try ends a talk that is on; one that cannot begin says why; without its model it says what to download', async () => {
  page()
  openVoice()
  await userEvent.click(screen.getByRole('button', { name: 'Talk' }))
  await settle()
  await tryIt()
  await settle()
  expect(screen.getByRole('button', { name: 'Talk' })).toHaveAttribute('aria-pressed', 'false')
  expect(screen.getByRole('button', { name: 'Stop trying' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Stop trying' }))
  mic.fails = 'NotAllowedError'
  await tryIt()
  await settle()
  expect(trying()).toHaveTextContent('The microphone was not allowed.')
  act(() => useVoice.setState({ models: modelsOf({}, { state: 'none' }) }))
  expect(screen.getByRole('button', { name: 'Try the microphone' })).toBeDisabled()
  expect(trying()).toHaveTextContent('To try it, download “Writes down what you say” above.')
})

test('whether any words cut the reading, or only those to stop, goes with the sound', async () => {
  openVoice()
  await tryIt()
  await speak()
  await userEvent.click(screen.getByRole('switch', { name: 'Let me interrupt while it reads' }))
  await speak()
  const sent = server.requests
    .filter(r => r.path.startsWith('/voice/hear'))
    .map(r => /interrupt=(\w+)/.exec(r.path)![1])
  expect(sent).toEqual(['true', 'false'])
  expect(JSON.parse(localStorage.getItem(VOICE_KEY)!)).toMatchObject({ interrupt: false })
})

test('how long a talk waits is chosen and kept; a try of the microphone waits for nothing', async () => {
  openVoice()
  expect(screen.getByRole('radio', { name: 'Normal, 1.5 s' })).toBeChecked()
  await userEvent.click(screen.getByRole('radio', { name: 'Long, 2.5 s' }))
  expect(JSON.parse(localStorage.getItem(VOICE_KEY)!)).toMatchObject({ pause: 2.5 })
  await tryIt()
  await speak()
  expect(server.requests.at(-1)!.path).toContain('pause=0&now=false')
})

test('Written down by: what is chosen goes to KOLONİ, what the card needs is downloaded there alone, and what writes is said', async () => {
  server.models = withCard({ state: 'none' }, { why: 'what the graphics card needs is not downloaded' })
  openVoice()
  const group = () => document.getElementById('set-row-writer')!
  const status = () => within(group()).getByRole('status')
  await waitFor(() => expect(group()).toBeInTheDocument())
  await waitFor(() =>
    expect(status()).toHaveTextContent('The processor writes: what the graphics card needs is not downloaded.'),
  )
  expect(screen.getByRole('radio', { name: 'Automatic' })).toBeChecked()
  const sent = () => server.requests.filter(r => r.method !== 'GET').map(r => [r.method, r.path, r.body])
  expect(sent()).toEqual([]) // (never by itself)

  server.models = withCard({}, { by: 'card' })
  await userEvent.click(screen.getByRole('button', { name: 'Download: Writes down on the graphics card' }))
  await waitFor(() => expect(status()).toHaveTextContent('The graphics card writes, from the next time you talk.'))
  server.models = withCard({}, { choice: 'card', why: 'no room on it', failed: true })
  await userEvent.click(screen.getByRole('radio', { name: 'Graphics card' }))
  await waitFor(() => expect(status()).toHaveTextContent('The processor writes: no room on it.'))
  server.models = withCard({}, { choice: 'card', by: 'card', card: 'NVIDIA GeForce RTX 5070 Ti' })
  await userEvent.click(screen.getByRole('button', { name: 'Try the graphics card again' }))
  await waitFor(() => expect(status()).toHaveTextContent('The graphics card writes: NVIDIA GeForce RTX 5070 Ti.'))
  expect(screen.queryByRole('button', { name: 'Try the graphics card again' })).toBeNull()
  expect(sent()).toEqual([
    ['POST', '/voice/models/card', {}],
    ['PUT', '/voice/writer', { choice: 'card' }],
    ['PUT', '/voice/writer', { choice: 'card' }],
  ])
})

test('an older look at the models that is answered late does not take a newer one’s place', async () => {
  const answers: ((models: unknown) => void)[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify(await new Promise(resolve => answers.push(resolve))))),
  )
  const older = loadModels()
  const newer = loadModels()
  answers[1](modelsOf({ state: 'none' }))
  await newer
  answers[0](modelsOf())
  await older
  expect(useVoice.getState().models).toEqual(modelsOf({ state: 'none' }))
})

test('the window that Talk opens asks for the two parts it needs, never the graphics card’s', async () => {
  server.models = withCard({ state: 'none' }, {})
  useVoice.setState({ models: server.models, asks: true })
  page()
  const window = screen.getByRole('dialog', { name: 'Talk with KOLONİ' })
  expect(window).toHaveTextContent('Both are here')
  expect(window).not.toHaveTextContent('graphics card')
})

test('where KOLONİ has no library for this computer the processor writes, and it says why', async () => {
  openVoice()
  expect(await screen.findByText('The processor writes: no library for this computer.')).toBeInTheDocument()
  expect(screen.getByRole('radio', { name: 'Processor' })).toBeDisabled()
})

test('where what runs the models is not installed, Settings say so', () => {
  useVoice.setState({ models: modelsOf({}, {}, false) })
  openVoice()
  expect(screen.getByRole('note')).toHaveTextContent('is not installed with KOLONİ')
  expect(screen.getByRole('button', { name: 'Listen' })).toBeDisabled()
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
      pause: 60,
      gemini: true,
    }),
  )
  vi.resetModules()
  const { useVoice: again } = await import('./voice')
  const { autoRead, mode, voice, rate, style, interrupt, pause, mic: chosen } = again.getState()
  expect({ autoRead, mode, voice, rate, style, interrupt, pause, mic: chosen }).toEqual({
    ...DEFAULTS,
    autoRead: true,
    mode: 'whole',
    rate: 1.2,
    style: 'calm',
  })
})
