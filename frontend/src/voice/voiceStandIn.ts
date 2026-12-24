import { act } from '@testing-library/react'
import { vi } from 'vitest'
import type { Heard, VoiceModels, VoicePart } from '../api/types'
import { DEFAULTS, stopReading, useVoice, type VoiceSettings } from './voice'

// For tests: the server's speech models, the microphone and the speakers, each a stand-in.

const part = (name: VoicePart['name'], over: Partial<VoicePart> = {}): VoicePart => ({
  name,
  state: 'here',
  got: 0,
  size: name === 'reading' ? 128_774_318 : 564_434_061,
  disk: name === 'reading' ? 145_295_768 : 1_037_257_645,
  error: null,
  ...over,
})
export const modelsOf = (
  reading: Partial<VoicePart> = {},
  listening: Partial<VoicePart> = {},
  installed = true,
): VoiceModels => ({
  package: installed,
  parts: [part('reading', reading), part('listening', listening)],
  writer: { choice: 'auto', by: 'processor', card: '', why: 'no library for this computer', failed: false },
})
/** On a computer whose graphics card can write down. */
export const withCard = (card: Partial<VoicePart>, writer: Partial<VoiceModels['writer']>): VoiceModels => {
  const { parts, writer: usual, ...rest } = modelsOf()
  const its = part('card', { size: 618_000_000, disk: 618_000_000, ...card })
  return { ...rest, parts: [...parts, its], writer: { ...usual, why: '', ...writer } }
}

const NOTHING: Heard = { state: 'quiet', open: true, partial: '', said: [], cut: false, holds: false, note: null }

/** A sound being played. */
class Playing {
  static all: Playing[] = []
  onended: (() => void) | null = null
  onerror: (() => void) | null = null
  paused = false
  playbackRate = 1
  play() {
    this.paused = false
    if (!Playing.all.includes(this)) Playing.all.push(this)
    return Promise.resolve()
  }
  pause() {
    this.paused = true
  }
}

export interface Request {
  method: string
  path: string
  body: Record<string, unknown> | null
}

/** What went to the server, and what it says. */
export const server = {
  requests: [] as Request[],
  models: modelsOf(),
  /** What the next pieces of sound come to, in order; then nothing. */
  heard: [] as Partial<Heard>[],
  /** An answer in place of the usual one, by the start of its path. */
  refuse: {} as Record<string, { status: number; detail: string }>,
  /** The bodies of the messages sent. */
  messages: () => server.requests.filter(r => r.method === 'POST' && r.path.endsWith('/messages')).map(r => r.body!),
  /** The texts asked to be read, in order. */
  read: () => server.requests.filter(r => r.path === '/voice/say').map(r => String(r.body!.text)),
}

/** The microphone a test speaks into: which were opened ('' the browser's own choice), how many closed again. */
export const mic = {
  opened: [] as string[],
  closed: 0,
  /** The browser's error, by its name, in place of a microphone. */
  fails: null as string | null,
  sound: null as ((loud: number, seconds: number) => void) | null,
}

/** The browser's own objects under `mic.ts`: its modules are shared between test files, so nothing of ours is mocked. */
function browserMic() {
  Object.defineProperty(navigator, 'mediaDevices', {
    configurable: true,
    value: {
      async getUserMedia({ audio }: { audio: { deviceId?: { exact: string } } }) {
        if (mic.fails) throw new DOMException('no', mic.fails)
        mic.opened.push(audio.deviceId?.exact ?? '')
        return { getTracks: () => [{ stop: () => void mic.closed++ }], getAudioTracks: () => [] }
      },
      enumerateDevices: async () => [
        { kind: 'audioinput', deviceId: 'virtual', label: 'Virtual cable' },
        { kind: 'audioinput', deviceId: 'desk', label: 'Desk microphone' },
      ],
    },
  })
  vi.stubGlobal(
    'AudioContext',
    class {
      sampleRate = 16_000
      audioWorklet = { addModule: async () => {} }
      createMediaStreamSource = () => ({ connect() {} })
      resume = async () => {}
      close = async () => {}
    },
  )
  vi.stubGlobal(
    'AudioWorkletNode',
    class {
      port: { onmessage: ((event: { data: Float32Array }) => void) | null } = { onmessage: null }
      constructor() {
        mic.sound = (loud, seconds) =>
          this.port.onmessage?.({ data: new Float32Array(16_000 * seconds).fill(loud / 32768) })
      }
    },
  )
}

/** A new page's voice, with these settings, and the stand-ins in place. */
export function standIn(change: Partial<VoiceSettings> = {}) {
  server.requests = []
  server.models = modelsOf()
  server.heard = []
  server.refuse = {}
  Object.assign(mic, { opened: [], closed: 0, fails: null, sound: null })
  Playing.all = []
  browserMic()
  useVoice.setState({
    ...DEFAULTS,
    ...change,
    speaking: null,
    stops: 0,
    fromStart: {},
    talking: false,
    models: server.models,
    asks: false,
    failed: null,
  })
  vi.stubGlobal('Audio', Playing)
  URL.createObjectURL = () => 'blob:x'
  URL.revokeObjectURL = () => {}
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const path = url.replace(/^\/api/, '')
      const method = init?.method ?? 'GET'
      const body = typeof init?.body === 'string' ? (JSON.parse(init.body) as Record<string, unknown>) : null
      server.requests.push({ method, path, body })
      const no = Object.entries(server.refuse).find(([start]) => path.startsWith(start) || path.endsWith(start))?.[1]
      if (no) return new Response(JSON.stringify({ detail: no.detail }), { status: no.status })
      const said = path.startsWith('/voice/hear')
        ? { ...NOTHING, ...server.heard.shift() }
        : path === '/voice/listen'
          ? { listener: 'l1' }
          : path.startsWith('/voice/models')
            ? server.models
            : path.endsWith('/messages')
              ? { message: null, run: { id: 'new' }, queued_why: null }
              : method === 'POST'
                ? {}
                : []
      return new Response(JSON.stringify(said), { status: 200 })
    }),
  )
}

/** Everything on its way comes in. */
export const settle = () => act(async () => void (await new Promise(resolve => setTimeout(resolve, 5))))

/** A quarter of a second is spoken (`loud` 0: plain silence), and comes to `heard`. */
export async function speak(heard: Partial<Heard> = {}, loud = 1000, seconds = 0.25) {
  server.heard.push(heard)
  await settle()
  await act(async () => mic.sound?.(loud, seconds))
  await settle()
}

/** What is said and over. */
export const saying = (text: string, over = false, order: Heard['said'][number]['order'] = ''): Partial<Heard> => ({
  said: [{ text, over, order, unsure: false }],
})

/** The sound that plays now ends, and the next, till all that waits is read. */
export async function readToTheEnd() {
  await settle()
  while (Playing.all.length) {
    const one = Playing.all.shift()!
    if (!one.paused) act(() => one.onended?.())
    await settle()
  }
}

/** What plays now, not paused. */
export const playing = () => Playing.all.filter(one => !one.paused).length

/** How fast each sound that began is played. */
export const rates = () => Playing.all.map(one => one.playbackRate)

/** The page goes: nothing is read or listened to any more. */
export function gone() {
  act(() => stopReading())
  vi.unstubAllGlobals()
  Reflect.deleteProperty(navigator, 'mediaDevices')
  vi.restoreAllMocks()
}
