import { Markdown } from '../chat/Markdown'
import { useReport } from './work'

/** What a finished agent said at its end: its report - of an Orchestrator (`lead`) the last words of its answer. */
export function Report({ projectId, agentId, lead }: { projectId: string; agentId: string; lead: boolean }) {
  const { said, error } = useReport(projectId, agentId)
  if (error) return <p role="alert">Its report could not be read: {error}</p>
  if (!said) return <p className="muted">Reading its report…</p>
  if (!said.report) return <p className="muted">It left no report.</p>
  return (
    <div className="wk-report markdown">
      <span className="wk-kick">{lead ? 'Its answer' : 'Its report'}</span>
      <Markdown>{said.report}</Markdown>
      {said.cut && <p className="muted">The rest is in its {lead ? 'chat' : 'window'}.</p>}
    </div>
  )
}
