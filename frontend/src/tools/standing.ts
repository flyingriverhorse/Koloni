import type { McpServer } from '../api/types'
import { titleOf } from '../agents/agentStatus'
import { count } from './paste'

/** How a flower stands: open; a closed bud; hollow and grey; hollow, orange and hanging; half its petals gone. */
export type Look = 'open' | 'bud' | 'off' | 'bad' | 'changed'

/** "Coder", "Coder and Reviewer", "3 agents". */
export const whoOf = (agents: string[]) =>
  agents.length > 2 ? `${agents.length} agents` : agents.map(titleOf).join(' and ')

const usingOf = (agents: string[]) => `${whoOf(agents)} ${agents.length > 1 ? 'are' : 'is'} using it`

/** A server's tools an agent is offered: usable, and not switched off. */
export const toolsOn = (server: McpServer) => server.tools.filter(tool => !tool.unusable && tool.mark !== 'off')

/** Its flower and the words under it: from what is on record alone. `taken`: a reading on this page took its trust back. */
export function standing(server: McpServer, taken: boolean, given: boolean, agents: string[]): [Look, string] {
  if (!server.enabled) return ['off', 'Turned off']
  if (taken) return ['changed', 'Changed: look again']
  if (server.read_error) return ['bad', 'Could not be read']
  if (server.read_at === null) return ['bud', 'Not started yet']
  const on = toolsOn(server).length
  const watched = server.trusted ? '' : ', watched'
  // (Its command or variables changed since: nothing of it is offered until it is read again.)
  if (on === 0 && server.tools.some(tool => tool.unusable && tool.mark !== 'off'))
    return ['bud', 'Read its tools again']
  if (on === 0) return ['off', `No tool is on${watched}`]
  if (agents.length > 0) return ['open', usingOf(agents) + watched]
  return ['open', (given ? count(on, 'tool') : 'No agent has it yet') + watched]
}

/** How its tools run, as a call of one goes (app/agent/outside_mixin.py): watched, by each one's mark, or unknown. */
export function runsOf(server: McpServer, taken: boolean): string {
  if (taken)
    return 'Its tools changed since you trusted it, so that trust was taken back. A second model looks at each use first.'
  if (!server.trusted)
    return 'You have not trusted it yet: a second model looks at each use first, also of a tool that “Runs without asking”.'
  // Those kept from a reading before may still be offered (app/api/mcp_servers.py `shown`).
  if (server.tools.length === 0 && server.read_error)
    return 'You trust it. Its tools cannot be shown: one kept from before may run without asking.'
  const on = toolsOn(server)
  const free = on.filter(tool => tool.mark === 'free').length
  if (free === 0)
    return 'You trust it. A second model still looks at each use first, until you mark a tool “Runs without asking”.'
  if (free === on.length) return 'You trust it. Its tools run without asking.'
  return `You trust it. ${count(free, 'tool')} ${free === 1 ? 'runs' : 'run'} without asking; at each use of the other ${on.length - free} a second model looks first.`
}
