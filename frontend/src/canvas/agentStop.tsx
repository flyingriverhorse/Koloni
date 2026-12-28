import { ChatCircleText, Stop } from '@phosphor-icons/react'
import { api } from '../api/client'
import type { Agent } from '../api/types'
import { useAsk } from '../memory/useAsk'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { PROOF_CALL } from '../chat/toolSummary'

const STOPPABLE: ReadonlySet<Agent['status']> = new Set(['queued', 'running', 'waiting', 'blocked'])

/**
 * D3 (0.1.11): whether the user may stop this agent alone - one at work below the Orchestrator that an agent opened with
 * spawn_agent. Not KOLONİ's own look of an old chat's Checked. The server holds the same rule (`stop_agent`).
 */
export function canStop(state: ConvState | null, agent: Agent | undefined): boolean {
  if (!state || !agent?.parent_agent_id || !STOPPABLE.has(agent.status)) return false
  const call = state.toolCalls.find(one => one.id === agent.tool_call_id)
  return call?.name === 'spawn_agent' && !call.provider_call_id.startsWith(PROOF_CALL)
}

/** Its window opened at its Tell box (or the Orchestrator's, for a CLI that hears nothing while it works). */
export function messageAgent(agentId: string) {
  useApp.getState().openAgentWindow(agentId)
  setTimeout(() => document.querySelector<HTMLInputElement>(`.agent-tell[data-agent="${agentId}"] input`)?.focus())
}

/** An agent's own Stop and Message (D3), on its node and in its window's head, while it may be stopped alone. */
export function StopAndMessage({ agentId, name, panel = false }: { agentId: string; name: string; panel?: boolean }) {
  const may = useApp(s =>
    canStop(
      s.conv,
      s.conv?.agents.find(one => one.id === agentId),
    ),
  )
  const { busy, error, ask } = useAsk()
  if (!may && !panel) return null
  const style = panel ? 'btn btn-small' : 'node-open nodrag'
  const tell = (
    <button
      type="button"
      className={style}
      aria-label={panel ? `Tell it something (${name})` : `Message ${name}`}
      title={`Message ${name} while it works`}
      onClick={event => {
        event.stopPropagation()
        if (panel) useApp.getState().select(null)
        messageAgent(agentId)
      }}
      onDoubleClick={event => event.stopPropagation()}
    >
      {panel ? 'Tell it something' : <ChatCircleText size={12} />}
    </button>
  )
  return (
    <>
      {panel && tell}
      {may && (
        <button
          type="button"
          className={style}
          aria-label={`Stop ${name}`}
          title={`Stop ${name}: its work so far is kept for your Take in`}
          disabled={busy}
          onClick={event => {
            event.stopPropagation()
            void ask(async () => {
              await api.post(`/agents/${agentId}/stop`)
            })
          }}
          onDoubleClick={event => event.stopPropagation()}
        >
          {panel ? 'Stop' : <Stop size={12} weight="fill" />}
        </button>
      )}
      {!panel && tell}
      {error && (
        <span role="alert" className={panel ? undefined : 'node-stop-why'}>
          {error}
        </span>
      )}
    </>
  )
}
