import { titleOf } from './agentStatus'
import { type LoadModels } from '../models/ModelNameInput'
import { FillTiers } from '../models/FillTiers'
import { type LoadFacts } from '../models/levels'
import { Plus, X } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { errorText } from '../api/client'
import {
  type Category,
  type Effort,
  type FillAll,
  type FilledProvider,
  type Knowledge,
  type KnowledgeItem,
  type RecordRow,
  type Provider,
  type Role,
  type RoleModel,
  type RolesActivity,
  type RolesHistory,
  type Skill,
  type Tier,
} from '../api/types'
import { ORCHESTRATOR } from './agentStatus'
import { drawn, kindName, lastLine, openerId } from './chart'
import { ExpertForm, type KnowledgeActions } from './KnowledgeTab'
import { type Part, type RoleChange, RolePanel } from './RolePanel'
import { Avatar, type CategoryActions, RoleLibrary } from './RoleLibrary'
import { EXPERT_TOOLS } from './roleTools'
import { HistoryTab } from './HistoryTab'
import { RecordTable } from './RecordTable'
import { RoleEditor } from './RoleEditor'

export interface RoleValues {
  name: string
  description: string
  instructions: string
  tools: string[]
  /** The role's own model; null follows the conversation. */
  provider_id: string | null
  model_id: string | null
  /** K-rol-model-sirasi: tried first, in this order; one not had now is passed over. null: none. */
  models: Role['models']
  /** Without a model of its own: always the first model of this tier (your rule); null: the Lead picks, from `tier_min` to `tier_max`. */
  tier: Role['tier']
  tier_min: Tier | null
  tier_max: Tier | null
  /** Its category's key (slice 63b). */
  kind: string
  /** The providers (ids) that may be picked for a sub-agent of this role; null: all in the team guide, empty: none. */
  pick_from: string[] | null
  /** How many tokens one agent of this role may use; null: no limit of the role's. */
  max_tokens: number | null
  /** Its agents' reasoning level, and the most one asked for a task may get; null: the model's own, no most. */
  effort: Effort | null
  max_effort: Effort | null
  /** How many tokens its agents' model reads at most, as you set it; null: as found. */
  context_window: number | null
  /** The skills (their names) its agents are given. */
  skills: string[]
  /** 89g: also offered to a Claude Code or Copilot Lead as one of its own sub-agents. */
  inside_cli: boolean
}

export interface Props {
  roles: Role[]
  /** Open on this one (from Ctrl+K) rather than the first. */
  picked?: string
  providers?: Provider[]
  onModels?: LoadModels
  /** What is known of the model being picked for the role: its levels and window. */
  onFacts?: LoadFacts
  onSave: (roleId: string, values: RoleValues) => Promise<void>
  /** Answers with the role made, where it can (the store does). */
  onCreate: (values: RoleValues) => Promise<Role | void>
  onDelete: (roleId: string) => Promise<void>
  onReset: (roleId: string) => Promise<void>
  /** What was measured of the agents that ended in the last 30 days, by role and model. Throws ApiError. */
  onRecord?: () => Promise<RecordRow[]>
  /** What each role's agents would run on now: read for the reasoning levels that model takes. Throws ApiError. */
  onRoleModels?: () => Promise<RoleModel[]>
  /** The skills KOLONİ keeps, listed on a role's Tools tab; the Tools page, where a role is given one (on that skill). */
  skills?: Skill[]
  onOpenSkills?: (skill?: string) => void
  /** Every provider's tiers from the catalogue, previewed, then saved in one go. */
  onFillAll?: () => Promise<FillAll>
  onSaveFillAll?: (providers: FilledProvider[]) => Promise<void>
  /** The roles' categories (slice 63b), and what changes them. */
  categories?: Category[]
  categoryActions?: CategoryActions
  /** The folder open now: an expert's knowledge is kept in it. */
  projectId?: string | null
  /** A role's category, or on / off, changed at once. Throws ApiError. */
  onPatch?: (roleId: string, change: RoleChange) => Promise<void>
  /** What the chart draws from the record, and the History tab's days. Each throws ApiError. */
  onActivity?: () => Promise<RolesActivity>
  onHistory?: (days: number) => Promise<RolesHistory>
  onOpenConversation?: (conversationId: string) => void
  /** The Tools page, where a role is given an MCP server (on that server, by its name). */
  onOpenTools?: (server?: string) => void
  /** KOLONİ's own tools switched off there (slice 61): a role keeps them, no agent is offered them. */
  off?: string[]
  /** The groups of tools shown here (`groupsHere`). */
  groups?: readonly string[]
  /** The MCP servers switched off there: given to no agent. */
  serversOff?: string[]
  /** K-bilgi: what makes an expert, and gives a role a knowledge. */
  knowledgeActions?: KnowledgeActions
  /** K-bilgi: the open project's Knowledge page (a role's Knowledge tab turns each on or off), and where it opens. */
  knowledge?: KnowledgeItem[]
  onOpenKnowledge?: () => void
}

