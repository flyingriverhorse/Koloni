import { ChatCircleDots, Microphone, MicrophoneSlash, X } from '@phosphor-icons/react'
import { useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import type { Heard } from '../api/types'
import { useApp } from '../state/store'
import { type Listening, listen } from './listen'
import { reader, ready, stopReading, useVoice } from './voice'
import { askForModels } from './VoiceControls'
import { MicChoice } from './VoiceSettings'

const UNSURE =
  'What was heard over the reading may be the voice that reads, so it was not sent. It is in the box: send it if you said it.'

/** A voice with no words yet holds a reading back for this long at most (ms): it may be a noise that goes on. */
const WORDLESS = 4000

interface With {
  /** The chat it is in; '' before there is one. Another chat ends it. */
  scope: string
  /** An answer is being made: what is said goes into it. */
  running: boolean
  /** The Orchestrator's question waits: what is said answers it. */
  asks: boolean
  onStop: () => void
  /**
   * Sends what was said; `over`: KOLONİ read aloud at some moment of it; `goesOn`: nothing of an answer to what they
   * said last was read to them yet. Answers the turn it went into; throws where it did not go.
   */
  onSay: (words: string, over: boolean, goesOn: boolean) => Promise<string>
  /** Stops a turn, where it still goes on. */
  onStopTurn: (turn: string) => void
  /** Puts what was said and did not go into the box, and says why (`err`). */
  onKeep: (words: string, over: boolean, err?: unknown) => void
  onError: (why: string | null) => void
}

/**
 * Talk (0.2.2): the user speaks, each thing they say goes to the Orchestrator as a message, what it answers is read
 * aloud, and it listens on. A word said alone may be an order (`order`, app/voice/words.py): `Dur` / `Stop` stops the
 * answer, `Bekle` / `Wait` the reading alone, `Sesi kapat` / `Stop listening` the conversation. End closes the
 * microphone, and it is over once the last words are written down and on their way.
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
  const [ending, setEnding] = useState(false)
  // Over, and what End left still goes, one after the other: this puts what has not gone into the box.
  const [left, setLeft] = useState<(() => void) | null>(null)
  const canTalk = useVoice(s => ready(s, 'listening') && ready(s, 'reading'))
  // A message is on its way: the first of a chat makes the chat, and the talk goes on in it.
  const sending = useRef(false)
  const scope = useRef(p.scope)
  const visit = useRef(0) // (goes up as the user goes to another chat: a talk of the one before knows it by that)

  function end() {
    if (!on) return left?.()
    if (ending) return talk.current?.stop() // (pressed again: not waited for)
    setEnding(true)
    stopReading()
    useVoice.setState({ talking: false })
    talk.current?.finish()
  }
  // (With `now`, in one step: what is sent or kept meanwhile is of one chat.)
  useLayoutEffect(() => {
    if (scope.current === p.scope) return
    const made = scope.current === '' && sending.current
    scope.current = p.scope
    if (made) return
    visit.current += 1
    talk.current?.stop()
    setLeft(null)
  }, [p.scope])
  useEffect(
    () => () => {
      // (Gone with its page before there was a chat: whichever is open from now on may be another.)
      if (scope.current === '') visit.current += 1
      talk.current?.stop()
    },
    [],
  )

  function start() {
    if (!canTalk) return askForModels()
    stopReading()
    now.current.onError(null)
    setHeard(null)
    setLast('')
    setMuted(false)
    setSilent(false)
    setEnding(false)
    setOn(true)
    const chat = visit.current
    /** Whether the user is in another chat by now - as the app has it: another page in its place, this one is not told. */
    const gone = () => {
      const its = now.current.scope
      return visit.current !== chat || (its !== '' && useApp.getState().conv?.conversation.id !== its)
    }
    useVoice.setState({ talking: true, failed: null })
    // What is said is sent one after the other; what did not go, or waited when the talk ended, is put into the box.
    let queue = Promise.resolve()
    let over = false // (nothing more is sent)
    let stops = 0 // (“Dur” so far: what was said before one and has not gone yet does not go)
    // The turn the last words went into, and how much was read out then.
    let asked: { turn: string; count: number } | null = null
    /** Whether nothing of an answer to them was read to the user yet, nor stopped by them. */
    const unheard = () =>
      asked?.count === reader.count &&
      useApp.getState().conv?.runs.find(one => one.id === asked?.turn)?.status !== 'cancelled'
    let waits = '' // (heard, and not sent yet)
    let then = now.current // (...where)
    let since = 0 // (since when a voice is heard)
    async function say(words: string, began: boolean, spokenIn: With, before: number) {
      if (before !== stops) return
      // (The box shown now is the chat's own, maybe just made - unless the user went to another meanwhile.)
      const keep = (its: With, err?: unknown) => (gone() ? its : now.current).onKeep(words, began, err)
      if (over || gone()) return keep(spokenIn)
      const here = now.current
      sending.current = true
      try {
        const turn = await here.onSay(words, began, unheard())
        if (before === stops) asked = { turn, count: reader.count }
        else here.onStopTurn(turn)
      } catch (err) {
        over = true
        mine.stop()
        keep(here, err)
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
        asked = null // (they want no more of it)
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
      // (An answer to the first half alone, not begun to be read, is not: the next one covers both.)
      stopReading()
      const at = stops
      queue = queue.then(() => say(text, began, spokenIn, at))
    }
    const mine = listen({
      waits: true,
      onHeard(came) {
        setHeard(came)
        waits = came.partial
        then = now.current
        if (came.cut) stopReading()
        came.said.forEach(said)
        reader.rest(!over && came.holds) // (after what stops it: nothing more of it sounds then)
        since = came.state === 'quiet' ? 0 : since || Date.now()
        reader.hold(!over && since > 0 && (waits !== '' || Date.now() - since < WORDLESS))
        if (came.note) now.current.onError(came.note)
      },
      onSilent: setSilent,
      onEnd(why, finished) {
        over ||= !finished
        // (What was heard and had not gone waits in the box.)
        const words = waits
        const its = then
        if (words) queue = queue.then(() => (gone() ? its : now.current).onKeep(words, true))
        reader.hold(false)
        talk.current = null
        setOn(false)
        if (!over) {
          const drop = () => {
            over = true
            setLeft(null)
          }
          setLeft(() => drop)
          void queue.then(() => setLeft(was => (was === drop ? null : was)))
        }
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
  const line = (on || left) && (
    <TalkLine
      heard={heard}
      last={last}
      running={p.running}
      asks={p.asks}
      muted={muted}
      silent={silent && !muted}
      ending={on ? (ending ? 'written' : false) : 'sent'}
      onMute={mute}
      onEnd={end}
    />
  )
  /** What is heard and goes in a moment: `now` sends it at once. */
  return { button, line, waits: on && !ending && Boolean(heard?.partial), now: () => talk.current?.now() }
}

/** After End: its last words are written down, then sent; false: it goes on. */
type Ending = false | 'written' | 'sent'

/** What the talk does now, in a few words. */
function stateOf(
  p: { heard: Heard | null; muted: boolean; silent: boolean; ending: Ending; asks: boolean; running: boolean },
  speaking: boolean,
) {
  const { heard, muted, silent } = p
  if (p.ending) return p.ending === 'sent' ? 'Sending the last words' : 'Writing down the last words'
  if (muted) return 'Muted'
  if (silent) return 'Nothing comes from this microphone. Choose another'
  if (!heard?.open) return 'Opening the models: you can already talk'
  if (heard.state === 'hearing') return 'Hearing you'
  if (heard.state === 'writing') return 'Writing it down'
  if (heard.state === 'waiting') return 'Go on, or it is sent in a moment'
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
  ending: Ending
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
      {p.silent && !p.ending && (
        <>
          <label htmlFor={mic} className="visually-hidden">
            Microphone
          </label>
          <MicChoice id={mic} />
        </>
      )}
      <span className="talk-act">
        {!p.ending && (
          <button type="button" className="btn btn-small" aria-pressed={p.muted} onClick={p.onMute}>
            {p.muted ? <MicrophoneSlash size={13} weight="fill" /> : <Microphone size={13} />} Mute
          </button>
        )}
        <button type="button" className="btn btn-small" onClick={p.onEnd}>
          <X size={13} /> End
        </button>
      </span>
    </div>
  )
}
