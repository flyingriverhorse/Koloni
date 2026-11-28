import { useId } from 'react'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { decidedSentence, openDecisions } from '../ready/decisionLog'
import { waitingCards } from './chatLine'
import { DecidedForYou } from './DecidedForYou'

/**
 * Ready for you's one line of Decided for you, in its panel's This chat (karar defteri; the chat itself says it beside
 * its tabs, `DecidedChip`): how many things were decided for you in its project, not yet
 * OK'd - Ready for you's Not seen, every chat's, any age, read with the project's board: one count (K1) - and how many wait for your word here; and Ready
 * for you, where its Decided for you says each, and its OK and Change are. Cards that wait are answered in the chat as
 * before. Nothing when nothing was decided for you: cards that wait alone have their own count and cards (a watched
 * chat's card is no "while you were away").
 * shortcut: "while you were away" - at Full auto the Orchestrator decides in a watched turn too (K-fullauto-sorma);
 * say "at Full auto" by the chat's level if the line is seen to mislead.
 */
export function DecidedLine({ conv }: { conv: ConvState | null }) {
  const decided = useApp(s => s.board?.decided ?? 0)
  if (!conv?.conversation.project_id) return null
  const waiting = waitingCards(conv)
  if (decided === 0) return null
  return (
    <p className="decided-line">
      <span>{decidedSentence(decided, waiting)}</span>{' '}
      {/* (at Not seen: what waits for your OK, one of any age, is there) */}
      <button type="button" className="link-btn" onClick={() => openDecisions(true)}>
        Open in Ready for you
      </button>
    </p>
  )
}

/**
 * The chat's Decided for you beside its tabs (0.1.11; it was the line above, a row of its own under them): "6 decided
 * for you" - the project's count, shown as the line is - which opens Ready for you with Decided for you in view, at Not
 * seen, as the line's Open in Ready for you does. Its title and its description say the whole sentence; in a narrow chat
 * it is its number (theme/board.css).
 */
export function DecidedChip({ conv }: { conv: ConvState | null }) {
  const id = useId()
  const decided = useApp(s => s.board?.decided ?? 0)
  if (!conv?.conversation.project_id || decided === 0) return null
  const said = `${decidedSentence(decided, waitingCards(conv))} Open in Ready for you`
  return (
    <>
      <button
        type="button"
        className="link-btn decided-chip"
        aria-describedby={id}
        title={said}
        onClick={() => openDecisions(true)}
      >
        <b>{decided}</b> <span className="decided-chip-long">decided for you</span>
      </button>
      <span id={id} className="visually-hidden">
        {said}
      </span>
    </>
  )
}

/**
 * Ready for you's list of a chat (the panel's This chat): its line - or, in a chat with no folder, which has no decision
 * log to say them in, Decided for you's own box, with its OK and Change.
 */
export function Decided({ state }: { state: ConvState }) {
  return state.conversation.project_id ? <DecidedLine conv={state} /> : <DecidedForYou state={state} />
}
