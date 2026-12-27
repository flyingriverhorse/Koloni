import { ChatCircleText, Copy, X } from '@phosphor-icons/react'
import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { FileChange, GitChange, View } from '../api/types'
import { ChangeActions, type ChangeAction } from '../changes/ChangeActions'
import { BESIDE, isBeside } from '../changes/copies'
import type { DiffLine } from '../changes/parseDiff'
import { placesOf } from '../changes/pieces'
import { useSplit } from '../changes/split'
import { askAbout } from '../chat/askAbout'
import { LIVE } from './changeGroups'
import { FileButtons } from './FileButtons'
import { LastOnIt } from './LastOnIt'
import { Lines } from './Lines'
import { Previewed } from './Previewed'
import { ahead, useDiff, useFile, wholeFile } from './reading'
import { useWidth } from './TwoPane'
import { type Mode, ViewerHead, saidOf } from './ViewerHead'
import { kindOf, outside, srcOf } from './views'

/** From this width on what changed stands side by side, where that is chosen. */
const TWO_COLUMNS = 880

export interface ViewerProps {
  path: string
  change: FileChange | undefined
  /** What git says of it (K-degisenler): changed since the last commit (a D is gone from disk). */
  inGit: GitChange['status'] | undefined
  /** The name git says it was renamed from. */
  was?: string | null
  /** When git was last asked - '' before its first answer: what changed is read again with it. */
  gitStamp: string
  /** The project shows its git: a file's lines can be ticked for a commit there. */
  hasGit: boolean
  view: View | undefined
  /** The file the chat's last `show` put before the user: it opens on its preview. */
  shown: boolean
  projectId: string
  /** K-dallar: a branch read from git - its lines and its changes only: no preview, nothing of KOLONİ's record. */
  branch: string | null
  who: string | null
  /** Its script runs: the user asked, for this page or for every page of the chat (`always`). */
  live: boolean
  always: boolean
  onRun(on: boolean): void
  onDecide(action: ChangeAction): Promise<void>
  /** How many files wait for you, and the way to the next. */
  waiting: number
  onNext(): void
  /** Lines asked for with the file, and how many times. */
  lines: { from: number; to: number; n: number } | null
}

const isGone = (change: FileChange | undefined, inGit: ViewerProps['inGit']) =>
  change?.kind === 'delete' || (inGit === 'D' && !ahead(change))

/** How a file can be looked at, and how it opens: on what changed, unless it was put before the user to be seen. */
function modesOf({ path, change, inGit, branch, shown, lines }: ViewerProps): { modes: Mode[]; first: Mode } {
  // (a preview is drawn from the project's files, not the branch's; by its name: a document the server lists has none)
  const kind = kindOf(path)
  const gone = isGone(change, inGit)
  // (a picture and a pdf are no text: not read as one, nor is there a diff of them)
  const drawn = kind === 'image' || kind === 'pdf'
  const can: Record<Mode, boolean> = {
    changes: Boolean(change ?? inGit) && (!drawn || gone),
    file: !gone && !drawn,
    preview: !gone && !branch && kind !== null,
  }
  const modes = (Object.keys(can) as Mode[]).filter(one => can[one])
  const asked = lines ? 'file' : shown || !can.changes ? 'preview' : 'changes'
  return { modes, first: modes.includes(asked) ? asked : modes[0] }
}

