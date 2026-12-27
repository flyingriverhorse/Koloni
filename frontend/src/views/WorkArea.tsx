import { type ReactNode, useEffect, useRef, useState } from 'react'
import { inProject } from '../changes/copies'
import { toFront } from '../shell/move'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { FilesWindow } from './FilesWindow'
import { useWidth } from './TwoPane'
import { WorkTabs } from './WorkTabs'
import { CANVAS, NO_TABS, SPACE, shownIn } from './tabs'
import { type Item, useViews } from './views'

/** Narrower than this, the Workspace shows its files alone; and a file has them beside it only from this on. */
const SLIM = 700
const ROOMY = 880
/** A row of tabs narrower than this has what the one shown can do under it, not beside them. */
const TIGHT = 620

/**
 * What comes new - a file an agent shows or writes to be seen, a server once its address is known - opens on its tab, the
 * focus left where it is. A file or the Workspace shown already, it does so only if that one opened by itself and was not
 * touched since (what this returns says it was); else it is marked new in the Workspace.
 */
function useArrivals(views: Item[], fresh: string[], at: string) {
  const opened = useRef(new Set<string>())
  const byItself = useRef(false)
  const arrived = views.find(
    v => fresh.includes(v.id) && !opened.current.has(v.id) && (v.kind !== 'server' || v.command.preview_url),
  )
  const arrivedAt = arrived && (arrived.kind === 'server' ? `preview:${arrived.id}` : arrived.path)
  useEffect(() => {
    if (!arrived || !arrivedAt) return
    opened.current.add(arrived.id)
    // (a change that waits for you is brought up once, as its run stops to ask (the store's `toBringUp`): not a second
    // time when the list of what is new comes - on CI that came after the user had left it)
    if (arrived.kind !== 'server' && arrived.status === 'proposed') return
    if (at !== CANVAS && !byItself.current) return
    byItself.current = true
    useApp.getState().openFiles(arrivedAt)
    // (as it arrives: not again as the user goes to another tab)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [arrived, arrivedAt])
  return () => void (byItself.current = false)
}

/**
 * What stands beside the chat: its tabs, in the canvas's row, and over the canvas - which stays as it is under it - the
 * Workspace or the file on the tab shown. A plain chat has no folder: the Canvas alone. `children`: the Canvas's own, in
 * the row while it is shown (its last messages).
 */
export function WorkArea({ children }: { children?: ReactNode }) {
  const conv = useApp(s => s.conv)
  const project = useApp(s => s.projects.find(p => p.id === s.projectId))
  const middle = useApp(s => (s.projectId && s.middles[s.projectId]) || NO_TABS)
  const at = project ? shownIn(middle, conv) : CANVAS
  const { views, fresh, see } = useViews(conv, at !== CANVAS)
  const touched = useArrivals(views, fresh, at)
  const box = useWidth()
  const row = useWidth()
  // The Workspace's own files, shown or hidden by the user.
  const [listed, setListed] = useState(true)
  const width = box.width ?? Infinity
  const files = filesOf(at, width, listed, middle.beside)
  return (
    <>
      <div ref={row.measure} className={`work-row${(row.width ?? Infinity) < TIGHT ? ' work-row-tight' : ''}`}>
        {project && (
          <WorkTabs
            at={at}
            tabs={middle.tabs}
            conv={conv}
            fresh={fresh}
            files={files}
            roomy={width >= ROOMY}
            onFiles={on => (at === SPACE ? setListed(on) : useApp.getState().showTab(at, on))}
            onTouch={touched}
          />
        )}
        <span className="work-row-canvas" hidden={at !== CANVAS}>
          {children}
        </span>
      </div>
      {project && (
        <Panel
          conv={conv}
          project={project}
          at={at}
          views={views}
          fresh={fresh}
          files={files}
          onSeen={see}
          measure={box.measure}
          onTouch={touched}
        />
      )}
    </>
  )
}

/** Where the list of files stands: beside what is shown, alone (a narrow Workspace), or not at all. */
export type FilesAt = 'beside' | 'alone' | 'none'
function filesOf(at: string, width: number, listed: boolean, beside: boolean): FilesAt {
  if (at !== SPACE) return beside && width >= ROOMY ? 'beside' : 'none'
  if (width < SLIM) return 'alone'
  return listed ? 'beside' : 'none'
}

function Panel({
  conv,
  project,
  at,
  measure,
  ...rest
}: {
  conv: ConvState | null
  project: { id: string; root_path: string }
  at: string
  views: Item[]
  fresh: string[]
  files: FilesAt
  measure: (el: HTMLElement | null) => void
  onSeen(ids: string[]): void
  onTouch(): void
}) {
  const branch = useApp(s => s.filesRef)
  const asked = useApp(s => s.filesAt)
  const switches = useApp(s => s.gitSwitches)
  useEffect(() => {
    // (shown, over an agent's window that stood over the canvas)
    const panel = at !== CANVAS && document.getElementById('files-window')
    if (panel) toFront(panel)
  }, [at, asked])
  return (
    <section
      ref={measure}
      id="files-window"
      className="view-panel"
      aria-label="Workspace"
      hidden={at === CANVAS}
      onPointerDownCapture={rest.onTouch}
      onKeyDownCapture={rest.onTouch}
      onKeyDown={event => {
        if (event.key !== 'Escape') return
        event.stopPropagation()
        useApp.getState().showTab(CANVAS)
        requestAnimationFrame(() => document.querySelector<HTMLElement>('.work-row [aria-selected="true"]')?.focus())
      }}
    >
      <FilesWindow
        // (anew in another conversation, and on another branch, looked at or switched to: its folders were read on
        // the one before)
        key={`${project.id} ${conv?.conversation.id} ${branch} ${switches}`}
        project={project}
        branch={branch}
        changes={inProject(conv?.fileChanges ?? [])}
        views={rest.views}
        fresh={rest.fresh}
        agents={conv?.agents ?? []}
        at={at}
        asked={asked}
        files={rest.files}
        onSeen={rest.onSeen}
        onDecide={useApp.getState().decide}
      />
    </section>
  )
}
