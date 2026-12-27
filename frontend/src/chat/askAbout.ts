import { api } from '../api/client'
import type { Agent, FileHistory } from '../api/types'
import { titleOf } from '../agents/agentStatus'
import { useApp } from '../state/store'

/** Text selected for "Ask about this" (slice 80): the file and lines where known (a file view, a diff), else none (a message). */
export interface Picked {
  path: string | null
  from: number | null
  to: number | null
  text: string
  /** Of a commit's diff, which one: the file as it was there. */
  commit?: string | null
  /** All of them lines a change removed: numbered as they were before it. */
  removed?: boolean
}

/** The agent whose change to the file is the last on record, as the screen names it, and whether it is at work still. */
export interface Writer {
  name: string
  atWork: boolean
}

/** A longer quote is cut, its line range kept: the Orchestrator reads the file for the rest. */
export const MOST_LINES = 60
/** An agent at work, for "and is still working". */
export const AT_WORK: ReadonlySet<Agent['status']> = new Set(['queued', 'running', 'waiting', 'blocked'])
/** `FileHistory.status` of a change that is (or may become) what the file holds (`handoff._STATUS`). */
export const WROTE: ReadonlySet<string> = new Set(['taken in', 'waiting'])

/** Where a quote is from: its file and lines, and its commit or the branch; '' of a message. */
function whereOf({ path, from, to, commit, removed }: Picked, branch: string | null): string {
  if (!path) return commit ? `From commit ${commit}` : '' // (alone, "commit ab12cd3:" reads as an order)
  const range = from === null ? '' : to === null || to === from ? `:${from}` : `:${from}–${to}`
  // (R125: on which branch, where the project is in git - the Orchestrator may be on another)
  const of = commit ? ` in commit ${commit}` : branch ? ` on ${branch}` : ''
  return `${path}${range}${removed ? ' (removed)' : ''}${of}`
}

