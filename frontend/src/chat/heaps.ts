import type { FileChange, ToolCall } from '../api/types'

/** So many files made, or deleted, at one look at the folder are one line (a browser's profile), not a row each. */
const HEAP = 20
/** So few beside them, elsewhere, keep their rows: the files the command was run for. */
const HANDFUL = 10

/** The deepest folder that holds all of `paths` but a handful, and a heap of them; '' for the project itself. */
function folderOf(paths: string[]): string {
  for (let folder = ''; ;) {
    const inside = new Map<string, number>()
    for (const path of paths) {
      const next = path.startsWith(folder) ? path.indexOf('/', folder.length) + 1 : 0
      if (next) inside.set(path.slice(0, next), (inside.get(path.slice(0, next)) ?? 0) + 1)
    }
    const [most] = [...inside].sort(([, a], [, b]) => b - a)
    if (!most || most[1] < HEAP || paths.length - most[1] > HANDFUL) return folder
    folder = most[0]
  }
}

/** Where a heap of no one folder is, by its top folders: "check.tmp, src and 2 more". */
function topsOf(paths: string[]): string {
  const tops = [...new Set(paths.map(path => (path.includes('/') ? path.split('/')[0] : 'the project folder')))]
  return tops.slice(0, 3).join(', ') + (tops.length > 3 ? ` and ${tops.length - 3} more` : '')
}

export interface Heap {
  /** "made 130 files in check.tmp/prof" */
  line: string
  calls: ToolCall[]
}

/**
 * An agent's calls as they are listed: a heap of files found made, or deleted, at one look at the folder - one step on
 * record, a call for each file (`observe_mixin._record_found`) - is one item in its first one's place. The records stay
 * a file each. Not files by whom is not known: each of those is said to be so.
 */
export function heapsOf(calls: ToolCall[], fileChanges: FileChange[]): (ToolCall | Heap)[] {
  const looks = new Map<string, [ToolCall, string][]>()
  if (calls.length >= HEAP) {
    const changed = new Map(fileChanges.map(change => [change.tool_call_id, change]))
    for (const call of calls) {
      const change = changed.get(call.id)
      if (change?.origin !== 'cli' || change.kind === 'modify') continue
      const look = `${call.message_id} ${change.kind}`
      const files = looks.get(look)
      if (files) files.push([call, change.path])
      else looks.set(look, [[call, change.path]])
    }
  }
  const heapOf = new Map<ToolCall, Heap>()
  for (const [look, files] of looks) {
    if (files.length < HEAP) continue
    const folder = folderOf(files.map(([, path]) => path))
    const its = files.filter(([, path]) => path.startsWith(folder)).map(([call]) => call)
    const where = folder.slice(0, -1) || topsOf(files.map(([, path]) => path))
    const line = `${look.endsWith(' delete') ? 'deleted' : 'made'} ${its.length} files in ${where}`
    for (const call of its) heapOf.set(call, { line, calls: its })
  }
  return calls.flatMap((call): (ToolCall | Heap)[] => {
    const heap = heapOf.get(call)
    return heap ? (heap.calls[0] === call ? [heap] : []) : [call]
  })
}
