import { type CSSProperties, type ReactNode, type Ref, useState } from 'react'
import { errorText } from '../api/client'
import type {
  Category,
  Colour,
  KnowledgeItem,
  KnowsMode,
  Provider,
  Role,
  RoleJobs,
  RoleModel,
  Skill,
} from '../api/types'
import type { LoadFacts, Takes } from '../models/levels'
import type { LoadModels } from '../models/ModelNameInput'
import { useConfirm } from '../shell/Confirm'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { titleOf } from './agentStatus'
import { canSwitch, kindColour, kindName } from './chart'
import { type KnowledgeActions, KnowledgeTab } from './KnowledgeTab'
import { Lately, useJobs } from './Lately'
import { ModelCards } from './ModelCards'
import type { WindowsProps } from './ReadsAnswer'
import { RoleFace } from './RoleFace'
import { CategoryForm } from './RoleHive'
import { ROLE_TOOLS, TOOL_GROUPS } from './roleTools'
import { backFrom, type RoleChange } from './roleValues'
import { RoleWords, type Words } from './RoleWords'
import { type Here, toolsBack } from './sides'
import { SixSides } from './SixSides'
import { cannotRun } from './SkillWindow'
import { ToolTiles } from './ToolTiles'
import { type PatchRole, type ReadRole, useRoleSaves } from './useRoleSaves'

export type { RoleChange } from './roleValues'

const TABS = ['Overview', 'Instructions', 'Tools', 'Knowledge', 'Lately'] as const
export type PanelTab = (typeof TABS)[number]
/** The Category list's last line: a new one, made and the role put in it. */
const NEW_CATEGORY = '+new'

interface Props extends Omit<WindowsProps, 'atWork'> {
  role: Role
  /** The categories it may be put in (slice 63b), and what makes a new one (answers its key). */
  categories: Category[]
  onNewCategory?: (name: string, colour: Colour) => Promise<string>
  tab: PanelTab
  onTab: (tab: PanelTab) => void
  /** Each answers the role as it is after, and throws ApiError. */
  onPatch: PatchRole
  onReset: (roleId: string, seen?: string) => Promise<Role>
  onRead?: ReadRole
  onDelete: (roleId: string) => Promise<void>
  /** A new role that starts as this one. */
  onCopy: (roleId: string) => void
  /** The Tools page, where a role is given a server: on that server, by its name. */
  onOpenTools?: (server?: string) => void
  /** The tools switched off on the Tools page (slice 61): kept by the role, offered to no agent; and the groups shown. */
  here: Here
  /** The MCP servers switched off there: given to no agent. */
  serversOff?: string[]
  /** The skills KOLONİ keeps, and the Tools page, where a role is given one: on that skill, by its name. */
  skills?: Skill[]
  onOpenSkills?: (skill?: string) => void
  /** Where its agents run now, and what stands in their way there (who uses what), with the levels that model takes. */
  runs?: RoleModel
  takes?: Takes
  /** The providers set up, and the Models page on one of them. */
  providers: Provider[]
  onOpenModels?: (providerId: string) => void
  onModels?: LoadModels
  onFacts?: LoadFacts
  /** How many of its agents are at work now, and its latest jobs. */
  working?: number
  /** The model it last ran on, where that is on record. */
  lastOn?: string | null
  onJobs?: (roleId: string) => Promise<RoleJobs>
  onHistory: () => void
  onOpenConversation?: (conversationId: string) => void
  /** Its Knowledge tab (K-bilgi): the folder open now, its knowledge, what gives a role one, and the Knowledge page. */
  knowledge?: { projectId: string | null; actions?: KnowledgeActions; items?: KnowledgeItem[]; onOpen?: () => void }
  /** Its words typed and not saved (`useRoleDrafts`). */
  typed: Partial<Words>
  onType: (next: (was: Partial<Words>) => Partial<Words>) => void
  /** Back to its cell. */
  onBack: () => void
  /** Its box, which takes the focus as it opens. */
  panel?: Ref<HTMLElement>
}