/** What "Ask about this" puts into the message box: where it is from and who wrote it, then the text fenced. */
export function quoteOf(picked: Picked, writer: Writer | null, branch: string | null = null): string {
  const { text } = picked
  const lines = text.replace(/\r\n?/g, '\n').replace(/\n+$/, '').split('\n')
  const kept = lines.slice(0, MOST_LINES)
  // (a fence longer than any run of backticks in the text, which would close it)
  const fence = '`'.repeat(Math.max(3, ...(text.match(/`+/g) ?? []).map(run => run.length + 1)))
  const who =
    writer && !picked.removed ? ` (${writer.name} wrote this${writer.atWork ? ' and is still working' : ''})` : ''
  const at = whereOf(picked, branch)
  const head = at ? `${at}${who}:\n` : ''
  const cut = lines.length > kept.length ? `\n(${lines.length - kept.length} more lines not quoted)` : ''
  return `${head}${fence}\n${kept.join('\n')}\n${fence}${cut}\n\n`
}

/** Whose change to `path` is the last on record (K-devir-4's file history), and whether that agent of this chat is at work. */
export async function writerOf(path: string): Promise<Writer | null> {
  const { projectId, conv } = useApp.getState()
  if (!projectId) return null
  const found = await api
    .get<FileHistory[] | null>(`/projects/${projectId}/file-history?path=${encodeURIComponent(path)}`)
    .catch(() => null)
  const last = Array.isArray(found) ? found[0] : undefined
  if (!last || !WROTE.has(last.status)) return null
  const agent = conv?.agents.find(one => one.id === last.agent_id)
  return { name: titleOf(last.agent_role), atWork: agent !== undefined && AT_WORK.has(agent.status) }
}

/** What is put in place of lines that could not be asked about: never unmasked. */
const NOT_QUOTED = '(KOLONİ did not answer: the lines are not quoted)'

/** A file's lines as the message is given them: of one named like a secret, masked as an attached one's text is. */
export async function given({ path, commit, text }: Picked): Promise<string> {
  if (!path && !commit) return text
  return api
    .post<{ text: string }>('/quote', { path, text })
    .then(said => said.text)
    .catch(() => NOT_QUOTED)
}

/** A quote of what is picked, put into the message box - the chat opened, the caret after it. */
export async function askAbout(picked: Picked) {
  const state = useApp.getState()
  // (the branch the Workspace reads: one looked at, else the project's own)
  const branch = (state.filesRef ?? state.gitBranch)?.replace(/^refs\/heads\//, '') ?? null
  // (a commit's lines are of the file as it was there: neither the branch nor who wrote it last is theirs)
  const now = picked.commit ? null : picked.path
  const quote = quoteOf({ ...picked, text: await given(picked) }, now ? await writerOf(now) : null, now ? branch : null)
  const key = state.conv?.conversation.id ?? `new in ${state.projectId ?? ''}`
  const was = useApp.getState().drafts[key] ?? '' // (read now: more may be typed since the press)
  state.setDraft(key, `${was}${was && !was.endsWith('\n\n') ? (was.endsWith('\n') ? '\n' : '\n\n') : ''}${quote}`)
  state.showChatTab('Chat', true)
  requestAnimationFrame(() => {
    const box = document.querySelector<HTMLTextAreaElement>('.composer-input')
    box?.focus()
    box?.setSelectionRange(box.value.length, box.value.length)
  })
}

const LINE = '.diff-line, .diff-half'

/** A line's number: the new side's where a diff has two, the old one's for a removed line. */
function numberOf(line: Element): number | null {
  const said = Array.from(line.querySelectorAll('.diff-no'))
    .map(no => no.textContent ?? '')
    .filter(Boolean)
  return said.length ? Number(said.at(-1)) : null
}

/** Every line under `root` a selection that begins in `first` may cover: a file view's or a diff's, or - side by side - those of its side. */
function linesOf(root: Element, first: Element): Element[] {
  const side = first.matches('.diff-half') ? Array.from(first.parentElement?.children ?? []).indexOf(first) : -1
  return side < 0
    ? Array.from(root.querySelectorAll('.diff-line'))
    : Array.from(root.querySelectorAll('.diff-row')).map(row => row.children[side])
}

/** Whether a change took all of these lines out; left out where not. */
const allRemoved = (lines: Element[]) =>
  (lines.length > 0 && lines.every(line => line.matches('.diff-del'))) || undefined

/**
 * The lines a selection covers in a file view or a diff under `root` (`.diff-line`, or a side's `.diff-half`), read from
 * their text alone - never the numbers or the +/- beside them. Outside such lines, the selection's own text.
 */
export function linesIn(root: Element, range: Range, said: string): Omit<Picked, 'path' | 'commit'> {
  const lineOf = (node: Node) => (node instanceof Element ? node : node.parentElement)?.closest(LINE) ?? null
  const first = lineOf(range.startContainer)
  let last = lineOf(range.endContainer)
  if (!first || !last || !root.contains(first) || !root.contains(last)) return { from: null, to: null, text: said }
  const all = linesOf(root, first)
  // (a selection that ends at the very start of a line - a triple click - is of the lines before it)
  if (last !== first) {
    const into = root.ownerDocument.createRange()
    into.setStart(last, 0)
    into.setEnd(range.endContainer, range.endOffset)
    if (!into.toString()) last = all[all.indexOf(last) - 1] ?? last
  }
  const lines = all.slice(all.indexOf(first), all.indexOf(last) + 1).filter(line => line?.querySelector('.diff-text'))
  const numbers = lines.map(numberOf).filter(n => n !== null)
  const inOne = first === last && first.querySelector('.diff-text')?.contains(range.commonAncestorContainer)
  return {
    from: numbers[0] ?? null,
    to: numbers.at(-1) ?? null,
    text: inOne ? said : lines.map(line => line.querySelector('.diff-text')?.textContent ?? '').join('\n'),
    removed: allRemoved(lines),
  }
}
