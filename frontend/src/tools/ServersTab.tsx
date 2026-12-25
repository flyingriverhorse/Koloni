import { Warning } from '@phosphor-icons/react'
import { useLayoutEffect, useState } from 'react'
import { errorText } from '../api/client'
import type { McpServer, McpServerChange } from '../api/types'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { AddServer, type Way } from './AddServer'
import { takenBack } from './cells'
import { Meadow } from './Meadow'
import type { Pasted } from './paste'
import { ReadyServers } from './ReadyServers'
import { ServerEditor } from './ServerEditor'
import { ServerPanel } from './ServerPanel'
import { standing } from './standing'
import type { Props as PageProps } from './ToolsPage'
import { useInUse } from './useMcpUse'
import { useTrust } from './useTrust'

/** What a server is not held to, and where none of its tools is to be had (app/agent.py, `_mcp`). */
const NOTES = [
  'It is not held to the project folder, to working copies or to the permission level: it can read and write anywhere and reach the network. A sub-agent that works in its copy can change the real project through a server’s tool.',
  'It is started in an empty folder of KOLONİ’s own, never in a project or a working copy, so that no file of a project decides what is started. Its tools are given full paths: an agent that has a server is told so, and the full path of the folder it works in - the project, or its working copy once it has one.',
  'So Full auto’s judge looks first at every tool’s call unless you say otherwise. “Runs without asking” is your word: KOLONİ cannot check that a tool only reads.',
  'What a tool changes on disk is not put on record as a change, as what a command changes is not; what it changes inside a working copy is found as a difference when the copy is taken into the project.',
  'Other programs on this machine can see the arguments of the command: put a secret in a variable.',
  'Only the servers added here are started by KOLONİ: a project’s .mcp.json is not read.',
  'No server’s tool is offered to an agy older than 1.4.9, or when an agent works only to answer another agent’s message or to speak in a discussion.',
]

/** What every server is, in sight; the rest of it behind ⓘ. */
const lead = (
  <p className="muted provider-note tools-lead">
    Each is a program that runs on this computer with your rights. Until you trust it, a second model looks at each use
    first.{' '}
    <Hint doc={GUIDE.mcpTrust}>
      <span className="hint-para">
        Programs that give agents more tools (MCP). Full auto’s judge looks at each tool’s call before it runs, unless
        you mark the tool Runs without asking. A server you add is watched: the judge looks at every call until you
        trust it. A judge is a second model’s reading, not a wall.
      </span>
      <span className="hint-para">
        <Warning size={13} color="var(--warn)" aria-hidden="true" /> A server runs with your rights on this machine.
      </span>
      {NOTES.map(note => (
        <span key={note} className="hint-para">
          {note}
        </span>
      ))}
    </Hint>
  </p>
)

/** A server of one's own being added: how, what "by hand" is filled from, how many times it was filled anew. */
export interface Adding {
  way: Way
  start?: Pasted
  n: number
  /** Its form is open. */
  open: boolean
}

type Actions = Pick<PageProps, 'roles' | 'onAdd' | 'onSave' | 'onDelete' | 'onRead' | 'onRoleServers'>

interface Props extends Actions {
  servers: McpServer[]
  /** This tab is the one shown. */
  shown: boolean
  /** What is typed in the search over the page. */
  wanted: string
  /** The server whose panel is open. */
  selected: string | null
  onSelect: (id: string | null) => void
  adding: Adding
  onAdding: (change: Partial<Adding>) => void
}

/** The Servers tab: the meadow of the servers connected, the panel of the one open, and what else there is to add. */
export function ServersTab({ servers, shown, wanted, selected, onSelect, adding, onAdding, ...actions }: Props) {
  const { roles, onSave, onDelete } = actions
  const [error, setError] = useState<string | null>(null)
  // Added on this page a moment ago: it grows, and asks about its first start.
  const [fresh, setFresh] = useState<string | null>(null)
  const work = useTrust(servers, actions, setError)
  const inUse = useInUse(shown && servers.length > 0)
  const open = adding.open ? null : (servers.find(server => server.id === selected) ?? null)
  // The flower opened - pressed, just added, or picked from Ctrl+K - is in sight.
  const openId = open?.id
  useLayoutEffect(() => {
    if (openId) document.getElementById(`tools-row-${openId}`)?.scrollIntoView?.({ block: 'nearest' })
  }, [openId])

  const givenTo = (server: McpServer) => roles.filter(role => role.mcp.includes(server.name))
  const readBack = (server: McpServer) => (takenBack(server, work.reads[server.id]) ? work.reads[server.id] : undefined)
  const saveServer = (server: McpServer, change: McpServerChange) => {
    setError(null)
    return onSave(server.id, change).catch(err => setError(errorText(err)))
  }
  function select(id: string | null) {
    setError(null)
    onAdding({ open: false })
    onSelect(id)
  }
  function added(id: string) {
    setFresh(id)
    select(id)
  }
  async function remove(server: McpServer) {
    setError(null)
    try {
      await onDelete(server.id)
    } catch (err) {
      return setError(errorText(err))
    }
    // The panel is gone with it: the focus goes to the flower beside, or to the button that adds one.
    const at = servers.indexOf(server)
    const next = servers[at + 1] ?? servers[at - 1]
    onSelect(null)
    document.getElementById(next ? `tools-row-${next.id}` : 'tools-add')?.focus()
  }

  return (
    <>
      {adding.open && (
        <AddServer
          servers={servers}
          way={adding.way}
          n={adding.n}
          start={adding.start}
          focus={adding.start === undefined}
          onClose={() => onAdding({ open: false })}
          onFill={start => onAdding({ way: 'hand', start, n: adding.n + 1 })}
          {...actions}
          onDone={id => {
            // Added: what the form was filled from is spent.
            onAdding({ start: undefined })
            if (id) added(id)
          }}
        />
      )}
      <Meadow
        plants={servers.map(server => {
          const agents = inUse[server.id] ?? []
          const [look, words] = standing(server, !!readBack(server), givenTo(server).length > 0, agents)
          return { server, look, words, used: look === 'open' && agents.length > 0 }
        })}
        open={openId ?? null}
        fresh={fresh}
        onOpen={id => select(id === openId ? null : id)}
      />
      {open && (
        <ServerPanel
          key={open.id}
          server={open}
          given={givenTo(open)}
          agents={inUse[open.id] ?? []}
          read={readBack(open)}
          busy={work.busy(open.id)}
          onSwitch={() => void saveServer(open, { enabled: !open.enabled })}
          onRemove={() => void remove(open)}
          onTrust={() => void work.trust(open)}
        >
          {/* Keyed by what was saved of it, so that a save reloads the form. */}
          <ServerEditor
            key={JSON.stringify([open.command, open.env_names])}
            server={open}
            fresh={fresh === open.id && open.read_at === null && open.read_error === null}
            {...actions}
            onRead={work.read}
            onSave={work.save}
            onDone={select}
          />
        </ServerPanel>
      )}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      <ReadyServers
        servers={servers}
        wanted={wanted}
        lead={lead}
        onAdd={actions.onAdd}
        onAdded={added}
        onShow={select}
      />
    </>
  )
}