const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`

const labels = (names: string[]) => names.map(name => ROLE_TOOLS.find(tool => tool.name === name)?.label ?? name)
/** The tools a change moved that did not name them itself (a reset, a knowledge): never moved unsaid. */
function toolsMoved(after: Role, before: Role): string {
  const on = labels(after.tools.filter(name => !before.tools.includes(name)))
  const off = labels(before.tools.filter(name => !after.tools.includes(name)))
  return [on.length && ` Tools turned on: ${on.join(', ')}.`, off.length && ` Tools turned off: ${off.join(', ')}.`]
    .filter(Boolean)
    .join('')
}

/** What a change of the model part is called where it is said to be saved. */
const SAID: [keyof RoleChange, string][] = [
  ['models', 'Try first'],
  ['effort', 'How hard it thinks'],
  ['max_effort', 'How hard it thinks'],
  ['pick_from', 'Who may move it'],
  ['inside_cli', 'Runs as'],
  ['max_tokens', 'Safety stop'],
]
const saidOf = (change: RoleChange) => SAID.find(([key]) => key in change)?.[1] ?? 'Which model'

type Saves = ReturnType<typeof useRoleSaves>

/** Its category, or a new one's form in its place. */
function CategoryRow({
  saves,
  categories,
  onNewCategory,
}: { saves: Saves } & Pick<Props, 'categories' | 'onNewCategory'>) {
  const [making, setMaking] = useState(false)
  const { role } = saves
  const put = (kind: string) => saves.change({ kind }, `In ${kindName(categories, kind)} now`)
  if (making)
    return (
      <CategoryForm
        button="Add"
        onSave={(name, colour) => {
          setMaking(false)
          onNewCategory?.(name, colour).then(
            kind => saves.change({ kind }, `In ${name} now`),
            err => saves.setError(errorText(err)),
          )
        }}
        onCancel={() => setMaking(false)}
      />
    )
  return (
    <label className="ag-line">
      <span>Category</span>
      <select
        className="input"
        aria-label={`${titleOf(role.name)}'s category`}
        value={role.kind}
        onChange={e => (e.target.value === NEW_CATEGORY ? setMaking(true) : put(e.target.value))}
      >
        {/* (A kind no category has is shown as it is, until another is picked.) */}
        {!categories.some(one => one.key === role.kind) && <option value={role.kind}>{role.kind}</option>}
        {categories.map(one => (
          <option key={one.key} value={one.key}>
            {one.name}
          </option>
        ))}
        {onNewCategory && <option value={NEW_CATEGORY}>New category…</option>}
      </select>
    </label>
  )
}

/** A copy of it, and what puts KOLONİ's own back as it came or deletes one of yours (asked first: it has no Undo). */
function RoleButtons({
  saves,
  onCopy,
  onReset,
  onPatch,
  onDelete,
}: { saves: Saves } & Pick<Props, 'onCopy' | 'onReset' | 'onPatch' | 'onDelete'>) {
  const { role } = saves
  const confirm = useConfirm()
  const reset = () =>
    saves.save(
      () => ({}),
      (after, before) => `Back to its default, saved.${toolsMoved(after, before)}`,
      now => onReset(role.id, now.updated_at),
      (before, after, now) => onPatch(role.id, backFrom(before, after, now), now.updated_at),
      // (It may give tools: not over a role the user has not seen as it is now.)
      () => false,
    )
  const remove = () => void onDelete(role.id).catch((err: Error) => saves.setError(err.message))
  return (
    <>
      <div className="ag-buttons">
        {canSwitch(role) && (
          <button type="button" className="btn" onClick={() => onCopy(role.id)}>
            Make a copy
          </button>
        )}
        {role.builtin ? (
          <button
            type="button"
            className="btn"
            title="Its words, tools and category as it came, with no model, limit, server or skill of yours"
            onClick={reset}
          >
            Reset to default
          </button>
        ) : (
          <button
            type="button"
            className="btn btn-danger"
            onClick={() =>
              confirm.ask(
                `Delete ${role.name}? This cannot be taken back; what it did stays in History.`,
                'Delete role',
                remove,
                'Keep it',
                true,
              )
            }
          >
            Delete role
          </button>
        )}
      </div>
      {confirm.shown()}
    </>
  )
}

