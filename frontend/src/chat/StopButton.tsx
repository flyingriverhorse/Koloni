import { Stop } from '@phosphor-icons/react'
import { api } from '../api/client'
import { useAsk } from '../memory/useAsk'

/** Stop, for something at work: asks `path` for it; a refusal stands beside it. */
export function StopButton(props: {
  path: string
  label: string
  title: string
  className?: string
  onStopped?: () => void
}) {
  const { path, label, title, className = 'btn btn-small', onStopped } = props
  const { busy, error, ask } = useAsk()
  return (
    <>
      <button
        type="button"
        className={className}
        aria-label={label}
        title={title}
        disabled={busy}
        onClick={() => void ask(async () => void (await api.post(path))).then(done => done && onStopped?.())}
      >
        <Stop size={12} weight="fill" /> Stop
      </button>
      {error && (
        <span role="alert" className="node-stop-why">
          {error}
        </span>
      )}
    </>
  )
}

/** The Stop of a watch of GitHub's checks. */
export const watchStop = (watch: { id: string; what: string }) => ({
  path: `/ci-watches/${watch.id}/stop`,
  label: `Stop watching GitHub’s checks of ${watch.what}`,
  title: 'KOLONİ watches them no more; on GitHub nothing changes',
})
