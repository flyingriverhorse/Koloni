import { ownTool } from '../agents/ownWork'
import type { Agent, Command, ToolCall } from '../api/types'
import { isBesideCall } from '../changes/copies'
import { argsOf, skillOf, toolName } from '../chat/toolSummary'
import { isTest } from '../commands/commandStatus'
import type { AgentNow, ConvState } from '../state/applyEvent'

/** What a tool does, as it works and once it is over, for who never saw its name: what it is done to comes in at `%`, and
 *  `bare` is said where that is not known; `many`: how several are counted ("read 3 files"). */
interface Does {
  now: string
  done: string
  named: string
  bare?: string
  many?: string
  /** What of its arguments names that, the first that is there; `cut`: how it is made short. */
  of?: string[]
  cut?(value: string): string
}

const lastName = (path: string) =>
  path
    .replace(/[\\/]+$/, '')
    .split(/[\\/]/)
    .at(-1)!
    .replace(/^\.+$/, '')
/** Its site, and of a longer one its last part: that is what tells two pages of a site apart. */
function address(url: string): string {
  const bare = url.replace(/^https?:\/\/(www\.)?/, '').replace(/[?#].*$/, '')
  const [site, ...parts] = bare.split('/').filter(Boolean)
  return parts.length > 1 ? `${site}/…/${parts.at(-1)}` : [site, ...parts].join('/')
}
const PATHS = ['path', 'file_path', 'notebook_path', 'AbsolutePath', 'TargetFile', 'DirectoryPath']
const onFile = (now: string, done: string): Does => ({
  now,
  done,
  named: ' %',
  bare: ' a file',
  many: 'files',
  of: PATHS,
  cut: lastName,
})
const plain = (now: string, done: string): Does => ({ now, done, named: '' })
const HANDS: Does = {
  now: 'Hands work to',
  done: 'handed work to',
  named: ' %',
  bare: ' an agent',
  of: ['name', 'role'],
}
const HELPER: Does = { ...HANDS, named: ' a helper: %', bare: ' a helper', of: ['description'] }

const READS = onFile('Reads', 'read')
const WRITES = onFile('Writes', 'wrote')
const EDITS = onFile('Edits', 'edited')
const LISTS: Does = { ...onFile('Looks through', 'looked through'), bare: ' the folder', many: 'folders' }
const FINDS: Does = {
  now: 'Searches the files',
  done: 'searched the files',
  named: ' for “%”',
  of: ['pattern', 'query', 'Query'],
}
const WEB: Does = { now: 'Searches the web', done: 'searched the web', named: ': %', of: ['query'] }
const PAGE: Does = { ...onFile('Reads', 'read'), bare: ' a page', many: 'pages', of: ['url', 'Url'], cut: address }
/** A request that is no reading: GET and HEAD are `PAGE`. */
const SENDS: Does = { ...PAGE, now: 'Sends to', done: 'sent to', many: undefined }
const LOOKS = plain('Looks at the page', 'looked at the page')
const TRIES = plain('Tries the page', 'tried the page')
const MEMORY = plain('Looks in the memory', 'looked in the memory')

/** Each tool by its name, a CLI's own without the CLI's: KOLONİ's, Claude Code's, Copilot's, agy's. */
const TOOLS: Record<string, Does> = {
  read_file: READS,
  Read: READS,
  NotebookRead: READS,
  view: READS,
  view_file: READS,
  learn_source: READS,
  write_file: WRITES,
  save_attachment: WRITES,
  Write: WRITES,
  create: WRITES,
  write_to_file: WRITES,
  edit_file: EDITS,
  Edit: EDITS,
  MultiEdit: EDITS,
  NotebookEdit: EDITS,
  edit: EDITS,
  apply_patch: EDITS,
  replace_file_content: EDITS,
  list_dir: LISTS,
  LS: LISTS,
  search: FINDS,
  Grep: FINDS,
  Glob: FINDS,
  grep: FINDS,
  glob: FINDS,
  grep_search: FINDS,
  find_by_name: FINDS,
  web_search: WEB,
  WebSearch: WEB,
  read_page: PAGE,
  WebFetch: PAGE,
  web_fetch: PAGE,
  view_image: { ...onFile('Looks at', 'looked at'), bare: ' a picture', many: 'pictures' },
  imageView: { ...onFile('Looks at', 'looked at'), bare: ' a picture', many: 'pictures' },
  browser_open: LOOKS,
  browser_read: LOOKS,
  browser_screenshot: LOOKS,
  browser_console: LOOKS,
  recall: MEMORY,
  remember: plain('Keeps a note', 'kept a note'),
  spawn_agent: HANDS,
  Agent: HELPER,
  Task: HELPER,
  task: HELPER,
  message_agent: { ...HANDS, now: 'Writes to', done: 'wrote to', of: ['to'] },
  take_in: { now: 'Takes in the work', done: 'took in the work', named: ' of %', of: ['agent'] },
  canvas: plain('Draws on the Canvas', 'drew on the Canvas'),
  show: { ...onFile('Shows you', 'showed you'), bare: ' something', many: 'files' },
  git: plain('Works with git', 'worked with git'),
  tell_user: plain('Writes to you', 'wrote to you'),
  agents_at_work: plain('Looks who is at work', 'looked who is at work'),
}
/** What an agent does for itself: nothing to read for who watches it. */
const ITS_OWN = new Set([
  'ToolSearch',
  'tool_search_tool',
  'TodoWrite',
  'TodoRead',
  'update_plan',
  'update_todo',
  'report_intent',
  'koloni_tools',
  'claude__agents',
])

type Made = Pick<ToolCall, 'name' | 'arguments' | 'origin'>
const named = ({ name, origin }: Made) => (origin === 'cli' ? ownTool(name).tool : name)

function toolDoes(call: Made): Does | null {
  const tool = named(call)
  if (tool === 'http_request' && !ofServer(call)) return sends(call) ? SENDS : PAGE
  if (!ofServer(call) && Object.hasOwn(TOOLS, tool)) return TOOLS[tool]
  if (tool.startsWith('browser_')) return TRIES
  if (tool.startsWith('computer_')) return plain('Uses the computer', 'used the computer')
  if (ITS_OWN.has(tool) || ITS_OWN.has(call.name)) return null
  const called = toolName(call).replaceAll('_', ' ')
  return plain(`Uses ${called}`, `used ${called}`)
}
const sends = (call: Made) => !/^(get|head)$/i.test(String(argsOf(call.arguments)?.method ?? 'GET').trim())
/** A tool of an MCP server's may be called as one of these. */
const ofServer = (call: Made) => call.origin === 'cli' && !!ownTool(call.name).server

/** What a call does: as it works, and once it is over; null where that is nothing to read for who watches. */
function saidOf(call: Made, done: boolean): string | null {
  const skill = skillOf(call)
  if (skill) return `${done ? 'used' : 'Uses'} the skill ${skill.name}`
  const does = toolDoes(call)
  if (!does) return null
  const args = argsOf(call.arguments)
  const value = does.of?.map(key => args?.[key]).find((one): one is string => typeof one === 'string' && !!one.trim())
  const what = value && (does.cut?.(value) ?? value).replace(/\s+/g, ' ').trim()
  return (done ? does.done : does.now) + (what ? does.named.replace('%', () => what) : (does.bare ?? ''))
}

/** The command a call runs: of several (a push, then its pull request) the one at work, else the last. */
function commandOf(call: ToolCall, state: ConvState): Command | undefined {
  const all = state.commands.filter(one => one.tool_call_id === call.id)
  return all.find(one => one.status === 'running') ?? all.at(-1)
}
const COMMANDS = new Set(['run_command', 'Bash', 'PowerShell', 'Monitor'])
const isCommand = (call: ToolCall, state: ConvState) =>
  !skillOf(call) && (COMMANDS.has(named(call)) || !!commandOf(call, state))

/** The tool of an agent's that runs now, in words: a command by what it runs. Null: none runs, or none to speak of. */
export function toolNow(agent: Agent, state: ConvState): string | null {
  for (const call of state.toolCalls) {
    if (call.agent_id !== agent.id || call.status !== 'running') continue
    const said = isCommand(call, state) ? runs(call, state) : saidOf(call, false)
    if (said) return said
  }
  return null
}
/** A call stands as running before its command does: until then it is judged, or waits for a place. */
function runs(call: ToolCall, state: ConvState): string | null {
  // (A CLI's own command too: it is on record by the call that ran it.)
  const command = commandOf(call, state)
  if (command && !(command.status in NOT_OVER)) return null
  const line = command?.command ?? argsOf(call.arguments)?.command
  const does = command?.status === 'running' ? 'Runs' : 'Is about to run'
  if (typeof line !== 'string' || !line.trim()) return `${does} a command`
  return `${does} ${isTest(line) ? 'the tests' : line.trim()}`
}
const NOT_OVER = { proposed: 1, approved: 1, running: 1 }

/** What its model writes as its CLI tells it, before it is done: the file being written, by its name and its lines so far,
 *  or any other call. */
export function beingWritten({ does, tool, origin, arguments: given = '{}', lines }: AgentNow): string | null {
  if (!tool) return does ? SAYS[does] : null
  const call = { name: tool, arguments: given, origin }
  const so = lines && lines > 1 ? `, ${lines} lines` : lines ? ', 1 line' : ''
  if (!COMMANDS.has(named(call))) {
    const said = saidOf(call, false)
    return said && said + so
  }
  // (A page written by a command - `cat > page.html` - is the page being written.)
  const { path, description } = argsOf(given) ?? {}
  if (typeof path === 'string') return `Writes ${path}${so}`
  return `Writes a command${typeof description === 'string' ? `: ${description}` : ''}${so}`
}
const SAYS = { thinks: 'Thinks', says: 'Writes its answer' }

/** How far back what it did before is read: of more than these no one thing is said. */
const BACK = 40

/** What a call did, and how several like it are counted; null: nothing to read for who watches. */
function didOf(call: ToolCall, state: ConvState): { does: string; many?: string; said: string } | null {
  if (isCommand(call, state)) {
    const tests = isTest(commandOf(call, state)?.command ?? '')
    return { does: 'ran', many: 'commands', said: tests ? 'ran the tests' : 'ran a command' }
  }
  const does = toolDoes(call)
  const said = does && saidOf(call, true)
  return said ? { does: does.done, many: does.many, said } : null
}

const SEARCHES = new Set([WEB.done, FINDS.done])
interface Alike {
  does: string
  many?: string
  said: Set<string>
  count: number
}
function wordsOf({ does, many, said, count }: Alike): string {
  // (One file edited three times is one file; two commands are two, the tests run twice the tests.)
  const all = many === 'commands' && !(said.size === 1 && said.has('ran the tests')) ? count : said.size
  if (all === 1) return [...said][0]
  return many ? `${does} ${all} ${many}` : does
}

/** The last one or two things it got done, in their order: "before: read notlar.md, ran 2 commands"; of several alike how many.
 *  Null: nothing yet. */
export function didBefore(agent: Agent, state: ConvState): string | null {
  const over = state.toolCalls.filter(
    one => one.agent_id === agent.id && one.status === 'succeeded' && !isBesideCall(state.fileChanges, one.id),
  )
  const groups: Alike[] = []
  for (const call of over.slice(-BACK).reverse()) {
    const did = didOf(call, state)
    if (!did) continue
    const last = groups.at(-1)
    if (last?.does === did.does && last.many === did.many) {
      last.said.add(did.said)
      last.count += 1
    } else if (groups.length === 2) break
    else groups.push({ ...did, said: new Set([did.said]), count: 1 })
  }
  // (What was searched for would fill the line, and hide what stands beside it.)
  const brief = (one: Alike) => (groups.length > 1 && SEARCHES.has(one.does) ? one.does : wordsOf(one))
  return groups.length ? `before: ${groups.reverse().map(brief).join(', ')}` : null
}
