import { Columns } from '@phosphor-icons/react'
import { useState } from 'react'
import { api } from '../api/client'
import type { FileChange, GitChange, View } from '../api/types'
import { ChangeActions, type ChangeAction } from '../changes/ChangeActions'
import { CHANGE_LABEL } from '../changes/changeLabel'
import { DiffView } from '../changes/DiffView'
import { SIDE_BY_SIDE, useSplit } from '../changes/split'
import { useApp } from '../state/store'
import { Code, GitDiff } from './Code'
import { DrawioView } from './DrawioView'
import { Frame, Note, PdfView } from './Drawn'
import { FileButtons } from './FileButtons'
import { LastOnIt } from './LastOnIt'
import { useWidth } from './TwoPane'
import { kindOf, outside, srcOf } from './views'

interface OpenedProps {
  path: string
  change: FileChange | undefined
  /** What git says of it (K-degisenler): changed in the working tree (a D is gone from disk). */
  inGit: GitChange['status'] | undefined
  /** Opened from the Changes tab: a file git says is changed opens on its diff against HEAD, not its code. */
  asChanged: boolean
  /** When git was last asked: the diff is read again with it. */
  gitStamp: string
  view: View | undefined
  /** The file the chat's last `show` put before the user: it opens on its preview. */
  shown: boolean
  projectId: string
  /** K-dallar: a branch read from git - its code and its diff only: no preview, nothing of KOLONİ's record. */
  branch: string | null
  who: string | null
  /** Its script runs: the user asked, for this page or for every page of the chat (`always`). */
  live: boolean
  always: boolean
  /** Its script runs from now on, or no longer (the page drawn again without it). */
  onRun(on: boolean): void
  onDecide(action: ChangeAction): Promise<void>
}

/** What the line over a page that asks says - and, the chat at Always, why this page asks all the same. */
const scriptAsked = (chatAlways: boolean) =>
  chatAlways
    ? 'Always is on in this chat for the pages its agents show; this page is not one of them, so its script runs only if you say: a script could send what is on the page out of KOLONİ.'
    : 'Its script runs only if you say: a script could send what is on the page out of KOLONİ.'

/** Over a page that asks: "Always run in this chat" - or, the chat at it already (this page none of its agents showed,
 *  which Always does not cover), "Turn off Always": the chat's Always is set over a preview alone. */
function AlwaysChoice({ on, onChoose }: { on: boolean; onChoose: (on: boolean) => void }) {
  return on ? (
    <button
      type="button"
      className="view-run"
      title="Always is on in this chat: the pages its agents show run their scripts without asking. This page is not one of them."
      onClick={() => onChoose(false)}
    >
      Turn off Always
    </button>
  ) : (
    <button
      type="button"
      className="view-run"
      title="The pages this chat’s agents show run their scripts without asking, in this chat only"
      onClick={() => onChoose(true)}
    >
      Always run in this chat
    </button>
  )
}

/** What a file opened is: its kind, gone from disk, shown with a diff, and whether it switches between its preview and its code. */
function openedOf({
  path,
  change,
  inGit,
  asChanged,
  branch,
}: Pick<OpenedProps, 'path' | 'change' | 'inGit' | 'asChanged' | 'branch'>) {
  // (a preview is drawn from the project's files, not the branch's; by its name: a document the server lists has none)
  const kind = branch ? null : kindOf(path)
  const gone = change?.kind === 'delete' || inGit === 'D'
  // (a change of this conversation shows its own diff; from the Changes tab, what git says changed shows its own)
  const diffed = change !== undefined || (asChanged && inGit !== undefined)
  const toggles = !gone && (kind === 'html' || kind === 'svg' || kind === 'md' || kind === 'drawio')
  return { kind, gone, diffed, toggles }
}

// (a changed pdf opens on its preview: its diff is no text at all)
const firstAsCode = (diffed: boolean, kind: string | null, shown: boolean) =>
  (diffed && kind !== 'pdf' && !shown) || !kind

/** Where its preview is loaded from: the view's address (it has the text not on disk yet), else the project's. */
const previewSrc = (view: View | undefined, path: string, projectId: string) =>
  view
    ? srcOf(view)
    : outside(path)
      ? null
      : `/api/projects/${projectId}/raw/${path.split('/').map(encodeURIComponent).join('/')}`

