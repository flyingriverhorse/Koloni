import { CaretDown, Warning } from '@phosphor-icons/react'
import { type CSSProperties, type ReactNode, useState } from 'react'
import { flushSync } from 'react-dom'
import { errorText } from '../api/client'
import type { BuiltinTool, ComputerAccess as Access } from '../api/types'
import { ROLE_TOOLS, type RoleTool, groupsHere, switchedOff } from '../agents/roleTools'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { openInView } from './inView'
import { ComputerAccess } from './ComputerAccess'
import { ComputerWay } from './ComputerWay'
import { Scene, type SceneId } from './Scenes'
import { tabReached } from './tabKeys'
import { useComputerAccess } from './useComputerAccess'

/** Its name as a role's tile says it. */
const tileOf = (name: string) => ROLE_TOOLS.find(tool => tool.name === name)?.label ?? name

/** What a tool with no role's tile does, and those whose switch does more than the tile's line says; one the server lists that is in neither shows by its name. */
const BUILT_IN: Record<string, { label: string; line: string }> = {
  web_search: { label: tileOf('web_search'), line: 'Looks things up on the web: a few results with their addresses' },
  http_request: {
    label: tileOf('http_request'),
    line: 'Calls an address on the internet and reads its answer; off, no page is read for a question either',
  },
  write_file: {
    label: tileOf('write_file'),
    line: 'Creates or replaces files, and puts a file you attached where you want it',
  },
  read_attachment: {
    label: 'Read attached files',
    line: 'Reads the text of files you attach to a message: code, PDF, Word',
  },
  recall_output: {
    label: 'Read earlier output again',
    line: 'Reads the whole output of an earlier command or tool in this chat that was cut short',
  },
  learn_source: {
    label: 'Learn a source from the chat',
    line: 'Reads a site, repository, folder or topic you name into a guide for every agent, in the background',
  },
  diagram_image: {
    label: tileOf('diagram_image'),
    line: 'Draws a draw.io diagram of the project as a PNG or SVG picture beside it',
  },
  spawn_agent: {
    label: tileOf('spawn_agent'),
    line: 'Hands work on; off, the Orchestrator works alone and takes no agent’s work in. Its git and steps stay',
  },
  computer: {
    label: 'Use this computer',
    line: 'Agents see and use the programs open here; off, no agent is given any of its tools',
  },
  computer_light: {
    label: 'Light at the screen’s edges',
    line: 'Shows while an agent uses the computer; the bar at the top with Stop always does',
  },
}

type Group = RoleTool['group']
type Item = Pick<RoleTool, 'name' | 'label' | 'line'>

/** A scene: what it shows, the groups of a role's Tools tab that are in it, and the tool no role's tile lists. */
const SCENES: { id: SceneId; name: string; says: string; colour: string; groups: Group[]; more?: string }[] = [
  {
    id: 'files',
    name: 'Files',
    says: 'Read and change your project',
    colour: 'parts',
    groups: ['Files'],
    more: 'read_attachment',
  },
  {
    id: 'run',
    name: 'Run commands',
    says: 'Tests, builds and git',
    colour: 'program',
    groups: ['Commands'],
    more: 'recall_output',
  },
  {
    id: 'see',
    name: 'Look at your app',
    says: 'Open pages, click, take pictures',
    colour: 'data',
    groups: ['Browser'],
  },
  { id: 'web', name: 'Look things up', says: 'Search the web and read pages', colour: 'phone', groups: ['Web'] },
  {
    id: 'computer',
    name: 'Use this computer',
    says: 'See and use your open programs',
    colour: 'docs',
    groups: ['Computer'],
  },
  {
    id: 'team',
    name: 'Work together',
    says: 'Ask, share work, remember',
    colour: 'design',
    groups: ['Team', 'To-do', 'Memory'],
    more: 'learn_source',
  },
]
type SceneOf = (typeof SCENES)[number]

/** Its colour: the scene's lines, and the ground of the open one and its list. */
const leadOf = (scene: SceneOf) => ({ '--lead': `var(--petal-${scene.colour})` }) as CSSProperties

/** A tool the server lists, in the page's words; by its name where it has none yet. */
const itemOf = (name: string): Item => ({ name, ...(BUILT_IN[name] ?? { label: name, line: '' }) })

/** A scene's tools by group: a role's tiles, and with the last the one no tile lists, where the server has it. */
const listsOf = (scene: SceneOf, tools: BuiltinTool[]): [Group, Item[]][] =>
  scene.groups.map((group, at) => [
    group,
    [
      ...ROLE_TOOLS.filter(tool => tool.group === group).map(tool => ({ ...tool, ...BUILT_IN[tool.name] })),
      ...tools
        .filter(tool => at === scene.groups.length - 1 && tool.name === scene.more)
        .map(tool => itemOf(tool.name)),
    ],
  ])

