import {
  BookOpen,
  BookOpenText,
  Browser,
  Desktop,
  Globe,
  type Icon,
  MagnifyingGlass,
  PencilSimple,
  TerminalWindow,
  Wrench,
} from '@phosphor-icons/react'
import type { Command, FileChange, Message, ToolCall } from '../api/types'
import { isBesideCall } from '../changes/copies'
import { commandStatus } from '../commands/commandStatus'
import { ownTool } from '../agents/ownWork'
import { skillOf, toolName, toolSummary, usedSkills } from './toolSummary'

/** Each message's calls, in the order they were made. */
export function callsByMessage(calls: ToolCall[]): Map<string, ToolCall[]> {
  const of = new Map<string, ToolCall[]>()
  for (const call of [...calls].sort((a, b) => a.seq - b.seq)) {
    const mine = of.get(call.message_id)
    if (mine) mine.push(call)
    else of.set(call.message_id, [call])
  }
  return of
}

/**
 * An agent's calls in a row, in the order the chat shows them, with no words of its between
 * them (K-ozet-satiri): two or more are one line. A step of the model is a message of its
 * own, so a run goes on across empty messages of the same agent and turn; words, anybody
 * else's message, or a call that stands alone (a card, a row that waits for you) end it.
 */
export function toolRuns(
  messages: Message[],
  callsOf: Map<string, ToolCall[]>,
  stands: (call: ToolCall) => boolean,
): ToolCall[][] {
  const runs: ToolCall[][] = [[]]
  let before: Message | undefined
  for (const message of messages) {
    if (
      message.role !== 'assistant' ||
      message.content ||
      message.run_id !== before?.run_id ||
      message.agent_id !== before.agent_id
    )
      runs.push([])
    before = message
    for (const call of callsOf.get(message.id) ?? []) {
      if (stands(call)) runs.push([])
      else runs[runs.length - 1].push(call)
    }
  }
  return runs.filter(run => run.length > 1)
}

/** What a run's line counts, by kind and in this order: [verb, one, more than one]. */
const KINDS: Record<string, [string, string, string]> = {
  read_file: ['read', 'file', 'files'],
  list_dir: ['listed', 'folder', 'folders'],
  search: ['searched', 'time', 'times'],
  recall: ['recalled', 'memory', 'memories'],
  read_backlog: ['read the To-do list', 'time', 'times'],
  add_task: ['added', 'task', 'tasks'],
  change_task: ['changed', 'task', 'tasks'],
  run_command: ['ran', 'command', 'commands'],
  edit_file: ['edited', 'file', 'files'],
  // (`isBesideCall`: not its own)
  beside: [
    'saw',
    'file change in the project, by whom is not known',
    'file changes in the project, by whom is not known',
  ],
  // Slice 51: every call on the agent's own browser, as one kind.
  browser: ['tried the page in', 'step', 'steps'],
  computer: ['used the computer in', 'step', 'steps'],
}
/** A CLI's own reading tools, by the kind they are: Claude Code's, Copilot's, agy's. */
const OWN_KINDS: Record<string, string> = {
  Read: 'read_file',
  NotebookRead: 'read_file',
  view: 'read_file',
  view_file: 'read_file',
  LS: 'list_dir',
  Glob: 'search',
  Grep: 'search',
  glob: 'search',
  grep: 'search',
  grep_search: 'search',
  find_by_name: 'search',
}
const ORDER = Object.keys(KINDS)
const rank = (kind: string) => (ORDER.includes(kind) ? ORDER.indexOf(kind) : ORDER.length)

/** Its kind by the tool's name alone (a CLI's own tool by what it does), else the tool as shown. */
function byName(call: ToolCall): string {
  if (skillOf(call)) return 'skill'
  const own = call.origin === 'cli' ? ownTool(call.name) : null
  if (own && !own.server) return OWN_KINDS[own.tool] ?? own.tool
  return Object.hasOwn(KINDS, call.name) ? call.name : toolName(call)
}

/** The kind a call is counted under: a change to a file, a command, the agent's browser, its own (KINDS), else its tool as shown. */
export function kindOf(call: ToolCall, commands: Command[], fileChanges: FileChange[]): string {
  if (isBesideCall(fileChanges, call.id)) return 'beside'
  const changes =
    fileChanges.some(f => f.tool_call_id === call.id) ||
    ['write_file', 'edit_file', 'save_attachment'].includes(call.name)
  const ran = commands.some(c => c.tool_call_id === call.id) || call.name === 'run_command'
  return changes
    ? 'edit_file'
    : ran
      ? 'run_command'
      : call.name.startsWith('browser_')
        ? 'browser'
        : call.name.startsWith('computer_')
          ? 'computer'
          : byName(call)
}

