import { ownTool } from '../agents/ownWork'
import type { Agent, ToolCall } from '../api/types'

/**
 * KOLONİ's own end-of-answer calls on the Lead's answer (`proof.PROOF_CALL`), and a test run of its made aside
 * (`ledger.ASIDE_CALL`). Checked is gone: no new one is made; an old chat's stay on record - their rows in the chat say
 * what they were (below), and the agents a look of KOLONİ's opened are not drawn on the Canvas (`kolonisAgent`).
 */
export const PROOF_CALL = 'koloni_proof_'
export const ASIDE_CALL = `${PROOF_CALL}aside_`

/** An agent KOLONİ opened itself for an old chat's Checked (a look at a turn's end), not one the Orchestrator opened. */
export const kolonisAgent = (calls: ToolCall[], agent: Agent) =>
  calls.some(call => call.id === agent.tool_call_id && call.provider_call_id.startsWith(PROOF_CALL))

/**
 * How a web call was answered, from the first line of its result (app/toolbox/web.py writes it):
 * which search answered - and that SearXNG did not, when the search fell back - or the
 * status and type a request came back with. Null for any other call, and for one that has
 * no answer: what is not known is not said.
 */
export function webNote(call: Pick<ToolCall, 'name' | 'result' | 'status'>): string | null {
  if (call.status !== 'succeeded' || !call.result) return null
  const head = call.result.split('\n', 1)[0]
  if (call.name === 'web_search') return /answered by .+$/.exec(head)?.[0] ?? null
  if (call.name === 'http_request') return /HTTP \d+.*$/.exec(head)?.[0] ?? null
  return null
}

/** A picture's path in KOLONİ's own folder (`browser.SHOT`, app/toolbox/browser.py). */
export const IN_SHOTS = /\.koloni\/browser\/shots\/[\p{L}\p{N}_.-]+\.png/u

/**
 * Slice 51: where a screenshot of the agent's browser was saved - by the name its call gave in that folder, where the
 * result says it was saved so, else named by KOLONİ from its agent's and its call's ids (`_shot`,
 * app/agent/browser_mixin.py); no name is read from the result, whose lines a page can put words in. The
 * view beside the chat serves it under the call's own id. 28e: so is the copy of an image view_image looked at
 * (`_view_image`), read from the end of the result KOLONİ wrote and only in its call's own folder (B-346: by the
 * image's own name; `<name>.<type>` before it). Null for any other call.
 */
export function shotOf(
  call: Pick<ToolCall, 'name' | 'status' | 'id' | 'agent_id' | 'arguments' | 'result'> & {
    origin?: ToolCall['origin']
  },
): string | null {
  if (call.status !== 'succeeded') return null
  const name = `${call.agent_id.slice(0, 8)}-${call.id.slice(0, 8)}`
  if (call.name === 'browser_screenshot') {
    const asked = String(argsOf(call.arguments)?.path ?? '').replaceAll('\\', '/')
    const own = IN_SHOTS.exec(asked)?.[0]
    return own && call.result?.includes(`screenshot saved: ${own} `) ? own : `.koloni/browser/shots/${name}.png`
  }
  // (B-347: or a CLI's own look at one; a computer_* step brings the picture of what it led to)
  if (call.name !== 'view_image' && !call.name.startsWith('computer_') && call.origin !== 'cli') return null
  const copy = /\(the user sees it under the step: (\.koloni\/images\/[^/]+(?:\/[^/]+)?\.(?:png|jpg|gif|webp))\)$/.exec(
    call.result ?? '',
  )?.[1]
  return copy && [`.koloni/images/${name}/`, `.koloni/images/${name}.`].some(own => copy.startsWith(own)) ? copy : null
}

export const shotUrl = (cid: string, call: ToolCall, path: string) =>
  `/api/conversations/${cid}/views/${call.id}/${encodeURIComponent(path.split('/').at(-1) ?? '')}`

type Named = Pick<ToolCall, 'name'> & { origin?: ToolCall['origin'] }

/**
 * A call's tool as it is shown. A tool of an MCP server the user connected is on record as
 * `server__tool` (app/extensions/mcp_client.py) and shown as `server · tool`. A CLI's own tool (origin
 * "cli") has a name of that CLI's making, shown without the CLI's (`claude__Read`: Read).
 */
