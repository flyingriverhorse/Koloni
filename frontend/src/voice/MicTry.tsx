import { Microphone } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import type { Heard } from '../api/types'
import { type Listening, listen } from './listen'
import { loadModels, ready, stopReading, useVoice } from './voice'

/** So long without a word, the try is over. */
const QUIET = 15_000

/** How full the bar is for a loudness: from -60 dB, a quiet room, to full. */
const full = (loud: number) => Math.max(0, Math.min(1, 1 + Math.log10(Math.max(loud, 1e-6)) / 3))

/** What the try hears now, in a few words. */
function stateOf(heard: Heard | null, silent: boolean) {
  if (silent) return 'Nothing comes from this microphone. Choose another above'
  if (!heard?.open) return 'Opening the model: you can already talk'
  if (heard.state === 'writing') return 'Writing it down'
  return heard.state === 'quiet' ? 'Hears nothing' : 'Hears you'
}

/**
 * Settings › Voice, under the microphone's choice: speak, and see how loud it comes and what is written down of it.
 * Nothing of it is sent to a chat or kept. The one listening of the page (listen.ts): it ends a talk that is on.
 */
export function MicTry() {
  const trying = useRef<Listening>(null)
  const [on, setOn] = useState(false)
  const [heard, setHeard] = useState<Heard | null>(null)
  const [words, setWords] = useState('')
  const [loud, setLoud] = useState(0)
  const [silent, setSilent] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const canListen = useVoice(s => ready(s, 'listening'))
  useEffect(() => () => trying.current?.stop(), [])

  function start() {
    stopReading()
    setHeard(null)
    setWords('')
    setLoud(0)
    setSilent(false)
    setError(null)
    setOn(true)
    let last = Date.now()
    const mine = listen({
      onHeard(came) {
        setHeard(came)
        if (came.cut) stopReading()
        if (came.said.length) setWords(before => [before, ...came.said.map(one => one.text)].filter(Boolean).join(' '))
        if (came.note) setError(came.note)
        if (!came.open || came.state !== 'quiet' || came.said.length) last = Date.now()
        else if (Date.now() - last > QUIET) mine.stop()
      },
      onLevel: setLoud,
      onSilent: setSilent,
      onEnd(why) {
        setOn(false)
        setError(why)
        void loadModels() // (which card wrote it down, or why none did: WrittenBy)
      },
    })
    trying.current = mine
  }

  const state = stateOf(heard, silent)
  const shown = [words, on && heard?.partial].filter(Boolean).join(' ')
  return (
    <div role="group" aria-label="Try the microphone" className="mic-try">
      <button
        type="button"
        className="btn btn-small"
        disabled={!canListen}
        onClick={() => (on ? trying.current?.stop() : start())}
      >
        <Microphone size={13} weight={on ? 'fill' : 'regular'} />
        {on ? 'Stop trying' : 'Try the microphone'}
      </button>
      {!canListen && <span className="muted">To try it, download “Writes down what you say” above.</span>}
      {on && (
        <meter
          aria-label="Microphone level"
          aria-valuetext={heard?.state === 'hearing' ? 'hears you' : 'hears nothing'}
          value={full(loud)}
        />
      )}
      {/* (A microphone that gave nothing is still said once the try is over.) */}
      <span role="status">{(on || silent) && state}</span>
      {shown && <p>“{shown}”</p>}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}