/** What is shown of the file in `mode`: its lines - null where there are none, or none yet -, and what is known of them. */
function useText(props: ViewerProps, mode: Mode) {
  const { path, change, inGit, gitStamp, view, projectId, branch } = props
  const at = { projectId, path, branch, change, inGit, stamp: gitStamp }
  const diff = useDiff(at)
  const file = useFile(at, branch || !view ? null : srcOf(view), mode === 'file' && !ahead(change))
  // (all of a new file is new, all of a deleted one gone: no place in it to go to, nor to mark)
  const edited = diff.git ? inGit === 'M' || inGit === 'R' : change?.kind === 'modify'
  // (what is on record of it is in the file as it is now)
  const stands = edited && (diff.git || (change !== undefined && LIVE.includes(change.status)))
  const seen = useMemo(() => {
    if (mode === 'changes') return { lines: diff.lines, unsure: false }
    // (not on disk yet: only the change itself has its text)
    if (ahead(change)) return { lines: diff.entire ? asWritten(diff.lines, edited) : null, unsure: false }
    if (file === null || file === 'failed' || file.text === null) return { lines: null, unsure: false }
    return wholeFile(file.text, stands ? diff.lines : null)
  }, [mode, change, edited, stands, diff.lines, diff.entire, file])
  const { lines, unsure } = seen
  const places = useMemo(() => (edited && !unsure && lines ? placesOf(lines).length : 0), [edited, unsure, lines])
  const most = useMemo(() => lines?.reduce((found, line) => Math.max(found, line.newNo ?? 0), 0) ?? 0, [lines])
  return { lines, unsure, places, most, edited, diff, file }
}

/** All of a file a change will write; what is new in it marked where it was there before. */
const asWritten = (lines: DiffLine[] | null, edited: boolean) =>
  edited ? lines : (lines?.flatMap(line => (line.newNo === null ? [] : [{ ...line, kind: 'ctx' as const }])) ?? null)

type Text = ReturnType<typeof useText>

/** The lines picked, and what they say, by their numbers; `of`: the lines it was last looked for in. */
interface Picked {
  from: number
  to: number
  of: DiffLine[] | null
  said: ReadonlyMap<number, string>
}
const pickedAt = (from: number, to: number): Picked => ({ from, to, of: null, said: new Map() })
const inOrder = ({ from, to }: Picked): [number, number] => [Math.min(from, to), Math.max(from, to)]

/** The lines picked, looked for in `lines`: let go (null) where what one says is another now. One that is folded away stays. */
function lookedFor(picked: Picked, lines: DiffLine[], whole: boolean): Picked | null {
  // (git's lines keep the \r of a CRLF file, the file's own do not)
  const now = new Map(within(lines, inOrder(picked)).map(line => [line.newNo!, line.text.replace(/\r$/, '')]))
  for (const [no, text] of picked.said) if (now.has(no) ? now.get(no) !== text : whole) return null
  return { ...picked, of: lines, said: new Map([...picked.said, ...now]) }
}

/** The lines picked, and the ways to a line and to a place that changed: brought into view once they are drawn. */
function useGoing({ lines, places }: Text, asked: ViewerProps['lines'], mode: Mode, toFile: () => void) {
  const [picked, setPicked] = useState(asked && pickedAt(asked.from, asked.to))
  if (picked && lines && picked.of !== lines) setPicked(lookedFor(picked, lines, mode === 'file'))
  const [here, setHere] = useState(-1)
  const box = useRef<HTMLElement | null>(null)
  const [goTo, setGoTo] = useState(asked ? atLine(asked.from) : null)
  const drawn = lines !== null
  useEffect(() => {
    if (goTo && drawn && box.current) toMiddle(box.current, box.current.querySelector(goTo.find))
  }, [goTo, mode, drawn])
  function pick(from: number, to: number) {
    setPicked(was => (was?.from === from && was.to === to ? was : pickedAt(from, to)))
  }
  return {
    box,
    here,
    range: picked && inOrder(picked),
    pick,
    letGo: () => setPicked(null),
    toLines(from: number, to: number) {
      pick(from, to)
      setGoTo(atLine(from))
      // (a line folded away among what changed, or not in the preview: it is in the whole file)
      if (!box.current?.querySelector(atLine(from).find)) toFile()
    },
    jump(by: 1 | -1) {
      const next = by === 1 ? (here + 1) % places : (Math.max(here, 0) - 1 + places) % places
      setHere(next)
      setGoTo({ find: `[data-place="${next}"]` })
    },
  }
}
/** Scrolls `box` alone: `scrollIntoView` moves the page round it too. */
function toMiddle(box: HTMLElement, line: Element | null) {
  if (!line) return
  const [at, of] = [line.getBoundingClientRect(), box.getBoundingClientRect()]
  box.scrollTop += at.top - of.top - (of.height - at.height) / 2
}
const atLine = (line: number) => ({ find: `[data-line="${line}"]` })

