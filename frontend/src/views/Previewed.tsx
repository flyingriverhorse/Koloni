import { useState } from 'react'
import type { View } from '../api/types'
import { useApp } from '../state/store'
import { DrawioView } from './DrawioView'
import { Frame, Note, PdfView } from './Drawn'
import { outside, srcOf } from './views'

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

/** Where its preview is loaded from: the view's address (it has the text not on disk yet), else the project's. */
const previewSrc = (view: View | undefined, path: string, projectId: string) =>
  view
    ? srcOf(view)
    : outside(path)
      ? null
      : `/api/projects/${projectId}/raw/${path.split('/').map(encodeURIComponent).join('/')}`

/** What the user chose for a page's script, and where the choice goes. */
export interface Script {
  /** It runs: the user asked, for this page or for every page of the chat (`always`). */
  live: boolean
  always: boolean
  /** Don't run was said of this page. */
  declined: boolean
  /** It runs from now on, or no longer (the page drawn again without it). */
  onRun(on: boolean): void
  onDecline(declined: boolean): void
}

/** B-168: once you said Run once or Don't run, a line says so and lets you change your mind. */
const ScriptSaid = ({ live, onChange }: { live: boolean; onChange(): void }) => (
  <div className="view-where" role="group" aria-label="Its script">
    <p className="muted">{live ? 'Script ran once.' : 'Script not run.'}</p>
    <button type="button" className="view-run" onClick={onChange}>
      {live ? 'Ask each time' : 'Run once'}
    </button>
  </div>
)

/** K-39-betik: the page is drawn; its script runs only if you say - once, or for every page of this chat. */
function ScriptAsk({
  always,
  onRun,
  onDecline,
  onFail,
}: {
  always: boolean
  onRun(): void
  onDecline(): void
  onFail(why: string | null): void
}) {
  // The chat's own choice, whatever this page is: a page it never made is asked about even while it is on (`always`).
  const chatAlways = useApp(s => s.conv?.conversation.page_scripts ?? false)
  const runAlways = (on: boolean) => {
    onFail(null)
    useApp
      .getState()
      .setPageScripts(on)
      .catch(() => onFail('It could not be saved. Try again.'))
  }
  return (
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
          <button type="button" className="view-run" onClick={onRun}>
            Run once
          </button>
          {/* (On for the chat, a page it never made still asks: here too it can be turned off.) */}
          <AlwaysChoice on={chatAlways} onChoose={runAlways} />
          <button type="button" className="view-run" onClick={onDecline}>
            Don’t run
          </button>
        </>
      )}
    </div>
  )
}

interface Props {
  path: string
  kind: NonNullable<View['kind']>
  view: View | undefined
  projectId: string
  script: Script
  /** A note is not given for a preview: one named like a secret, say. */
  onFailed(): void
}

/** What it draws, by its kind, from `src`. */
function Drawing({
  path,
  kind,
  projectId,
  live,
  src,
  onFailed,
}: Omit<Props, 'view' | 'script'> & { live: boolean; src: string }) {
  if (kind === 'image') return <img className="view-image" src={src} alt={path} />
  if (kind === 'md') return <Note src={src} onFailed={onFailed} />
  if (kind === 'pdf') return <PdfView key={src} src={src} path={path} />
  // (by its path: written again, its text is posted to the same frame)
  if (kind === 'drawio') return <DrawioView key={path} src={src} path={path} projectId={projectId} />
  // (A drawing's script never runs: there is nothing in it to ask for.)
  return <Frame key={`${src} ${live}`} src={src} title={path} live={live && kind === 'html'} />
}

/** A file drawn: a page or a drawing in a sandboxed frame - a page's script only once asked for -, a note, a picture, a pdf, a diagram; or why not. */
export function Previewed({ path, kind, view, projectId, script, onFailed }: Props) {
  const { live, always, declined, onRun, onDecline } = script
  const [error, setError] = useState<string | null>(null)
  const src = previewSrc(view, path, projectId)
  const asks = kind === 'html' && !view?.too_large
  const said = live || declined
  return (
    <>
      {asks && !always && said && (
        <ScriptSaid
          live={live}
          onChange={() => {
            onDecline(false)
            onRun(!live)
          }}
        />
      )}
      {asks && (always || !said) && (
        <ScriptAsk always={always} onRun={() => onRun(true)} onDecline={() => onDecline(true)} onFail={setError} />
      )}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      <div className="view-body">
        {view?.too_large ? (
          <p className="view-empty muted">Too large to show: over 5 MB.</p>
        ) : !src ? (
          <p className="view-empty muted">Outside the project: not previewed here.</p>
        ) : (
          <Drawing path={path} kind={kind} projectId={projectId} live={live} src={src} onFailed={onFailed} />
        )}
      </div>
    </>
  )
}
