import type { Merge, MergeFile } from '../api/types'
import { headsOf } from '../canvas/turns'
import type { ConvState } from '../state/applyEvent'
import { isKept } from './copies'

/** Its work went into the project's folder: committed, or put in with no commit - not a pull request, nor a merge that brought nothing. */
export const cameIn = ({ commit, files, ...merge }: Merge) =>
  !isKept({ commit, files, ...merge }) &&
  (commit?.state === 'put_in' || (commit?.state === 'committed' && !!commit.sha)) &&
  files.some(file => file.state === 'applied')

/**
 * The answer that brought it in: the one whose take_in did; for the user's own click, the newest of its request's when
 * they clicked.
 */
export function broughtBy({ runs }: Pick<ConvState, 'runs'>, { taken, decided_at: at, run_id }: Merge): string {
  if (runs.some(run => run.id === taken?.run)) return taken!.run!
  const heads = headsOf(runs)
  const then = runs.filter(run => heads.get(run.id) === heads.get(run_id) && (!at || run.created_at <= at))
  if (then.length > 0 || runs.some(run => run.id === run_id)) return then.at(-1)?.id ?? run_id
  return runs.at(-1)?.id ?? run_id // (its answer is older than those on the page: under the newest, not nowhere)
}

/** All that KOLONİ's own line of where an answer's work is would say, `cameIn`'s lines say: nothing else of it changed the project or waits. */
export const saidInFull = (state: Pick<ConvState, 'merges' | 'fileChanges' | 'toolCalls'>, runId: string) => {
  const own = <T extends { run_id: string }>(list: T[]) => list.filter(one => one.run_id === runId)
  const merges = own(state.merges)
  return (
    merges.length > 0 &&
    merges.every(cameIn) &&
    !own(state.fileChanges).some(change => change.status === 'applied') &&
    !own(state.toolCalls).some(call => call.name === 'diagram_image')
  )
}

type Files = Pick<MergeFile, 'path' | 'kind' | 'additions' | 'deletions'>[]
const count = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`
const gone = (files: Files) => files.every(file => file.kind === 'deleted')

/** The files a card asks about: of a kept copy, not those to copy by hand - a branch's are all what its merge brings. */
export const askedOf = ({ files, branch, taken }: Merge) =>
  files.filter(
    ({ state }) => state === 'ready' || (!!branch && !!taken?.waits && (state === 'conflict' || state === 'merged')),
  )

/** What the card asks: "Put README.md into your folder?" */
export function putAsk(files: Files): string {
  if (gone(files)) return `Delete ${files.length === 1 ? files[0].path : count(files.length, 'file')} from your folder?`
  if (files.length === 1) return `Put ${files[0].path} into your folder?`
  const what = count(files.length, 'file')
  return `Put ${files.some(file => file.kind === 'deleted') ? `the changes to ${what}` : what} into your folder?`
}

/** What its agent made that git ignores, by name: "models/, dist/". */
export const ignoredBy = ({ branch }: Pick<Merge, 'branch'>) => {
  const made = branch?.made_ignored ?? []
  if (made.includes('?')) return { what: 'files that git ignores', many: true }
  return { what: made.slice(0, 3).join(', ') + (made.length > 3 ? ' and more' : ''), many: made.length > 1 }
}

/** What a card asks; null where nothing of a copy can be put in. */
export function askOf(merge: Merge, name: string): string | null {
  const asked = askedOf(merge)
  if (asked.length > 0) return putAsk(asked)
  if (merge.branch?.only_ignored) return `${name} made only ${ignoredBy(merge).what}, which git ignores`
  return merge.branch && merge.taken?.waits ? `Put ${name}'s work into your folder?` : null
}

/** What came of it, in words that stay true whatever becomes of the file later: "README.md went into your folder." */
export function wentIn(files: Files): string {
  const what = files.length === 1 ? files[0].path : count(files.length, 'file')
  if (gone(files)) return `${what} ${files.length === 1 ? 'was' : 'were'} deleted from your folder.`
  return `${files.some(file => file.kind === 'deleted') ? `The changes to ${what}` : what} went into your folder.`
}

/** Once undone: "Undone: README.md was taken out of your folder again." */
export function outAgain(files: Files): string {
  const what = files.length === 1 ? files[0].path : count(files.length, 'file')
  const [was, it] = files.length === 1 ? ['was', 'it was'] : ['were', 'they were']
  const made = files.every(file => file.kind === 'new')
  return `Undone: ${what} ${was} ${made ? 'taken out of your folder again' : `put back as ${it} before`}.`
}

/** "7 lines", "3 lines added, 1 removed"; null where a file's are not known. */
function linesOf(files: Files): string | null {
  if (files.some(file => file.additions == null || file.deletions == null)) return null
  const added = files.reduce((all, file) => all + file.additions!, 0)
  const removed = files.reduce((all, file) => all + file.deletions!, 0)
  if (files.every(file => file.kind === 'new')) return count(added, 'line')
  return [added > 0 && `${count(added, 'line')} added`, removed > 0 && `${count(removed, 'line')} removed`]
    .filter(Boolean)
    .join(', ')
}

/** Whose it is and how much: "Coder wrote it: 1 new file, 7 lines." */
export function whose(files: Files, name: string): string {
  const of = (kind: MergeFile['kind']) => files.filter(file => file.kind === kind).length
  const [made, changed, deleted] = [of('new'), of('changed'), of('deleted')]
  const did = made === files.length ? 'wrote' : deleted === files.length ? 'deleted' : 'changed'
  const what = [
    made > 0 && count(made, 'new file'),
    changed > 0 && count(changed, 'changed file'),
    deleted > 0 && count(deleted, 'deleted file'),
    linesOf(files),
  ]
  return `${name} ${did} ${files.length === 1 ? 'it' : 'them'}: ${what.filter(Boolean).join(', ')}.`
}