/** A file opened: its latest change, its preview or its code - a page, a drawing or a note either of the two. */
export function Opened({
  path,
  change,
  inGit,
  asChanged,
  gitStamp,
  view,
  shown,
  projectId,
  branch,
  who,
  live,
  always,
  onRun,
  onDecide,
}: OpenedProps) {
  const [declined, setDeclined] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // The chat's own choice, whatever this page is: a page it never made is asked about even while it is on (`always`).
  const chatAlways = useApp(s => s.conv?.conversation.page_scripts ?? false)
  const runAlways = (on: boolean) => {
    setError(null)
    useApp
      .getState()
      .setPageScripts(on)
      .catch(() => setError('It could not be saved. Try again.'))
  }
  const { kind, gone, diffed, toggles } = openedOf({ path, change, inGit, asChanged, branch })
  const [asCode, setAsCode] = useState(firstAsCode(diffed, kind, shown))
  const body = useWidth()
  const wide = (body.width ?? Infinity) >= SIDE_BY_SIDE
  const [split, chooseSplit] = useSplit()
  const src = previewSrc(view, path, projectId)
  const showsCode = asCode || !kind || gone

  /** Over it: its path, who made it and its note; Preview or Code (Diff) where it has both. */
  const where = () => (
    <div className="view-where">
      <p className="mono muted" title={path}>
        {path}
        {who && ` · ${who}`}
        {view?.note && <span className="view-note"> · {view.note}</span>}
      </p>
      {!outside(path) && !branch && <FileButtons projectId={projectId} path={path} />}
      {toggles && (
        <div className="files-modes" role="group" aria-label="Show">
          <button type="button" className="view-run" aria-pressed={!asCode} onClick={() => setAsCode(false)}>
            Preview
          </button>
          <button type="button" className="view-run" aria-pressed={asCode} onClick={() => setAsCode(true)}>
            {diffed ? 'Diff' : 'Code'}
          </button>
        </div>
      )}
    </div>
  )

  /** B-168: once you said Run once or Don't run, a line says so and lets you change your mind. */
  const scriptSaid = () =>
    !showsCode &&
    kind === 'html' &&
    !view?.too_large &&
    !always &&
    (live || declined) && (
      <div className="view-where" role="group" aria-label="Its script">
        <p className="muted">{live ? 'Script ran once.' : 'Script not run.'}</p>
        <button
          type="button"
          className="view-run"
          onClick={() => {
            setDeclined(false)
            onRun(!live)
          }}
        >
          {live ? 'Ask each time' : 'Run once'}
        </button>
      </div>
    )

  /** K-39-betik: the page is drawn; its script runs only if you say - once, or for every page of this chat. */
  const scriptAsk = () =>
    !showsCode &&
    kind === 'html' &&
    !view?.too_large &&
    (always || (!live && !declined)) && (
      <div className="view-where" role="group" aria-label={always ? 'Its script' : 'Run its script?'}>
        <p
          className="muted"
          title="A page's script can reach outside KOLONİ: its first step out and a WebRTC connection are not stopped"
        >
          {always ? 'Scripts run in this chat without asking.' : scriptAsked(chatAlways)}
        </p>
        {always ? (
          <button
            type="button"
            className="view-run"
            title="Each page asks again before its script runs"
            onClick={() => runAlways(false)}
          >
            Ask each time
          </button>
        ) : (
          <>
            <button type="button" className="view-run" onClick={() => onRun(true)}>
              Run once
            </button>
            {/* (On for the chat, a page it never made still asks: here too it can be turned off.) */}
            <AlwaysChoice on={chatAlways} onChoose={runAlways} />
            <button type="button" className="view-run" onClick={() => setDeclined(true)}>
              Don’t run
            </button>
          </>
        )}
      </div>
    )

  /** Over a diff: what the change added and took away, how it stands and what you can do; side by side or in one column. */
  const changeInfo = () => (
    <div className="changes-info">
      {change && (
        <>
          <span className="mono" style={{ color: 'var(--ok)' }}>
            +{change.additions}
          </span>
          <span className="mono" style={{ color: 'var(--del)' }}>
            −{change.deletions}
          </span>
          {(change.status === 'proposed' || change.status === 'applied') && (
            <span className={CHANGE_LABEL[change.status][1]}>{CHANGE_LABEL[change.status][0]}</span>
          )}
          <ChangeActions change={change} onDecide={onDecide} />
        </>
      )}
      {showsCode && (
        <button
          type="button"
          className="icon-btn"
          aria-label="Side by side"
          aria-pressed={split}
          disabled={!wide}
          title={
            wide
              ? 'Before and after side by side, or in one column'
              : 'Too narrow for two columns: hide the files, or expand the window'
          }
          onClick={chooseSplit}
        >
          <Columns size={14} />
        </button>
      )}
    </div>
  )

  /** Its diff - this conversation's change, or what git says changed - else its code. */
  const code = () =>
    change ? (
      <DiffView
        diff={change.diff}
        path={path}
        split={split && wide}
        readWhole={() => api.get<{ diff: string }>(`/file-changes/${change.id}/diff`).then(read => read.diff)}
      />
    ) : asChanged && inGit ? (
      <GitDiff projectId={projectId} path={path} branch={branch} stamp={gitStamp} split={split && wide} />
    ) : (
      <Code projectId={projectId} path={path} branch={branch} copy={branch ? null : (view && srcOf(view)) || null} />
    )

  /** What it draws, by its kind, from `src`. */
  const drawn = (src: string) =>
    kind === 'image' ? (
      <img className="view-image" src={src} alt={path} />
    ) : kind === 'md' ? (
      <Note src={src} />
    ) : kind === 'pdf' ? (
      <PdfView key={src} src={src} path={path} />
    ) : kind === 'drawio' ? (
      // (by its path: written again, its text is posted to the same frame)
      <DrawioView key={path} src={src} path={path} projectId={projectId} />
    ) : (
      // (A drawing's script never runs: there is nothing in it to ask for.)
      <Frame key={`${src} ${live}`} src={src} title={path} live={live && kind === 'html'} />
    )

  /** Its preview: drawn, or why it is not. */
  const preview = () =>
    view?.too_large ? (
      <p className="view-empty muted">Too large to show: over 5 MB.</p>
    ) : !src ? (
      <p className="view-empty muted">Outside the project: not previewed here.</p>
    ) : (
      drawn(src)
    )

  return (
    <>
      {where()}
      {!outside(path) && !branch && <LastOnIt projectId={projectId} path={path} stamp={gitStamp} />}
      {scriptSaid()}
      {scriptAsk()}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      {diffed && changeInfo()}
      {/* (Selected code here can be asked about, by its path and lines: slice 80.) */}
      <div
        ref={body.measure}
        className={showsCode ? 'changes-body' : 'view-body'}
        data-ask={showsCode ? path : undefined}
      >
        {showsCode ? code() : preview()}
      </div>
    </>
  )
}
