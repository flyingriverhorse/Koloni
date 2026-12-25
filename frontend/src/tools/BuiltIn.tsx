import { Warning } from '@phosphor-icons/react'
import { useLayoutEffect, useState } from 'react'
import { errorText } from '../api/client'
import type { BuiltinTool, ComputerAccess as Access } from '../api/types'
import { ROLE_TOOLS, type RoleTool, groupsHere, switchedOff } from '../agents/roleTools'
import { GUIDE } from '../shell/guide'
import { Hint } from '../shell/Hint'
import { openInView } from './inView'
import { ComputerAccess } from './ComputerAccess'
import { ComputerWay } from './ComputerWay'
import { Scene, type SceneId } from './Scenes'
import { useComputerAccess } from './useComputerAccess'

/** Its name as a role's tile says it. */
const tileOf = (name: string) => ROLE_TOOLS.find(tool => tool.name === name)?.label ?? name

/** What each of KOLONİ's own switchable tools does; one the server lists that is not here shows by its name. */
const BUILT_IN: Record<string, { label: string; line: string }> = {
  web_search: { label: tileOf('web_search'), line: 'Looks things up on the web: a few results with their addresses' },
  http_request: {
    label: tileOf('http_request'),
    line: 'Calls an address on the internet and reads its answer; off, no page is read for a question either',
  },
  read_attachment: {
    label: 'Read attached files',
    line: 'Reads the text of files you attach to a message: code, PDF, Word',
  },
  recall_output: {
    label: 'Read earlier output again',
    line: 'Reads the whole output of an earlier command or tool in this chat that was cut short',
  },
  diagram_image: {
    label: tileOf('diagram_image'),
    line: 'Draws a draw.io diagram of the project as a PNG or SVG picture beside it',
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

/** A scene: what it shows, the groups of a role's Tools tab that are in it, and the tools no role's tile lists. */
const SCENES: { id: SceneId; name: string; says: string; colour: string; groups: Group[]; more?: Item[] }[] = [
  {
    id: 'files',
    name: 'Files',
    says: 'Read and change your project',
    colour: 'parts',
    groups: ['Files'],
    more: [{ name: 'read_attachment', label: 'Read attached files', line: 'code, PDF, Word' }],
  },
  {
    id: 'run',
    name: 'Run commands',
    says: 'Tests, builds and git',
    colour: 'program',
    groups: ['Commands'],
    more: [{ name: 'recall_output', label: 'Read earlier output again', line: 'what was cut short' }],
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
    more: [{ name: 'computer_light', label: 'Light at the screen’s edges', line: 'while an agent is at it' }],
  },
  {
    id: 'team',
    name: 'Work together',
    says: 'Ask, share work, remember',
    colour: 'design',
    groups: ['Team', 'To-do', 'Memory'],
  },
]
type SceneOf = (typeof SCENES)[number]

/** A scene's tools by group: a role's tiles, and with the first those no tile lists that the server has. */
const listsOf = (scene: SceneOf, tools: BuiltinTool[]): [Group, Item[]][] =>
  scene.groups.map((group, at) => [
    group,
    [
      ...ROLE_TOOLS.filter(tool => tool.group === group),
      ...(at === 0 ? (scene.more ?? []).filter(item => tools.some(tool => tool.name === item.name)) : []),
    ],
  ])
/** Every tool a role can be given there is switched off; what else is listed (the light) gives no agent anything. */
const goneIn = (scene: SceneOf, off: string[]) =>
  ROLE_TOOLS.filter(tool => scene.groups.includes(tool.group)).every(tool => off.includes(tool.name))
const itemsOf = (scene: SceneOf, tools: BuiltinTool[]) => listsOf(scene, tools).flatMap(([, items]) => items)

const has = (words: string[], wanted: string) => words.join('\n').toLowerCase().includes(wanted)

interface Props {
  tools: BuiltinTool[]
  onSwitch: (name: string, on: boolean) => Promise<void>
  /** What is typed in the search over the page. */
  wanted: string
  /** Opens the Agents page, where each is given its tools. */
  onAgents: () => void
}

/**
 * KOLONİ's own tools: six scenes of what agents do with them, the panel of the one open, and the few switches that
 * take a tool from every agent, whatever its role lists.
 */
export function BuiltIn({ tools, onSwitch, wanted, onAgents }: Props) {
  const [error, setError] = useState<string | null>(null)
  const [open, setOpen] = useState<SceneId | null>(null)
  const [asked, setAsked] = useState(wanted)
  const here = groupsHere(tools)
  const scenes = SCENES.filter(scene => scene.groups.every(group => here.includes(group)))
  const access = useComputerAccess(here.includes('Computer'))
  // (Without Web requests no page is read for a question either.)
  const none = switchedOff(tools)
  const off = none.includes('http_request') ? [...none, 'read_page'] : none
  // What is searched for opens the first scene that has it.
  if (asked !== wanted) {
    setAsked(wanted)
    const found = scenes.find(scene =>
      has([scene.name, scene.says, ...itemsOf(scene, tools).flatMap(item => [item.label, item.line])], wanted),
    )
    setOpen(wanted && found ? found.id : null)
  }
  const shown = scenes.find(scene => scene.id === open)
  const shownId = shown?.id
  useLayoutEffect(() => {
    if (shownId) openInView(`tools-scene-${shownId}`)
  }, [shownId])
  const switches = tools.filter(({ name }) => has([BUILT_IN[name]?.label ?? name, BUILT_IN[name]?.line ?? ''], wanted))
  return (
    <section className="tools-builtin" aria-label="KOLONİ’s tools">
      <div className="scenes">
        {scenes.map(scene => {
          const gone = goneIn(scene, off)
          const lacks = scene.id === 'computer' && !gone && (access?.lacks?.length ?? 0) > 0
          return (
            <button
              key={scene.id}
              id={`tools-scene-${scene.id}`}
              type="button"
              className={`scene${gone ? ' scene-off' : ''}`}
              style={{ '--lead': `var(--petal-${scene.colour})` } as React.CSSProperties}
              aria-expanded={open === scene.id}
              aria-controls={open === scene.id ? 'tools-scene-open' : undefined}
              onClick={() => setOpen(open === scene.id ? null : scene.id)}
            >
              <Scene id={scene.id} />
              <b>{scene.name}</b>{' '}
              {lacks ? (
                <small className="scene-lacks">
                  <Warning size={12} weight="fill" aria-hidden /> Needs a permission from macOS
                </small>
              ) : (
                <small>{gone ? 'Switched off for every agent' : scene.says}</small>
              )}
            </button>
          )
        })}
      </div>
      {shown && <ScenePanel scene={shown} tools={tools} off={off} access={access} onAgents={onAgents} />}
      <div className="what-else">
        <h3>Switch off for every agent</h3>
        <p className="muted provider-note tools-lead">
          Everything else is given agent by agent,{' '}
          <button type="button" className="link-btn" onClick={onAgents}>
            on the Agents page
          </button>
          .{' '}
          <Hint doc={GUIDE.builtInTools}>
            One you switch off is given to no agent, whatever its role lists. Claude Code’s, Codex’s and agy’s own web
            tools, and Codex’s apps, switch off with them. While Search the web or Web requests is off, a command that
            reaches the internet (curl, git clone, an https address) is not run, and its row says why. Codex run Native
            at Full auto is only told.
          </Hint>
        </p>
        {error && (
          <div role="alert" className="alert">
            {error}
          </div>
        )}
        {switches.length === 0 ? (
          <p className="what-else-none">
            {shown
              ? 'No switch has these words: the tool is above, given agent by agent.'
              : 'None of KOLONİ’s own tools has these words. A server or a skill may: look on their tabs.'}
          </p>
        ) : (
          <ul>
            {switches.map(({ name, on }) => {
              const { label, line } = BUILT_IN[name] ?? { label: name, line: '' }
              return (
                <li key={name} className="switch-row">
                  <label className="what-else-text" htmlFor={`builtin-${name}`}>
                    <b>{label}</b>
                    <span id={`builtin-${name}-line`} className="muted">
                      {line}
                    </span>
                  </label>
                  <input
                    id={`builtin-${name}`}
                    type="checkbox"
                    role="switch"
                    className="switch"
                    aria-label={label}
                    aria-describedby={line ? `builtin-${name}-line` : undefined}
                    checked={on}
                    onChange={() => {
                      setError(null)
                      onSwitch(name, !on).catch(err => setError(errorText(err)))
                    }}
                  />
                </li>
              )
            })}
          </ul>
        )}
      </div>
    </section>
  )
}

/** The panel under the scenes: every tool of the one open, and for the computer what it may do and where it works. */
function ScenePanel({
  scene,
  tools,
  off,
  access,
  onAgents,
}: {
  scene: SceneOf
  tools: BuiltinTool[]
  off: string[]
  access: Access | null
  onAgents: () => void
}) {
  const lists = listsOf(scene, tools)
  return (
    <section id="tools-scene-open" className="open-panel" aria-labelledby="tools-scene-name">
      <div className="open-panel-head">
        <div>
          <h3 id="tools-scene-name">{scene.name}</h3>
          <p className="muted">
            What an agent can do here, if you gave it. No step waits for your yes: in a Full auto chat a second model
            looks first at what is out of the ordinary.
          </p>
        </div>
        <div className="open-panel-acts">
          <button type="button" className="btn" onClick={onAgents}>
            Choose which agents
          </button>
        </div>
      </div>
      {lists.map(([group, items]) => (
        <div key={group} className="open-panel-part">
          {/* As a role's Tools tab names them, where there is more than one. */}
          {lists.length > 1 && <h4>{group}</h4>}
          <ul className="scene-can">
            {items.map(item => (
              <li key={item.name}>
                {item.label} <span className="muted">{off.includes(item.name) ? 'switched off below' : item.line}</span>
              </li>
            ))}
          </ul>
        </div>
      ))}
      {scene.id === 'computer' && (
        <ComputerAccess access={access}>
          <ComputerWay />
        </ComputerAccess>
      )}
    </section>
  )
}
