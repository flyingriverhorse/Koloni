/**
 * One listening: the microphone's sound goes to KOLONİ in pieces of a quarter of a second, one request at a time, and
 * each answer says what came of it (app/api/voice.py). One at a time in the page: Talk, Dictate and Settings' try of the
 * microphone take it from each other. Another microphone chosen meanwhile takes the place of the open one.
 */
import { api, errorText } from '../api/client'
import type { Heard } from '../api/types'
import { openMic, RATE } from './mic'
import { tabReads } from './reader'
import { reader, useVoice } from './voice'

const PIECE = RATE / 4
/** The most the server takes at once: ten seconds. */
const MOST = RATE * 10
/** A microphone that gives nothing at all for this long is not the one the user speaks into. */
const SILENT = RATE * 8
/** As loud as plain silence ever is: a live microphone's own noise is over it (Kovan's measure). */
const NOTHING = 0.0004

export interface Ears {
  /** What is said goes on over the pause the user chose (Talk); else each part of it is over at a short one. */
  waits?: boolean
  onHeard: (heard: Heard) => void
  /** How loud the piece that just came is (`level`). */
  onLevel?: (loud: number) => void
  /** The microphone has given nothing but plain silence so far, or now it gives more. */
  onSilent?: (silent: boolean) => void
  /** It is over, once: null, or why. `finished`: all that was said before `finish` is written down. */
  onEnd: (error: string | null, finished: boolean) => void
}

export interface Listening {
  /** Silence goes on in the microphone's place, or its sound again. */
  mute: (on: boolean) => void
  /** What was said so far is over, without waiting for the pause. */
  now: () => void
  /** No more is heard; the words not written down yet still come, then its end. */
  finish: () => void
  /** Over at once: nothing more comes of it. */
  stop: () => void
}

let current: { stop: () => void; dictates: boolean } | null = null

/** Ends the dictation going on, if one is (the user types): nothing more of it is written into the box. */
export function stopDictating() {
  if (current?.dictates) current.stop()
}

/** How loud a piece is: its root mean square, 0 to 1. */
const level = (sound: Int16Array) =>
  Math.sqrt(sound.reduce((sum, one) => sum + (one / 32768) ** 2, 0) / Math.max(1, sound.length))

/** Listens until it is finished or stopped, or fails. */
export function listen(ears: Ears, dictates = false): Listening {
  current?.stop()
  let listener: string | null = null
  // Each with whether KOLONİ read aloud as it was taken: it may wait long for its turn.
  let waiting: { sound: Int16Array<ArrayBuffer>; reading: boolean }[] = []
  let close = () => {}
  let [over, busy, muted, last, silent] = [false, false, false, false, false]
  // How long nothing at all came of this microphone. Heard once, it is the right one: the browser takes the noise out,
  // so a user who is quiet may be plain silence too.
  let quiet = 0
  let atOnce = false
  let works = false
  let mic = 0 // (which opening of a microphone: one that comes late is closed)

  function end(error: string | null, finished = false) {
    if (over) return
    over = true
    unwatch()
    close()
    if (current === mine) current = null
    ears.onEnd(error, finished)
  }

  function onSound(sound: Int16Array<ArrayBuffer>) {
    if (over || last) return
    const loud = level(sound)
    ears.onLevel?.(loud)
    works ||= !muted && loud > NOTHING
    quiet = muted || works ? 0 : quiet + sound.length
    if (silent !== quiet > SILENT) ears.onSilent?.((silent = !silent))
    waiting.push({ sound: muted ? new Int16Array(sound.length) : sound, reading: reader.sounding || tabReads() })
    void send()
  }

  /** The pieces that go next, as many as were taken alike, and how they are asked. */
  function next() {
    let size = 0
    const reading = waiting[0]?.reading ?? false
    const upTo = waiting.findIndex(one => one.reading !== reading || (size += one.sound.length) > MOST)
    const taken = upTo < 0 ? waiting : waiting.slice(0, Math.max(1, upTo))
    waiting = waiting.slice(taken.length)
    const all = waiting.length === 0
    const { interrupt, pause } = useVoice.getState()
    const how = { reading, interrupt, pause: ears.waits ? pause : 0, now: all && atOnce, end: all && last }
    if (all) atOnce = false
    const query = Object.entries(how).map(([name, value]) => `&${name}=${value}`)
    return { sound: taken.map(one => one.sound), ends: how.end, query: query.join('') }
  }

  async function send() {
    const ready = waiting.reduce((sum, one) => sum + one.sound.length, 0)
    if (over || busy || listener === null || (ready < PIECE && !last)) return
    busy = true
    const { sound, ends, query } = next()
    try {
      const heard = await api.upload<Heard>(`/voice/hear?listener=${listener}${query}`, new Blob(sound))
      if (over) return
      ears.onHeard(heard)
      if (ends) end(null, true)
    } catch (err) {
      end(errorText(err))
    } finally {
      busy = false
    }
    void send()
  }

  async function open() {
    close()
    close = () => {}
    const mineIs = ++mic
    quiet = 0
    works = false
    try {
      const opened = await openMic(useVoice.getState().mic, onSound, () => end('The microphone is gone.'))
      if (over || last || mineIs !== mic) opened()
      else close = opened
    } catch (err) {
      if (mineIs === mic) end(errorText(err))
    }
  }

  const mine = { stop: () => end(null), dictates }
  current = mine
  const unwatch = useVoice.subscribe((now, was) => {
    if (now.mic !== was.mic && !last) void open()
  })
  void open()
  api.post<{ listener: string }>('/voice/listen').then(
    begun => {
      listener = begun.listener
      void send()
    },
    err => end(errorText(err)),
  )
  return {
    mute: on => void (muted = on),
    now: () => void (atOnce = true),
    finish() {
      last = true
      close()
      close = () => {}
      void send()
    },
    stop: mine.stop,
  }
}
