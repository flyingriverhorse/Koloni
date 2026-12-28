import { useEffect, useMemo, useRef, useState } from 'react'
import { errorText } from '../api/client'
import { type DiffLine, parseDiff } from './parseDiff'
import { type Fold, piecesOf, rowsOf } from './pieces'
import { useColours } from './useColours'

const SIGNS = { add: ['+', 'added '], del: ['−', 'removed '] } as const

/** Not in colour only: a sign to see, and a word for a screen reader. */
export function Sign({ kind }: { kind: DiffLine['kind'] }) {
  if (kind !== 'add' && kind !== 'del') return <span className="diff-sign" />
  return (
    <>
      <span className="diff-sign" aria-hidden>
        {SIGNS[kind][0]}
      </span>
      <span className="visually-hidden">{SIGNS[kind][1]}</span>
    </>
  )
}

interface Props {
  diff: string
  /** The file's name: its language colours it (slice 42a). */
  path?: string
  /** Before and after side by side. */
  split?: boolean
  /** Reads the diff with all of the file around it: what lies between the hunks then opens. */
  readWhole?: () => Promise<string>
}

/**
 * A unified diff as numbered lines, what did not change folded past a few lines beside a change;
 * `split` puts before and after side by side. A fold opens on a click, and the focus goes to the
 * first line it showed.
 */
export function DiffView({ diff, path, split = false, readWhole }: Props) {
  // The whole file's diff, once read - for this diff only.
  const [whole, setWhole] = useState<{ of: string; diff: string } | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const [opened, setOpened] = useState<ReadonlySet<number>>(new Set())
  const [focus, setFocus] = useState<number | null>(null)
  const box = useRef<HTMLDivElement>(null)
  const shown = whole?.of === diff ? whole.diff : diff
  const lines = useMemo(() => parseDiff(shown), [shown])
  // (highlight.js's own output, which escapes the text: the only HTML set here)
  const { html, large } = useColours(lines, path)
  useEffect(() => {
    if (focus !== null) box.current?.querySelector<HTMLElement>('[data-focus]')?.focus()
  }, [focus])
  if (lines.length === 0) return <p className="muted diff-empty">No textual difference.</p>

  function open(fold: Fold) {
    const shows = () => {
      setOpened(new Set([...opened, fold.at]))
      setFocus(fold.at)
    }
    if (fold.sent) return shows()
    readWhole?.().then(
      read => {
        setWhole({ of: diff, diff: read })
        shows()
      },
      error => setFailed(errorText(error)),
    )
  }
  const text = (i: number) =>
    html?.[i] != null ? (
      <span className="diff-text" dangerouslySetInnerHTML={{ __html: html[i] }} />
    ) : (
      <span className="diff-text">{lines[i].text}</span>
    )
  // The first line a fold showed takes the focus (from the script only: not a tab stop).
  const focusOf = (i: number | null) =>
    i !== null && lines[i].kind === 'ctx' && lines[i].oldNo === focus ? { 'data-focus': '', tabIndex: -1 } : {}
  const fold = (piece: Fold, key: number) =>
    piece.sent || readWhole ? (
      <button key={key} type="button" className="diff-fold" onClick={() => open(piece)}>
        {piece.count} unchanged lines <span aria-hidden>▸</span>
      </button>
    ) : (
      <div key={key} className="diff-fold">
        {piece.count} unchanged lines
      </div>
    )
  const half = (i: number | null, side: 'oldNo' | 'newNo') =>
    i === null ? (
      <div className="diff-half diff-none" />
    ) : (
      <div className={`diff-half diff-${lines[i].kind}`}>
        <span className="diff-no">{lines[i][side]}</span>
        <Sign kind={lines[i].kind} />
        {text(i)}
      </div>
    )
  const pieces = piecesOf(lines, opened)
  // shortcut: what follows the last hunk sent is not counted (the diff does not say how long the file is); upgrade if it is missed.
  return (
    <>
      {large && <p className="muted diff-note">plain text, file too large to colour</p>}
      {failed && (
        <p className="muted diff-note" role="status">
          {failed}
        </p>
      )}
      {split ? (
        <div ref={box} className="diff diff-split mono">
          {rowsOf(lines, pieces).map((row, key) =>
            Array.isArray(row) ? (
              <div key={key} className="diff-row" {...focusOf(row[0])}>
                {half(row[0], 'oldNo')}
                {half(row[1], 'newNo')}
              </div>
            ) : (
              fold(row, key)
            ),
          )}
        </div>
      ) : (
        <div ref={box} className="diff mono">
          {pieces.map((piece, key) =>
            typeof piece === 'number' ? (
              <div key={key} className={`diff-line diff-${lines[piece].kind}`} {...focusOf(piece)}>
                <span className="diff-no">{lines[piece].oldNo ?? ''}</span>
                <span className="diff-no">{lines[piece].newNo ?? ''}</span>
                <Sign kind={lines[piece].kind} />
                {text(piece)}
              </div>
            ) : (
              fold(piece, key)
            ),
          )}
        </div>
      )}
    </>
  )
}
