import { Stop } from '@phosphor-icons/react'
import { api } from '../api/client'
import type { CiWatch } from '../api/types'
import { useAsk } from '../memory/useAsk'
import type { ConvState } from '../state/applyEvent'

/** "Watching GitHub’s checks of #12 · 8 of 49 done": how many ended, once GitHub lists any. */
const lineOf = (one: CiWatch) =>
  `Watching GitHub’s checks of ${one.what}${one.total ? ` · ${one.done} of ${one.total} done` : ''}`

/** GitHub's checks KOLONİ watches for the chat (watch_ci, 0.2.2), a line each, also when its answer is over; gone when
 *  they end. Stop: watched no more, and no answer wakes for them. */
export function CiLines({ conv }: { conv: ConvState | null }) {
  return conv?.ciWatches.map(one => <CiLine key={one.id} watch={one} />)
}

function CiLine({ watch }: { watch: CiWatch }) {
  const { busy, error, ask } = useAsk()
  return (
    <div className="at-work ci-line">
      <span>{lineOf(watch)}</span>
      <button
        type="button"
        className="btn btn-small"
        aria-label={`Stop watching GitHub’s checks of ${watch.what}`}
        title="KOLONİ watches them no more; on GitHub nothing changes"
        disabled={busy}
        onClick={() =>
          void ask(async () => {
            await api.post(`/ci-watches/${watch.id}/stop`)
          })
        }
      >
        <Stop size={12} weight="fill" /> Stop
      </button>
      {error && (
        <span role="alert" className="node-stop-why">
          {error}
        </span>
      )}
    </div>
  )
}
