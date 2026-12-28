import { useEffect, useState } from 'react'
import { titleOf } from '../agents/agentStatus'
import type { Agent, FileChange, View } from '../api/types'
import type { ChangeAction } from '../changes/ChangeActions'
import { madeBy } from '../changes/copies'
import { type PickedLines, useApp } from '../state/store'
import { CopyChanges, CopyFile } from './CopyChanges'
import { FileButtons } from './FileButtons'
import { FileList, LISTS, type List, SHAPES, type Shape, foundRows } from './FileList'
import { Preview } from './Preview'
import { TwoPane, type TreeFile, keep, stored } from './TwoPane'
import { Viewer } from './Viewer'
import { type Changed, WhatChanged } from './WhatChanged'
import type { FilesAt } from './WorkArea'
import { CLOSED, LIVE, PLACE, changeRows, changeTree, standsOn } from './changeGroups'
import { COPIES, PREVIEWS, fileTree } from './fileTree'
import { type FoldersRead, useFolders, useFound, useGitList, useStamp } from './projectFiles'
import { CANVAS, SPACE, copyOf } from './tabs'
import { FOLDER, type Item, PREVIEW_OF, keyOf, outside, shownIn } from './views'

interface Props {
  project: { id: string; root_path: string }
  /** K-dallar: a branch's full name - that branch is shown read only, from git (Look in the git map). */
  branch?: string | null
  /** The conversation's changes in the project: each file's latest is the one it shows. */
  changes: FileChange[]
  /** What agents wrote or showed, and the servers they keep running (Previews). */
  views: Item[]
  /** The views not opened yet: a dot each. */
  fresh: string[]
  agents: Agent[]
  /** The tab shown (tabs.ts): the Workspace, or a file's. */
  at: string
  /** What was last asked for from outside, and how many times: a folder to bring into view, a file on its preview or at lines. */
  asked: { key: string | null; n: number; lines?: PickedLines }
  /** Where its list of files stands. */
  files: FilesAt
  /** These views were opened: no longer new. */
  onSeen(ids: string[]): void
  onDecide(changeId: string, action: ChangeAction): Promise<void>
}

// shortcut: remembered per browser, not per project (the folders are per project); key it by the project if users miss that.
const LIST_KEY = 'koloni-files-list'
const SHAPE_KEY = 'koloni-changes-shape'
/** Which of Changed's groups and folders the user opened or shut (all open at first, but Closed). */
const OPEN_KEY = 'koloni-changes-open'
const NONE: never[] = []

const isRecord = (read: unknown) => typeof read === 'object' && read !== null && !Array.isArray(read)
const rootOf = (path: string) => path.split(/[\\/]/).filter(Boolean).at(-1) ?? 'project'
/** The key of the file on the tab shown; null on the Workspace and the Canvas. */
const fileOn = (at: string) => (at === SPACE || at === CANVAS ? null : keyOf(at))
/** A folder asked for, one name after the other; and whether it is `chosen` that was asked for on its preview. */
const foldersTo = (asked: string | null) => (asked?.startsWith(FOLDER) ? asked.slice(FOLDER.length).split('/') : null)
const onPreview = (asked: string | null, chosen: string | null) =>
  Boolean(asked?.startsWith(PREVIEW_OF)) && keyOf(asked!.slice(PREVIEW_OF.length)) === chosen
/** The lines asked for with the file shown. */
const linesOn = ({ key, lines, n }: Props['asked'], chosen: string | null) =>
  lines && key !== null && keyOf(key) === chosen ? { ...lines, n } : null

/** The folders over some files of the tree, by their keys. */
const foldersOver = (files: TreeFile[]) =>
  files.flatMap(({ path }) => {
    const parts = path.split('/').filter(Boolean)
    return parts.slice(0, -1).map((_, n) => `/${parts.slice(0, n + 1).join('/')}`)
  })

