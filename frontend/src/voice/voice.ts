/**
 * How answers are read aloud, as this browser keeps it, what is being read right now (slice 32a), and which of the
 * speech models are on this computer (0.2.2; app/voice).
 */
import { create } from 'zustand'
import { api, errorText } from '../api/client'
import type { VoiceModels, VoicePart } from '../api/types'
import { makeReader, MOST } from './reader'
import { sentences, speakable } from './speakable'

export interface VoiceSettings {
  /** The Lead's answers are read as they come (while the user talks, they are anyway). */
  autoRead: boolean
  /** Read all of it as it is written, or the short line the Lead adds to be said. */
  mode: 'whole' | 'summary'
  /** One of `VOICES`, counted from 0. */
  voice: number
  rate: number
  /** The microphone's id in this browser; '': the browser's own choice. */
  mic: string
  /** Any words of the user's cut the reading; else only those to stop. */
  interrupt: boolean
  /** The seconds of silence after which what is said in a talk is sent: one of `PAUSES`. */
  pause: number
  /** How the Lead speaks, in the user's words: sent with the message (at most 300 characters). */
  style: string
}

export const VOICE_KEY = 'koloni-voice'
/** Each half and half of two of the model's own ten (worker.py's `MIXES`), here counted from 1. */
const MIXES = [
  '1 and 2',
  '1 and 4',
  '2 and 5',
  '3 and 4',
  '3 and 5',
  '6 and 7',
  '6 and 9',
  '7 and 10',
  '8 and 9',
  '8 and 10',
  '2 and 8',
  '5 and 7',
]
export const VOICES = [
  ...Array.from({ length: 10 }, (_, at) => `Voice ${at + 1}`),
  ...MIXES.map((two, at) => `Voice ${at + 11} (${two})`),
]
export const PAUSES = [
  [0.8, 'Short (0.8 s)'],
  [1.5, 'Normal (1.5 s)'],
  [2.5, 'Long (2.5 s)'],
] as const
export const DEFAULTS: VoiceSettings = {
  autoRead: false,
  mode: 'summary',
  voice: 0,
  rate: 1,
  mic: '',
  interrupt: true,
  pause: 1.5,
  style: '',
}

/** A number within these, or `usual`. */
const within = (kept: unknown, least: number, most: number, usual: number) =>
  typeof kept === 'number' && kept >= least && kept <= most ? kept : usual

/** What this browser kept. (Before 0.2.2 `voice` was a browser voice's name; what else it kept then is let go.) */
function stored(): VoiceSettings {
  try {
    const kept = JSON.parse(localStorage.getItem(VOICE_KEY) ?? '{}') as Partial<Record<keyof VoiceSettings, unknown>>
    const { autoRead, mode, voice, rate, mic, interrupt, pause, style } = kept
    return {
      autoRead: autoRead === true,
      mode: mode === 'whole' ? 'whole' : 'summary',
      voice: Math.floor(within(voice, 0, VOICES.length - 1, 0)),
      rate: within(rate, 0.5, 2, 1),
      mic: typeof mic === 'string' ? mic : '',
      interrupt: interrupt !== false,
      pause: PAUSES.find(([one]) => one === pause)?.[0] ?? DEFAULTS.pause,
      style: typeof style === 'string' ? style : '',
    }
  } catch {
    return DEFAULTS
  }
}

interface VoiceState extends VoiceSettings {
  /** The message being read aloud, while it is. */
  speaking: string | null
  /** Grows at every stop: a reading that was going on does not pick up again after it. */
  stops: number
  /**
   * What was said of an answer the Lead wrote no line to say for: its first sentences.
   * shortcut: kept in memory only, so its "Said aloud" line is gone on reload; upgrade to a server field if the user misses it.
   */
  fromStart: Record<string, string>
  /** The user talks with the Orchestrator (Talk): what it answers is read as with Auto-read. */
  talking: boolean
  /** The speech models on this computer; null until they are known. */
  models: VoiceModels | null
  /** The window that downloads them is open. */
  asks: boolean
  /** Why it could not be read aloud, till the user moves on. */
  failed: string | null
  set(change: Partial<VoiceSettings>): void
}

export const useVoice = create<VoiceState>()(set => ({
  ...stored(),
  speaking: null,
  stops: 0,
  fromStart: {},
  talking: false,
  models: null,
  asks: false,
  failed: null,
  set(change) {
    set(change)
    const { autoRead, mode, voice, rate, mic, interrupt, pause, style } = useVoice.getState()
    try {
      localStorage.setItem(VOICE_KEY, JSON.stringify({ autoRead, mode, voice, rate, mic, interrupt, pause, style }))
    } catch {
      // the choice just does not persist
    }
  },
}))

