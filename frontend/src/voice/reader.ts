/**
 * Reading aloud (slice 32a; since 0.2.2 with the voice on this computer): each text goes to KOLONİ, which hands back its
 * sound (app/api/voice.py); they are played in the order given. A text is asked for once the one before it starts to
 * sound: one ahead, so a stop leaves nothing at work.
 */
import { keyHeader } from '../api/client'

export interface SpeakHow {
  /** One of the ten, 0 to 9. */
  voice: number
  rate: number
}

// The tabs of this browser share the speakers: one that reads aloud says so to the others, till when at most.
// shortcut: two that read at once are one to them, and a tab that crashed as it read counts for five minutes; a mark for
// each tab if that bites. Another browser's reading is not known.
const READS = 'koloni-reads'
const AT_MOST = 5 * 60_000
let mark = ''
function tellTabs(reads: boolean) {
  try {
    if (reads) localStorage.setItem(READS, (mark = `${Date.now() + AT_MOST} ${Math.random()}`))
    else if (localStorage.getItem(READS) === mark) localStorage.removeItem(READS)
  } catch {
    // no storage: a tab knows of its own reading alone
  }
}

/** Whether a tab of this browser reads aloud now, as it says. */
export function tabReads(): boolean {
  try {
    return parseInt(localStorage.getItem(READS) ?? '0') > Date.now()
  } catch {
    return false
  }
}

/** The most the app takes in one text (schemas_voice.VoiceSayIn). */
export const MOST = 4000

async function sound(text: string, how: SpeakHow, signal: AbortSignal): Promise<Blob> {
  let res: Response
  try {
    res = await fetch('/api/voice/say', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...keyHeader() },
      body: JSON.stringify({ text, ...how }),
      signal,
    })
  } catch (err) {
    if (signal.aborted) throw err
    throw new Error('It could not be read aloud: the app could not be reached.')
  }
  if (!res.ok) {
    const data = await res.json().catch(() => null)
    throw new Error(
      typeof data?.detail === 'string' ? data.detail : `It could not be read aloud: the app answered ${res.status}.`,
    )
  }
  return res.blob()
}

/** Plays `blob` to its end, or until `signal` stops it; `onStart` once it sounds. Its address is let go either way. */
function play(blob: Blob, signal: AbortSignal, onStart: () => void): Promise<void> {
  const url = URL.createObjectURL(blob)
  const audio = new Audio(url)
  return new Promise<void>((resolve, reject) => {
    const end = (error?: Error) => {
      audio.pause()
      URL.revokeObjectURL(url)
      signal.removeEventListener('abort', stop)
      if (error) reject(error)
      else resolve()
    }
    const stop = () => end()
    signal.addEventListener('abort', stop)
    audio.onended = stop
    audio.onerror = () => end(new Error('It could not be read aloud: the browser could not play its sound.'))
    audio
      .play()
      .then(onStart, (err: unknown) =>
        end(
          err instanceof Error && err.name === 'NotAllowedError'
            ? new Error('The browser plays sound only after you click on the page.')
            : err instanceof Error
              ? err
              : new Error(String(err)),
        ),
      )
  })
}

/** What reads aloud. On a failure what waited is given up, and `onFail` hears why. */
export function makeReader(onFail: (why: string) => void) {
  // The last sound queued (the next plays after it), and the start of the last one (the next is asked for then).
  let played: Promise<unknown> = Promise.resolve()
  let started: Promise<unknown> = Promise.resolve()
  let round = new AbortController()
  // While the user speaks (`hold`): done when they are.
  let held: Promise<void> | null = null
  let letGo = () => {}
  const sounds = (on: boolean) => {
    self.sounding = on
    tellTabs(on)
  }
  if (typeof window !== 'undefined') window.addEventListener('pagehide', () => tellTabs(false))
  const self = {
    /** A sound of its comes out of the speakers now, or is about to: what is heard meanwhile may be it. */
    sounding: false,
    /** How many sounds have begun: whether anything was read out since. */
    count: 0,
    /** The user speaks, or no more: a reading that has not begun does not begin over them. */
    hold(on: boolean) {
      if (on) held ??= new Promise(resolve => (letGo = resolve))
      else {
        held = null
        letGo()
      }
    },
    /** `begins`: the first text of a reading, which waits while the user speaks. */
    speak(text: string, how: SpeakHow, onEnd?: () => void, begins = false) {
      const { signal } = round
      const before = started
      let begun = () => {}
      started = new Promise<void>(resolve => (begun = resolve))
      const coming = before.then(() => (signal.aborted ? null : sound(text, how, signal)))
      coming.catch(() => {}) // (heard below, in its turn)
      played = played.then(async () => {
        try {
          const blob = await coming
          while (begins && held && !signal.aborted) await held
          if (blob && !signal.aborted) {
            sounds(true)
            self.count += 1
            await play(blob, signal, begun)
          }
        } catch (err) {
          if (!signal.aborted) {
            self.cancel()
            onFail(err instanceof Error ? err.message : String(err))
          }
        } finally {
          sounds(false)
          begun()
          onEnd?.()
        }
      })
    },
    /** Stops reading and drops whatever was waiting to be read. */
    cancel() {
      round.abort()
      round = new AbortController()
      started = Promise.resolve()
      sounds(false)
      if (held) {
        // (what waited for the user is over; what comes next waits anew)
        self.hold(false)
        self.hold(true)
      }
    },
  }
  return self
}