export function toolName(call: Named): string {
  if (call.origin === 'cli') {
    const own = ownTool(call.name)
    return own.server ? `${own.server} · ${own.tool}` : own.tool
  }
  const mcp = /^([a-z][a-z0-9-]{0,15})__(.+)$/.exec(call.name)
  return mcp ? `${mcp[1]} · ${mcp[2]}` : call.name
}

type Summed = Named & Pick<ToolCall, 'arguments'> & Partial<Pick<ToolCall, 'status' | 'provider_call_id' | 'result'>>

/** One line naming a tool call and its target, e.g. `read_file src/a.py`. */
export function toolSummary(call: Summed): string {
  const name = toolName(call)
  const args = argsOf(call.arguments)
  if (!args) return name
  const said =
    ownOrNotAsked(call, args) ?? agentCall(call.name, args) ?? lookupCall(call.name, args) ?? screenCall(call, args)
  if (said !== null) return said
  // A note is named by its subject; its words are in the call itself.
  if (call.name === 'remember')
    return typeof args.about === 'string' && args.about ? 'remember ' + args.about : 'remember'
  if (typeof args.path === 'string') return `${name} ${args.path}`
  if (call.name === 'list_dir' && args.path === undefined) return 'list_dir .'
  return name
}

type Args = Record<string, unknown>

/** What a CLI's own tool does, by its name: Claude Code's, Copilot's, agy's, Codex's (`toolRuns.OWN_KINDS` counts by them). */
const OWN_DOES: Record<string, 'page' | 'web' | 'file' | 'search' | 'tools'> = {
  WebFetch: 'page',
  web_fetch: 'page',
  WebSearch: 'web',
  web_search: 'web',
  Read: 'file',
  NotebookRead: 'file',
  view: 'file',
  view_file: 'file',
  Glob: 'search',
  Grep: 'search',
  glob: 'search',
  grep: 'search',
  grep_search: 'search',
  ToolSearch: 'tools',
}

