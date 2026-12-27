import { titleOf } from '../agents/agentStatus'
import { ArrowsIn, ArrowsOut, DotsSixVertical, X } from '@phosphor-icons/react'
import { type CSSProperties, type KeyboardEvent, useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import type { Agent, FileChange, GitChange, ProjectEntry, View } from '../api/types'
import type { ChangeAction } from '../changes/ChangeActions'
import { CHANGE_LABEL } from '../changes/changeLabel'
import { isBeside, madeBy } from '../changes/copies'
import { AT_WORK } from '../agents/agentStatus'
import { commandStatus } from '../commands/commandStatus'
import { useMove } from '../shell/move'
import { useApp } from '../state/store'
import { CopyChanges } from './CopyChanges'
import { FileButtons } from './FileButtons'
import { Opened } from './Opened'
import { Preview } from './Preview'
import { CLOSED, LIVE, changeRows, changeTree, changesCount, changesSaid, standsOn } from './changeGroups'
import { TwoPane, type TreeFile, keep, stored } from './TwoPane'
import { FOLDER, type Item, LETTER, PREVIEW_OF, STATUS_WORDS, clock, fileName, keyOf, onBranch, outside } from './views'

interface Props {
  project: { id: string; root_path: string }
  /** K-dallar: a branch's full name - the window shows that branch read only, from git (Look in the git map). */
  branch?: string | null
  /** The conversation's changes in the project: each file's latest is the one it shows. */
  changes: FileChange[]
  /** What agents wrote or showed, and the servers they keep running (Previews). */
  views: Item[]
  /** The views not opened yet: a dot each. */
  fresh: string[]
  agents: Agent[]
  open: boolean
  /** The file it was asked to open, and how many times it was asked. */
  at: { key: string | null; n: number }
  /** As tall as the open chat, as a share of the canvas. */
  height: number
  expanded: boolean
  onExpand(): void
  onClose(): void
  /** These views were opened: no longer new. */
  onSeen(ids: string[]): void
  onDecide(changeId: string, action: ChangeAction): Promise<void>
  /** A press or a key in it: it is in use. */
  onTouch?(): void
}

/** Which list the Workspace's left pane shows: the project's files, or only what changed (K-degisenler). */
// shortcut: remembered per browser, not per project (the folders are per project); key it by the project if users miss that.
const LIST_KEY = 'koloni-files-list'
const LISTS = ['files', 'changes'] as const
type List = (typeof LISTS)[number]
/**
 * The Changes tab's files by name with their folder after it, or ("Show folders as a tree") in their folders - and which
 * of its groups and folders the user opened or shut (all open at first, but Closed).
 */
const SHAPE_KEY = 'koloni-changes-shape'
const OPEN_KEY = 'koloni-changes-open'
const SHAPES = ['flat', 'tree'] as const
type Shape = (typeof SHAPES)[number]
const PREVIEWS = 'Previews'
// What agents changed in their working copies so far (slice 70), each copy one entry: `copy:` and its agent's id.
const COPIES = 'Working copies'
const NONE: never[] = []

/** A changed file's row in the tree, under `place`: M / A / D (a dot while it waits), Gone, or how its change stands; by whom and when. */
function changedEntry(key: string, path: string, place: string, change: FileChange, by: string): TreeFile {
  const [letter, tone, words] = LETTER[change.kind]
  const live = LIVE.includes(change.status)
  // In the project since its change, and not on disk now: deleted by hand (B-55), as the server read the disk.
  const gone = change.gone
  const said = [CHANGE_LABEL[change.status][0], ...(gone ? ['not on disk now'] : [])]
  return {
    id: key,
    path: place,
    title: [path, ...said, isBeside(change) ? by : `by ${by}`, clock(change.created_at)].join(' · '),
    meta: [words, ...said].join(', '),
    changed: live,
    mark: gone ? (
      'Gone'
    ) : live ? (
      <>
        <span className={tone}>{letter}</span>
        {change.status === 'proposed' && <span className="tree-wait" />}
      </>
    ) : (
      CHANGE_LABEL[change.status][0]
    ),
  }
}

/** The window's class and its place: wide when expanded, else as tall as `height` of the canvas and where it was moved to. */
const frameOf = (expanded: boolean, moved: boolean, height: number, spot: CSSProperties) => ({
  className: `view-panel${expanded ? ' view-panel-wide' : ''}${moved ? ' moved' : ''}`,
  // (As tall as this share of the canvas less the row it stands on, beside the closed chat: base.css.)
  style: expanded ? undefined : { ['--h' as string]: `${height * 100}%`, ...(moved ? spot : {}) },
})

/**
 * The Workspace window (slice 42c; named so in 42d), beside the chat as the view window was (slice 39): the project's
 * own tree as VS Code has it, its folders read as they open, what this conversation changed marked
 * on it (M / A / D, a dot while it waits for you) and the servers agents keep running above it.
 * A file opened shows its latest change, or its preview - a page or a drawing in a sandboxed frame
 * of an origin of its own whose script runs only once asked for - or its code, read only. Dragged
 * by its header anywhere on the canvas (slice 38e); kept on the page while closed, as an empty box.
 * On a `branch` (K-dallar) it shows that branch from git, read only: its tree, a file's code, and as Changes what
 * it changed since it left the project's branch - nothing of this conversation's, nothing checked out.
 */
export function FilesWindow({
  project,
  branch = null,
  changes: ours,
  views: shown,
  fresh,
  agents,
  open,
  at: asked,
  height,
  expanded,
  onExpand,
  onClose,
  onSeen,
  onDecide,
  onTouch,
}: Props) {
  const changes = branch ? NONE : ours
  const views = branch ? NONE : shown
  const rootName = project.root_path.split(/[\\/]/).filter(Boolean).at(-1) ?? 'project'
  const rootKey = `/${rootName}`
  const [tabs, setTabs] = useState<string[]>([])
  const [chosen, setChosen] = useState<string | null>(null)
  // The pages whose script the user chose to run: they run, written again or not, until the app is left.
  const [running, setRunning] = useState<ReadonlySet<string>>(new Set())
  // K-39-betik: "Always run in this chat" - its pages run their scripts without asking.
  const always = useApp(s => s.conv?.conversation.page_scripts ?? false)
  // (Changes: the chat's merges say how its copies stand; your messages, where each change came from.)
  const merges = useApp(s => s.conv?.merges ?? NONE)
  const messages = useApp(s => s.conv?.messages ?? NONE)
  // B-165: the file the chat's last `show` put before the user, as its result names it - on record, so over a reload too.
  const lastShown = useApp(
    s =>
      /^shown: (.+) is in the view/.exec(
        s.conv?.toolCalls.filter(c => c.name === 'show' && c.status === 'succeeded').at(-1)?.result ?? '',
      )?.[1] ?? null,
  )
  const folderKey = `koloni-files-folders-${project.id}`
  const [folders, setFolders] = useState<Record<string, boolean>>(() =>
    stored(folderKey, {}, read => typeof read === 'object' && read !== null && !Array.isArray(read)),
  )
  const [list, setList] = useState<List>(() => stored(LIST_KEY, 'files', read => LISTS.includes(read as List)))
  function chooseList(next: List) {
    setList(next)
    keep(LIST_KEY, next)
  }
  const [shape, setShape] = useState<Shape>(() => stored(SHAPE_KEY, 'flat', read => SHAPES.includes(read as Shape)))
  function chooseShape(next: Shape) {
    setShape(next)
    keep(SHAPE_KEY, next)
  }
  // The groups and folders of Changes the user opened or shut, by their key - this browser's, whatever the project.
  const [changesOpen, setChangesOpen] = useState<Record<string, boolean>>(() =>
    stored(OPEN_KEY, {}, read => typeof read === 'object' && read !== null && !Array.isArray(read)),
  )
  const box = useRef<HTMLElement>(null)
  const tabList = useRef<HTMLDivElement>(null)
  const move = useMove('koloni-view-spot', box)
  const moved = move.moved && !expanded
  const who = (id: string | null) => {
    const agent = agents.find(a => a.id === id)
    return agent ? titleOf(agent.name || agent.role_name) : 'an agent'
  }

  function show(key: string) {
    setTabs(was => (was.includes(key) ? was : [...was, key]))
    setChosen(key)
  }
  const [took, setTook] = useState(0)
  // The file asked for on its preview, and by which ask: asked again, it opens on it again.
  const [previewAsk, setPreviewAsk] = useState<{ key: string; n: number } | null>(null)
  const [reveal, setReveal] = useState<{ key: string; n: number } | undefined>()

  // Each file once: the change it stands on (no versions, slice 42c §3) - in Files one in a copy too; in Changes not.
  const latest = standsOn(changes, true)
  const record = standsOn(changes)
  const servers = views.filter(v => v.kind === 'server')
  const files = views.filter((v): v is View => v.kind !== 'server')
  const viewOf = (key: string) => files.find(v => keyOf(v.path) === key)
  const inTree = (path: string) => (outside(path) ? path : `${rootName}/${path}`)
  // Each file's path as written, by its key (which may be folded to one case: `keyOf`).
  const named = new Map<string, string>()
  function nameIn(key: string, path: string) {
    if (!named.has(key)) named.set(key, path.replaceAll('\\', '/'))
    return named.get(key) as string
  }
  // The folders read so far, by their path in the project ('' the root), and when: read again as
  // changes come and are decided, and as it opens - each kept on screen till its new answer comes.
  // B-338: and as the user comes back to the page (a file added outside KOLONİ), at most every 2 s.
  const [back, setBack] = useState(0)
  useEffect(() => {
    if (!open) return
    let last = Date.now()
    const again = () => {
      if (document.visibilityState !== 'visible' || Date.now() - last < 2000) return
      last = Date.now()
      setBack(n => n + 1)
    }
    window.addEventListener('focus', again)
    document.addEventListener('visibilitychange', again)
    return () => {
      window.removeEventListener('focus', again)
      document.removeEventListener('visibilitychange', again)
    }
  }, [open])
  const stamp = `${open} ${back} ${changes.map(c => c.id + c.status).join(' ')}`
  const [read, setRead] = useState<Record<string, { at: string; list: ProjectEntry[] | null }>>({})
  const asking = useRef(new Set<string>())
  // What git says is changed (K-degisenler), asked as the folders are - once a stamp, kept on screen till the new
  // answer comes; null where the project shows no git, or git did not answer (`failed`). The latest question's answer is the one kept.
  const [gitList, setGitList] = useState<{ at: string; list: GitChange[] | null; failed?: boolean }>()
  const gitAsk = useRef(0)
  useEffect(() => {
    if (!open) return
    const n = ++gitAsk.current
    api
      .get<GitChange[] | null>(`/projects/${project.id}/changes${branch ? `?ref=${encodeURIComponent(branch)}` : ''}`)
      .then(
        found => n === gitAsk.current && setGitList({ at: stamp, list: Array.isArray(found) ? found : null }),
        () => n === gitAsk.current && setGitList({ at: stamp, list: null, failed: true }),
      )
  }, [open, stamp, project.id, branch])
  const inGit = new Map((gitList?.list ?? []).map(c => [keyOf(c.path), c.status]))

  /** The folders read so far, each entry under its folder: a file by its key, a folder by its path under the root. */
  const readInto = (entries: Map<string, TreeFile>) => {
    for (const [folder, { list }] of Object.entries(read))
      for (const entry of list ?? []) {
        const path = folder ? `${folder}/${entry.name}` : entry.name
        const id = entry.kind === 'dir' ? `${rootKey}/${path}` : keyOf(path)
        if (entry.kind !== 'dir') nameIn(id, path)
        entries.set(id, { id, path: inTree(path), folder: entry.kind === 'dir', title: path, meta: '' })
      }
  }
  /** The Files tab's tree: the Previews, the copies at work, the project's folders read, the files shown and changed - new ones dotted. */
  const treeOf = () => {
    const entries = new Map<string, TreeFile>()
    for (const v of servers)
      entries.set(`preview:${v.id}`, {
        id: `preview:${v.id}`,
        path: `${PREVIEWS}/${v.path}`,
        title: `${v.command.command} · ${commandStatus(v.command).label} · by ${who(v.command.agent_id)}`,
        meta: commandStatus(v.command).label,
        dot: fresh.includes(v.id),
      })
    for (const a of agents.filter(a => !branch && a.copy?.state === 'own' && AT_WORK.has(a.status)))
      entries.set(`copy:${a.id}`, {
        id: `copy:${a.id}`,
        path: `${COPIES}/${who(a.id)}'s copy`,
        title: `What ${who(a.id)} changed in its working copy so far`,
        meta: 'working copy',
      })
    entries.set(rootKey, { id: rootKey, path: rootName, folder: true, title: project.root_path, meta: '' })
    readInto(entries)
    for (const v of files) {
      const key = keyOf(v.path)
      const path = nameIn(key, v.path)
      if (!entries.has(key))
        entries.set(key, { id: key, path: inTree(path), title: path, meta: STATUS_WORDS[v.status] })
    }
    for (const [key, change] of latest) {
      const path = nameIn(key, change.path)
      entries.set(key, changedEntry(key, path, inTree(path), change, madeBy(change, who(change.agent_id))))
    }
    for (const [key, entry] of entries) {
      const view = viewOf(key)
      if (view && fresh.includes(view.id)) entry.dot = true
    }
    return entries
  }
  const entries = treeOf()
  /** The Changes tab (K-degisenler; sample A, 7 Nov): this chat's record and what git says changed, by what you have to do. */
  const changesTab = () => {
    const changeList = changeRows({ changes, git: gitList?.list, agents, merges, messages, name: who, branch })
    for (const row of changeList) if (!row.key.startsWith('copy:')) nameIn(row.key, row.path)
    const asTree = list === 'changes' && shape === 'tree'
    return { changeList, changedRows: changeTree(changeList, asTree) }
  }
  const { changeList, changedRows } = changesTab()
  function onListKey(event: KeyboardEvent<HTMLDivElement>) {
    const at = LISTS.indexOf(list)
    const to = ({ ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: LISTS.length - 1 } as Record<string, number>)[
      event.key
    ]
    if (to === undefined) return
    event.preventDefault()
    const next = LISTS[(to + LISTS.length) % LISTS.length]
    chooseList(next)
    event.currentTarget.querySelector<HTMLElement>(`[data-list="${next}"]`)?.focus()
  }

  // Open: what the user left open; till then the root, the Previews, and the folders of a changed file.
  const changedFolders = new Set(
    [...entries.values()]
      .filter(e => e.changed)
      .flatMap(e =>
        e.path
          .split('/')
          .slice(0, -1)
          .map((_, n, parts) => `/${parts.slice(0, n + 1).join('/')}`),
      ),
  )
  const atFirst = (key: string) =>
    key === rootKey || key === `/${PREVIEWS}` || key === `/${COPIES}` || changedFolders.has(key)
  const isOpen = (key: string) => folders[key] ?? atFirst(key)
  function onFolder(key: string, opened: boolean) {
    setFolders(was => {
      if ((was[key] ?? atFirst(key)) === opened) return was
      const next = { ...was, [key]: opened }
      keep(folderKey, next)
      return next
    })
  }
  function isChangesOpen(key: string) {
    return changesOpen[key] ?? key !== `/${CLOSED}`
  }
  function onChangesFolder(key: string, opened: boolean) {
    setChangesOpen(was => {
      if ((was[key] ?? key !== `/${CLOSED}`) === opened) return was
      // (what is no longer in the list is let go)
      const next = Object.fromEntries(
        Object.entries({ ...was, [key]: opened }).filter(([at]) =>
          changedRows.some(row => `/${row.path}/`.startsWith(`${at}/`)),
        ),
      )
      keep(OPEN_KEY, next)
      return next
    })
  }
  // What the left pane lists: the project's files, or what changed - each with which of its folders are open.
  const pane =
    list === 'changes'
      ? { files: changedRows, label: 'Changes', isOpen: isChangesOpen, onFolder: onChangesFolder, on: record }
      : { files: [...entries.values()], label: 'Files', isOpen, onFolder, on: latest }
  // Each open folder of the project is read, one level, once a stamp.
  const foldersToRead = () =>
    (open
      ? [rootKey, ...[...entries.values()].filter(e => e.folder).map(e => e.id)]
          .filter(key => isOpen(key) && (key === rootKey || key.startsWith(`${rootKey}/`)))
          .map(key => key.slice(rootKey.length + 1))
          .filter(folder => read[folder]?.at !== stamp)
      : []
    ).join('\n')
  const want = foldersToRead()
  useEffect(() => {
    for (const folder of want ? want.split('\n') : []) {
      const ask = `${stamp}\n${folder}`
      if (asking.current.has(ask)) continue
      asking.current.add(ask)
      const done = (list: ProjectEntry[] | null) => {
        asking.current.delete(ask)
        setRead(was => ({ ...was, [folder]: { at: stamp, list } }))
      }
      // (a folder that is not there - one a change will make, or took away - is empty)
      api
        .get<ProjectEntry[]>(`/projects/${project.id}/files?path=${encodeURIComponent(folder)}${onBranch(branch)}`)
        .then(
          list => done(Array.isArray(list) ? list : null),
          () => done(null),
        )
    }
  }, [want, stamp, project.id, branch])

  // The files whose change waits for you, by path: "Next waiting" goes through them.
  const waiting = [...latest]
    .filter(([, c]) => c.status === 'proposed')
    .map(([key]) => key)
    .sort((a, b) => a.localeCompare(b))
  const next = () => show(waiting[(waiting.indexOf(chosen ?? '') + 1) % waiting.length])
  /**
   * A folder asked for (K-shared-bagli: the shared folder, from the canvas's column): it and the folders over it, open -
   * the project's own too - and it chosen in the tree, in view (B-163). Its parts, none where a file was asked for.
   */
  const revealAsked = () => {
    setTook(asked.n)
    const parts = asked.key?.startsWith(FOLDER) ? asked.key.slice(FOLDER.length).split('/') : []
    if (parts.length) {
      onFolder(rootKey, true)
      setReveal({ key: `${rootKey}/${parts.join('/')}`, n: asked.n })
    }
    for (const n of parts.keys()) onFolder(`${rootKey}/${parts.slice(0, n + 1).join('/')}`, true)
    return parts
  }
  /** Its button, with nothing open: what waits, else what is new. */
  const firstOf = () => {
    const fresher = views.find(v => fresh.includes(v.id))
    // (Else, as it first opens - after a reload too - what was last shown, while it is there: B-165. Its tab closed
    // later, it is not opened again.)
    const shownLast =
      took === 0 && lastShown !== null && files.find(v => keyOf(v.path) === keyOf(lastShown) && (v.sha || v.too_large))
    return (
      waiting[0] ??
      (fresher && (fresher.kind === 'server' ? `preview:${fresher.id}` : keyOf(fresher.path))) ??
      (shownLast ? keyOf(shownLast.path) : null)
    )
  }
  const takeAsk = () => {
    const parts = revealAsked()
    const previewing = asked.key?.startsWith(PREVIEW_OF) ? keyOf(asked.key.slice(PREVIEW_OF.length)) : null
    setPreviewAsk(previewing ? { key: previewing, n: asked.n } : null)
    const key = previewing ?? asked.key ?? (chosen ? null : firstOf())
    if (key && !parts.length) show(key)
  }
  // Asked from outside - "View diff", a change that waits: that file, on a tab; its button, with nothing
  // open: what waits, else what is new.
  if (asked.n !== took) takeAsk()

  // What is shown is seen.
  const server = servers.find(v => `preview:${v.id}` === chosen)
  const seenNow = () => {
    const shownView = chosen ? (server ?? viewOf(chosen)) : undefined
    return open && shownView && fresh.includes(shownView.id) ? shownView.id : null
  }
  const seen = seenNow()
  useEffect(() => {
    if (seen) onSeen([seen])
  }, [seen, onSeen])

  function onKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.key !== 'Escape') return
    event.stopPropagation()
    onClose()
  }
  function closeTab(key: string) {
    const left = tabs.filter(other => other !== key)
    setTabs(left)
    if (chosen === key) setChosen(left.at(-1) ?? null)
    // (the focus stays among the tabs: on the one shown now)
    requestAnimationFrame(() => tabList.current?.querySelector<HTMLElement>('[aria-selected="true"]')?.focus())
  }
  const nameOf = (key: string) =>
    key.startsWith('copy:')
      ? `${who(key.slice(5))}'s copy`
      : key.startsWith('preview:')
        ? (servers.find(v => `preview:${v.id}` === key)?.path ?? key)
        : fileName(named.get(key) ?? key)
  // B-165: two tabs of one name ("index.html" at the root and in game/) - the one in a folder says its folder.
  // shortcut: only its own folder is said, so files in folders of one name (a/game, b/game) still read alike; say more of the path if met.
  const tabName = (key: string) => {
    const [name, path] = [nameOf(key), named.get(key) ?? key]
    return path.includes('/') && tabs.some(other => other !== key && nameOf(other) === name)
      ? path.split('/').slice(-2).join('/')
      : name
  }
  // Show in folder and Open (0.1.12): on a row of a file of the project's own - not a branch's, a copy's or a server's.
  const rowTools = (file: TreeFile, current: boolean) => {
    const path = named.get(file.id)
    return (
      !branch &&
      path &&
      !outside(path) &&
      !/^(copy|preview):/.test(file.id) && (
        <FileButtons projectId={project.id} path={path} tabIndex={current ? 0 : -1} />
      )
    )
  }
  const change = chosen ? pane.on.get(chosen) : undefined
  const view = chosen ? viewOf(chosen) : undefined
  const frame = frameOf(expanded, moved, height, move.style)

  /** Its header: the grip it is moved by, the open files' tabs, Expand or Shrink, and Close. */
  const top = () => (
    <div className="view-top" {...(expanded ? {} : move.header)}>
      {!expanded && (
        <span
          className="move-grip"
          aria-label="Move workspace"
          title="Move workspace: drag, or the arrow keys; a double click or Enter puts it back"
          {...move.handle}
        >
          <DotsSixVertical size={14} />
        </span>
      )}
      <div ref={tabList} className="view-tabs" role="tablist" aria-label="Open files">
        {/* A tab's × is for the mouse; from the keyboard Delete closes it (a tablist holds tabs only). */}
        {tabs.map(key => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={key === chosen}
            aria-keyshortcuts="Delete"
            className="view-tab"
            title={`${named.get(key) ?? key} - Delete closes the tab (the file stays in the tree)`}
            onClick={() => setChosen(key)}
            onKeyDown={event => event.key === 'Delete' && closeTab(key)}
          >
            {tabName(key)}
            <span
              className="view-tab-close"
              aria-hidden
              onClick={event => {
                event.stopPropagation()
                closeTab(key)
              }}
            >
              <X size={10} />
            </span>
          </button>
        ))}
      </div>
      {/* At the right end, as a window's are (the user's, 6 Nov): Expand or Shrink, then Close last. */}
      <button
        type="button"
        className="icon-btn"
        aria-label={expanded ? 'Shrink workspace' : 'Expand workspace'}
        title={expanded ? 'Shrink workspace' : 'Expand workspace'}
        onClick={onExpand}
      >
        {expanded ? <ArrowsIn size={14} /> : <ArrowsOut size={14} />}
      </button>
      <button
        type="button"
        className="icon-btn"
        aria-label="Close workspace"
        title="Close workspace (Esc)"
        onClick={onClose}
      >
        <X size={14} />
      </button>
    </div>
  )

  /** Over the left pane: Files or Changes. */
  const listTabs = () => (
    <div className="two-pane-tabs" role="tablist" aria-label="Show" onKeyDown={onListKey}>
      {LISTS.map(id => (
        <button
          key={id}
          type="button"
          role="tab"
          data-list={id}
          aria-selected={list === id}
          tabIndex={list === id ? 0 : -1}
          className="two-pane-title"
          onClick={() => chooseList(id)}
        >
          {/* (no count till git answered the first time: what it lists is not known yet) */}
          {id === 'files' ? 'Files' : gitList ? `Changes · ${changesCount(changeList, gitList.list)}` : 'Changes'}
        </button>
      ))}
    </div>
  )

  /** At the left pane's head: the branch read, what Changes lists and how, and the files that wait. */
  const paneHead = () => (
    <>
      {branch && (
        <p className="files-waiting" role="status">
          <span>
            <b className="mono">{branch.replace(/^refs\/(heads|remotes)\//, '')}</b> · read only
            {list === 'changes' && ', against your branch'}
          </span>
          <button type="button" className="link-btn" onClick={() => useApp.getState().openFiles()}>
            Back to the project
          </button>
        </p>
      )}
      {list === 'changes' && (
        <>
          <p className="files-waiting muted" role="status">
            {changesSaid(gitList?.at === stamp ? gitList : undefined, changeList.length, rootName, branch)}
          </p>
          <label className="files-waiting">
            <input
              type="checkbox"
              checked={shape === 'tree'}
              onChange={event => chooseShape(event.target.checked ? 'tree' : 'flat')}
            />
            Show folders as a tree
          </label>
        </>
      )}
      {waiting.length > 0 && (
        <p className="files-waiting">
          {/* (files whose change waits: the button counts what waits in the conversation, as the Board does) */}
          <span>{waiting.length === 1 ? '1 file waits' : `${waiting.length} files wait`}</span>
          <button type="button" className="link-btn" onClick={next}>
            Next waiting <span aria-hidden>▸</span>
          </button>
        </p>
      )}
    </>
  )

  /**
   * B-187: the page the chat last put before the user opens as it was shown, not on its diff - but a change
   * of it that waits for you opens on its diff. So does an output asked for from the canvas (K-belge-ciktilari).
   */
  const asShown = (key: string) =>
    ((lastShown !== null && keyOf(lastShown) === key) || previewAsk?.key === key) && change?.status !== 'proposed'

  /** The file chosen, opened. */
  const opened = (chosen: string) => (
    <Opened
      // (anew when a change comes to it: a changed file opens on its diff)
      key={`${chosen} ${Boolean(change)} ${inGit.get(chosen) ?? ''} ${list} ${previewAsk?.key === chosen ? previewAsk.n : ''}`}
      path={named.get(chosen) ?? chosen}
      change={change}
      inGit={inGit.get(chosen)}
      // (as VS Code: Explorer opens the code, Source Control the diff)
      asChanged={list === 'changes'}
      gitStamp={gitList?.at ?? ''}
      view={view}
      shown={asShown(chosen)}
      projectId={project.id}
      branch={branch}
      who={change ? madeBy(change, who(change.agent_id)) : view ? who(view.agent_id) : null}
      // (Always: only a page of this chat's own - not one of the project's it never made.)
      live={running.has(chosen) || (always && view !== undefined)}
      always={always && view !== undefined}
      onRun={on => setRunning(new Set(on ? [...running, chosen] : [...running].filter(key => key !== chosen)))}
      onDecide={action => (change ? onDecide(change.id, action) : Promise.resolve())}
    />
  )

  /** The right pane: a server's page, a copy's changes, the file chosen, or what to do. */
  const right = () => (
    <>
      {server && <Preview key={server.id} command={server.command} who={who(server.command.agent_id)} />}
      {chosen?.startsWith('copy:') && (
        <CopyChanges
          agentId={chosen.slice(5)}
          stamp={agents.find(a => a.id === chosen.slice(5))?.last_event_at ?? ''}
          group={changeList.find(row => row.key === chosen)?.group}
        />
      )}
      {!server && chosen && !chosen.startsWith('copy:') && opened(chosen)}
      {!chosen && <p className="view-empty muted">Pick a file in the tree.</p>}
    </>
  )

  /** Open: its header, and its two panes. */
  const body = () => (
    <>
      {top()}
      <TwoPane
        name="files"
        title={listTabs()}
        label={pane.label}
        files={pane.files}
        selected={chosen ?? undefined}
        reveal={reveal}
        onOpen={show}
        isOpen={pane.isOpen}
        onFolder={pane.onFolder}
        head={paneHead()}
        rowTools={rowTools}
      >
        {right()}
      </TwoPane>
    </>
  )

  return (
    <section
      ref={box}
      id="files-window"
      className={frame.className}
      aria-label="Workspace"
      hidden={!open}
      style={frame.style}
      onKeyDown={onKeyDown}
      onPointerDownCapture={onTouch}
      onKeyDownCapture={onTouch}
    >
      {open && body()}
    </section>
  )
}