/** On a branch looked at (K-dallar): which one, and the way back. */
const BranchNote = ({ branch }: { branch: string | null }) =>
  branch && (
    <p className="files-waiting" role="status">
      <span>
        <b className="mono">{branch.replace(/^refs\/(heads|remotes)\//, '')}</b>, read only
      </span>
      <button type="button" className="link-btn" onClick={() => useApp.getState().openFiles()}>
        Back to the project
      </button>
    </p>
  )

/** A choice kept in this browser. */
function useKept<T>(key: string, fallback: T, valid: (read: unknown) => boolean): [T, (next: (was: T) => T) => void] {
  const [value, setValue] = useState<T>(() => stored(key, fallback, valid))
  return [
    value,
    next =>
      setValue(was => {
        const now = next(was)
        if (now !== was) keep(key, now)
        return now
      }),
  ]
}

/**
 * The Workspace, or the file on the tab shown (WorkArea), beside the chat. The list: the project's own tree, its folders
 * read as they open, what changed said on it, the servers agents keep running above it - or what changed alone. Beside
 * it all that changed (WhatChanged), or the file (Viewer), an agent's copy, a server's page. On the Canvas it draws and
 * reads nothing: the pages set running go on when it is back. On a `branch` (K-dallar) it shows that branch from git,
 * read only: its tree, a file's lines, what it changed since it left the project's branch - nothing of this
 * conversation's, nothing checked out.
 */
export function Workspace({
  project,
  branch = null,
  changes: ours,
  views: shown,
  fresh,
  agents,
  at,
  asked,
  files: listAt,
  onSeen,
  onDecide,
}: Props) {
  // (a branch looked at has nothing of this conversation's)
  const [changes, views, working] = branch ? [NONE, NONE, NONE] : [ours, shown, agents]
  const rootName = rootOf(project.root_path)
  const rootKey = `/${rootName}`
  const open = at !== CANVAS
  const chosen = fileOn(at)
  // The pages whose script the user chose to run: they run, written again or not, until the app is left.
  const [running, setRunning] = useState<ReadonlySet<string>>(new Set())
  // K-39-betik: "Always run in this chat" - its pages run their scripts without asking.
  const always = useApp(s => s.conv?.conversation.page_scripts ?? false)
  // (Changed: the chat's merges say how its copies stand; your messages, where each change came from.)
  const merges = useApp(s => s.conv?.merges ?? NONE)
  const messages = useApp(s => s.conv?.messages ?? NONE)
  // B-165: the file the chat's last `show` put before the user, as its result names it - on record, so over a reload too.
  const lastShown = useApp(s => shownIn(s.conv).at(-1) ?? null)
  const [folders, setFolders] = useKept<Record<string, boolean>>(`koloni-files-folders-${project.id}`, {}, isRecord)
  const [list, setList] = useKept<List>(LIST_KEY, 'files', read => LISTS.includes(read as List))
  const [shape, setShape] = useKept<Shape>(SHAPE_KEY, 'flat', read => SHAPES.includes(read as Shape))
  const [changesOpen, setChangesOpen] = useKept<Record<string, boolean>>(OPEN_KEY, {}, isRecord)
  // The files folded or opened in What changed, and the words looked for: till another chat or project is opened.
  const [folds, setFolds] = useState<Record<string, boolean>>({})
  const [words, setWords] = useState('')
  const who = (id: string | null) => {
    const agent = agents.find(a => a.id === id)
    return agent ? titleOf(agent.name || agent.role_name) : 'an agent'
  }

  // Each file once: the change it stands on (no versions, slice 42c §3) - `latest`: one in a copy too.
  const latest = standsOn(changes, true)
  const record = standsOn(changes)
  // Each file's path as written, by its key (which may be folded to one case: `keyOf`).
  const named = new Map<string, string>()
  function nameIn(key: string, path: string) {
    if (!named.has(key)) named.set(key, path.replaceAll('\\', '/'))
    return named.get(key) as string
  }
  /** From its list: the file on its tab, the list still beside it. */
  const show = (key: string) => useApp.getState().showTab(named.get(key) ?? key, true)

  const [stamp, again] = useStamp(open, changes)
  const of = { projectId: project.id, branch, open, stamp }
  const gitList = useGitList(of)
  const inGitNow = gitList?.list ?? NONE
  const inGit = new Map(inGitNow.map(c => [keyOf(c.path), c.status]))
  const [read, setRead] = useState<FoldersRead>({})
  const found = useFound(project.id, words.trim())
  const entries = fileTree({
    root: { key: rootKey, name: rootName, path: project.root_path },
    read,
    views,
    fresh,
    agents: working,
    latest,
    git: inGitNow,
    who,
    nameIn,
  })
  // (the file shown, in a folder not read yet: by the path it was asked for)
  if (chosen) nameIn(chosen, at)
  const changeList = changeRows({ changes, git: gitList?.list, agents, merges, messages, name: who, branch })
  for (const row of changeList) if (!row.key.startsWith('copy:')) nameIn(row.key, row.path)

  // Open: what the user left open; till then the root, the Previews, and the folders of a file this chat changed.
  const live = new Set([...latest].filter(([, change]) => LIVE.includes(change.status)).map(([key]) => key))
  const over = foldersOver(entries.filter(e => live.has(e.id)))
  const opensAtFirst = new Set([rootKey, `/${PREVIEWS}`, `/${COPIES}`, ...over])
  const atFirst = (key: string) => opensAtFirst.has(key)
  const isOpen = (key: string) => folders[key] ?? atFirst(key)
  const onFolder = (key: string, open: boolean) =>
    setFolders(was => ((was[key] ?? atFirst(key)) === open ? was : { ...was, [key]: open }))
  const shutAtFirst = (key: string) => key === `/${CLOSED}`
  const isChangesOpen = (key: string) => changesOpen[key] ?? !shutAtFirst(key)
  const changedRows = () => changeTree(changeList, shape === 'tree')
  const onChangesFolder = (key: string, open: boolean) =>
    setChangesOpen(was => {
      if ((was[key] ?? !shutAtFirst(key)) === open) return was
      // (what is no longer in the list is let go)
      const rows = changedRows()
      const all = Object.entries({ ...was, [key]: open })
      return Object.fromEntries(all.filter(([at]) => rows.some(row => `/${row.path}/`.startsWith(`${at}/`))))
    })
  // What the list holds: the files found by name, those that changed, or the project's - each with which folders are open.
  function pane() {
    if (words.trim() && !branch) {
      const rows = foundRows(found, entries)
      for (const row of rows) nameIn(row.id, row.title)
      return { files: rows, label: 'Found', isOpen, onFolder }
    }
    return list === 'changes'
      ? { files: changedRows(), label: 'Changed', isOpen: isChangesOpen, onFolder: onChangesFolder }
      : { files: entries, label: 'Files', isOpen, onFolder }
  }
  // Each open folder of the project is read, one level, once a stamp; the root where only it is asked about (its README).
  const want = () =>
    (open ? [rootKey, ...(listAt === 'none' ? [] : entries.filter(e => e.folder).map(e => e.id))] : [])
      .filter(key => key === rootKey || (isOpen(key) && key.startsWith(`${rootKey}/`)))
      .map(key => key.slice(rootKey.length + 1))
      .filter(folder => read[folder]?.at !== stamp)
      .join('\n')
  useFolders(of, want(), setRead)

  // The files whose change waits for you, by path: "Next waiting" goes through them.
  const waiting = [...latest]
    .filter(([, c]) => c.status === 'proposed')
    .map(([key]) => key)
    .sort((a, b) => a.localeCompare(b))
  const next = () => show(waiting[(waiting.indexOf(chosen ?? '') + 1) % waiting.length])
  // A folder asked for (K-shared-bagli: the shared folder, from the canvas's column): it and the folders over it, open - the
  // project's own too - and it in view (B-163).
  const parts = foldersTo(asked.key)
  const reveal = parts ? { key: `${rootKey}/${parts.join('/')}`, n: asked.n } : undefined
  useEffect(() => {
    if (!parts) return
    onFolder(rootKey, true)
    for (const n of parts.keys()) onFolder(`${rootKey}/${parts.slice(0, n + 1).join('/')}`, true)
    // (once as it is asked for: a folder the user closes after stays closed)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [asked.n])

  const servers = views.filter(v => v.kind === 'server')
  const server = servers.find(v => `preview:${v.id}` === chosen)
  const view = chosen ? views.find((v): v is View => v.kind !== 'server' && keyOf(v.path) === chosen) : undefined
  // What is shown is seen.
  const seen = [server, view].find(one => one && fresh.includes(one.id))?.id
  useEffect(() => {
    if (seen) onSeen([seen])
  }, [seen, onSeen])

  // Show in folder and Open (0.1.12): on a row of a file of the project's own - not a branch's, a copy's or a server's.
  const rowTools = (file: TreeFile, current: boolean) => {
    const path = /^(copy|preview):/.test(file.id) || branch ? undefined : named.get(file.id)
    if (!path || outside(path)) return null
    return <FileButtons projectId={project.id} path={path} tabIndex={current ? 0 : -1} />
  }
  const gitAt = gitList?.at ?? ''
  const byWhom = (change: FileChange | undefined, view: View | undefined) =>
    change ? madeBy(change, who(change.agent_id)) : view ? who(view.agent_id) : null
  /**
   * The change a file stands on. (Where git sees it changed, not one still in a copy, nor one that is over: what it sees is
   * someone else's since.)
   */
  const standing = (key: string) => {
    if (!inGit.has(key)) return record.get(key) ?? latest.get(key)
    const change = record.get(key)
    return change && PLACE[change.status as keyof typeof PLACE][0] !== CLOSED ? change : undefined
  }
  /** All that changed: what waits for you first, then as git lists it, then what this chat's agents made that it does not. */
  const changed = (): Changed[] => {
    const made = [...record].filter(([, c]) => LIVE.includes(c.status)).map(([k]) => k)
    return [...new Set([...waiting, ...inGit.keys(), ...made])].map(key => {
      const stands = standing(key)
      const change = stands && (LIVE.includes(stands.status) || !inGit.has(key)) ? stands : undefined
      return {
        key,
        path: named.get(key) ?? key,
        change,
        inGit: inGit.get(key),
        who: byWhom(change, undefined),
      }
    })
  }

  /** The file chosen, opened. */
  const file = (chosen: string) => {
    const change = standing(chosen)
    const previewing = onPreview(asked.key, chosen)
    const lines = linesOn(asked, chosen)
    // B-187: the page the chat last put before the user opens as it was shown, not on what changed - but a change of it
    // that waits for you opens on that. So does an output asked for from the canvas (K-belge-ciktilari).
    const isLast = lastShown !== null && keyOf(lastShown) === chosen
    const itsOwn = view !== undefined
    return (
      <Viewer
        // (anew when a change comes to it, or it is asked for once more - its preview, or lines of it: it opens there again)
        key={[chosen, Boolean(change), inGit.get(chosen), (previewing || lines) && asked.n].join(' ')}
        path={named.get(chosen) ?? chosen}
        change={change}
        inGit={inGit.get(chosen)}
        was={inGitNow.find(one => keyOf(one.path) === chosen)?.was}
        gitStamp={gitAt}
        hasGit={Boolean(gitList?.list)}
        view={view}
        shown={(isLast || previewing) && change?.status !== 'proposed'}
        projectId={project.id}
        branch={branch}
        who={byWhom(change, view)}
        // (Always: only a page of this chat's own - not one of the project's it never made.)
        live={running.has(chosen) || (always && itsOwn)}
        always={always && itsOwn}
        onRun={on => setRunning(new Set(on ? [...running, chosen] : [...running].filter(key => key !== chosen)))}
        onDecide={action => (change ? onDecide(change.id, action) : Promise.resolve())}
        waiting={waiting.length}
        onNext={next}
        lines={lines}
      />
    )
  }

  /** Beside the list: a server's page, a copy's changes, the file chosen; with none chosen, all that changed. */
  function main() {
    if (server) return <Preview key={server.id} command={server.command} who={who(server.command.agent_id)} />
    if (at.startsWith('copy:')) {
      const { agentId, path } = copyOf(at)
      if (path) return <CopyFile agentId={agentId} path={path} />
      return (
        <CopyChanges
          agentId={agentId}
          stamp={agents.find(a => a.id === agentId)?.last_event_at ?? ''}
          group={changeList.find(row => row.key === chosen)?.group}
        />
      )
    }
    if (chosen) return file(chosen)
    const top = read['']?.list
    return (
      <WhatChanged
        projectId={project.id}
        branch={branch}
        files={changed()}
        git={gitList && gitList.list}
        onAgain={gitList?.failed ? again : null}
        stamp={gitAt}
        readme={top?.find(one => one.kind === 'file' && one.name.toLowerCase() === 'readme.md')?.name ?? null}
        empty={top?.length === 0}
        folds={folds}
        onFolds={setFolds}
        onDecide={onDecide}
      />
    )
  }

  if (!open) return null
  const { files, label, isOpen: isPaneOpen, onFolder: onPaneFolder } = pane()
  return (
    <>
      {/* (over a file too, its list hidden: it is the branch's, not the project's) */}
      <BranchNote branch={branch} />
      <TwoPane
        name="files"
        at={listAt}
        label={label}
        files={files}
        selected={chosen ?? undefined}
        reveal={reveal}
        onOpen={show}
        isOpen={isPaneOpen}
        onFolder={onPaneFolder}
        head={
          <FileList
            list={list}
            onList={next => {
              setWords('')
              setList(() => next)
            }}
            shape={shape}
            onShape={next => setShape(() => next)}
            words={words}
            onWords={branch ? null : setWords}
            found={found}
            rows={changeList}
            git={gitList}
            asking={gitList?.at !== stamp}
            branch={branch}
            waiting={waiting.length}
            onNext={next}
          />
        }
        rowTools={rowTools}
      >
        {main()}
      </TwoPane>
    </>
  )
}