/** What was read or searched for, in words, by a CLI's own tool or KOLONİ's read_page: "read example.com/news"; null for any other call. */
function lookedUp(call: Summed, args: Args): string | null {
  const own = call.origin === 'cli' ? ownTool(call.name) : null
  const does = call.name === 'read_page' ? 'page' : own && !own.server ? OWN_DOES[own.tool] : undefined
  const first = (...keys: string[]) =>
    keys.map(key => args[key]).find((value): value is string => typeof value === 'string' && value.trim() !== '')
  if (does === 'web') {
    const query = first('query')
    return query ? `searched the web for "${query}"` : 'searched the web'
  }
  if (does === 'tools') return 'looked up its own tools'
  if (does === 'search') {
    const pattern = first('pattern', 'Query', 'query')
    return pattern ? `searched for "${pattern}"` : null
  }
  if (does === 'page') return read(first('url')?.replace(/^https?:\/\//, ''))
  // (Its last two names: a CLI gives the whole path, and the open row shows it.)
  if (does === 'file')
    return read(first('file_path', 'notebook_path', 'path', 'AbsolutePath')?.split(/[\\/]/).slice(-2).join('/'))
  return null
}

const read = (what: string | undefined) => (what ? `read ${what}` : null)

/**
 * The skill a call opened (`use_skill`, or Claude Code's own Skill tool on one KOLONİ gave it, `koloni:<name>`), with
 * the file of it that was read, or a script of it that ran (`run_skill_script`). Null for any other call.
 */
export function skillOf(
  call: Named & Pick<ToolCall, 'arguments'>,
): { name: string; file?: string; script?: string } | null {
  const args = argsOf(call.arguments)
  const text = (key: string) => (typeof args?.[key] === 'string' ? args[key].trim() : '')
  if (call.name === 'claude__Skill' && call.origin === 'cli') {
    const name = text('skill').replace(/^koloni:/, '')
    return name ? { name } : null
  }
  if (call.name === 'use_skill' && text('name')) {
    const file = text('file')
    return { name: text('name'), ...(file && file !== 'SKILL.md' && { file }) }
  }
  return call.name === 'run_skill_script' && text('skill')
    ? { name: text('skill'), script: text('script') || 'a script' }
    : null
}

/** The skills these calls went by, each once, in words: "used the skill letters", "used the skills letters, slides"; null: none. */
export function usedSkills(calls: ToolCall[]): string | null {
  const names = [...new Set(calls.flatMap(call => skillOf(call)?.name ?? []))]
  return names.length ? `used the skill${names.length === 1 ? '' : 's'} ${names.join(', ')}` : null
}

function skillCall(call: Summed): string | null {
  const skill = skillOf(call)
  if (!skill) return null
  if (skill.script) return `ran ${skill.script} of the skill ${skill.name}`
  return skill.file ? `read ${skill.file} of the skill ${skill.name}` : `used the skill ${skill.name}`
}

/** k-canli-016: a look KOLONİ opened at a turn's end (`PROOF_CALL`, an old chat's Checked) - its, not the Orchestrator's spawn: "KOLONİ's look: Reviewer". */
const kolonisLook = (call: Summed, args: Args): string | null =>
  call.name === 'spawn_agent' && call.provider_call_id?.startsWith(PROOF_CALL) && typeof args.role === 'string'
    ? `KOLONİ’s look: ${args.role}`
    : null

/** A test run of KOLONİ's made aside (`ASIDE_CALL`): never in the project - "run_command · in a temporary copy". */
const aside = (call: Summed): string | null =>
  call.name === 'run_command' && call.provider_call_id?.startsWith(ASIDE_CALL)
    ? 'run_command · in a temporary copy'
    : null

/** KOLONİ's own look or test run aside, a question not asked, a skill, or what was read or searched for. */
const ownOrNotAsked = (call: Summed, args: Args): string | null =>
  kolonisLook(call, args) ?? aside(call) ?? notAsked(call, args) ?? skillCall(call) ?? lookedUp(call, args)

/** A call's arguments; null where they are not an object. */
export function argsOf(given: string): Args | null {
  try {
    const parsed: unknown = JSON.parse(given || '{}')
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return null
    return parsed as Args
  } catch {
    return null
  }
}

/**
 * A question never put to the user, in words - why is its result: an ask_user KOLONİ refused (the user's message waits,
 * Take in's options, a team's lead in its recipe, nobody watching) or failed ("Ready for you", asked a third time), or
 * native Codex's own way to ask, declined (llm/model_native.py `ASKS_USER`; what it holds is not measured, so not read).
 * Null for any other call.
 */
function notAsked(call: Summed, args: Args): string | null {
  if (call.status !== 'denied' && call.status !== 'failed') return null
  if (call.name === 'codex__item_tool_requestUserInput') return 'Wanted to ask you with its own tool · not asked'
  if (call.name !== 'ask_user') return null
  const first = typeof args.question === 'string' ? args.question.trim().split('\n', 1)[0] : ''
  return first ? `Wanted to ask: ${first} · not asked` : 'Wanted to ask you · not asked'
}

/** A search, and the tools about agents, by their target; null: not one of them, or its target is not as expected. (An old chat's `pick_teams` is a plain row.) */
function agentCall(tool: string, args: Args): string | null {
  if (tool === 'search' && typeof args.pattern === 'string') {
    return `search "${args.pattern}"`
  }
  if (tool === 'spawn_agent' && typeof args.role === 'string') return `spawn_agent ${args.role}`
  if (tool === 'message_agent' && typeof args.to === 'string') return `message_agent ${args.to}`
  if (tool === 'create_role' && typeof args.name === 'string') return `create_role ${args.name}`
  return null
}

/** The memory, the web and a notice, by what was asked or said; null as `agentCall`'s. */
function lookupCall(tool: string, args: Args): string | null {
  if (tool === 'recall' && typeof args.query === 'string') return 'recall "' + args.query + '"'
  if (tool === 'learn_source' && typeof args.source === 'string') return `learn_source ${args.source}`
  if (tool === 'web_search' && typeof args.query === 'string') return `web_search "${args.query}"`
  if (tool === 'http_request' && typeof args.url === 'string') {
    return `http_request ${typeof args.method === 'string' ? args.method.toUpperCase() : ''} ${args.url}`.replace(
      '  ',
      ' ',
    )
  }
  if (tool === 'notify' && typeof args.message === 'string') return `notify "${args.message}"`
  return null
}

/** What it did in its browser, or with your computer. */
const screenCall = (call: Summed, args: Args): string | null => browserCall(call.name, args) ?? computerCall(call, args)

// Slice 51: what the agent did in its browser, in words.
function browserCall(tool: string, args: Args): string | null {
  if (tool === 'browser_open') return typeof args.url === 'string' ? `opened ${args.url}` : 'opened a page'
  if (tool === 'browser_click') return clicked(args)
  if (tool === 'browser_type') return typeof args.selector === 'string' ? `typed into ${args.selector}` : 'typed'
  if (tool === 'browser_key') return typeof args.key === 'string' ? `pressed ${args.key}` : 'pressed a key'
  if (tool === 'browser_scroll') return scrolled(args)
  if (tool === 'browser_read') return 'read the page'
  if (tool === 'browser_screenshot') return photographed(args)
  if (tool === 'browser_console') return 'read the console'
  return null
}

function clicked(args: Args): string {
  if (typeof args.text === 'string') return `clicked ${args.text}`
  if (typeof args.selector === 'string') return `clicked ${args.selector}`
  return typeof args.x === 'number' && typeof args.y === 'number' ? `clicked at ${args.x}, ${args.y}` : 'clicked'
}

// (0.2.4: the window it asked for; one it left as it was is in the step's result)
const photographed = ({ width, theme }: Args) =>
  [
    'took a screenshot',
    ...(typeof width === 'number' ? [`${width} px wide`] : []),
    ...(typeof theme === 'string' ? [`${theme} theme`] : []),
  ].join(', ')

const scrolled = (args: Args) =>
  typeof args.dy === 'number' ? `scrolled ${args.dy > 0 ? 'down' : 'up'} ${Math.abs(args.dy)}` : 'scrolled'

/** 0.2.2: what the agent did with your computer, in words, and in which program - as KOLONİ names it before a done step's result. */
function computerCall(call: Summed, args: Args): string | null {
  const does = stepsDid(call, args) ?? COMPUTER_DID[call.name]?.(args)
  if (!does) return null
  const program = call.status === 'succeeded' ? /^([^:,\n]{1,80})[:,] /.exec(call.result ?? '')?.[1] : undefined
  return program && call.name in IN_PROGRAM ? `${does} ${IN_PROGRAM[call.name]} ${program}` : does
}

/** Several steps in one call: what they did, as its result says it in its first frame ("pressed 7, +, 5, ="), or how many of them were done. */
function stepsDid(call: Summed, args: Args): string | null {
  if (call.name !== 'computer_press' || !Array.isArray(args.steps)) return null
  const result = call.result ?? ''
  const did = /^[^\n]*: did all \d+ steps\n\[[^\n]*\n([^\n]+)\n\[/.exec(result)?.[1]
  const some = /^Of \d+ steps the first (\d+) are done/.exec(result)?.[1]
  const all = `${args.steps.length} step${args.steps.length === 1 ? '' : 's'}`
  return did ?? (some ? `did ${some} of ${all}` : `did ${all}`)
}

const COMPUTER_DID: Record<string, (args: Args) => string> = {
  computer_windows: () => 'listed the open windows',
  computer_look: args => (args.window == null ? 'looked at the screen' : 'looked at a window'),
  computer_read: () => 'read a window',
  computer_press: args => (typeof args.element === 'number' ? `pressed element ${args.element}` : pointed(args)),
  computer_type: args => (typeof args.element === 'number' ? `wrote into element ${args.element}` : 'wrote'),
  computer_keys: args => `pressed ${typeof args.keys === 'string' ? args.keys : 'a key'}`,
  computer_scroll: args => scrolled(args),
  computer_window: args => (typeof args.action === 'string' ? `window: ${args.action}` : 'changed a window'),
  computer_open: args => (typeof args.program === 'string' ? `opened the program ${args.program}` : 'opened a program'),
}
const IN_PROGRAM: Record<string, string> = {
  computer_look: 'of',
  computer_press: 'in',
  computer_type: 'in',
  computer_keys: 'in',
  computer_scroll: 'in',
  computer_window: 'of',
}

const pointed = (args: Args) =>
  typeof args.to_x === 'number' ? 'dragged' : `pressed at ${String(args.x)}, ${String(args.y)}`

/** Whether a call waits for you to type a secret (its card, `SecretWanted`): one not started yet, of a batch, does not. */
export function asksSecret(call: ToolCall): boolean {
  return call.name === 'ask_secret' && call.status === 'pending' && call.started_at !== null
}