export const EMPTY: RoleValues = {
  name: '',
  description: '',
  instructions: '',
  tools: [],
  provider_id: null,
  model_id: null,
  models: null,
  tier: null,
  tier_min: null,
  tier_max: null,
  kind: 'build',
  pick_from: null,
  max_tokens: null,
  effort: null,
  max_effort: null,
  context_window: null,
  skills: [],
  inside_cli: false,
}

/** A role's model's window as found, and where from: the provider says it (Anthropic's Models API, llama-server's `/props`). */
function foundOf(row: RoleModel | undefined, providers: Provider[]) {
  if (!row) return undefined
  const window = row.context_window ?? null
  const anthropic = providers.find(p => p.name === row.provider_name)?.kind === 'anthropic'
  return { window, from: anthropic ? 'from Anthropic' : 'from the server' }
}

/** The roles agents can take: built-in ones, your own, and any an agent created. */
// One array for "no providers": a new one at each render would read the roles' models again each time.
const NO_PROVIDERS: Provider[] = []
const NO_CATEGORIES: Category[] = []

/** The New role button. */
const NEW_ROLE = 'agents-new-role'

type Tab = 'roles' | 'history'
const TABS: [Tab, string][] = [
  ['roles', 'Roles'],
  ['history', 'History'],
]

/** The Orchestrator's strip, over the roles: it opens any role that is on, by its own judgement. */
function LeadStrip({
  lead,
  activity,
  chosen,
  onOpen,
}: {
  lead: Role
  activity: RolesActivity | null
  chosen: boolean
  onOpen: () => void
}) {
  return (
    <div className={`lead-strip${chosen ? ' lead-strip-chosen' : ''}`}>
      <Avatar name={ORCHESTRATOR} colour="var(--accent-fill)" />
      <span className="lead-strip-what">
        <b>{ORCHESTRATOR}</b>
        {(activity?.running[lead.name] ?? 0) > 0 && <span className="role-card-now">now</span>}
        <span className="muted">
          {' '}
          · {lead.description}
          {activity && ` · ${lastLine(lead, activity.last[lead.name])}`}
        </span>
      </span>
      <button
        id={openerId(lead.id)}
        type="button"
        className="btn btn-small"
        aria-label="Open the Orchestrator"
        aria-current={chosen || undefined}
        onClick={onOpen}
      >
        Open
      </button>
    </div>
  )
}

/**
 * The Agents page (slices 81b, 63b): Roles - the Orchestrator, then each role once, a card in its category, across the
 * page; a role opened beside them; History - what they did.
 */
