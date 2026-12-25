import { type KeyboardEvent, useState } from 'react'
import type { BuiltinTool, McpRead, McpServer, McpServerChange, NewMcpServer, Role, Skill } from '../api/types'
import { Cell } from '../shell/Cell'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { RUNS_CELL, RUNS_WORD, type Runs } from './cells'
import { type SkillActions, SkillsSection } from './Skills'
import { AddMenu } from './AddServer'
import { BuiltIn } from './BuiltIn'
import { type Adding, ServersTab } from './ServersTab'

export interface Props {
  servers: McpServer[]
  /** Open on this one (from Ctrl+K). */
  picked?: string
  roles: Role[]
  onAdd: (values: NewMcpServer) => Promise<McpServer>
  onSave: (serverId: string, change: McpServerChange) => Promise<void>
  onDelete: (serverId: string) => Promise<void>
  /** Starts the server once and keeps the tools it lists; `osv`: osv.dev is asked first; `inProject`: the files from a
   * project the reading before named, which the user said to start anyway (97). */
  onRead: (serverId: string, osv: boolean, inProject?: Record<string, string | null>) => Promise<McpRead>
  onRoleServers: (roleId: string, mcp: string[]) => Promise<void>
  /** KOLONİ's own tools, each on or off for every agent (slice 61). */
  builtin?: BuiltinTool[]
  /** Throws ApiError. */
  onSwitchTool?: (name: string, on: boolean) => Promise<void>
  /** KOLONİ's store of skills (K-skill-uyum), its third part; `picked` "skills" or "skill:<name>" opens there. */
  skills?: Skill[]
  skillActions?: SkillActions
}

/** What the search over the page asks, by the tab it looks through. */
const ASKS = {
  servers: ['Search what your agents could do', 'What should your agents be able to do?'],
  skills: ['Search what your agents could know', 'What should your agents know how to do?'],
}

const KINDS = [
  ['builtin', 'KOLONİ’s tools'],
  ['servers', 'Servers'],
  ['skills', 'Skills'],
] as const
type Kind = (typeof KINDS)[number][0]

/** What the cells of KOLONİ's own tools say, once, over them: each cell with its word - the word is what a screen reader says. */
function ToolsKey() {
  return (
    <div className="cell-legend tools-key" role="group" aria-label="What the cells say">
      {(Object.keys(RUNS_WORD) as Runs[]).map(runs => (
        <span key={runs}>
          <Cell {...RUNS_CELL[runs]} label={RUNS_WORD[runs]} hidden /> {RUNS_WORD[runs]}
        </span>
      ))}
    </div>
  )
}

/** The tab a page opened anew is on: Skills or Built-in where `picked` says so and that tab is there, else Servers. */
const firstKind = (
  toSkills: string | undefined,
  skillActions: SkillActions | undefined,
  picked: string | undefined,
  onSwitchTool: Props['onSwitchTool'],
): Kind => (toSkills && skillActions ? 'skills' : picked === 'builtin' && onSwitchTool ? 'builtin' : 'servers')

