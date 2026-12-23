import { ChatCircleDots, Microphone, MicrophoneSlash, X } from '@phosphor-icons/react'
import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import type { Heard } from '../api/types'
import { type Listening, listen } from './listen'
import { ready, stopReading, useVoice } from './voice'
import { askForModels } from './VoiceControls'
import { MicChoice } from './VoiceSettings'

const UNSURE =
  'What was heard over the reading may be the voice that reads, so it was not sent. It is in the box: send it if you said it.'

interface With {
  /** The chat it is in; '' before there is one. Another chat ends it. */
  scope: string
  /** An answer is being made: what is said goes into it. */
  running: boolean
  /** The Orchestrator's question waits: what is said answers it. */
  asks: boolean
  onStop: () => void
  /** Sends what was said; `over`: KOLONİ read aloud at some moment of it. Answers the turn it went into; throws where it did not go. */
  onSay: (words: string, over: boolean) => Promise<string>
  /** Stops a turn, where it still goes on. */
  onStopTurn: (turn: string) => void
  /** Puts what was said and did not go into the box, and says why (`err`). */
  onKeep: (words: string, over: boolean, err?: unknown) => void
  onError: (why: string | null) => void
}

/**
 * Talk (0.2.2): the user speaks, each thing they say goes to the Orchestrator as a message, what it answers is read
 * aloud, and it listens on. A word said alone may be an order (`order`, app/voice/words.py): `Dur` / `Stop` stops the
 * answer, `Bekle` / `Wait` the reading alone, `Sesi kapat` / `Stop listening` the conversation.
 */
export function useTalk(p: With) {
  const now = useRef(p)
  useLayoutEffect(() => {
    now.current = p
  })
  const talk = useRef<Listening>(null)
  const [on, setOn] = useState(false)
  const [heard, setHeard] = useState<Heard | null>(null)
  const [last, setLast] = useState('')
  const [muted, setMuted] = useState(false)
  const [silent, setSilent] = useState(false)
  const canTalk = useVoice(s => ready(s, 'listening') && ready(s, 'reading'))
  // A message is on its way: the first of a chat makes the chat, and the talk goes on in it.
  const sending = useRef(false)
  const scope = useRef(p.scope)
  const left = useRef(false) // (it ended because the user went to another chat)

  const end = () => talk.current?.stop()
  useEffect(() => {
    if (scope.current === p.scope) return
    const made = scope.current === '' && sending.current
    scope.current = p.scope
    if (made) return
    left.current = true
    talk.current?.stop()
  }, [p.scope])
  useEffect(() => () => talk.current?.stop(), [])

  function start() {
    if (!canTalk) return askForModels()
    stopReading()
    now.current.onError(null)
    setHeard(null)
    setLast('')
    setMuted(false)
    setSilent(false)
    setOn(true)
    left.current = false
    useVoice.setState({ talking: true, failed: null })
    // What is said is sent one after the other; what did not go, or waited when the talk ended, is put into the box.
    let queue = Promise.resolve()
    let over = false
    let stops = 0 // (“Dur” so far: what was said before one and has not gone yet does not go)
    async function say(words: string, began: boolean, spokenIn: With, before: number) {
      if (before !== stops) return
      // (The box shown now is the chat's own, maybe just made - unless the user went to another meanwhile.)
      const keep = (its: With, err?: unknown) => (left.current ? its : now.current).onKeep(words, began, err)
      if (over) return keep(spokenIn)
      const asked = now.current
      sending.current = true
      try {
        const turn = await asked.onSay(words, began)
        if (before !== stops) asked.onStopTurn(turn)
      } catch (err) {
        mine.stop()
        keep(asked, err)
      } finally {
        sending.current = false
      }
    }
    function said({ text, over: began, order, unsure }: Heard['said'][number]) {
      if (order === 'end') return mine.stop()
      setLast(text)
      const spokenIn = now.current
      if (unsure) return spokenIn.onKeep(text, began, new Error(UNSURE))
      if (order) {
        stopReading()
        // (Alone while a question waits, it is the answer to it - "Shall I go on?" "Stop." -, the Orchestrator's to
        // read: the turn is not stopped unasked. Said over the reading, it was for the reading.)
        if (!spokenIn.asks || began) {
          if (order === 'stop' && !spokenIn.asks) {
            stops += 1
            if (spokenIn.running) spokenIn.onStop()
          }
          return
        }
      }
      const at = stops
      queue = queue.then(() => say(text, began, spokenIn, at))
    }
    const mine = listen({
      onHeard(came) {
        setHeard(came)
        if (came.cut) stopReading()
        came.said.forEach(said)
        if (came.note) now.current.onError(came.note)
      },
      onSilent: setSilent,
      onEnd(why) {
        over = true
        talk.current = null
        setOn(false)
        useVoice.setState({ talking: false })
        stopReading()
        if (why) now.current.onError(why)
      },
    })
    talk.current = mine
  }
  function mute() {
    talk.current?.mute(!muted)
    setMuted(!muted)
  }

  const button = (
    <button
      type="button"
      className="icon-btn composer-talk"
      aria-label="Talk"
      aria-pressed={on}
      title={
        !canTalk
          ? 'Talk: the voice models are not on this computer yet - press to download them'
          : on
            ? 'Talking with the Orchestrator: press to end'
            : 'Talk: say it, it is sent, and the answer is read to you'
      }
      onClick={() => (on ? end() : start())}
    >
      <ChatCircleDots size={15} weight={on ? 'fill' : 'regular'} />
    </button>
  )
  const line = on && (
    <TalkLine
      heard={heard}
      last={last}
      running={p.running}
      asks={p.asks}
      muted={muted}
      silent={silent && !muted}
      onMute={mute}
      onEnd={end}
    />
  )
  return { button, line }
}