/** The computer's two switches that are no tool of it: over its list, and under it. */
const COMPUTER = 'computer'
const LIGHT = 'computer_light'
const placed = (name: string) =>
  name === COMPUTER ||
  name === LIGHT ||
  ROLE_TOOLS.some(tool => tool.name === name) ||
  SCENES.some(scene => scene.more === name)

const has = (item: Item, wanted: string) => `${item.name}\n${item.label}\n${item.line}`.toLowerCase().includes(wanted)
const named = (item: Item, wanted: string) => `${item.name}\n${item.label}`.toLowerCase().includes(wanted)

/** The scene that has what is searched for: a tool of that name first, then the scene's own words, then a tool's line. */
const sceneWith = (scenes: { scene: SceneOf; items: Item[] }[], wanted: string) =>
  scenes.find(({ items }) => items.some(item => named(item, wanted))) ??
  scenes.find(({ scene }) => `${scene.name}\n${scene.says}`.toLowerCase().includes(wanted)) ??
  scenes.find(({ items }) => items.some(item => has(item, wanted)))

/** The line of a scene that says it opens: how many tools it has, how many of them are off (all: its own line says it),
 * or were found. */
const countOf = (items: Item[], off: string[], wanted: string) => {
  const found = wanted ? items.filter(item => has(item, wanted)).length : 0
  if (found) return `${found} found`
  const gone = items.filter(item => off.includes(item.name)).length
  return `${items.length} ${items.length === 1 ? 'tool' : 'tools'}${gone && gone < items.length ? ` · ${gone} off` : ''}`
}

interface Props {
  tools: BuiltinTool[]
  onSwitch: (name: string, on: boolean) => Promise<void>
  /** What is typed in the search over the page. */
  wanted: string
  /** Opens the Agents page, where each is given its tools. */
  onAgents: () => void
}

/**
 * KOLONİ's own tools: six scenes of what agents do with them, as tabs over the list of the one open. Each has a switch
 * at its row, which takes it from every agent, whatever its role lists.
 */
export function BuiltIn({ tools, onSwitch, wanted, onAgents }: Props) {
  const [error, setError] = useState<string | null>(null)
  const [open, setOpen] = useState<SceneId>('files')
  const [asked, setAsked] = useState(wanted)
  const here = groupsHere(tools)
  const scenes = SCENES.filter(scene => scene.groups.every(group => here.includes(group))).map(scene => ({
    scene,
    // (The computer's two switches are found by the search, and no tool in its count.)
    items: listsOf(scene, tools).flatMap(([, items]) => items),
    more: scene.id === 'computer' ? tools.filter(({ name }) => name === COMPUTER || name === LIGHT) : [],
  }))
  const access = useComputerAccess(here.includes('Computer'))
  const off = switchedOff(tools)
  const others = tools.filter(tool => !placed(tool.name)).map(tool => itemOf(tool.name))
  const found = wanted
    ? sceneWith(
        scenes.map(({ scene, items, more }) => ({ scene, items: [...items, ...more.map(tool => itemOf(tool.name))] })),
        wanted,
      )
    : undefined
  if (asked !== wanted) {
    setAsked(wanted)
    if (found) setOpen(found.scene.id)
  }
  const shown = scenes.find(({ scene }) => scene.id === open) ?? scenes[0]
  const pick = (id: SceneId) => {
    flushSync(() => setOpen(id))
    openInView(`tools-scene-${id}`)
  }
  const row = (item: Item) => (
    <ToolRow
      key={item.name}
      item={item}
      on={!off.includes(item.name)}
      heldBy={tools.find(tool => tool.name === item.name)?.held_by}
      found={!!wanted && has(item, wanted)}
      onSwitch={on => {
        setError(null)
        onSwitch(item.name, on).catch(err => setError(errorText(err)))
      }}
    />
  )
  return (
    <section className="tools-builtin" aria-label="KOLONİ’s tools">
      <p className="muted tools-lead">
        What your agents can do. You choose which of them may{' '}
        <button type="button" className="link-btn" onClick={onAgents}>
          on the Agents page
        </button>
        ; a switch here takes a tool from every one.{' '}
        <Hint doc={GUIDE.builtInTools}>
          No step waits for your yes: in a Full auto chat a second model looks first at what is out of the ordinary.
          Claude Code’s, Codex’s and agy’s own web tools, and Codex’s apps, switch off with Search the web and Web
          requests. While one of the two is off, a command that reaches the internet (curl, git clone, an https address)
          is not run, and its row says why. Codex run Native at Full auto is only told.
        </Hint>
      </p>
      {wanted && !found && !others.some(item => has(item, wanted)) && (
        <p className="what-else-none" role="status">
          None of KOLONİ’s own tools has these words. A server or a skill may: look on their tabs.
        </p>
      )}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      <div className="scenes-over">
        <div
          className="scenes"
          role="tablist"
          aria-label="What agents can do"
          onKeyDown={event => {
            const to = tabReached(
              event,
              scenes.findIndex(one => one === shown),
              scenes.length,
            )
            if (to === undefined) return
            const { id } = scenes[to].scene
            pick(id)
            document.getElementById(`tools-scene-${id}`)?.focus({ preventScroll: true })
          }}
        >
          {scenes.map(({ scene, items }) => (
            <SceneTab
              key={scene.id}
              scene={scene}
              count={countOf(items, off, wanted)}
              gone={items.every(item => off.includes(item.name))}
              lacks={scene.id === 'computer' && (access?.lacks?.length ?? 0) > 0}
              open={scene === shown.scene}
              onOpen={() => pick(scene.id)}
            />
          ))}
        </div>
        <ScenePanel scene={shown.scene} tools={tools} access={access} row={row} />
      </div>
      {others.length > 0 && (
        <section className="open-panel" aria-labelledby="tools-others">
          <h3 id="tools-others">Other tools</h3>
          <ul className="scene-can">
            {others.map(item => (
              <li key={item.name}>{row(item)}</li>
            ))}
          </ul>
        </section>
      )}
    </section>
  )
}