/** Its words, kept with Save; typed and not saved, they stay while another tab is looked at. */
function WordsTab({ saves, typed, onType }: { saves: Saves } & Pick<Props, 'typed' | 'onType'>) {
  const { role } = saves
  const changed = (Object.keys(typed) as (keyof Words)[]).filter(key => typed[key] !== role[key])
  const words = { name: role.name, description: role.description, instructions: role.instructions, ...typed }
  return (
    <form
      className="ag-new"
      onSubmit={e => {
        e.preventDefault()
        // (Refused, what was typed stays to be mended; what was typed meanwhile stays too.)
        void saves
          .change(Object.fromEntries(changed.map(key => [key, words[key]])), 'Its words')
          .then(
            kept =>
              kept &&
              onType(now =>
                Object.fromEntries(Object.entries(now).filter(([key, text]) => text !== words[key as keyof Words])),
              ),
          )
      }}
    >
      <RoleWords
        words={words}
        fixedName={role.builtin}
        isLead={!canSwitch(role)}
        // (Typed back to what is saved, there is nothing to keep.)
        onType={change =>
          onType(now =>
            Object.fromEntries(
              Object.entries({ ...now, ...change }).filter(([key, text]) => text !== role[key as keyof Words]),
            ),
          )
        }
      />
      <div className="ag-buttons">
        <button type="submit" className="btn btn-primary" disabled={!changed.length || !words.name.trim()}>
          Save
        </button>
        <button type="button" className="btn" disabled={!changed.length} onClick={() => onType(() => ({}))}>
          Cancel
        </button>
      </div>
    </form>
  )
}

/** Its servers and skills: given on the Tools page, listed here, each a way there. */
function GivenThere({
  role,
  here,
  serversOff = [],
  skills = [],
  onOpenTools,
  onOpenSkills,
}: Pick<Props, 'role' | 'here' | 'serversOff' | 'skills' | 'onOpenTools' | 'onOpenSkills'>) {
  return (
    <div className="tool-extra">
      <h4 className="tool-extra-head">
        Servers and skills
        {onOpenTools && (
          <button type="button" className="link-btn" onClick={() => onOpenTools()}>
            on Tools →
          </button>
        )}
      </h4>
      <div className="chips">
        {role.mcp.length + role.skills.length === 0 && <span className="muted">none</span>}
        {role.mcp.map(name => {
          // Switched off on the Tools page: kept by the role, given to no agent.
          const isOff = serversOff.includes(name)
          return (
            <button
              key={name}
              type="button"
              className="chip mono"
              aria-label={`${name}${isOff ? ', off' : ''}, on the Tools page`}
              disabled={!onOpenTools}
              onClick={() => onOpenTools?.(name)}
            >
              {name}
              {isOff && <span className="muted"> · off</span>}
            </button>
          )
        })}
        {role.skills.map(name => {
          const skill = skills.find(one => one.name === name)
          const why = skill && cannotRun(skill, role, here.off ?? [], serversOff)
          return (
            <button
              key={name}
              type="button"
              className="chip"
              aria-label={`${name}${why ? `, cannot run here: ${why}` : ''}, on the Tools page`}
              title={why ? `Cannot run here: ${why}` : undefined}
              disabled={!onOpenSkills}
              onClick={() => onOpenSkills?.(name)}
            >
              {why && (
                <span className="warn" aria-hidden="true">
                  ⚠{' '}
                </span>
              )}
              {name}
            </button>
          )
        })}
      </div>
    </div>
  )
}