/** A file on its tab: its name and what became of it, how it is looked at, and its lines or its preview. */
export function Viewer(props: ViewerProps) {
  const { path, gitStamp, view, projectId, live, always } = props
  const { modes, first } = modesOf(props)
  const [mode, setMode] = useState<Mode>(first)
  const [declined, setDeclined] = useState(false)
  const [history, setHistory] = useState(false)
  const text = useText(props, mode)
  const { diff, edited } = text
  const going = useGoing(text, props.lines, mode, () => modes.includes('file') && setMode('file'))
  const { width, measure } = useWidth()
  const [split, chooseSplit] = useSplit()
  const sides = mode === 'changes' && edited && (width ?? Infinity) >= TWO_COLUMNS
  return (
    <div
      className="viewer"
      onKeyDown={event => {
        if (event.key !== 'Escape' || !going.range) return
        // (first Esc lets go of the lines, the next leaves the file)
        event.stopPropagation()
        going.letGo()
      }}
    >
      <ViewerHead
        viewer={props}
        said={saidOf(props, diff.lines)}
        modes={modes}
        mode={mode}
        onMode={setMode}
        split={sides ? split : null}
        onSplit={chooseSplit}
        most={mode === 'preview' ? 0 : text.most}
        onLines={going.toLines}
        places={{ at: going.here, count: mode === 'preview' ? 0 : text.places }}
        onJump={going.jump}
        inGit={diff.git}
        onHistory={() => setHistory(!history)}
      />
      <Decision viewer={props} inGit={diff.git} />
      {history && (
        <LastOnIt projectId={projectId} path={path} stamp={gitStamp || 'asked'} onClose={() => setHistory(false)} />
      )}
      {mode === 'preview' ? (
        <Previewed
          path={path}
          kind={kindOf(path)!}
          view={view}
          projectId={projectId}
          script={{ live, always, declined, onRun: props.onRun, onDecline: setDeclined }}
          onFailed={() => setMode('file')}
        />
      ) : (
        <Text viewer={props} mode={mode} text={text} going={going} split={sides && split} measure={measure} />
      )}
    </div>
  )
}

/** Its lines; or why there are none. */
function Text({
  viewer,
  mode,
  text: { lines, unsure, diff, file },
  going: { box, range, pick, letGo, here },
  split,
  measure,
}: {
  viewer: ViewerProps
  mode: Mode
  text: Text
  going: ReturnType<typeof useGoing>
  split: boolean
  measure(el: HTMLElement | null): void
}) {
  const { path } = viewer
  const onBox = useCallback(
    (el: HTMLElement | null) => {
      box.current = el
      measure(el)
    },
    [box, measure],
  )
  const picked = () => (range && lines ? textOf(lines, range) : '')
  return (
    <div
      ref={onBox}
      className="changes-body"
      // (Selected lines can be asked about, by the file's path and their numbers: slice 80.)
      data-ask={path}
      data-ask-was={viewer.was}
      tabIndex={0}
      role="group"
      aria-label={mode === 'changes' ? `Changes in ${path}` : path}
    >
      {unsure && <p className="muted diff-note">It was written again since: what is new in it is not marked here.</p>}
      {lines?.length ? (
        <Lines path={path} lines={lines} whole={mode === 'file'} split={split} picked={range} onPick={pick} here={here}>
          {range && <AskBar range={range} text={picked} path={path} was={viewer.was} onLeave={letGo} />}
        </Lines>
      ) : mode === 'changes' ? (
        <NoChanges viewer={viewer} failed={diff.failed} empty={lines !== null} />
      ) : (
        <NoText viewer={viewer} read={file} failed={diff.failed} />
      )}
    </div>
  )
}

const within = (lines: DiffLine[], [from, to]: [number, number]) =>
  lines.filter(line => line.newNo !== null && line.newNo >= from && line.newNo <= to)
const textOf = (lines: DiffLine[], range: [number, number]) =>
  within(lines, range)
    .map(line => line.text)
    .join('\n')

const Said = ({ children }: { children: ReactNode }) => <p className="view-empty muted">{children}</p>

