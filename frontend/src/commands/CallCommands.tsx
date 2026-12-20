import { Fragment } from 'react'
import type { Command, ToolCall } from '../api/types'
import { WAITS_FOR_A_PLACE } from '../changes/changeLabel'
import { CommandApproval, type CommandDecision } from './CommandApproval'
import { CommandRow } from './CommandRow'

/**
 * Every command one call asked for, the one that waits for your answer first. A call may ask more than one - take_in's
 * pull request asks its push, then `gh pr create` (G77: the chat drew only the first, the push, and gh's card never
 * showed there).
 */
export const commandsOf = (commands: Command[], callId: string) =>
  commands
    .filter(c => c.tool_call_id === callId)
    .sort((a, b) => Number(b.status === 'proposed') - Number(a.status === 'proposed'))

/** A command's call in the chat: each command's row, and while one waits for your word or a place, that. */
export function CallCommands({
  call,
  commands,
  onDecide,
}: {
  call: ToolCall
  commands: Command[]
  onDecide: (commandId: string, decision: CommandDecision) => Promise<void>
}) {
  // (one approved while another of its call waits runs once that is answered: it waits for no place)
  const asks = commands.some(c => c.status === 'proposed')
  return commands.map(command => (
    <Fragment key={command.id}>
      <CommandRow command={command} failed={call.status === 'failed'} live />
      {command.status === 'proposed' && (
        <CommandApproval command={command} why={call.why_asked} onDecide={decision => onDecide(command.id, decision)} />
      )}
      {command.status === 'approved' && !asks && (
        <div role="note" className="muted cmd-approval-note">
          Approved — {WAITS_FOR_A_PLACE}
        </div>
      )}
    </Fragment>
  ))
}
