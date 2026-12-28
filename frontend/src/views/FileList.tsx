import { MagnifyingGlass } from '@phosphor-icons/react'
import type { ProjectFound } from '../api/types'
import type { TreeFile } from './TwoPane'
import { type ChangeRow, changesCount, changesSaid } from './changeGroups'
import type { GitList } from './projectFiles'
import { fileName, keyOf } from './views'

/** Which list the Workspace shows: the project's files, or only what changed (K-degisenler). */
export const LISTS = ['files', 'changes'] as const
export type List = (typeof LISTS)[number]
/** Changed: files by name with their folder after it, or ("Show folders as a tree") in their folders. */
export const SHAPES = ['flat', 'tree'] as const
export type Shape = (typeof SHAPES)[number]

type Found = ProjectFound | 'failed' | undefined

/** The files found, each by its name with its folder after it - and what the tree says of it, where it has it. */
export function foundRows(found: Found, entries: TreeFile[]): TreeFile[] {
  if (!found || found === 'failed') return []
  const known = new Map(entries.map(one => [one.id, one]))
  return found.paths.map(path => {
    const id = keyOf(path)
    const was = known.get(id)
    const where = path.includes('/') ? path.slice(0, path.lastIndexOf('/')) : undefined
    return { id, path: fileName(path), where, title: path, meta: was?.meta ?? '', mark: was?.mark }
  })
}

function foundSaid(found: Found): string {
  if (found === undefined) return 'Looking…'
  if (found === 'failed') return 'The files could not be looked through.'
  const { paths, more } = found
  if (!paths.length) return more ? 'Not found in the time there is: give more of its name.' : 'No file has this name.'
  return `${paths.length === 1 ? '1 file' : `${paths.length} files`}${more ? ', and there may be more' : ''}`
}

interface Props {
  list: List
  onList(list: List): void
  shape: Shape
  onShape(shape: Shape): void
  words: string
  // shortcut: null on a branch looked at - its names are not searched; give `/files/find` a `ref` if that is missed.
  onWords: ((words: string) => void) | null
  found: Found
  rows: ChangeRow[]
  git: GitList | undefined
  /** What git says is being asked. */
  asking: boolean
  branch: string | null
  /** How many files have a change that waits for you, and the way to the next of them. */
  waiting: number
  onNext(): void
}

/** Over the list: Find a file, All files or Changed, and what is listed. */
export function FileList({ list, onList, words, onWords, found, rows, git, waiting, onNext, ...rest }: Props) {
  // (no count till git answered the first time: what it lists is not known yet)
  const count = git ? changesCount(rows, git.list) : 0
  const finding = onWords !== null && words.trim() !== ''
  return (
    <div className="file-list">
      {onWords && (
        <label className="file-find">
          <MagnifyingGlass size={14} aria-hidden />
          <input
            type="search"
            className="input"
            aria-label="Find a file"
            placeholder="Find a file"
            value={words}
            onChange={event => onWords(event.target.value)}
            onKeyDown={event => {
              if (event.key !== 'Escape' || !words) return
              // (first Esc empties it, the next leaves the Workspace)
              event.stopPropagation()
              onWords('')
            }}
          />
        </label>
      )}
      <div className="usage-seg viewer-modes" role="group" aria-label="Files to list">
        <button type="button" aria-pressed={!finding && list === 'files'} onClick={() => onList('files')}>
          All files
        </button>
        <button type="button" aria-pressed={!finding && list === 'changes'} onClick={() => onList('changes')}>
          Changed{count > 0 && ` ${count}`}
        </button>
      </div>
      {finding ? (
        <p className="files-said muted" role="status">
          {foundSaid(found)}
        </p>
      ) : (
        list === 'changes' && <ChangedSaid {...rest} rows={rows} git={git} />
      )}
      {waiting > 0 && (
        <p className="files-said">
          <span>{waiting === 1 ? '1 file waits' : `${waiting} files wait`}</span>
          <button type="button" className="link-btn" onClick={onNext}>
            Next waiting
          </button>
        </p>
      )}
    </div>
  )
}

/** What Changed lists, and how. */
function ChangedSaid({
  rows,
  git,
  asking,
  branch,
  shape,
  onShape,
}: Pick<Props, 'rows' | 'git' | 'asking' | 'branch' | 'shape' | 'onShape'>) {
  return (
    <>
      <p className="files-said muted" role="status">
        {changesSaid(asking ? undefined : git, rows.length, branch)}
      </p>
      {rows.length > 0 && (
        <label className="files-said">
          <input
            type="checkbox"
            checked={shape === 'tree'}
            onChange={event => onShape(event.target.checked ? 'tree' : 'flat')}
          />
          Show folders as a tree
        </label>
      )}
    </>
  )
}
