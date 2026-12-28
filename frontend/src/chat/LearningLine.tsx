import { api } from '../api/client'
import type { Message } from '../api/types'
import { useAsk } from '../memory/useAsk'
import { StopButton } from './StopButton'

interface Props {
  message: Message
  learning: NonNullable<Message['learning']>
  /** Open Memory's Sources at a source, by its id. */
  onSource?: (id: string) => void
}

/** A source the Orchestrator has learned (learn_source, 0.2.4), in KOLONİ's words: while it is, with Stop; then See its card, and Undo
 *  where this learning made it and nothing changed it since. */
export function LearningLine({ message, learning, onSource }: Props) {
  const { busy, error, ask } = useAsk()
  const { knowledge_id: id, topic, status, undo } = learning
  return (
    <p className="msg msg-from muted" role="note">
      <span>
        {message.content}
        {status === 'undone' && ' · undone'}
        {status === 'learning' && (
          <>
            {' · '}
            <StopButton
              path={`/learnings/${message.id}/stop`}
              label={`Stop: ${message.content}`}
              title="It is learned no more; a guide that was there before stays as it was"
              className="usage-open"
            />
          </>
        )}
        {onSource && status !== 'learning' && status !== 'undone' && (
          <>
            {' · '}
            <button type="button" className="usage-open" aria-label={`See ${topic}`} onClick={() => onSource(id)}>
              See
            </button>
          </>
        )}
        {undo && (
          <>
            {' · '}
            <button
              type="button"
              className="usage-open"
              aria-label={`Undo learning ${topic}`}
              disabled={busy}
              onClick={() => void ask(async () => void (await api.post(`/learnings/${message.id}/undo`)))}
            >
              Undo
            </button>
          </>
        )}
      </span>
      {error && (
        <span role="alert" className="alert">
          {error}
        </span>
      )}
    </p>
  )
}