/** A scene as the tab of its list. */
function SceneTab({
  scene,
  count,
  gone,
  lacks,
  open,
  onOpen,
}: {
  scene: SceneOf
  count: string
  /** Every tool of it is switched off. */
  gone: boolean
  /** macOS has not given a permission it needs. */
  lacks: boolean
  open: boolean
  onOpen: () => void
}) {
  return (
    <button
      id={`tools-scene-${scene.id}`}
      type="button"
      role="tab"
      className={`scene${gone ? ' scene-off' : ''}`}
      style={leadOf(scene)}
      aria-selected={open}
      aria-controls="tools-scene-open"
      tabIndex={open ? 0 : -1}
      onClick={onOpen}
    >
      <Scene id={scene.id} />
      <b>{scene.name}</b>{' '}
      {lacks && !gone ? (
        <small className="scene-lacks">
          <Warning size={12} weight="fill" aria-hidden /> Needs a permission from macOS
        </small>
      ) : (
        <small>{gone ? 'Switched off for every agent' : scene.says}</small>
      )}{' '}
      <span className="scene-count">
        {count} <CaretDown size={11} weight="bold" aria-hidden />
      </span>
    </button>
  )
}

/** A tool: its name and line, and the switch that takes it from every agent - which waits while another keeps it off. */
function ToolRow({
  item,
  on,
  heldBy,
  found,
  onSwitch,
}: {
  item: Item
  on: boolean
  /** The other switch that keeps it off. */
  heldBy?: string | null
  found: boolean
  onSwitch: (on: boolean) => void
}) {
  const id = `builtin-${item.name}`
  const line = heldBy ? `off with ${BUILT_IN[heldBy]?.label ?? tileOf(heldBy)}` : item.line
  return (
    <div className="tool-switch">
      <div>
        <label htmlFor={id}>
          <b>{found ? <mark>{item.label}</mark> : item.label}</b>
        </label>{' '}
        <span id={`${id}-line`} className="muted">
          {line}
        </span>
      </div>
      <input
        id={id}
        type="checkbox"
        role="switch"
        className="switch"
        aria-label={item.label}
        aria-describedby={line ? `${id}-line` : undefined}
        checked={on}
        aria-disabled={!!heldBy} // (not `disabled`: the keyboard still reaches it, and why is read out)
        onChange={() => !heldBy && onSwitch(!on)}
      />
    </div>
  )
}

/** The list under the scenes: every tool of the one open, and for the computer what it may do and where it works. */
function ScenePanel({
  scene,
  tools,
  access,
  row,
}: {
  scene: SceneOf
  tools: BuiltinTool[]
  access: Access | null
  row: (item: Item) => ReactNode
}) {
  const lists = listsOf(scene, tools)
  const computer = scene.id === 'computer'
  return (
    <div
      id="tools-scene-open"
      role="tabpanel"
      className="open-panel"
      style={leadOf(scene)}
      aria-labelledby="tools-scene-name"
    >
      {/* (Seen where the scenes are in rows, and this list is not right under its own; the computer's switch says it.) */}
      <h3 id="tools-scene-name" className={`open-panel-head scene-name${computer ? ' visually-hidden' : ''}`}>
        {scene.name}
      </h3>
      {computer && <div className="open-panel-part">{row(itemOf(COMPUTER))}</div>}
      {lists.map(([group, items]) => (
        <div key={group} className="open-panel-part">
          {/* As a role's Tools tab names them, where there is more than one. */}
          {lists.length > 1 && <h4>{group}</h4>}
          <ul className="scene-can">
            {items.map(item => (
              <li key={item.name}>{row(item)}</li>
            ))}
          </ul>
        </div>
      ))}
      {computer && (
        <>
          <ComputerAccess access={access}>
            <ComputerWay />
          </ComputerAccess>
          {tools.some(tool => tool.name === LIGHT) && <div className="open-panel-part">{row(itemOf(LIGHT))}</div>}
        </>
      )}
    </div>
  )
}