/** What the talk does now, in a few words. */
function stateOf(
  p: { heard: Heard | null; muted: boolean; silent: boolean; asks: boolean; running: boolean },
  speaking: boolean,
) {
  const { heard, muted, silent } = p
  if (muted) return 'Muted'
  if (silent) return 'Nothing comes from this microphone. Choose another'
  if (!heard?.open) return 'Opening the models: you can already talk'
  if (heard.state === 'hearing') return 'Hearing you'
  if (heard.state === 'writing') return 'Writing it down'
  if (speaking) return 'Reading the answer: talk to cut in'
  if (p.asks) return 'The Orchestrator asked you something: say your answer'
  if (p.running) return 'The Orchestrator works: say more, or “Stop”'
  return 'Listening'
}

/** Over the box while the user talks: what it does, what it heard, Mute and End - the microphones, where one is silent. */
function TalkLine(p: {
  heard: Heard | null
  last: string
  running: boolean
  asks: boolean
  muted: boolean
  silent: boolean
  onMute: () => void
  onEnd: () => void
}) {
  const speaking = useVoice(s => s.speaking !== null)
  const mic = useId()
  const state = stateOf(p, speaking)
  const partial = p.heard?.partial
  return (
    <div role="group" aria-label="Talk" className="talk-line">
      <span role="status">
        <b>{state}</b>
        {p.last && !partial && <span className="muted"> · You said: “{p.last}”</span>}
      </span>
      {/* (As it is being said: not read out, it changes with every word.) */}
      {partial && (
        <span className="muted" aria-hidden="true">
          {partial}
        </span>
      )}
      {p.silent && (
        <>
          <label htmlFor={mic} className="visually-hidden">
            Microphone
          </label>
          <MicChoice id={mic} />
        </>
      )}
      <span className="talk-act">
        <button type="button" className="btn btn-small" aria-pressed={p.muted} onClick={p.onMute}>
          {p.muted ? <MicrophoneSlash size={13} weight="fill" /> : <Microphone size={13} />} Mute
        </button>
        <button type="button" className="btn btn-small" onClick={p.onEnd}>
          <X size={13} /> End
        </button>
      </span>
    </div>
  )
}