export function AgentsPage({
  roles,
  providers = NO_PROVIDERS,
  categories = NO_CATEGORIES,
  categoryActions,
  onModels,
  onRecord,
  onRoleModels,
  onFillAll,
  onSaveFillAll,
  projectId = null,
  onPatch,
  onActivity,
  onHistory,
  onOpenConversation,
  onOpenTools,
  off,
  groups,
  serversOff,
  skills,
  onOpenSkills,
  picked,
  knowledgeActions,
  knowledge: knowledgeItems,
  onOpenKnowledge,
  ...handlers
}: Props) {
  const [selected, setSelected] = useState<string | null>(picked ?? null)
  // What is open beside the cards, a role or a new one's form. Opened, it takes the focus - in the page it comes after
  // every card -; closed, the focus goes back to what opened it.
  const beside = useRef<HTMLElement>(null)
  // A new role being made, and the kind of work it is added in; started blank, as an expert or as a copy of a role
  // (its id; '' until one is picked).
  const [adding, setAdding] = useState<{ kind: string } | null>(null)
  const [start, setStart] = useState<'blank' | 'expert' | 'copy'>('blank')
  const [copyId, setCopyId] = useState('')
  // A role added to a group from its menu is said for a moment.
  const [said, setSaid] = useState<string | null>(null)
  useEffect(() => {
    if (!said) return
    const gone = setTimeout(() => setSaid(null), 4000)
    return () => clearTimeout(gone)
  }, [said])
  // shortcut: the tab is the page's, not in the address (the app has no routes; Models keeps its tab the same way).
  const [tab, setTab] = useState<Tab>('roles')
  const [error, setError] = useState<string | null>(null)
  // Read once when the page opens: what ended later is in the next reading.
  const [record, setRecord] = useState<RecordRow[] | string>([])
  useEffect(() => {
    let latest = true
    onRecord?.().then(
      rows => latest && setRecord(rows),
      err => latest && setRecord(errorText(err)),
    )
    return () => {
      latest = false
    }
  }, [onRecord])
  // What each role's agents would run on now, by role name, with the levels that model takes and its window as
  // found: read again when a role changes, or a provider (a tier may now find a model).
  // shortcut: of the model as saved, not one being picked in the editor; upgrade if a picked model's levels are wanted before saving.
  const [models, setModels] = useState<Record<string, RoleModel> | 'failed'>({})
  useEffect(() => {
    let latest = true
    onRoleModels?.().then(
      rows => latest && setModels(Object.fromEntries(rows.map(row => [row.role, row]))),
      () => latest && setModels('failed'),
    )
    return () => {
      latest = false
    }
  }, [onRoleModels, roles, providers])
  // Who is at work, where each role last ran, the Lead's jobs: read when the page opens and when a role changes.
  const [activity, setActivity] = useState<RolesActivity | null>(null)
  useEffect(() => {
    let latest = true
    onActivity?.().then(
      read => latest && setActivity(read),
      () => latest && setActivity(null),
    )
    return () => {
      latest = false
    }
  }, [onActivity, roles])

  const act = (work: Promise<void> | undefined) => {
    setError(null)
    work?.catch(err => setError(errorText(err)))
  }
  const lead = roles.find(role => role.builtin && role.name === 'Lead')
  const library = drawn(roles)
  const current = adding === null ? (roles.find(role => role.id === selected) ?? null) : null
  const known = models === 'failed' ? undefined : models
  const runs = (role: Role) => known?.[role.name]
  const copy = start === 'copy' ? roles.find(role => role.id === copyId) : undefined
  const editor = (role: Role | null) => (at: Part | undefined, done: () => void) => (
    // Keyed by role and its last change so a save, reset or switch reloads the form; a new one by what it copies.
    <RoleEditor
      key={role ? `${role.id}:${role.updated_at}` : `new:${adding?.kind}:${copy?.id}`}
      role={role}
      at={at}
      copyOf={role ? undefined : copy}
      kind={adding?.kind}
      runs={role ? runs(role) : undefined}
      takes={!role ? undefined : models === 'failed' ? null : models[role.name] && (models[role.name].efforts ?? null)}
      found={!role ? undefined : models === 'failed' ? null : foundOf(models[role.name], providers)}
      providers={providers}
      categories={categories}
      onModels={onModels}
      off={off}
      groups={groups}
      {...handlers}
      onCreate={create}
      onCancel={done}
      onDone={done}
    />
  )
  async function create(values: RoleValues) {
    const made = await handlers.onCreate(values)
    if (!made) return made
    // Made: what follows is tried one by one, and what is refused is said - the form closes on the role either way, so
    // Create is never pressed again for a role that is there.
    const left: string[] = []
    const tryIt = (what: string, work: Promise<void> | undefined) =>
      work?.catch(err => void left.push(`${what} — ${errorText(err)}`))
    // A copy's servers, skills and knowledge, which a new role is not made with (decision 6).
    if (copy) {
      if (copy.mcp.length) await tryIt('its servers', onPatch?.(made.id, { mcp: copy.mcp }))
      if (copy.skills.length) await tryIt('its skills', onPatch?.(made.id, { skills: copy.skills }))
      for (const one of copy.knows ?? [])
        await tryIt(
          knowledgeItems?.find(item => item.id === one.knowledge_id)?.knowledge.topic ?? 'a knowledge',
          knowledgeActions?.useKnowledge?.(one.knowledge_id, made.id, one.mode),
        )
    }
    setSelected(made.id)
    setError(left.length ? `Made ${made.name}; not given: ${left.join('; ')}` : null)
    return made
  }
  // K-bilgi: an expert's knowledge is the project's (its Knowledge page); the role uses it in full.
  async function createExpert(name: string, knowledge: Knowledge) {
    if (!projectId || !knowledgeActions?.createExpert)
      throw new Error('Open a folder first: knowledge is kept in a project.')
    // (One request: the role, its knowledge and the role using it, or none of them.)
    await knowledgeActions.createExpert(
      {
        ...EMPTY,
        name,
        // (The server knows these words: app/memory/knows.py EXPERT_DESCRIPTION, kept in step.)
        description: `Knows ${knowledge.topic}: carries its whole guide and answers from its sources.`,
        tools: EXPERT_TOOLS,
        // (An expert advises: a category of planning where there is one.)
        kind: categories.find(one => one.key === 'plan')?.key ?? adding?.kind ?? 'build',
      },
      knowledge,
    )
    close()
  }
  const newRole = () => {
    flushSync(() => {
      setAdding({ kind: 'build' })
      setStart('blank')
      setCopyId('')
      setSelected(null)
    })
    beside.current?.focus()
  }
  const open = (id: string) => {
    flushSync(() => {
      setSelected(id)
      setAdding(null)
    })
    beside.current?.focus()
    // (Narrower beside it, the cards take more rows: the open one may have moved out of sight.)
    document.getElementById(openerId(id))?.scrollIntoView?.({ block: 'nearest' })
  }
  const close = () => {
    flushSync(() => {
      setAdding(null)
      // (Not a role just made: it opens as the form closes.)
      if (!adding) setSelected(null)
    })
    // (A role switched on under Off has no card there to go back to.)
    const opener = document.getElementById(openerId(selected ?? ''))
    ;((!adding && opener) || document.getElementById(NEW_ROLE))?.focus()
  }

  /** The tab’s own: History, or Roles - the Orchestrator and the roles. */
  const tabContent = () =>
    tab === 'history' ? (
      <HistoryTab
        onHistory={onHistory}
        onOpenConversation={onOpenConversation}
        recordOf={name =>
          typeof record === 'string' ? (
            <p role="alert" className="alert">
              The record could not be read: {record}
            </p>
          ) : (
            <RecordTable record={record.filter(row => row.role_name === name)} />
          )
        }
      />
    ) : (
      <div className="agents-roles">
        {lead && (
          <LeadStrip lead={lead} activity={activity} chosen={current?.id === lead.id} onOpen={() => open(lead.id)} />
        )}
        <p className="agents-legend muted">
          The Orchestrator opens the roles that are on, as its own judgement says. Switch a role off to keep it out; it
          still opens where you name it in your message.
        </p>
        <RoleLibrary
          roles={library}
          categories={categories}
          selected={current?.id ?? null}
          onOpen={open}
          onSwitch={(role, on) => act(onPatch?.(role.id, { enabled: on }))}
          onKind={(role, key) => {
            setSaid(null)
            act(
              onPatch?.(role.id, { kind: key }).then(() =>
                setSaid(`${role.name} is in ${kindName(categories, key)} now.`),
              ),
            )
          }}
          actions={categoryActions}
          act={act}
        />
      </div>
    )

  /** Beside them on Roles: a new role being made, or the role open. */
  const side = () =>
    tab !== 'roles' ? null : adding !== null ? (
      <aside ref={beside} tabIndex={-1} className="role-panel" aria-label="New role">
        <div className="role-panel-head">
          <div>
            <h2>New role</h2>
            <span className="muted">Agents in this role are opened by the Orchestrator.</span>
          </div>
          <button type="button" className="icon-btn" aria-label="Close the new role" onClick={close}>
            <X size={14} />
          </button>
        </div>
        <div className="files-modes role-starts" role="group" aria-label="Start from">
          {(
            [
              ['blank', 'Blank'],
              ['expert', 'An expert'],
              ['copy', 'A copy'],
            ] as const
          ).map(([one, title]) => (
            <button
              key={one}
              type="button"
              className="view-run"
              aria-pressed={start === one}
              onClick={() => setStart(one)}
            >
              {title}
            </button>
          ))}
        </div>
        {start === 'copy' && (
          <div className="field">
            <label htmlFor="role-copy">Copy of</label>
            <select id="role-copy" className="input" value={copyId} onChange={e => setCopyId(e.target.value)}>
              <option value="">Pick a role…</option>
              {library.map(role => (
                <option key={role.id} value={role.id}>
                  {titleOf(role.name)}
                </option>
              ))}
            </select>
          </div>
        )}
        {start === 'expert' ? (
          <>
            <ExpertForm providers={providers} onCreate={createExpert} onCancel={close} />
            <p className="muted role-expert-may">
              <b>It may:</b> read, ask, look up and learn its knowledge — its tiles, changed on its Tools tab.
            </p>
          </>
        ) : (
          (start === 'blank' || copy) && editor(null)(undefined, close)
        )}
      </aside>
    ) : (
      current && (
        <RolePanel
          key={current.id}
          panel={beside}
          role={current}
          categories={categories}
          onNewCategory={categoryActions?.addCategory}
          onPatch={(roleId, change) => onPatch?.(roleId, change) ?? Promise.resolve()}
          onOpenTools={onOpenTools}
          off={off}
          groups={groups}
          serversOff={serversOff}
          skills={skills}
          onOpenSkills={onOpenSkills}
          editor={editor(current)}
          runs={runs(current)}
          providers={providers}
          knowledge={{ projectId, actions: knowledgeActions, items: knowledgeItems, onOpen: onOpenKnowledge }}
          onClose={close}
        />
      )
    )

  return (
    <div className="paged">
      <div className="page-head">
        <h2>Agents</h2>
        <span className="muted">Who does the work: the roles the Orchestrator opens agents in</span>
        {tab === 'roles' && (
          <div className="page-head-right">
            <button id={NEW_ROLE} type="button" className="btn btn-primary btn-small" onClick={newRole}>
              <Plus size={13} />
              New role
            </button>
          </div>
        )}
      </div>
      <FillTiers providers={providers} onFillAll={onFillAll} onSaveFillAll={onSaveFillAll} />
      {/* The arrow keys go from tab to tab, Home and End to the ends, the chosen one alone in the Tab order (the tabs pattern). */}
      <div
        className="tabs agents-tabs"
        role="tablist"
        aria-label="Agents"
        onKeyDown={e => {
          const at = TABS.findIndex(([one]) => one === tab)
          const to = { ArrowRight: at + 1, ArrowLeft: at - 1 + TABS.length, Home: 0, End: TABS.length - 1 }[e.key]
          if (to === undefined) return
          e.preventDefault()
          const next = TABS[to % TABS.length][0]
          setTab(next)
          document.getElementById(`agents-tab-${next}`)?.focus()
        }}
      >
        {TABS.map(([one, title]) => (
          <button
            key={one}
            id={`agents-tab-${one}`}
            type="button"
            role="tab"
            className="tab"
            aria-selected={tab === one}
            tabIndex={tab === one ? 0 : -1}
            onClick={() => setTab(one)}
          >
            {title}
          </button>
        ))}
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      {/* B-170: read out, not drawn - drawn, it pushed the page down and back as it came and went. */}
      <span role="status" className="visually-hidden">
        {said}
      </span>
      <div role="tabpanel" aria-labelledby={`agents-tab-${tab}`} className="agents-page">
        {tabContent()}
        {side()}
      </div>
    </div>
  )
}