/** Why there is nothing to show, and what can be done with it instead: from the project's own files, not a branch's. */
const Instead = ({ viewer: { projectId, path, branch }, children }: { viewer: ViewerProps; children: ReactNode }) => (
  <div className="view-empty muted">
    <p>{children}</p>
    {!branch && !outside(path) && <FileButtons projectId={projectId} path={path} labelled />}
  </div>
)

/** Why there are no changes to show; nothing while they are read. */
function NoChanges({ viewer, failed, empty }: { viewer: ViewerProps; failed: string | undefined; empty: boolean }) {
  if (empty) return <Said>No textual difference.</Said>
  return failed ? <Instead viewer={viewer}>{failed}</Instead> : null
}

/** Why there is no text to show; nothing while it is read. */
function NoText({ viewer, read, failed }: { viewer: ViewerProps; read: Text['file']; failed: string | undefined }) {
  if (ahead(viewer.change)) return failed ? <Said>Too large to show whole: see its changes.</Said> : null
  if (read === null) return null
  // (a file outside the project is not read here: only a change to it is shown)
  if (read === 'failed') return <Said>It could not be read.</Said>
  // (a .pptx, a picture)
  if (read.binary) return <Instead viewer={viewer}>Not text: there is no code to show.</Instead>
  return <Said>Too large to show: over 256 KB.</Said>
}

/** Under the last line picked: ask about them, copy them, or let go of them. */
function AskBar({
  range: [from, to],
  text,
  path,
  was,
  onLeave,
}: {
  range: [number, number]
  text(): string
  path: string
  was: ViewerProps['was']
  onLeave(): void
}) {
  const [copied, setCopied] = useState('')
  const one = from === to
  const said = one ? `Copied line ${from}` : `Copied lines ${from} to ${to}`
  return (
    <div className="line-ask">
      <div role="group" aria-label={one ? `Line ${from}` : `Lines ${from} to ${to}`}>
        <button
          type="button"
          className="btn btn-small btn-primary"
          onClick={() => {
            onLeave()
            void askAbout({ path, was, from, to, text: text() })
          }}
        >
          <ChatCircleText size={14} aria-hidden />
          {one ? 'Ask about this line' : 'Ask about these lines'}
        </button>
        <button
          type="button"
          className="btn btn-small"
          onClick={() =>
            void navigator.clipboard?.writeText(text()).then(
              () => setCopied(said),
              () => {},
            )
          }
        >
          <Copy size={14} aria-hidden />
          <span aria-live="polite">{copied === said ? copied : 'Copy'}</span>
        </button>
        <button
          type="button"
          className="icon-btn"
          aria-label="Let go of the lines"
          title="Let go of the lines"
          onClick={onLeave}
        >
          <X size={14} />
        </button>
      </div>
    </div>
  )
}

function DecisionSaid({ change, who }: { change: FileChange; who: string }) {
  if (change.status === 'proposed')
    return (
      <span className="view-say-words">
        <b>{who} wants to change this file.</b> It is not written yet.
      </span>
    )
  if (change.status !== 'applied') return null
  const said = isBeside(change) ? `${BESIDE}.` : `${who} changed this in the project itself.`
  return <span className="view-say-words">{said}</span>
}

/** Its change waits for you, or was made in the project itself: what there is to decide. */
function Decision({
  viewer: { change, who, waiting, onNext, onDecide },
  inGit,
}: {
  viewer: ViewerProps
  inGit: boolean
}) {
  // (in git, what an agent wrote is taken back from More: git has it among the rest that changed)
  if (!change || (inGit && change.status === 'applied')) return null
  return (
    <div className="view-say" role="group" aria-label={change.status === 'proposed' ? 'Waits for you' : 'Its change'}>
      <DecisionSaid change={change} who={who ?? 'An agent'} />
      <ChangeActions change={change} onDecide={onDecide} back="Put it back as it was" />
      {change.status === 'proposed' && waiting > 1 && (
        <button type="button" className="btn btn-small" onClick={onNext}>
          Next waiting, {waiting} in all
        </button>
      )}
    </div>
  )
}