/** What a role on a CLI run Native can do with that CLI's own tools though a tile for it is empty: a tile switched off
 *  on the Tools page says so itself. (The web and Open sub-agents hold: app/agent/native_mixin.py `withheld`.) */
function stillCan({ kind }: Provider, tools: string[], off: string[] = []): string[] {
  const empty = (...names: string[]) => names.filter(name => !tools.includes(name) && !off.includes(name)).length
  const runs = tools.includes('run_command')
  const codex = kind === 'codex_cli'
  const still = {
    'read files': empty('list_dir', 'read_file', 'search', 'view_image') > 0 && (!codex || runs),
    'both write and edit files':
      empty('write_file', 'edit_file') === 1 && WRITES.some(one => tools.includes(one)) && writesBoth(kind, runs),
    'open web pages': codex && tools.includes('web_search') && empty('http_request', 'read_page') === 2,
  }
  return Object.entries(still).flatMap(([can, does]) => (does ? [can] : []))
}
const WRITES = ['write_file', 'edit_file']
const writesBoth = (kind: Provider['kind'], runs: boolean) =>
  kind === 'claude_cli' || kind === 'agy_cli' || (kind === 'copilot_cli' && runs)

/** How many tools, servers and skills it has, that none of them asks, and what no empty tile holds where it runs. */
function ToolsSum({
  role,
  here,
  skills = [],
  serversOff = [],
  runs,
  providers,
}: Pick<Props, 'role' | 'here' | 'skills' | 'serversOff' | 'runs' | 'providers'>) {
  const { groups = TOOL_GROUPS, off = [] } = here
  const on = providers.find(one => one.name === runs?.provider_name)
  const native = on?.mode === 'native' ? on : undefined
  const still = native ? stillCan(native, role.tools, off) : []
  const shown = ROLE_TOOLS.filter(tool => groups.includes(tool.group))
  // As its agents have them (app/extensions/skills.py `split`): ticked, on, and with every group of tools it asks for.
  const given = skills.filter(skill => role.skills.includes(skill.name) && !cannotRun(skill, role, off, serversOff))
  return (
    <>
      <p className="muted tool-sum">
        <span>
          May use{' '}
          <b>
            {shown.filter(tool => role.tools.includes(tool.name)).length} of {shown.length}
          </b>{' '}
          tools · {plural(role.mcp.length, 'MCP server')} ·{' '}
          {skills.length > 0 ? `${given.length} of ${skills.length} skills` : plural(role.skills.length, 'skill')}
        </span>{' '}
        <Hint doc={GUIDE.rolePanel}>
          No tool here waits for your yes: Full auto’s judge looks first at what leaves the ordinary.
          {native && ` On ${native.name}, run Native, its own check looks at its own tools.`} Only the Orchestrator’s
          own questions come to you on a card.
        </Hint>
      </p>
      {native && still.length > 0 && (
        <p className="ag-note">
          On {native.name} (Native) this role can still {still.join(' and ')}: the CLI does that with its own tools,
          though a tile for it is empty.
        </p>
      )}
    </>
  )
}

