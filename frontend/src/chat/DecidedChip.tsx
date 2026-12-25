import { useId } from 'react'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { decidedSentence } from '../ready/decisionLog'
import { DECIDED, openWork } from '../ready/ready'

/**
 * The chat's Decided for you beside its tabs (0.1.11): "6 decided for you" - the project's decisions not yet OK'd, read
 * with its board - which opens the Work page at them. Its title and its description say the whole sentence; in a narrow
 * chat it is its number (theme/board.css).
 */
export function DecidedChip({ conv }: { conv: ConvState | null }) {
  const id = useId()
  const decided = useApp(s => s.board?.decided ?? 0)
  if (!conv?.conversation.project_id || decided === 0) return null
  const said = `${decidedSentence(decided)} Open in Work`
  return (
    <>
      <button
        type="button"
        className="link-btn decided-chip"
        aria-describedby={id}
        title={said}
        onClick={() => openWork(DECIDED)}
      >
        <b>{decided}</b> <span className="decided-chip-long">decided for you</span>
      </button>
      <span id={id} className="visually-hidden">
        {said}
      </span>
    </>
  )
}
