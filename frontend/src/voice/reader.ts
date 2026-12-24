/**
 * Reading aloud (slice 32a; since 0.2.2 with the voice on this computer): each text goes to KOLONİ, which hands back its
 * sound (app/api/voice.py); they are played in the order given. A text is asked for once the one before it starts to
 * sound: one ahead, so a stop leaves nothing at work.
 */
import { keyHeader } from '../api/client'

export interface SpeakHow {
  /** One of the ten, 0 to 9. */
  voice: number
  /** How fast it is played, its pitch kept: the voice itself always reads at its natural pace, faster it swallows words. */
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
    return Number.parseInt(localStorage.getItem(READS) ?? '0', 10) > Date.now()
  } catch {
    return false
  }
}

/** The most the app takes in one text (schemas_voice.VoiceSayIn). */
export const MOST = 4000

async function sound(text: string, voice: number, signal: AbortSignal): Promise<Blob> {
  let res: Response
  try {
    res = await fetch('/api/voice/say', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...keyHeader() },
      body: JSON.stringify({ text, voice }),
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

/** The sound that plays: it stands still, or goes on from there. */
type Now = { rest: () => void; go: () => void }

/** Plays `blob` at `rate` to its end, or until `signal` stops it; `onStart` once it sounds. Its address is let go either way. */
function play(
  blob: Blob,
  rate: number,
  signal: AbortSignal,
  onStart: () => void,
  hand: (now: Now) => void,
): Promise<void> {
  const url = URL.createObjectURL(blob)
  const audio = new Audio(url)
  audio.playbackRate = rate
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
    const go = () =>
      void audio.play().then(onStart, (err: unknown) => {
        const name = (err as Error | undefined)?.name
        if (name === 'AbortError') return // (it was told to rest before it sounded)
        end(
          name === 'NotAllowedError'
            ? new Error('The browser plays sound only after you click on the page.')
            : err instanceof Error
              ? err
              : new Error(String(err)),
        )
      })
    hand({ rest: () => audio.pause(), go })
    go()
  })
}

/** Something to wait for while it is shut. */
function gate() {
  let open = () => {}
  const self = {
    shut: null as Promise<void> | null,
    set(shut: boolean) {
      if (shut) self.shut ??= new Promise(resolve => (open = resolve))
      else {
        self.shut = null
        open()
      }
    },
  }
  return self
}

/** What reads aloud. On a failure what waited is given up, and `onFail` hears why. */
export function makeReader(onFail: (why: string) => void) {
  // The last sound queued (the next plays after it), and the start of the last one (the next is asked for then).
  let played: Promise<unknown> = Promise.resolve()
  let started: Promise<unknown> = Promise.resolve()
  let round = new AbortController()
  const held = gate() // (the user speaks: `hold`)
  const still = gate() // (they may have begun to over a reading: `rest`)
  let now: Now | null = null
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
    hold: held.set,
    /**
     * The user may have begun to speak over it, or it was not them: what sounds stands still, then goes on from there.
     * (`sounding` stays: what is heard was said over a reading.)
     */
    rest(on: boolean) {
      if (on === (still.shut !== null)) return
      still.set(on)
      if (on) now?.rest()
      else now?.go()
    },
    /** `begins`: the first text of a reading, which waits while the user speaks. */
    speak(text: string, how: SpeakHow, onEnd?: () => void, begins = false) {
      const { signal } = round
      const before = started
      let begun = () => {}
      started = new Promise<void>(resolve => (begun = resolve))
      const coming = before.then(() => (signal.aborted ? null : sound(text, how.voice, signal)))
      coming.catch(() => {}) // (heard below, in its turn)
      played = played.then(async () => {
        try {
          const blob = await coming
          while (!signal.aborted && ((begins && held.shut) || still.shut)) await (still.shut ?? held.shut)
          if (blob && !signal.aborted) {
            sounds(true)
            self.count += 1
            await play(blob, how.rate, signal, begun, playing => (now = playing))
          }
        } catch (err) {
          if (!signal.aborted) {
            self.cancel()
            onFail(err instanceof Error ? err.message : String(err))
          }
        } finally {
          now = null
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
      now = null
      still.set(false)
      if (held.shut) {
        // (what waited for the user is over; what comes next waits anew)
        held.set(false)
        held.set(true)
      }
    },
  }
  return self
}
