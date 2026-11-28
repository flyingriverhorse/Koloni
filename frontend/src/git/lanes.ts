import type { GitCommitRow } from '../api/types'

/** One commit's row of the graph: its lane, the lanes that come down into it, those that pass by, and its lines down. */
export interface Lanes {
  at: number
  up: number[]
  by: number[]
  down: [from: number, to: number][]
}

/** The first lane free (none past the last taken). */
const free = (lanes: (string | null)[]) => (lanes.includes(null) ? lanes.indexOf(null) : lanes.length)

/**
 * The lanes of commits newest first, as `git log --graph` lays them: a commit in the lane that waits for it (a new
 * one where none does - a branch's tip), its first parent on in that lane, any other parent in a lane of its own -
 * or into the lane that waits for it already, where a branch joins. A history in a line is one lane.
 * A parent drawn already - listed before its child, as git's order by date may list it - gets no line: none could
 * reach it, and one opened for it would run to the bottom (the log is read in topological order: `history.log`).
 */
export function lanesOf(commits: Pick<GitCommitRow, 'sha' | 'parents'>[]): Lanes[] {
  const lanes: (string | null)[] = []
  const drawn = new Set<string>()
  return commits.map(one => {
    drawn.add(one.sha)
    const before = [...lanes]
    const up = before.flatMap((sha, i) => (sha === one.sha ? [i] : []))
    const at = up[0] ?? free(lanes)
    for (const i of up) lanes[i] = null
    const down: [number, number][] = one.parents.flatMap((parent, p) => {
      if (drawn.has(parent)) return []
      let to = lanes.indexOf(parent)
      if (to < 0) {
        to = p === 0 && lanes[at] == null ? at : free(lanes)
        lanes[to] = parent
      }
      return [[at, to]]
    })
    while (lanes.length && lanes.at(-1) === null) lanes.pop()
    const by = before.flatMap((sha, i) => (sha !== null && sha !== one.sha ? [i] : []))
    return { at, up, by, down }
  })
}

/** What a ref is, for its chip's colour: a tag, a remote's branch (`origin/…`), or a local branch. */
export function refKind(ref: string, remotes: string[]): 'tag' | 'remote' | 'local' {
  if (ref.startsWith('tag: ')) return 'tag'
  return remotes.some(remote => ref.startsWith(`${remote}/`)) ? 'remote' : 'local'
}
