import { useEffect, useState } from 'react'
import { AT_WORK } from '../agents/agentStatus'
import { api } from '../api/client'
import type { Merge, StepsAfter } from '../api/types'
import { type ConvState, TERMINAL } from '../state/applyEvent'
import { useApp } from '../state/store'
import { isKept } from './copies'

/** The card's chat - the open one, or another that Work shows - as it rests, for what may have changed since it was asked;
 *  null: something of it is at work. */
function restsAs(chats: (ConvState | null)[], id: string): string | null {
  const conv = chats.find(chat => chat?.merges.some(one => one.id === id))
  if (!conv) return null
  if (conv.runs.some(run => !TERMINAL.has(run.status)) || conv.agents.some(one => AT_WORK.has(one.status))) return null
  return `${conv.conversation.id} ${conv.runs.length} ${conv.merges.map(one => one.status).join()} ${conv.conversation.archived_at}`
}

/** What goes on by itself once the card's work is put in, as the server reads its record; null: nothing, or not known. */
function useStepsAfter(id: string): StepsAfter | null {
  const rests = useApp(s => restsAs([s.conv, ...Object.values(s.readyChats)], id))
  const [after, setAfter] = useState<{ of: string; said: StepsAfter } | null>(null)
  useEffect(() => {
    if (rests === null) return
    let here = true
    api.get<StepsAfter>(`/conversations/${rests.split(' ')[0]}/go-on/after/${id}`).then(
      said => here && setAfter({ of: rests, said }),
      () => {}, // (the card asks as ever)
    )
    return () => void (here = false)
  }, [id, rests])
  return after && after.of === rests && after.said.goes_on ? after.said : null
}

/** On a card that the rest of the work waits for: what goes on once you put it in. */
export function NeedsYes({ merge }: { merge: Merge }) {
  const after = useStepsAfter(merge.id)
  if (!after || !isKept(merge)) return null
  const { goes_on, others } = after
  const rest = others > 1 ? `the other ${others} cards` : 'the other card'
  return (
    <div className="cmd-approval-note merge-note" role="note" aria-label="What goes on">
      Put {others > 0 ? `this and ${rest}` : 'it'} in, and{' '}
      {goes_on === 'rest' ? 'the rest goes on' : 'the Orchestrator goes on if something is left'}.
    </div>
  )
}
