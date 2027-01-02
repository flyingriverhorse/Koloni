import { type ReactNode, useEffect, useRef, useState } from 'react'
import { inProject } from '../changes/copies'
import { writesOnCanvas } from '../canvas/tour'
import { PlanDraft } from '../chat/PlanDraft'
import { isMeanwhile } from '../chat/planText'
import { toFront } from '../shell/move'
import { useOnPhone } from '../shell/phone'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { useWidth } from './TwoPane'
import { WorkTabs } from './WorkTabs'
import { Workspace } from './Workspace'
import { focusShown } from './rowEnd'
import { CANVAS, MAP, NO_TABS, SPACE, draftOf, isDraft, lastAsked, tabShown, tabsIn } from './tabs'
import { type Item, asShown, keyOf, shownIn, useViews } from './views'

/** Narrower than this, the Workspace shows its files or what changed, one at a time; and a file has them beside it only from this on. */
const SLIM = 700
const ROOMY = 880
/** A row of tabs narrower than this has what the one shown can do under it, not beside them. */
const TIGHT = 620
/** What Canvas and Workspace need for their names - on a phone Chat too -, and a file's tab: with less room for up to three files, they are icons. */
const NAMED = 210
const CHAT_NAMED = 75
const A_FILE = 86
/** ...and the Canvas's Recent beside them, with the marks a tab and Recent may have. */
const RECENT = 110
const rowClass = (width: number, files: number, phone: boolean, recent: boolean) =>
  [
    'work-row',
    width < TIGHT && 'work-row-tight',
    width < Math.min(TIGHT, NAMED + (phone ? CHAT_NAMED : 0) + (recent ? RECENT : 0) + A_FILE * Math.min(files, 3)) &&
      'work-row-icons',
  ]
    .filter(Boolean)
    .join(' ')

/** The tab a view opens on. */
const tabOf = (view: Item) => (view.kind === 'server' ? `preview:${view.id}` : view.path)

const byShow = (view: Item, conv: ConvState | null) => shownIn(conv).some(path => keyOf(path) === keyOf(view.path))
/** Whether an agent put it before the user on purpose: a server once its address is known, a file by `show`. */
const isMeant = (view: Item, conv: ConvState | null) =>
  view.kind === 'server' ? Boolean(view.command.preview_url) : byShow(view, conv)
/** Whether it gets a tab: also what a command made, or a picture an agent took to look - not what it only wrote. */
const isShown = (view: Item, conv: ConvState | null) =>
  isMeant(view, conv) || (view.kind !== 'server' && view.status === 'shown')

/**
 * What an agent shows comes on its tab, the focus left where it is - in front of the Canvas or the Workspace; where the
 * user reads a file, or on a phone the chat, only marked on its tab; so too on the Canvas they went to themselves during
 * this answer (`stays`) or write on, and what nobody put there on purpose (`isMeant`): a command made it, half done perhaps.
 */
