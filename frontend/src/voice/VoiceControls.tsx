import { Microphone, SpeakerHigh, Stop, X } from '@phosphor-icons/react'
import { useEffect, useId, useRef, useState } from 'react'
import type { Message } from '../api/types'
import { type Listening, listen } from './listen'
import { tabReads } from './reader'
import { cannotRead, noSample, readAnswer, readSample, ready, stopReading, useVoice } from './voice'

/** Opens the window that downloads the speech models. */
export const askForModels = () => useVoice.setState({ asks: true })

/** 🔊 over an answer of the Lead's: reads it all aloud; ■ while it reads - Auto-read's too, while it is still written. */
export function ReadAloud({ id, content, written }: { id: string; content: string; written: boolean }) {
  const speaking = useVoice(s => s.speaking === id)
  useVoice(s => s.models) // (what can be read changes with them)
  if (!written && !speaking) return null
  const why = cannotRead()
  return (
    <button
      type="button"
      className="icon-btn read-aloud"
      aria-label={speaking ? 'Stop reading' : 'Read aloud'}
      title={why ?? (speaking ? 'Stop reading' : 'Read aloud')}
      onClick={() => (speaking ? stopReading() : why ? askForModels() : readAnswer(id, content))}
    >
      {speaking ? <Stop size={14} weight="fill" /> : <SpeakerHigh size={14} />}
    </button>
  )
}

/** Under an answer: what was said aloud of it - the Lead's own line, or its first sentences, said so. */
export function SaidAloud({ message }: { message: Message }) {
  const fromStart = useVoice(s => s.fromStart[message.id])
  const said = message.spoken ?? fromStart
  if (!said) return null
  return (
    <div className="msg-said">
      <span className="muted">
        {message.spoken ? 'Said aloud: ' : 'Said aloud, read from the start of the answer: '}
      </span>
      {said}
    </div>
  )
}

/** Beside the message box: the Lead's answers read aloud as they come, or not. */
export function AutoRead() {
  const on = useVoice(s => s.autoRead)
  const mode = useVoice(s => s.mode)
  const about = useId()
  useVoice(s => s.models)
  const what = mode === 'whole' ? 'the whole answer, as it is written' : 'a summary, when the work ends'
  const why = cannotRead()
  const says = why ?? (on ? `Auto-read is on: ${what}.` : 'Auto-read is off: answers are read from their 🔊 button.')
  return (
    <button
      type="button"
      className="icon-btn composer-auto-read"
      aria-label="Auto-read"
      aria-pressed={on}
      aria-describedby={about}
      title={says}
      onClick={() => {
        if (on) stopReading()
        else if (why) return askForModels()
        useVoice.getState().set({ autoRead: !on })
      }}
    >
      <SpeakerHigh size={15} weight={on ? 'fill' : 'regular'} />
      <span id={about} className="visually-hidden">
        {says}
      </span>
    </button>
  )
}

/** Beside the message box: why it could not be read aloud. */
export function ReadFailed() {
  const failed = useVoice(s => s.failed)
  if (!failed) return null
  const dismiss = () => useVoice.setState({ failed: null })
  return (
    <div role="alert" className="alert voice-failed">
      {failed}
      <button type="button" className="icon-btn" aria-label="Dismiss" title="Dismiss" onClick={dismiss}>
        <X size={12} />
      </button>
    </div>
  )
}

/** Settings › Voice: hear the voice as it is set - or what it needs first. */
export function VoiceListen() {
  const canRead = useVoice(s => ready(s, 'reading'))
  useEffect(() => noSample, [])
  return (
    <>
      <button type="button" className="btn btn-small" disabled={!canRead} onClick={readSample}>
        <SpeakerHigh size={13} />
        Listen
      </button>
      {!canRead && <span className="muted">To hear the voice, download “Reads aloud” above.</span>}
      <ReadFailed />
    </>
  )
}

/**
 * The microphone: what is said is written into the message box where the cursor is, as it is
 * heard. Nothing is sent by itself. Pressed again, it stops once the last words are written;
 * once the user types, at once.
 */
export function Dictate({
  onStart,
  onText,
  onError,
}: {
  onStart: () => { before: string; after: string }
  /** `over`: some of it was said while KOLONİ read aloud, and may be its voice. */
  onText: (text: string, over: boolean) => void
  onError: (why: string | null) => void
}) {
  const [state, setState] = useState<'off' | 'listening' | 'finishing'>('off')
  const listening = useRef<Listening>(null)
  const canListen = useVoice(s => ready(s, 'listening'))
  useEffect(() => () => listening.current?.stop(), [])
  function start() {
    if (!canListen) return askForModels()
    stopReading()
    onError(null)
    const { before, after } = onStart()
    const gap = before && !/\s$/.test(before) ? ' ' : ''
    const said: string[] = []
    let shown = ''
    let over = false
    setState('listening')
    listening.current = listen(
      {
        onHeard(heard) {
          if (heard.cut) stopReading()
          said.push(...heard.said.map(one => one.text))
          over ||= tabReads() || heard.said.some(one => one.over)
          const text = [...said, heard.partial].filter(Boolean).join(' ')
          // (Only what changed is written: words typed or sent meanwhile are not put back.)
          if (text !== shown) onText(before + gap + text + (after && !/^\s/.test(after) ? ' ' : '') + after, over)
          shown = text
          if (heard.note) onError(heard.note)
        },
        onEnd(why) {
          setState('off')
          if (why) onError(why)
        },
      },
      true,
    )
  }
  function press() {
    if (state === 'off') return start()
    setState('finishing')
    listening.current?.finish()
  }
  return (
    <button
      type="button"
      className="icon-btn composer-mic"
      aria-label="Dictate"
      aria-pressed={state === 'listening'}
      title={
        !canListen
          ? 'Dictate: the model that writes down is not on this computer yet - press to download it'
          : state === 'off'
            ? 'Dictate: what you say is written into the box, and nothing is sent'
            : state === 'listening'
              ? 'Listening: press to stop'
              : 'Writing down the last words'
      }
      onClick={press}
    >
      <Microphone size={15} weight={state === 'off' ? 'regular' : 'fill'} />
    </button>
  )
}
