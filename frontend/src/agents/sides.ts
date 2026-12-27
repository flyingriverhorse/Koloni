import { ROLE_TOOLS, TOOL_GROUPS, type RoleTool } from './roleTools'

/** The six sides of a role's cell, clockwise from the upper left: what it can do, and the tools that let it. */
const named = (...names: string[]) => ROLE_TOOLS.filter(tool => names.includes(tool.name))
const ofGroups = (...groups: string[]) => ROLE_TOOLS.filter(tool => groups.includes(tool.group))
export const SIDES: { key: string; label: string; can: string; tools: RoleTool[] }[] = [
  {
    key: 'read',
    label: 'Read files',
    can: 'read files',
    tools: named('list_dir', 'read_file', 'search', 'view_image'),
  },
  { key: 'write', label: 'Change files', can: 'change files', tools: named('write_file', 'edit_file') },
  { key: 'run', label: 'Run commands', can: 'run commands', tools: named('run_command') },
  { key: 'web', label: 'Use the web', can: 'use the web', tools: ofGroups('Web') },
  { key: 'screen', label: 'Use a screen', can: 'use a screen', tools: ofGroups('Browser', 'Computer') },
  { key: 'team', label: 'Open agents', can: 'open agents', tools: named('spawn_agent') },
]

/** What is drawn here: the groups shown (`groupsHere`), and the tools switched off on the Tools page. */
export interface Here {
  groups?: readonly string[]
  off?: string[]
}

export interface Side {
  label: string
  can: string
  /** Its tools shown here; a tool of a hidden group is on no side, so no side can give it. */
  all: RoleTool[]
  /** Those the role has, and of them those the Tools page has switched off: given to no agent. */
  has: RoleTool[]
  stopped: RoleTool[]
  /** How it is drawn: by what an agent of the role really gets. */
  lit: 'on' | 'half' | 'none'
}

/** One side of a role with these tools, wherever it is drawn: the cell, the big cell, the filters, the words. */
export function sideOf(at: number, tools: string[], { groups = TOOL_GROUPS, off = [] }: Here): Side {
  const { label, can, tools: every } = SIDES[at]
  const all = every.filter(tool => groups.includes(tool.group))
  const has = all.filter(tool => tools.includes(tool.name))
  const stopped = has.filter(tool => off.includes(tool.name))
  const given = has.length - stopped.length
  return { label, can, all, has, stopped, lit: given === 0 ? 'none' : given === all.length ? 'on' : 'half' }
}

/** A side in a few words: what the role has of it, and what the Tools page keeps from it. */
export function sideSays({ all, has, stopped }: Side): string {
  const have = !has.length ? 'no' : has.length === all.length ? 'yes' : `${has.length} of ${all.length} tools`
  if (!stopped.length) return have
  return stopped.length === has.length
    ? `${have}, but off on the Tools page`
    : `${have}, ${stopped.length} off on the Tools page`
}

/** What a click on a side moves: away what the role has of it, or, where it has none, all of it. One it has in part never
 *  gives the rest (a role with the browser would get your computer): the tiles add one by one. */
export const sideMoves = (side: Side): { on: boolean; tools: RoleTool[] } =>
  side.has.length ? { on: false, tools: side.has } : { on: true, tools: side.all }

/** Where the tools of a side of two groups work: some have one name in both ("Scroll"). */
const PLACES: Partial<Record<RoleTool['group'], string>> = { Browser: 'in a browser', Computer: 'on your computer' }

/** The tools by name, those of a browser and of your computer said apart. */
export function names(tools: RoleTool[]): string {
  const groups = [...new Set(tools.map(tool => tool.group))]
  return groups
    .map(group => {
      const labels = tools.filter(tool => tool.group === group).map(tool => tool.label)
      return `${PLACES[group] ? `${PLACES[group]}: ` : ''}${labels.join(', ')}`
    })
    .join('; ')
}

/** What a click does, in words: "Turns on: Search", "Turns on, on your computer: Press". */
export const moveSays = ({ on, tools }: { on: boolean; tools: RoleTool[] }) =>
  `Turns ${on ? 'on' : 'off'}${tools.some(tool => PLACES[tool.group]) ? ', ' : ': '}${names(tools)}`

/** A role's list with these tools given or taken: the role's own list, so that a tool no side or tile shows stays as it is. */
export const withTools = (tools: string[], moved: RoleTool[], on: boolean) => {
  const which = moved.map(tool => tool.name)
  return on ? [...tools, ...which.filter(name => !tools.includes(name))] : tools.filter(name => !which.includes(name))
}

/** The list as it is now with what a change moved, from `before` to `after`, put back - and nothing else. */
export const toolsBack = (before: string[], after: string[], now: string[]) => [
  ...before.filter(name => now.includes(name) || !after.includes(name)),
  ...now.filter(name => !before.includes(name) && !after.includes(name)),
]

/** A click on tools: which, given or taken, and what is said of it. */
export type MoveTools = (moved: RoleTool[], on: boolean, words: string) => void

/** What a role can do, in words: never by the lit sides alone. */
export function canWords(tools: string[], here: Here): string {
  return (
    SIDES.map((_, at) => sideOf(at, tools, here))
      .filter(side => side.lit !== 'none')
      .map(side => (side.lit === 'half' ? `${side.can} (in part)` : side.can))
      .join(', ') || 'nothing but talk'
  )
}

/** The names of the tools a role has that no tile here shows, so that none it keeps is out of sight. */
export const unseen = (tools: string[], { groups = TOOL_GROUPS }: Here) =>
  tools.filter(name => !ROLE_TOOLS.some(tool => tool.name === name && groups.includes(tool.group)))
