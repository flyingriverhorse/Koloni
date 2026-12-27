import { type Ref, useMemo, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { errorText } from '../api/client'
import type {
  Category,
  Knowledge,
  KnowledgeItem,
  ModelWindow,
  Provider,
  RecordRow,
  Role,
  RoleJobs,
  RoleModel,
  RolesActivity,
  RolesHistory,
  Skill,
} from '../api/types'
import type { LoadFacts } from '../models/levels'
import type { LoadModels } from '../models/ModelNameInput'
import { modelName } from '../shell/modelName'
import { ORCHESTRATOR, titleOf } from './agentStatus'
import { canSwitch, drawn, kindName, openerId } from './chart'
import { draftRole, hasDraft, type Making, madeFrom, type Start, typeWords, useRoleDrafts } from './drafts'
import { HistoryTab } from './HistoryTab'
import { ExpertForm, type KnowledgeActions } from './KnowledgeTab'
import { NewRole } from './NewRole'
import type { WindowsProps } from './ReadsAnswer'
import { Hex, LitDefs, RoleFace } from './RoleFace'
import { type CategoryActions, RoleHive } from './RoleHive'
import { type PanelTab, RolePanel } from './RolePanel'
import { EXPERT_TOOLS, ROLE_TOOLS } from './roleTools'
import { EMPTY, type RoleValues } from './roleValues'
import type { Words } from './RoleWords'
import { type Here, SIDES, sideOf } from './sides'
import { type Said, withSaid } from './reads'
import { useRead } from './useRead'
import type { PatchRole, ReadRole } from './useRoleSaves'

export interface Props {
  roles: Role[]
  /** Open on this one (from Ctrl+K) rather than the Orchestrator. */
  picked?: string
  providers?: Provider[]
  onModels?: LoadModels
  /** What is known of the model being picked for a role: its levels. */
  onFacts?: LoadFacts
  /** Each answers the role as it is after, and throws ApiError. */
  onCreate: (values: RoleValues) => Promise<Role>
  onPatch: PatchRole
  onReset: (roleId: string, seen?: string) => Promise<Role>
  onRead?: ReadRole
  onDelete: (roleId: string) => Promise<void>
  /** What was measured of the agents that ended in the last 30 days, by role and model. Throws ApiError. */
  onRecord?: () => Promise<RecordRow[]>
  /** What each role's agents would run on now, with the reasoning levels that model takes. Throws ApiError. */
  onRoleModels?: () => Promise<RoleModel[]>
  /** How much each model reads, and the user's own number for one that says none. Each throws ApiError. */
  onWindows?: () => Promise<ModelWindow[]>
  onSayWindow?: WindowsProps['onSayWindow']
  /** The skills KOLONİ keeps, listed on a role's Tools tab; the Tools page, where a role is given one (on that skill). */
  skills?: Skill[]
  onOpenSkills?: (skill?: string) => void
  /** The roles' categories (slice 63b), and what changes them. */
  categories?: Category[]
  categoryActions?: CategoryActions
  /** The folder open now: an expert's knowledge is kept in it. */
  projectId?: string | null
  /** Who is at work and where each role last ran, a role's latest jobs, and the History tab's days. Each throws ApiError. */
  onActivity?: () => Promise<RolesActivity>
  onJobs?: (roleId: string) => Promise<RoleJobs>
  onHistory?: (days: number) => Promise<RolesHistory>
  onOpenConversation?: (conversationId: string) => void
  /** The Tools page, where a role is given an MCP server (on that server, by its name). */
  onOpenTools?: (server?: string) => void
  /** The Models page, on that provider. */
  onOpenModels?: (providerId: string) => void
  /** KOLONİ's own tools switched off on the Tools page (slice 61): a role keeps them, no agent is offered them. */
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

// One array for "no providers": a new one at each render would read the roles' models again each time.
const NO_PROVIDERS: Provider[] = []
const NO_CATEGORIES: Category[] = []
const NOTHING: Partial<Words> = {}

/** The model of a role's last agent, by its name; its provider's where the record has no model. */
const lastOn = (last: RolesActivity['last'][string] | undefined) =>
  last?.model_id ? modelName(last.model_id) : last?.provider_name

/** The New role button. */
const NEW_ROLE = 'agents-new-role'

type View = 'roles' | 'history'
const VIEWS: [View, string][] = [
  ['roles', 'Roles'],
  ['history', 'History'],
]
const viewId = (one: View) => `agents-tab-${one}`

/** Roles and History. The arrow keys go from one to the other, Home and End to the ends, the chosen one alone in the Tab
 *  order (the tabs pattern). */
function Views({ view, onView }: { view: View; onView: (view: View) => void }) {
  return (
    <div
      className="tabs"
      role="tablist"
      aria-label="Agents"
      onKeyDown={e => {
        const at = VIEWS.findIndex(([one]) => one === view)
        const to = { ArrowRight: at + 1, ArrowLeft: at - 1 + VIEWS.length, Home: 0, End: VIEWS.length - 1 }[e.key]
        if (to === undefined) return
        e.preventDefault()
        const next = VIEWS[to % VIEWS.length][0]
        onView(next)
        document.getElementById(viewId(next))?.focus()
      }}
    >
      {VIEWS.map(([one, title]) => (
        <button
          key={one}
          id={viewId(one)}
          type="button"
          role="tab"
          className="tab"
          aria-selected={view === one}
          tabIndex={view === one ? 0 : -1}
          onClick={() => onView(one)}
        >
          {title}
        </button>
      ))}
    </div>
  )
}

/** The Orchestrator's row, over the roles: the one you talk to, and how many are at work. */
function LeadRow({
  lead,
  here,
  activity,
  chosen,
  onOpen,
}: {
  lead: Role
  here: Here
  activity: RolesActivity | null
  chosen: boolean
  onOpen: () => void
}) {
  const working = activity && Object.values(activity.running).reduce((n, one) => n + one, 0)
  return (
    <div className={`ag-lead${chosen ? ' ag-lead-chosen' : ''}`}>
      <span className="ag-lead-cell">
        <Hex
          className="ag-queen"
          w={104}
          h={112}
          slope={27}
          rim={3.5}
          gap={9}
          lit={SIDES.map((_, at) => sideOf(at, lead.tools, here).lit)}
        />
        <RoleFace role={lead} size={40} />
      </span>
      <div>
        <h3>You talk to the {ORCHESTRATOR}</h3>
        <p className="muted">
          It does small jobs itself and opens the roles that are on, by its own judgement. One that is off opens only in
          a chat where you name it.
        </p>
      </div>
      {working !== null && <b>{working ? `${working} at work now` : 'nobody at work now'}</b>}
      <button
        id={openerId(lead.id)}
        type="button"
        className="ag-lead-open"
        aria-label={`Open the ${ORCHESTRATOR}`}
        aria-current={chosen || undefined}
        onClick={onOpen}
      />
    </div>
  )
}

const STARTS: [Start, string][] = [
  ['blank', 'Blank'],
  ['expert', 'An expert'],
  ['copy', 'A copy'],
]

/** What a new role starts from: nothing, a knowledge, or a role that is there. */
function StartFrom({
  start,
  copyId,
  library,
  onStart,
  onCopyOf,
}: {
  start: Start
  copyId: string
  library: Role[]
  onStart: (start: Start) => void
  onCopyOf: (roleId: string) => void
}) {
  return (
    <>
      <div className="files-modes ag-starts" role="group" aria-label="Start from">
        {STARTS.map(([one, title]) => (
          <button
            key={one}
            type="button"
            className="view-run"
            aria-pressed={start === one}
            onClick={() => onStart(one)}
          >
            {title}
          </button>
        ))}
      </div>
      {start === 'copy' && (
        <div className="field">
          <label htmlFor="role-copy">Copy of</label>
          <select id="role-copy" className="input" value={copyId} onChange={e => onCopyOf(e.target.value)}>
            <option value="">Pick a role…</option>
            {library.map(role => (
              <option key={role.id} value={role.id}>
                {titleOf(role.name)}
              </option>
            ))}
          </select>
        </div>
      )}
    </>
  )
}

const inOrder = (tools: string[]) => JSON.stringify([...tools].sort())

/** Makes a role; a copy is given then what a new role is not made with - its servers, skills and knowledge. Each is
 *  tried by itself, and what was refused is said: the role is there either way. */
async function makeRole(
  values: RoleValues,
  copy: Role | undefined,
  {
    onCreate,
    onPatch,
    knowledgeActions,
    knowledge,
  }: Pick<Props, 'onCreate' | 'onPatch' | 'knowledgeActions' | 'knowledge'>,
): Promise<{ made: Role; left: string[] }> {
  const made = await onCreate(values)
  let now = made
  const left: string[] = []
  const tryIt = async (what: string, work: () => Promise<Role> | undefined) => {
    try {
      now = (await work()) ?? now
    } catch (err) {
      left.push(`${what} (${errorText(err)})`)
    }
  }
  if (copy?.mcp.length) await tryIt('its servers', () => onPatch(made.id, { mcp: copy.mcp }))
  if (copy?.skills.length) await tryIt('its skills', () => onPatch(made.id, { skills: copy.skills }))
  for (const one of copy?.knows ?? [])
    await tryIt(knowledge?.find(item => item.id === one.knowledge_id)?.knowledge.topic ?? 'a knowledge', () =>
      knowledgeActions?.useKnowledge?.(one.knowledge_id, made.id, one.mode),
    )
  // (A knowledge ticks the tools it needs with it: the role keeps the tools it was made with, and no other.)
  if (inOrder(now.tools) !== inOrder(made.tools))
    await tryIt('its tools as you picked them', () => onPatch(made.id, { tools: made.tools }))
  return { made, left }
}

const EXPERT_MAY = EXPERT_TOOLS.map(name => ROLE_TOOLS.find(tool => tool.name === name)?.label ?? name).join(', ')

/** What the page reads beside the roles: as it opens, and again as what it stands on changes. */
function useReadings({ roles, providers = NO_PROVIDERS, onRecord, onRoleModels, onActivity, onWindows }: Props) {
  // shortcut: read as the page opens and as a role changes, not while agents come and go; feed it from the chats' events if "at work now" is seen to lag.
  const activity = useRead(onActivity, roles)
  // (A tier may find another model once a provider changes.)
  const both = useMemo(() => [roles, providers], [roles, providers])
  const models = useRead(onRoleModels, both)
  const [said, setSaid] = useState<Said[]>([])
  const named = JSON.stringify(roles.map(role => [role.provider_id, role.model_id, role.models]))
  const onModels = useMemo(() => [providers, named], [providers, named])
  // Reading them asks every server: a number saved stands at once, over any list whose reading began before it was.
  const readWindows = useMemo(
    () => onWindows && (() => onWindows().then(rows => ({ rows, knows: said.length }))),
    [onWindows, said],
  )
  const windows = useRead(readWindows, onModels)
  return {
    activity: typeof activity === 'string' ? null : activity,
    record: useRead(onRecord) ?? [],
    models: Array.isArray(models) ? Object.fromEntries(models.map(row => [row.role, row])) : undefined,
    modelsFailed: typeof models === 'string',
    windows:
      typeof windows === 'string'
        ? ('failed' as const)
        : windows
          ? withSaid(windows.rows, said.slice(windows.knows), providers)
          : undefined,
    windowSaid: (one: Said) => setSaid(all => [...all, one]),
  }
}

/** Roles put in another category from the cells: the last one said, with its Undo - it need not be the role that is read. */
function useMoves(
  { roles, categories = NO_CATEGORIES, onPatch, onRead }: Props,
  act: (work: Promise<unknown>) => void,
) {
  const [moved, setMoved] = useState<{ role: Role; text: string; was?: string } | null>(null)
  const put = (role: Role, kind: string) => {
    setMoved(null)
    act(
      onPatch(role.id, { kind }).then(now =>
        setMoved({ role: now, text: `${now.name} is in ${kindName(categories, kind)} now, saved.`, was: role.kind }),
      ),
    )
  }
  const undo = ({ role, was }: { role: Role; was: string }) =>
    act(
      onPatch(role.id, { kind: was }, role.updated_at).then(
        now => setMoved({ role: now, text: 'Taken back.' }),
        async err => {
          setMoved(null)
          await onRead?.(role.id)
          throw err
        },
      ),
    )
  // (Changed since, it is not taken back.)
  const same = moved && roles.find(role => role.id === moved.role.id)?.updated_at === moved.role.updated_at
  const said = (
    <div role="status" className={moved ? 'ag-moved' : undefined}>
      {moved && (
        <>
          <span>{moved.text}</span>
          {same && moved.was && (
            <button type="button" onClick={() => undo({ role: moved.role, was: moved.was! })}>
              Undo
            </button>
          )}
          <button type="button" aria-label="Close" onClick={() => setMoved(null)}>
            ×
          </button>
        </>
      )}
    </div>
  )
  return { put, said }
}

/** The panel of a new role. */
function MakeRole({
  making,
  onMaking,
  page,
  windows,
  onSayWindow,
  onMade,
  onClose,
  onCancel,
  panel,
}: {
  making: Making
  onMaking: (change: Partial<Making>) => void
  page: Props & { here: Here }
  onMade: (role: Role, left: string[]) => void
  /** Leaves it as typed. */
  onClose: () => void
  /** Throws away what was typed. */
  onCancel: () => void
  panel: Ref<HTMLElement>
} & WindowsProps) {
  const { roles, providers = NO_PROVIDERS, categories = NO_CATEGORIES, projectId, knowledgeActions } = page
  const from = madeFrom(making)
  const draft = useRoleDrafts(s => s.made[from])
  const copy = making.start === 'copy' ? roles.find(role => role.id === making.copyId) : undefined
  // K-bilgi: an expert's knowledge is the project's (its Knowledge page); the role uses it in full.
  async function createExpert(name: string, knowledge: Knowledge) {
    if (!projectId || !knowledgeActions?.createExpert)
      throw new Error('Open a folder first: knowledge is kept in a project.')
    // (One request: the role, its knowledge and the role using it, or none of them.)
    const made = await knowledgeActions.createExpert(
      {
        ...EMPTY,
        name,
        // (The server knows these words: app/memory/knows.py EXPERT_DESCRIPTION, kept in step.)
        description: `Knows ${knowledge.topic}: carries its guide and answers from its sources.`,
        tools: EXPERT_TOOLS,
        // (An expert advises: a category of planning where there is one.)
        kind: categories.find(one => one.key === 'plan')?.key ?? making.kind,
      },
      knowledge,
    )
    onMade(made, [])
  }
  return (
    <aside ref={panel} tabIndex={-1} className="ag-read" aria-label="New role">
      <button type="button" className="link-btn ag-back" onClick={onClose}>
        Back to the roles
      </button>
      <div className="ag-head">
        <h2>New role</h2>
        <button type="button" className="btn btn-small" aria-label="Close the new role" onClick={onClose}>
          Close
        </button>
      </div>
      <p className="muted">Agents in this role are opened by the {ORCHESTRATOR}.</p>
      <StartFrom
        start={making.start}
        copyId={making.copyId}
        library={drawn(roles)}
        onStart={start => onMaking({ start })}
        onCopyOf={copyId => onMaking({ copyId })}
      />
      {making.start === 'expert' ? (
        <>
          <ExpertForm providers={providers} onCreate={createExpert} onCancel={onCancel} />
          <p className="muted">
            <b>It may:</b> {EXPERT_MAY}. Change that afterwards on its Tools tab.
          </p>
        </>
      ) : (
        (making.start === 'blank' || copy) && (
          <NewRole
            // (Keyed by what it copies: another picked fills the form again.)
            key={copy?.id}
            copyOf={copy}
            kind={making.kind}
            draft={draft}
            onDraft={next => draftRole(from, next)}
            categories={categories}
            providers={providers}
            here={page.here}
            onModels={page.onModels}
            onFacts={page.onFacts}
            windows={windows}
            onSayWindow={onSayWindow}
            onCreate={async values => {
              const { made, left } = await makeRole(values, copy, page)
              onMade(made, left)
            }}
            onCancel={onCancel}
          />
        )
      )}
    </aside>
  )
}

/** What is open beside the cells: a role on one of its tabs, or a new one being made. */
function useBeside(roles: Role[], picked?: string) {
  // (A draft of a role deleted since, in another window, opens nothing.)
  const there = (id: string) => roles.some(role => role.id === id)
  // What was typed and not saved before the page was left: opened on that, unless a role was asked for.
  const [left] = useState(() => (picked ? undefined : Object.keys(useRoleDrafts.getState().typed).filter(there).at(-1)))
  const [selected, setSelected] = useState<string | null>(picked ?? left ?? null)
  const [tab, setTab] = useState<PanelTab>(left ? 'Instructions' : 'Overview')
  const [making, setMakingHere] = useState<Making | null>(() => {
    const drafts = useRoleDrafts.getState()
    const was = picked ? null : drafts.making
    return was && hasDraft(drafts, was) && (was.start !== 'copy' || there(was.copyId)) ? was : null
  })
  const setMaking = (next: Making | null) => {
    setMakingHere(next)
    useRoleDrafts.setState({ making: next })
  }
  return { selected, setSelected, tab, setTab, making, setMaking }
}

/**
 * The Agents page: the Orchestrator, then each role once, a six-sided cell in its category's frame, its sides lit where
 * it can do that; beside them the one that is read, or a new one being made; History - what they did.
 */
export function AgentsPage(props: Props) {
  const { roles, providers = NO_PROVIDERS, categories = NO_CATEGORIES, categoryActions, off, groups, picked } = props
  const here: Here = { groups, off }
  const page = { ...props, here }
  // shortcut: the tab is the page's, not in the address (the app has no routes; Models keeps its tab the same way).
  const [view, setView] = useState<View>('roles')
  const [days, setDays] = useState(30)
  const [historyOf, setHistoryOf] = useState('')
  const { selected, setSelected, tab, setTab, making, setMaking } = useBeside(roles, picked)
  const typed = useRoleDrafts(s => s.typed)
  const [error, setError] = useState<string | null>(null)
  // What is open beside the cells. Opened, it takes the focus - in the page it comes after every cell -; closed, the
  // focus goes back to what opened it.
  const beside = useRef<HTMLElement>(null)
  const { activity, record, models, modelsFailed, windows, windowSaid } = useReadings(props)
  const lead = roles.find(role => !canSwitch(role))
  const current = roles.find(role => role.id === selected) ?? lead
  const act = (work: Promise<unknown> | undefined) => {
    setError(null)
    work?.catch(err => setError(errorText(err)))
  }
  const moves = useMoves(props, act)
  const sayWindow: WindowsProps['onSayWindow'] =
    props.onSayWindow &&
    ((provider_id, model_id, tokens) =>
      props.onSayWindow!(provider_id, model_id, tokens).then(() => windowSaid({ provider_id, model_id, tokens })))
  const show = () => {
    beside.current?.focus({ preventScroll: true })
    if (beside.current) beside.current.scrollTop = 0
    // (Under the cells on a narrow page.)
    beside.current?.scrollIntoView?.({ block: 'nearest' })
  }
  const open = (id: string) => {
    flushSync(() => {
      setView('roles')
      setSelected(id)
      setMaking(null)
    })
    show()
  }
  /** `kind`: the category it was asked for in; none: as its form was left, else Build. */
  const make = (kind?: string, copyId = '') => {
    flushSync(() => {
      if (kind && !copyId && useRoleDrafts.getState().made.blank)
        draftRole('blank', was => ({ ...(was ?? EMPTY), kind }))
      setMaking({ kind: kind ?? 'build', start: copyId ? 'copy' : 'blank', copyId })
      setError(null)
    })
    show()
  }
  const back = (to: string) => (document.getElementById(to) ?? document.getElementById(NEW_ROLE))?.focus()
  const closeNew = () => {
    flushSync(() => setMaking(null))
    back(NEW_ROLE)
  }
  const side = () =>
    making ? (
      <MakeRole
        making={making}
        onMaking={change => setMaking({ ...making, ...change })}
        page={page}
        windows={windows}
        onSayWindow={sayWindow}
        panel={beside}
        onMade={(made, left) => {
          draftRole(madeFrom(making), null)
          open(made.id)
          setError(left.length ? `Made ${made.name}; not given: ${left.join('; ')}` : null)
        }}
        onClose={closeNew}
        onCancel={() => {
          draftRole(madeFrom(making), null)
          closeNew()
        }}
      />
    ) : (
      current && (
        <RolePanel
          {...page}
          key={current.id}
          panel={beside}
          role={current}
          tab={tab}
          onTab={setTab}
          categories={categories}
          providers={providers}
          onNewCategory={categoryActions?.addCategory}
          onCopy={id => make(current.kind, id)}
          onDelete={async id => {
            await props.onDelete(id)
            typeWords(id, () => ({}))
            back(openerId(lead?.id ?? ''))
          }}
          runs={models?.[current.name]}
          takes={modelsFailed ? null : models?.[current.name] && (models[current.name].efforts ?? null)}
          windows={windows}
          onSayWindow={sayWindow}
          working={activity?.running[current.name]}
          lastOn={lastOn(activity?.last[current.name])}
          onHistory={() => {
            setView('history')
            setHistoryOf(current.name)
          }}
          knowledge={{
            projectId: props.projectId ?? null,
            actions: props.knowledgeActions,
            items: props.knowledge,
            onOpen: props.onOpenKnowledge,
          }}
          typed={typed[current.id] ?? NOTHING}
          onType={next => typeWords(current.id, next)}
          onBack={() => back(openerId(current.id))}
        />
      )
    )
  return (
    <div className="paged ag-page">
      <LitDefs />
      <div className="ag-top">
        <h2>Agents</h2>
        <Views view={view} onView={setView} />
        {view === 'roles' ? (
          <button id={NEW_ROLE} type="button" className="btn btn-primary" onClick={() => make()}>
            New role
          </button>
        ) : (
          <label>
            <span className="muted">Period</span>
            <select className="input" value={days} onChange={e => setDays(Number(e.target.value))}>
              <option value={30}>Last 30 days</option>
              <option value={7}>Last 7 days</option>
            </select>
          </label>
        )}
      </div>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      {/* B-170: over the page, not in it - there it pushed the cells down and back as it came and went. */}
      {moves.said}
      <div role="tabpanel" aria-labelledby={viewId(view)} className="ag-two">
        {view === 'history' ? (
          <HistoryTab
            days={days}
            onHistory={props.onHistory}
            roles={roles}
            categories={categories}
            role={historyOf}
            onRole={setHistoryOf}
            record={record}
            onOpenConversation={props.onOpenConversation}
            onOpenRole={open}
          />
        ) : (
          <>
            <div className="ag-roles">
              {lead && (
                <LeadRow
                  lead={lead}
                  here={here}
                  activity={activity}
                  chosen={!making && current?.id === lead.id}
                  onOpen={() => open(lead.id)}
                />
              )}
              <RoleHive
                roles={drawn(roles)}
                categories={categories}
                providers={providers}
                here={here}
                runs={models}
                activity={activity}
                selected={making ? null : (current?.id ?? null)}
                onOpen={open}
                onSwitch={(role, enabled) => act(props.onPatch(role.id, { enabled }))}
                onKind={moves.put}
                onNew={make}
                actions={categoryActions}
                act={act}
              />
            </div>
            {side()}
          </>
        )}
      </div>
    </div>
  )
}
