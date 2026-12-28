import { AT_WORK } from '../agents/agentStatus'
import type { Agent, FileChange, GitChange, View } from '../api/types'
import { CHANGE_LABEL } from '../changes/changeLabel'
import { isBeside, madeBy } from '../changes/copies'
import { commandStatus } from '../commands/commandStatus'
import { GIT_SAYS, LIVE, didOf } from './changeGroups'
import type { FoldersRead } from './projectFiles'
import type { TreeFile } from './TwoPane'
import { type Item, STATUS_WORDS, clock, keyOf, outside } from './views'

export const PREVIEWS = 'Previews'
// What agents changed in their working copies so far (slice 70), each copy one entry: `copy:` and its agent's id.
export const COPIES = 'Working copies'

/** What a changed file's row says after its name, in a word. */
const TONE = { M: 'changed', D: 'deleted', A: 'new', '?': 'new', R: 'changed' } as const
const Word = ({ tone, children }: { tone: string; children: string }) => (
  <span className={`tree-word tree-word-${tone}`}>{children}</span>
)

/** A changed file's row in the tree, under `place`: what became of it, or how its change stands; by whom and when. */
function changedEntry(key: string, path: string, place: string, change: FileChange, did: string, by: string): TreeFile {
  const live = LIVE.includes(change.status)
  // In the project since its change, and not on disk now: deleted by hand (B-55), as the server read the disk.
  const gone = change.gone
  const said = [CHANGE_LABEL[change.status][0], ...(gone ? ['not on disk now'] : [])]
  return {
    id: key,
    path: place,
    title: [path, ...said, isBeside(change) ? by : `by ${by}`, clock(change.created_at)].join(' · '),
    meta: [did, ...said].join(', '),
    changed: live,
    mark: gone ? (
      'gone'
    ) : change.status === 'proposed' ? (
      <Word tone="waits">waits</Word>
    ) : live ? (
      <Word tone={did}>{did}</Word>
    ) : (
      CHANGE_LABEL[change.status][0]
    ),
  }
}

interface Sources {
  root: { key: string; name: string; path: string }
  read: FoldersRead
  views: Item[]
  fresh: string[]
  /** The agents whose copies are listed. */
  agents: Agent[]
  /** The change each file stands on, by its key; and what git says changed. */
  latest: Map<string, FileChange>
  git: GitChange[]
  who(agentId: string | null): string
  /** A file's path as written, by its key; kept from the first time it is met. */
  nameIn(key: string, path: string): string
}

/** What is no file of the project's: the servers that run (Previews), and the copies at work. */
function besideRows({ views, fresh, agents, who }: Sources): TreeFile[] {
  const servers = views
    .filter(v => v.kind === 'server')
    .map(v => ({
      id: `preview:${v.id}`,
      path: `${PREVIEWS}/${v.path}`,
      title: `${v.command.command} · ${commandStatus(v.command).label} · by ${who(v.command.agent_id)}`,
      meta: commandStatus(v.command).label,
      dot: fresh.includes(v.id),
    }))
  const copies = agents
    .filter(a => a.copy?.state === 'own' && AT_WORK.has(a.status))
    .map(a => ({
      id: `copy:${a.id}`,
      path: `${COPIES}/${who(a.id)}'s copy`,
      title: `What ${who(a.id)} changed in its working copy so far`,
      meta: 'working copy',
    }))
  return [...servers, ...copies]
}

/** The folders read, each entry under its folder: a file by its key, a folder by its path under the root. */
const readRows = ({ root, read, nameIn }: Sources): TreeFile[] =>
  Object.entries(read).flatMap(([folder, { list }]) =>
    (list ?? []).map(({ name, kind, secret }) => {
      const path = folder ? `${folder}/${name}` : name
      const isFolder = kind === 'dir'
      const id = isFolder ? `${root.key}/${path}` : keyOf(path)
      if (!isFolder) nameIn(id, path)
      return { id, path: `${root.name}/${path}`, folder: isFolder, title: path, meta: secret ? 'secret' : '' }
    }),
  )

/** What git says changed - in a folder not read yet too, which is dotted then, and one gone from disk. */
const gitRows = ({ root, git, nameIn }: Sources): TreeFile[] =>
  git.map(({ path: written, status }) => {
    const id = keyOf(written)
    const path = nameIn(id, written)
    const mark = <Word tone={TONE[status]}>{TONE[status]}</Word>
    const said = GIT_SAYS[status]
    return { id, path: `${root.name}/${path}`, title: `${path} · ${said}`, meta: said, changed: true, mark }
  })

/** All files: the Previews, the copies at work, the project's folders read, the files shown and changed - new ones dotted. */
export function fileTree(from: Sources): TreeFile[] {
  const { root, views, fresh, latest, git, who, nameIn } = from
  const inGit = new Map(git.map(one => [keyOf(one.path), one.status]))
  const inTree = (path: string) => (outside(path) ? path : `${root.name}/${path}`)
  const top = { id: root.key, path: root.name, folder: true, title: root.path, meta: '' }
  const rows = [...besideRows(from), top, ...readRows(from), ...gitRows(from)]
  const entries = new Map<string, TreeFile>(rows.map(row => [row.id, row]))
  const files = views.filter((v): v is View => v.kind !== 'server')
  for (const v of files) {
    const key = keyOf(v.path)
    const path = nameIn(key, v.path)
    if (!entries.has(key)) entries.set(key, { id: key, path: inTree(path), title: path, meta: STATUS_WORDS[v.status] })
  }
  for (const [key, change] of latest) {
    const path = nameIn(key, change.path)
    const by = madeBy(change, who(change.agent_id))
    entries.set(key, changedEntry(key, path, inTree(path), change, didOf(change, inGit.get(key)), by))
  }
  for (const v of files) if (fresh.includes(v.id)) entries.get(keyOf(v.path))!.dot = true
  return [...entries.values()]
}