/** A knowledge given, changed or taken away. The server ticks the tools it needs with it: said, and taken back too. */
function knowledgeSaver(saves: Saves, actions: KnowledgeActions | undefined, onPatch: Props['onPatch']) {
  const useIt = actions?.useKnowledge
  if (!useIt) return undefined
  const { role } = saves
  const modeIn = (one: Role, id: string) => one.knows?.find(k => k.knowledge_id === id)?.mode ?? null
  return (item: KnowledgeItem, mode: KnowsMode | null) => {
    const word = { full: 'Full', map: 'Map', off: 'off' }[mode ?? 'off']
    saves.save(
      now => {
        const others = (now.knows ?? []).filter(one => one.knowledge_id !== item.id)
        const own = { knowledge_id: item.id, topic: item.knowledge.topic, project_id: item.project_id }
        return { knows: mode ? [...others, { ...own, mode }] : others }
      },
      (after, before) => `${item.knowledge.topic}: ${word}, saved.${toolsMoved(after, before)}`,
      now => useIt(item.id, role.id, mode, now.updated_at),
      async (before, after, latest) => {
        const ids = new Set([...(before.knows ?? []), ...(after.knows ?? [])].map(one => one.knowledge_id))
        const moved = [...ids].filter(id => modeIn(before, id) !== modeIn(after, id))
        // (One in full puts another out of full: that one goes back last.)
        moved.sort((a, b) => Number(modeIn(before, a) === 'full') - Number(modeIn(before, b) === 'full'))
        let now = latest
        for (const id of moved) now = await useIt(id, role.id, modeIn(before, id), now.updated_at)
        // (By the tools it had as the Undo came: those the server ticks with a knowledge given back are not kept.)
        const tools = toolsBack(before.tools, after.tools, latest.tools)
        const same = JSON.stringify([...now.tools].sort()) === JSON.stringify([...tools].sort())
        return same ? now : onPatch(role.id, { tools }, now.updated_at)
      },
    )
  }
}

/** What is to be known of it before its tabs: made by an agent, at work, off, or that it could not run now. */
function RoleNotes({
  role,
  runs,
  working,
  providers,
  onOpenModels,
}: Pick<Props, 'role' | 'runs' | 'working' | 'providers' | 'onOpenModels'>) {
  const where = providers.find(one => one.name === runs?.provider_name)
  return (
    <>
      {role.created_by_agent && <span className="tag tag-accent">Created by an agent</span>}
      {!!working && <p className="ag-note">{working} at work now.</p>}
      {!role.enabled && <p className="ag-note">Off: it opens only in a chat where you name it.</p>}
      {runs?.cannot_run && (
        <p className="ag-note ag-note-warn">
          It would not run now on {runs.provider_name}: {runs.cannot_run}{' '}
          {onOpenModels && where && (
            <button type="button" className="link-btn" onClick={() => onOpenModels(where.id)}>
              Open it on Models
            </button>
          )}
        </p>
      )}
    </>
  )
}

const tabId = (one: PanelTab) => `role-tab-${one.toLowerCase()}`

/** The arrow keys go from tab to tab, the chosen one alone in the Tab order (the tabs pattern). */
function Tabs({ tabs, tab, name, onTab }: { tabs: PanelTab[]; tab: PanelTab; name: string; onTab: Props['onTab'] }) {
  return (
    <div
      className="tabs ag-tabs"
      role="tablist"
      aria-label={`${name}'s parts`}
      onKeyDown={e => {
        const by = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0
        if (!by) return
        const next = tabs[(tabs.indexOf(tab) + by + tabs.length) % tabs.length]
        onTab(next)
        document.getElementById(tabId(next))?.focus()
      }}
    >
      {tabs.map(one => (
        <button
          key={one}
          id={tabId(one)}
          type="button"
          role="tab"
          className="tab"
          aria-selected={tab === one}
          tabIndex={tab === one ? 0 : -1}
          onClick={() => onTab(one)}
        >
          {one}
        </button>
      ))}
    </div>
  )
}

/** A role read: what it can do, its model, words, tools and knowledge, and what it did last. Each change is saved at
 *  once and can be taken back; only its words have a Save. */
