import { type ReactNode, useState } from 'react'
import { titleOf } from '../agents/agentStatus'
import type { McpRead, McpServer, Role } from '../api/types'
import { since } from '../board/columns'
import { useConfirm } from '../shell/Confirm'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { foundIn } from './cells'
import { count, packageOf } from './paste'
import { readyOf, titleOfServer } from './ready'
import { runsOf, toolsOn, whoOf } from './standing'
import { useLastUse } from './useMcpUse'

/** npx's name@version, uvx's name==version or name@version; none, or @latest, takes the newest each start. */
const unpinnedOf = (command: string[]) => {
  const saved = packageOf(command)
  return saved !== null && !/.@(?!latest$)|==/.test(saved) ? saved : null
}

/** What removing it takes with it: said before it is done, as none of it comes back. */
const removing = (server: McpServer, given: Role[]) =>
  [
    `Remove ${titleOfServer(server)}?`,
    server.env_names.length > 0 && `What was typed for ${server.env_names.join(', ')} is deleted.`,
    server.read_at !== null && 'What you chose for each of its tools is lost.',
    given.length > 0 && `${given.map(role => titleOf(role.name)).join(', ')} can no longer use it.`,
    'It cannot be undone.',
  ]
    .filter(Boolean)
    .join(' ')

interface Props {
  server: McpServer
  /** The roles that list it. */
  given: Role[]
  /** The agents with a call of it open. */
  agents: string[]
  /** A reading on this page took its trust back: that reading. */
  read?: McpRead
  /** At work: its tools being read, or a change of it saved - its Trust waits for what comes of it. */
  busy: boolean
  onSwitch: () => void
  onRemove: () => void
  onTrust: () => void
  /** Its editor. */
  children: ReactNode
}

/** The panel under the meadow for the flower that is open: what it is for, who uses it, how it runs, its editor. */
export function ServerPanel({ server, given, agents, read, busy, onSwitch, onRemove, onTrust, children }: Props) {
  const confirm = useConfirm()
  const last = useLastUse(server.id, agents.join())
  const title = titleOfServer(server)
  const want = readyOf(server)?.want
  const use =
    agents.length > 0
      ? `${whoOf(agents)} ${agents.length > 1 ? 'are' : 'is'} using it now.`
      : last
        ? `Last called by ${titleOf(last.agent)}, ${since(last.at)} ago.`
        : last === null && server.read_at !== null
          ? 'No call of it is on record yet.'
          : ''
  return (
    <section id={`tools-server-${server.id}`} className="open-panel" aria-labelledby={`tools-server-name-${server.id}`}>
      <div className="open-panel-head">
        <div>
          <h3 id={`tools-server-name-${server.id}`}>{want ?? title}</h3>
          <p className="muted">
            {server.read_at === null ? (
              `${title} is added, but nothing of it was started yet.`
            ) : (
              <>
                {want && `${title}: `}
                {count(toolsOn(server).length, 'tool')} for your agents, read {since(server.read_at)} ago. {use}
              </>
            )}
          </p>
        </div>
        <div className="open-panel-acts">
          <button type="button" className="btn" onClick={onSwitch}>
            {server.enabled ? 'Turn off' : 'Turn on'}
          </button>
          <button
            type="button"
            className="btn"
            disabled={busy}
            onClick={() => confirm.ask(removing(server, given), 'Remove it', onRemove, 'Keep it')}
          >
            Remove
          </button>
        </div>
      </div>
      {confirm.shown()}
      {!server.enabled && (
        <p className="muted provider-note">It is turned off: no agent is given it. What you chose for it stays.</p>
      )}
      {/* Nothing is known of how it runs, and nothing is there to trust, before its first reading. */}
      {server.read_at !== null && <Runs server={server} read={read} working={busy} onTrust={onTrust} />}
      {children}
    </section>
  )
}

/** How its tools run and, while it is not trusted, its trust: with what a reading found, where that took it back. */
function Runs({
  server,
  read,
  working,
  onTrust,
}: {
  server: McpServer
  read?: McpRead
  working: boolean
  onTrust: () => void
}) {
  const [seeing, setSeeing] = useState(false)
  const unpinned = unpinnedOf(server.command)
  const said = read ? 'Trust it again' : 'Trust this server'
  return (
    <div className={`server-runs${read ? ' server-runs-changed' : ''}`}>
      <p>
        {runsOf(server, !!read)}{' '}
        <Hint doc={GUIDE.mcpTrust}>
          {server.trusted
            ? 'You trusted its tools as they were last read. Another command, another variable, or a reading that finds a new or changed tool watches it again.'
            : 'Until you trust it, Full auto’s judge looks at every call of its tools first, told that you have not trusted the server, and “Runs without asking” waits. Read its tools and what they say first. Another command, another variable, or a reading that finds a new or changed tool watches it again.'}
        </Hint>
      </p>
      {!server.trusted && (
        <div className="tools-bar tools-trust">
          {read && (
            <button
              type="button"
              className="btn btn-small btn-primary"
              aria-expanded={seeing}
              aria-controls={`tools-found-${server.id}`}
              onClick={() => setSeeing(!seeing)}
            >
              See the difference
            </button>
          )}
          {/* Trust is in the tools read: none while a reading runs or a change is saved. */}
          <button
            type="button"
            className="btn btn-small"
            disabled={working}
            aria-describedby={unpinned ? `mcp-trust-note-${server.id}` : undefined}
            onClick={onTrust}
          >
            {said}
          </button>
          {unpinned && (
            <span id={`mcp-trust-note-${server.id}`} className="muted provider-note">
              <span className="mono">{unpinned}</span> updates itself: trust covers future versions
            </span>
          )}
        </div>
      )}
      {/* What the reading found against the one before: names only - a tool's words before are not kept. */}
      {read && (
        <p id={`tools-found-${server.id}`} className="muted provider-note" hidden={!seeing}>
          {foundIn(read)}
        </p>
      )}
    </div>
  )
}