/**
 * A run's line: what was done, counted by kind ("Read 4 files, listed 4 folders"; any other
 * tool as the canvas counts it, "notify ×2"), and what runs now; how many failed, were
 * refused or were cut off (`marks`); its state. Only what was done is counted: what did not
 * end well is in its mark, and what still runs is the one named.
 */
export function runHead(
  given: ToolCall[],
  { commands, fileChanges }: { commands: Command[]; fileChanges: FileChange[] },
) {
  // A command that exited with an error ended its call well (app/agent): its own record says it failed.
  const calls = given.map(call =>
    call.status === 'succeeded' && commands.some(c => c.tool_call_id === call.id && commandStatus(c).tone === 'del')
      ? { ...call, status: 'failed' as const }
      : call,
  )
  const kinds = new Map<string, ToolCall[]>()
  for (const call of calls.filter(c => c.status === 'succeeded')) {
    const kind = kindOf(call, commands, fileChanges)
    kinds.set(kind, [...(kinds.get(kind) ?? []), call])
  }
  // By name, not counted: which skill it went by is what the user looks for (one a script of ran, too).
  const skills = usedSkills([...kinds.values()].flat())
  kinds.delete('skill')
  const sorted = [...kinds].sort(([a], [b]) => rank(a) - rank(b))
  const done = sorted.map(([kind, of]) => {
    if (!Object.hasOwn(KINDS, kind)) return `${kind} ×${of.length}`
    const [verb, one, more] = KINDS[kind]
    const said = `${verb} ${of.length} ${of.length === 1 ? one : more}`
    if (kind !== 'edit_file') return said
    // (Lines made, in the project or the agent's copy: not those of a change turned down or undone.)
    const made = fileChanges.filter(f => MADE.has(f.status) && of.some(call => call.id === f.tool_call_id))
    return made.length
      ? `${said} (+${made.reduce((n, f) => n + f.additions, 0)} −${made.reduce((n, f) => n + f.deletions, 0)})`
      : said
  })
  const now = calls.find(call => call.status === 'running')
  if (skills) done.unshift(skills)
  const what = [done.join(', '), now && `now: ${toolSummary(now)}`].filter(Boolean).join(' · ')
  const count = (end: End) => calls.filter(call => endOf(call, commands) === end).length
  // Done if any was; else the worst there is.
  const status: End = calls.some(call => call.status === 'running' || call.status === 'pending')
    ? 'running'
    : (ENDS.find(end => count(end) > 0) ?? 'succeeded')
  const marks = ENDS.slice(1)
    .filter(end => count(end) > 0)
    .map(end => [end, count(end)] as [End, number])
  // (A line that begins with a tool's own name keeps it as the tool's row has it: `notify`.)
  const named = !skills && sorted.length > 0 && !Object.hasOwn(KINDS, sorted[0][0])
  return { what: named ? what : what.charAt(0).toUpperCase() + what.slice(1), marks, status }
}

/** How a run's call ended, as its line counts it: the call's own status, parked, or refused - by a judge, or by KOLONİ
 *  itself (`runHead`). */
export type End = ToolCall['status'] | 'parked' | 'judged' | 'refused'
const ENDS: End[] = ['succeeded', 'failed', 'denied', 'judged', 'refused', 'parked', 'interrupted', 'unknown']

/** F411: a command its call was denied for - parked for the morning (☾ Away), or refused - is that, not rejected. The
 *  judge refused it where a model answered (`judged.model`); a code limit or a push KOLONİ holds names none (F708). */
function endOf(call: ToolCall, commands: Command[]): End {
  const ran = call.status === 'denied' ? commands.find(c => c.tool_call_id === call.id) : undefined
  if (ran?.status === 'parked') return 'parked'
  if (ran?.status !== 'refused' || ran.judged?.verdict !== 'refuse') return call.status
  return ran.judged.model ? 'judged' : 'refused'
}
export const MADE = new Set<FileChange['status']>(['applied', 'merged', 'in_copy'])

/** Each kind's icon in the chat, by VS Code's meaning: a book reads, a pencil edits, a terminal runs. */
const ICONS: Record<string, Icon> = {
  read_file: BookOpen,
  list_dir: BookOpen,
  learn_source: BookOpen,
  search: MagnifyingGlass,
  recall: MagnifyingGlass,
  skill: BookOpenText,
  run_command: TerminalWindow,
  edit_file: PencilSimple,
  beside: PencilSimple,
  browser: Browser,
  computer: Desktop,
  web_search: Globe,
  http_request: Globe,
  read_page: Globe,
}

/** The icon a step leads with in the chat: its kind's, else a tool's. */
export function stepIcon(
  call: ToolCall,
  { commands, fileChanges }: { commands: Command[]; fileChanges: FileChange[] },
): Icon {
  return ICONS[kindOf(call, commands, fileChanges)] ?? Wrench
}
