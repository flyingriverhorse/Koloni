import type { CiWatch } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { StopButton, watchStop } from './StopButton'

/** "Watching GitHub’s checks of #12 · 8 of 49 done": how many ended, once GitHub lists any. */
const lineOf = (one: CiWatch) =>
  `Watching GitHub’s checks of ${one.what}${one.total ? ` · ${one.done} of ${one.total} done` : ''}`

/** GitHub's checks KOLONİ watches for the chat (watch_ci, 0.2.2), a line each, also when its answer is over; gone when
 *  they end. Stop: watched no more, and no answer wakes for them. */
export function CiLines({ conv }: { conv: ConvState | null }) {
  return conv?.ciWatches.map(one => (
    <div key={one.id} className="at-work ci-line">
      <span>{lineOf(one)}</span>
      <StopButton {...watchStop(one)} />
    </div>
  ))
}
