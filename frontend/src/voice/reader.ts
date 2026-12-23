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
  const self = {
    /** A sound of its comes out of the speakers now: what is heard meanwhile may be it. */
    sounding: false,
    speak(text: string, how: SpeakHow, onEnd?: () => void) {
      const { signal } = round
      const before = started
      let begun = () => {}
      started = new Promise<void>(resolve => (begun = resolve))
      const coming = before.then(() => (signal.aborted ? null : sound(text, how, signal)))
      coming.catch(() => {}) // (heard below, in its turn)
      played = played.then(async () => {
        try {
          const blob = await coming
          if (blob && !signal.aborted)
            await play(blob, signal, () => {
              self.sounding = !signal.aborted
              begun()
            })
        } catch (err) {
          if (!signal.aborted) {
            self.cancel()
            onFail(err instanceof Error ? err.message : String(err))
          }
        } finally {
          self.sounding = false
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
      self.sounding = false
    },
  }
  return self
}
