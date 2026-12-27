import { Robot } from '@phosphor-icons/react'
import type { Agent } from '../api/types'
import { ranOn } from '../shell/modelName'
import { StatusLabel } from '../shell/StatusLabel'
import { AGENT_STATUS, titleOf } from './agentStatus'

interface Props {
  agent: Agent
  /** Asked to show this agent (the canvas selects its node). */
  onSelect: (agentId: string) => void
  /** What it changed in its working copy waits for the user's decision: it is not done yet. */
  asks?: boolean
}

/**
 * What an agent was opened for, in a line: the short name its opener gave the job, else (B-363) its task's own words -
 * not the folder line a Lead opens its brief with ("Project folder: ./ (git repo…)"), nor KOLONİ's "KOLONİ opened you
 * at the same time as…" (then role and status say it).
 * shortcut: those two openings only; widen it if other boilerplate is seen to lead a task.
 */
export function jobLine({ job, task }: { job?: string | null; task?: string | null }): string {
  const words = (one: string) => (/^\s*Project folder\b/i.test(one) ? (/[.)]\s+(\S.*)$/.exec(one)?.[1] ?? '') : one)
  const line =
    (task ?? '')
      .split('\n')
      .map(words)
      .find(one => one.trim()) ?? ''
  return job ?? (line.startsWith('KOLONİ opened you') ? '' : line)
}

/** One sub-agent in a list: its role, what it was asked to do and how it is going. */
export function SpawnRow({ agent, onSelect, asks = false }: Props) {
  const [label, color] = asks ? ['changes wait for your decision', 'var(--warn)'] : AGENT_STATUS[agent.status]
  const firstLine = jobLine(agent)
  const on = ranOn(agent.provider_name, agent.model_id, agent.model_from, agent.effort)
  return (
    <div className="tool-row">
      <button
        type="button"
        className="tool-row-head"
        title="Show this agent on the canvas"
        onClick={() => onSelect(agent.id)}
      >
        <span style={{ color, display: 'grid' }}>
          <Robot size={13} className={agent.status === 'running' ? 'pulse' : undefined} />
        </span>
        <span className="tool-row-summary">
          <strong>{titleOf(agent.name || agent.role_name)}</strong> <span className="muted">{firstLine}</span>
        </span>
        {/* L1: a role that writes, done with no file changed on KOLONİ's record. */}
        {agent.changed_nothing && <span className="tag tag-warn">No file changed</span>}
        {/* On a provider paid per token its role's first model is not on (0.2.1: no card asks first). */}
        {agent.paid && (
          <span className="tag" title={agent.paid}>
            paid per token
          </span>
        )}
        <StatusLabel color={color}>{label}</StatusLabel>
      </button>
      {/* Which model it was given, how hard it thinks, and why, in its opener's words. */}
      {on && (
        <div className="tool-row-note muted">
          {on}
          {agent.chosen_why && `: ${agent.chosen_why}`}
        </div>
      )}
    </div>
  )
}