function useArrivals(views: Item[], fresh: string[], conv: ConvState | null, at: string, phone: boolean) {
  const brought = useRef(new Set<string>())
  // (each time it is shown: shown again, it comes again)
  const arrived = views.find(v => fresh.includes(v.id) && !brought.current.has(asShown(conv, v)) && isShown(v, conv))
  const once = arrived && asShown(conv, arrived)
  const arrivedAt = arrived && tabOf(arrived)
  useEffect(() => {
    if (!once || !arrivedAt) return
    brought.current.add(once)
    const { middles, projectId, bringFile } = useApp.getState()
    const stays = middles[projectId ?? '']?.stays
    const onCanvas = (at === MAP || (at === CANVAS && !phone)) && (!stays || stays !== lastAsked(conv))
    bringFile(arrivedAt, (at === SPACE || onCanvas) && isMeant(arrived, conv) && !writesOnCanvas())
    // (as it arrives: not again as the user goes to another tab)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [once, arrivedAt])
}

/** The tab shown, and what lies over the chat and the Canvas on it: `CANVAS`, nothing, on the Canvas's own tab too. */
function useShown(conv: ConvState | null, inProject: boolean) {
  const middle = useApp(s => s.middles[s.projectId ?? ''] ?? NO_TABS)
  const phone = useOnPhone()
  const chosen = tabShown(middle, conv, phone)
  const tab = inProject || chosen === MAP || isDraft(chosen) ? chosen : CANVAS
  const tabs = inProject ? middle.tabs : tabsIn(middle.tabs.filter(isDraft), conv)
  return { phone, tab, at: tab === MAP ? CANVAS : tab, tabs, beside: middle.beside }
}

/**
 * What stands beside the chat: its tabs, in the canvas's row, and over the canvas - which stays as it is under it - the
 * Workspace or the file on the tab shown. A plain chat has no folder: the Canvas alone, on a phone a tab beside the chat's. `children`: the Canvas's own, in
 * the row while it is shown (its last messages).
 */
export function WorkArea({ children }: { children?: ReactNode }) {
  const conv = useApp(s => s.conv)
  const project = useApp(s => s.projects.find(p => p.id === s.projectId))
  const { phone, tab, at, tabs, beside } = useShown(conv, project !== undefined)
  const { views, fresh, see } = useViews(conv, at !== CANVAS && !isDraft(at))
  useArrivals(views, fresh, conv, tab, phone)
  const box = useWidth()
  const row = useWidth()
  // The Workspace's own files, shown or hidden by the user.
  const [listed, setListed] = useState(true)
  const width = box.width ?? Infinity
  const files = filesOf(at, width, listed, beside)
  const onCanvas = tab === (phone ? MAP : CANVAS)
  return (
    <>
      <div
        ref={row.measure}
        className={rowClass(row.width ?? Infinity, tabsIn(tabs, conv).length, phone, onCanvas && Boolean(children))}
        data-map={tab === MAP || undefined}
      >
        {(project || phone || tabs.length > 0) && (
          <WorkTabs
            at={tab}
            tabs={tabs}
            space={Boolean(project)}
            conv={conv}
            fresh={views.filter(v => fresh.includes(v.id)).map(v => keyOf(tabOf(v)))}
            files={files}
            roomy={width >= ROOMY}
            onFiles={on => (at === SPACE ? setListed(on) : useApp.getState().showTab(at, on))}
          />
        )}
        <span className="work-row-canvas" hidden={!onCanvas}>
          {children}
        </span>
      </div>
      {(project || isDraft(at)) && (
        <Panel
          conv={conv}
          project={project}
          at={at}
          views={views}
          fresh={fresh}
          files={files}
          onSeen={see}
          measure={box.measure}
        />
      )}
    </>
  )
}

/** Where the list of files stands: beside what is shown, alone (a narrow Workspace), or not at all. */
export type FilesAt = 'beside' | 'alone' | 'none'
function filesOf(at: string, width: number, listed: boolean, beside: boolean): FilesAt {
  if (at !== SPACE) return beside && width >= ROOMY ? 'beside' : 'none'
  if (!listed) return 'none'
  return width < SLIM ? 'alone' : 'beside'
}

function Panel({
  conv,
  project,
  at,
  measure,
  ...rest
}: {
  conv: ConvState | null
  project?: { id: string; root_path: string }
  at: string
  views: Item[]
  fresh: string[]
  files: FilesAt
  measure: (el: HTMLElement | null) => void
  onSeen(ids: string[]): void
}) {
  const branch = useApp(s => s.filesRef)
  const asked = useApp(s => s.filesAt)
  const switches = useApp(s => s.gitSwitches)
  const draft = draftOf(at, conv)
  useEffect(() => {
    // (shown, over an agent's window that stood over the canvas)
    const panel = at !== CANVAS && document.getElementById('files-window')
    if (panel) toFront(panel)
  }, [at, asked])
  const was = useRef(at)
  useEffect(() => {
    // (what was pressed to open a file may be gone with the page it stood on: the focus goes to the file's tab)
    if (was.current !== at && document.activeElement === document.body) focusShown()
    was.current = at
  }, [at])
  return (
    <section
      ref={measure}
      id="files-window"
      className="view-panel"
      aria-label="Workspace"
      hidden={at === CANVAS}
      onKeyDown={event => {
        if (event.key !== 'Escape') return
        event.stopPropagation()
        useApp.getState().showTab(CANVAS)
        focusShown()
      }}
    >
      {conv && draft?.plan && (
        <PlanDraft
          key={at}
          run={draft}
          plan={draft.plan}
          stale={draft.id !== conv.runs.at(-1)?.id}
          meanwhile={isMeanwhile(conv.runs, draft)}
        />
      )}
      {project && (
        <Workspace
          // (anew in another conversation, and on another branch, looked at or switched to: its folders were read on
          // the one before)
          key={`${project.id} ${conv?.conversation.id} ${branch} ${switches}`}
          project={project}
          branch={branch}
          changes={inProject(conv?.fileChanges ?? [])}
          views={rest.views}
          fresh={rest.fresh}
          agents={conv?.agents ?? []}
          at={draft ? CANVAS : at}
          asked={asked}
          files={rest.files}
          onSeen={rest.onSeen}
          onRevert={useApp.getState().revertChange}
        />
      )}
    </section>
  )
}