export function RolePanel(props: Props) {
  const { role: saved, categories, tab: asked, onTab, onPatch, knowledge, working = 0, here, providers, runs } = props
  const saves = useRoleSaves(saved, onPatch, props.onRead)
  const { role } = saves
  const isLead = !canSwitch(role)
  const jobs = useJobs(saved, isLead ? undefined : props.onJobs, working)
  const tabs = TABS.filter(one => one !== 'Knowledge' || knowledge)
  const tab = tabs.includes(asked) ? asked : 'Overview'
  const title = titleOf(role.name)
  const atWork = new Set(
    typeof jobs === 'object'
      ? jobs.jobs.filter(job => job.status === 'running').map(job => `${job.provider_name} ${job.model_id ?? ''}`)
      : [],
  )
  const body: Record<PanelTab, () => ReactNode> = {
    Overview: () => (
      <>
        <SixSides role={role} here={here} now={working > 0} onTools={saves.moveTools} />
        <ModelCards
          role={role}
          values={role}
          set={change => saves.change(change, saidOf(change))}
          isLead={isLead}
          providers={providers}
          onModels={props.onModels}
          onFacts={props.onFacts}
          runs={runs}
          savedTakes={props.takes}
          windows={props.windows}
          onSayWindow={props.onSayWindow}
          atWork={atWork}
        />
        {!isLead && <CategoryRow saves={saves} categories={categories} onNewCategory={props.onNewCategory} />}
        <RoleButtons
          saves={saves}
          onCopy={props.onCopy}
          onReset={props.onReset}
          onPatch={onPatch}
          onDelete={props.onDelete}
        />
      </>
    ),
    Instructions: () => <WordsTab saves={saves} typed={props.typed} onType={props.onType} />,
    Tools: () => (
      <>
        <ToolsSum {...props} role={role} />
        <ToolTiles tools={role.tools} here={here} onTools={saves.moveTools} />
        <GivenThere {...props} role={role} />
      </>
    ),
    Knowledge: () => (
      <KnowledgeTab
        role={role}
        projectId={knowledge?.projectId ?? null}
        items={knowledge?.items}
        onUse={knowledgeSaver(saves, knowledge?.actions, onPatch)}
        onOpenKnowledge={knowledge?.onOpen}
      />
    ),
    Lately: () =>
      isLead ? (
        <p className="muted">
          What the Orchestrator does is the chats themselves.
          {props.lastOn && ` It last ran on ${props.lastOn}.`}
        </p>
      ) : (
        <Lately jobs={jobs} onHistory={props.onHistory} onOpenConversation={props.onOpenConversation} />
      ),
  }
  return (
    <aside
      ref={props.panel}
      tabIndex={-1}
      className="ag-read"
      aria-label={`Role ${title}`}
      style={{ '--c': isLead ? 'var(--accent)' : kindColour(categories, role.kind) } as CSSProperties}
      onKeyDown={e => {
        if (e.key !== 'Escape') return
        e.stopPropagation()
        props.onBack()
      }}
    >
      <button type="button" className="link-btn ag-back" onClick={props.onBack}>
        Back to the roles
      </button>
      <div className="ag-head">
        <RoleFace role={role} size={30} />
        <h2>{title}</h2>
        {!isLead && (
          <>
            <span className="muted">{role.enabled ? 'on' : 'off'}</span>
            <input
              type="checkbox"
              role="switch"
              className="model-agents"
              aria-label={`${role.name} on`}
              checked={role.enabled}
              onChange={e => saves.change({ enabled: e.target.checked }, e.target.checked ? 'On' : 'Off')}
            />
          </>
        )}
      </div>
      <p className="muted">{role.description}</p>
      <RoleNotes role={role} runs={runs} working={working} providers={providers} onOpenModels={props.onOpenModels} />
      <Tabs tabs={tabs} tab={tab} name={title} onTab={onTab} />
      {saves.error && (
        <div role="alert" className="alert">
          {saves.error}
        </div>
      )}
      <div role="status" className={saves.said ? 'ag-saved' : undefined}>
        {saves.said && <span>{saves.said}</span>}
        {saves.undo && (
          <button type="button" className="link-btn" onClick={saves.undo}>
            Undo
          </button>
        )}
      </div>
      <div role="tabpanel" aria-labelledby={tabId(tab)} className="ag-tab">
        {body[tab]()}
      </div>
    </aside>
  )
}
