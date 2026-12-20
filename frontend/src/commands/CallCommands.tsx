import { Fragment } from 'react'
import type { Command, ToolCall } from '../api/types'
import { WAITS_FOR_A_PLACE } from '../changes/changeLabel'
import { CommandRow } from './CommandRow'

/**
 * Every command one call asked for, one of a card from before 0.2.1 that waited first. A call may run more than one -
 * take_in's pull request its push, then `gh pr create` (G77).
 */
export const commandsOf = (commands: Command[], callId: string) =>
  commands
    .filter(c => c.tool_call_id === callId)
    .sort((a, b) => Number(b.status === 'proposed') - Number(a.status === 'proposed'))

/** A command's call in the chat: each command's row, and while one waits for a place, that. (0.2.1: no command waits
 *  on a card - one of an old chat still "proposed" reads as its row.) */
export function CallCommands({ call, commands }: { call: ToolCall; commands: Command[] }) {
  // (one approved while another of its call waits runs once that is answered: it waits for no place)
  const asks = commands.some(c => c.status === 'proposed')
  return commands.map(command => (
    <Fragment key={command.id}>
      <CommandRow command={command} failed={call.status === 'failed'} live />
      {command.status === 'approved' && !asks && (
        <div role="note" className="muted cmd-approval-note">
          Approved — {WAITS_FOR_A_PLACE}
        </div>
      )}
    </Fragment>
  ))
}