/** KOLONİ's tools in three tabs (0.1.0-ui, layout A): its own, the MCP servers the user added, and its skills. */
export function ToolsPage({ servers, picked, builtin = [], onSwitchTool, skills = [], skillActions, ...rest }: Props) {
  const toSkills = picked?.startsWith('skill') ? picked : undefined
  // shortcut: the tab chosen is kept while the page is open, not in the address; a page opened anew is on Servers
  // (or where `picked` says). Keep it in the address if the user is seen coming back to another tab.
  const kinds = KINDS.filter(([id]) => (id !== 'builtin' || onSwitchTool) && (id !== 'skills' || skillActions))
  const [kind, setKind] = useState<Kind>(firstKind(toSkills, skillActions, picked, onSwitchTool))
  // What waits on a tab, beside its name: the servers watched. (Before its first reading there is nothing to trust.)
  const watched = servers.filter(server => !server.trusted && server.read_at !== null).length
  const badges: Record<Kind, string> = {
    builtin: '',
    servers: watched ? `${watched} watching` : '',
    skills: '',
  }
  const [selected, setSelected] = useState<string | null>(toSkills ? null : (picked ?? null))
  const [addingSkill, setAddingSkill] = useState(false)
  const [adding, setAdding] = useState<Adding>({ way: 'paste', n: 0, open: false })
  const [wanted, setWanted] = useState('')
  // The arrow keys, Home and End move along the tabs (WAI-ARIA tabs: one tab stop, chosen as it is reached).
  function onTabKey(event: KeyboardEvent<HTMLDivElement>) {
    const at = kinds.findIndex(([id]) => id === kind)
    const to = ({ ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: kinds.length - 1 } as Record<string, number>)[
      event.key
    ]
    if (to === undefined) return
    event.preventDefault()
    const next = kinds[(to + kinds.length) % kinds.length][0]
    setKind(next)
    document.getElementById(`tools-tab-${next}`)?.focus()
  }
  return (
    <div className="memory-page tools-page">
      <div className="conv-head">
        <h2>Tools</h2>
        {kind !== 'builtin' && (
          <input
            type="search"
            className="input tools-find"
            aria-label={ASKS[kind][0]}
            placeholder={ASKS[kind][1]}
            value={wanted}
            onChange={event => setWanted(event.target.value)}
          />
        )}
        <AddMenu
          onServer={way => {
            // (Another way and back keeps what was typed.)
            setAdding(was => ({ ...was, way, start: undefined, open: true }))
            setKind('servers')
          }}
          onSkill={
            skillActions &&
            (() => {
              setKind('skills')
              setAddingSkill(true)
            })
          }
        />
      </div>
      <div className="tabs tools-tabs" role="tablist" aria-label="Kinds of tools" onKeyDown={onTabKey}>
        {kinds.map(([id, label]) => (
          <button
            key={id}
            id={`tools-tab-${id}`}
            type="button"
            role="tab"
            className="tab"
            aria-selected={kind === id}
            aria-controls={`tools-panel-${id}`}
            tabIndex={kind === id ? 0 : -1}
            onClick={() => setKind(id)}
          >
            {label} {badges[id] && <span className="tools-badge">{badges[id]}</span>}
          </button>
        ))}
      </div>
      {onSwitchTool && (
        <div
          id="tools-panel-builtin"
          role="tabpanel"
          aria-labelledby="tools-tab-builtin"
          className="tools-panel"
          hidden={kind !== 'builtin'}
        >
          <p className="muted provider-note tools-lead">
            KOLONİ’s own tools, grouped as a role’s Tools tab has them: one “by role” is given there; one with a switch,
            switched off here, is given to no agent.{' '}
            <Hint doc={GUIDE.builtInTools}>
              One you switch off is given to no agent, whatever its role lists. Claude Code’s, Codex’s and agy’s own web
              tools, and Codex’s apps, switch off with them. While Search the web or Web requests is off, a command that
              reaches the internet (curl, git clone, an https address) is not run, and its row says why. Codex run
              Native at Full auto is only told.
            </Hint>
          </p>
          <ToolsKey />
          <BuiltIn tools={builtin} onSwitch={onSwitchTool} />
        </div>
      )}
      <div
        id="tools-panel-servers"
        role="tabpanel"
        aria-labelledby="tools-tab-servers"
        className="tools-panel"
        hidden={kind !== 'servers'}
      >
        <ServersTab
          servers={servers}
          shown={kind === 'servers'}
          wanted={wanted.trim().toLowerCase()}
          selected={selected}
          onSelect={setSelected}
          adding={adding}
          onAdding={change => setAdding(was => ({ ...was, ...change }))}
          {...rest}
        />
      </div>
      {skillActions && (
        <div
          id="tools-panel-skills"
          role="tabpanel"
          aria-labelledby="tools-tab-skills"
          className="tools-panel"
          hidden={kind !== 'skills'}
        >
          <SkillsSection
            skills={skills}
            roles={rest.roles}
            off={builtin.filter(tool => !tool.on).map(tool => tool.name)}
            serversOff={servers.filter(server => !server.enabled).map(server => server.name)}
            picked={toSkills}
            wanted={wanted.trim().toLowerCase()}
            adding={addingSkill}
            onAdding={setAddingSkill}
            {...skillActions}
          />
        </div>
      )}
    </div>
  )
}