/** What reads aloud. */
export const reader = makeReader(failed => useVoice.setState({ failed }))

const partOf = (models: VoiceModels | null, name: VoicePart['name']) => models?.parts.find(part => part.name === name)

/** Whether a part of the speech models can be used: it is downloaded, and what runs it is installed. */
export const ready = (s: { models: VoiceModels | null }, name: VoicePart['name']) =>
  s.models?.package === true && partOf(s.models, name)?.state === 'here'

let next: ReturnType<typeof setTimeout> | undefined
// The looks begun, and the newest one shown: an older one answered after it is let go.
let looks = 0
let shown = 0

/** Asks which speech models are here - again in half a second, while one is on its way. */
export async function loadModels(): Promise<void> {
  clearTimeout(next)
  const mine = ++looks
  const models = await api.get<VoiceModels>('/voice/models').catch(() => null)
  if (!models?.parts || mine < shown) return
  shown = mine
  useVoice.setState({ models })
  if (models.parts.some(part => part.state === 'downloading' || part.state === 'unpacking'))
    next = setTimeout(() => void loadModels(), 500)
}

/** Downloads parts of the speech models; answers why not, or null. */
export async function download(names: VoicePart['name'][]): Promise<string | null> {
  try {
    for (const name of names) await api.post(`/voice/models/${name}`)
    return null
  } catch (err) {
    return errorText(err)
  } finally {
    await loadModels()
  }
}

/** Takes a part off the disk, or stops its download; answers why not, or null. */
export async function remove(name: VoicePart['name']): Promise<string | null> {
  try {
    await api.delete(`/voice/models/${name}`)
    return null
  } catch (err) {
    return errorText(err)
  } finally {
    await loadModels()
  }
}

/** What is to write down what the user says; a graphics card that failed is tried again. Answers why not, or null. */
export async function chooseWriter(choice: VoiceModels['writer']['choice']): Promise<string | null> {
  try {
    await api.put('/voice/writer', { choice })
    return null
  } catch (err) {
    return errorText(err)
  } finally {
    await loadModels()
  }
}

/** Why nothing can be read aloud as things stand; null when it can. */
export function cannotRead(): string | null {
  if (typeof Audio === 'undefined') return 'This browser cannot play sound.'
  return ready(useVoice.getState(), 'reading') ? null : 'The voice is not on this computer yet: press to download it.'
}

// Texts still to be read for the message being read; a stop makes the old ones' ends count for nothing.
let left = 0
let round = 0

/** A text cut where the app would refuse it. */
const cut = (part: string) =>
  Array.from({ length: Math.ceil(part.length / MOST) }, (_, i) => part.slice(i * MOST, (i + 1) * MOST))

/** Reads `text` aloud for message `id`, sentence by sentence. `after`: queued behind what is being read, not instead of it. */
export function read(id: string, text: string, after = false) {
  if (cannotRead()) return
  if (!after) {
    stopReading()
    useVoice.setState({ failed: null })
  }
  const { done, rest } = sentences(`${text} `)
  const parts = [...done, rest].filter(Boolean).flatMap(cut)
  if (parts.length === 0) return
  const { voice, rate } = useVoice.getState()
  const mine = round
  const begins = left === 0
  left += parts.length
  // shortcut: one count for all that is queued, so ■ moves to the newer answer while an older one's
  // sentences are still read; upgrade to a count per answer if that confuses anyone.
  useVoice.setState({ speaking: id })
  const ended = () => {
    if (mine !== round) return
    left -= 1
    if (left === 0) useVoice.setState({ speaking: null })
  }
  parts.forEach((part, at) => reader.speak(part, { voice, rate }, ended, begins && at === 0))
}

const SAMPLE = 'This is how the answers will sound. Yanıtlar böyle okunacak.'
let soon: ReturnType<typeof setTimeout> | undefined
/** The voice as it sounds (Settings › Voice). */
export function readSample() {
  clearTimeout(soon)
  read('preview', SAMPLE)
}
/** The same once the choice rests, so that arrow keys through the voices do not have each of them made. */
export function readSampleSoon() {
  clearTimeout(soon)
  soon = setTimeout(readSample, 200)
}
/** (Settings closed: it is not read any more.) */
export const noSample = () => clearTimeout(soon)

/** Reads a whole answer: its words, with code passed over. */
export function readAnswer(id: string, markdown: string) {
  read(id, speakable(markdown))
}

/** Stops reading, and whatever was going to be read of it: typing, the mic, sending, Stop. */
export function stopReading() {
  round += 1
  left = 0
  reader.cancel()
  useVoice.setState(s => ({ speaking: null, stops: s.stops + 1 }))
}
