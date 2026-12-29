import { Fragment, type MouseEvent, type ReactNode, memo, useEffect, useMemo, useRef, useState } from 'react'
import { Sign } from '../changes/DiffView'
import type { DiffLine } from '../changes/parseDiff'
import {
  type Fold,
  type LineRange,
  type Piece,
  between,
  goneAt,
  numberIn,
  piecesOf,
  placesOf,
  rowsOf,
  withMark,
} from '../changes/pieces'
import { useColours } from '../changes/useColours'
import { useApp } from '../state/store'

export const manyLines = (n: number) => (n === 1 ? '1 line' : `${n} lines`)

/** Where a line differs from the one across from it. */
type Marked = [from: number, to: number] | undefined

interface LineProps {
  as: 'line' | 'half'
  no: number | null
  /** The line's number in the file as it is now: what it is picked by. */
  now: number | null
  kind: DiffLine['kind']
  text: string
  html: string | null
  from?: number
  to?: number
  picked?: boolean
  /** The place that changed it begins, by its number; and whether that is the one gone to. */
  place?: number
  here?: boolean
  /** The first line a fold showed: it takes the focus (from the script only: not a tab stop). */
  shown?: boolean
  /** Its number opens this file at it, as it is on this branch. */
  path?: string
  branch?: string | null
}

/** One line. (Kept as it is while its own does not change: a file may have thousands, and lines are picked by dragging.) */
export const Line = memo(function Line(p: LineProps) {
  const marked = p.from !== undefined && p.to !== undefined
  const className = [`diff-${p.as}`, `diff-${p.kind}`, p.picked && 'line-picked', p.here && 'line-here']
  return (
    <div
      className={className.filter(Boolean).join(' ')}
      data-line={p.now ?? undefined}
      data-removed={p.kind === 'del' ? p.no : undefined}
      data-place={p.place}
      {...(p.shown && { 'data-focus': '', tabIndex: -1 })}
    >
      {p.path !== undefined && p.now !== null ? (
        <button
          type="button"
          className="diff-no"
          aria-label={`Open at line ${p.now}`}
          onClick={() => useApp.getState().openFiles(p.path, { from: p.now!, to: p.now! }, p.branch)}
        >
          {p.no}
        </button>
      ) : (
        <span className="diff-no">{p.no}</span>
      )}
      <Sign kind={p.kind} />
      {/* (highlight.js's own output, which escapes the text: the only HTML set here) */}
      {p.html !== null ? (
        <span
          className="diff-text"
          dangerouslySetInnerHTML={{ __html: marked ? withMark(p.html, p.from!, p.to!) : p.html }}
        />
      ) : marked ? (
        <span className="diff-text">
          {p.text.slice(0, p.from)}
          <mark>{p.text.slice(p.from, p.to)}</mark>
          {p.text.slice(p.to)}
        </span>
      ) : (
        <span className="diff-text">{p.text}</span>
      )}
    </div>
  )
})

/** For each changed line that has one across from it, what of it differs. */
export function differing(lines: DiffLine[]): Marked[] {
  const out: Marked[] = []
  for (const start of placesOf(lines)) {
    const { count, replaced } = goneAt(lines, start)
    for (let k = 0; replaced && k < count && lines[start + count + k]?.kind === 'add'; k++) {
      const found = between(lines[start + k].text, lines[start + count + k].text)
      if (!found) continue
      out[start + k] = [found.from, found.before]
      out[start + count + k] = [found.from, found.after]
    }
  }
  return out
}

/** Lines that went, in the file as it is now: shut or opened there. */
type Gone = { gone: number }
/** The whole file: each run of removed lines one thin line, and - opened - they under it. */
function wholeOf(lines: DiffLine[], opened: ReadonlySet<number>): (Piece | Gone)[] {
  const out: (Piece | Gone)[] = []
  for (let i = 0; i < lines.length; i++) {
    if (lines[i].kind === 'hunk') continue
    if (lines[i].kind !== 'del') {
      out.push(i)
      continue
    }
    const { count } = goneAt(lines, i)
    out.push({ gone: i })
    if (opened.has(i)) for (let k = 0; k < count; k++) out.push(i + k)
    i += count - 1
  }
  return out
}

interface Props {
  path: string
  lines: DiffLine[]
  /** All of the file, lines that went behind a thin line; else what changed, with the rest folded. */
  whole: boolean
  /** Before and after side by side. */
  split?: boolean
  picked: LineRange | null
  onPick(from: number, to: number, removed: boolean): void
  /** Under the last line picked. */
  children?: ReactNode
  /** The place that changed gone to last, by its number. */
  here: number
}

/**
 * A file's lines in the Workspace: what changed, or the whole file. A line is picked by its number, more by dragging over
 * them or with Shift. In the whole file a thin line stands where lines went, and opens them.
 */
export function Lines({ path, lines, whole, split = false, picked, onPick, children, here }: Props) {
  const [opened, setOpened] = useState<ReadonlySet<number>>(new Set())
  const [gone, setGone] = useState<ReadonlySet<number>>(new Set())
  const [focus, setFocus] = useState<number | null>(null)
  const box = useRef<HTMLDivElement>(null)
  const { html, large } = useColours(lines, path)
  const places = useMemo(() => new Map(placesOf(lines).map((i, n) => [i, n])), [lines])
  const differs = useMemo(() => (whole ? [] : differing(lines)), [lines, whole])
  useEffect(() => {
    if (focus !== null) box.current?.querySelector<HTMLElement>('[data-focus]')?.focus()
  }, [focus])
  // Where a drag over the numbers began; null: none is on.
  const [from, setFrom] = useState<{ no: number; removed: boolean } | null>(null)
  const pressed = useRef({ x: 0, y: 0 })
  useEffect(() => {
    const end = () => setFrom(null)
    window.addEventListener('mouseup', end)
    return () => window.removeEventListener('mouseup', end)
  }, [])
  const lineAt = (event: MouseEvent) =>
    (event.target as Element).closest<HTMLElement>('[data-line], [data-removed]')?.dataset
  function onMouseDown(event: MouseEvent) {
    if (event.button !== 0 || !(event.target as Element).closest('.diff-no')) return
    const data = lineAt(event)
    if (!data) return
    const removed = data.removed !== undefined
    const at = Number(data.removed ?? data.line)
    // (nor is text selected as the pointer goes on)
    event.preventDefault()
    pressed.current = { x: event.clientX, y: event.clientY }
    const first = event.shiftKey && picked?.removed === removed ? picked.from : at
    setFrom({ no: first, removed })
    onPick(first, at, removed)
  }
  function onMouseOver(event: MouseEvent) {
    // (a pointer that stood still while the lines moved under it, at the file's end, drags nothing)
    const still = event.clientX === pressed.current.x && event.clientY === pressed.current.y
    if (!from || still) return
    const at = lineAt(event)?.[from.removed ? 'removed' : 'line']
    if (at) onPick(from.no, Number(at), from.removed)
  }

  const line = (i: number, as: 'line' | 'half' = 'line', old = false) => {
    const { kind, text, oldNo, newNo } = lines[i]
    const now = old ? null : newNo
    // (in the whole file lines that went are their thin line's)
    const place = whole && kind === 'del' ? undefined : places.get(i)
    return (
      <Line
        as={as}
        no={now ?? oldNo}
        now={now}
        kind={kind}
        text={text}
        html={html?.[i] ?? null}
        from={differs[i]?.[0]}
        to={differs[i]?.[1]}
        picked={picked !== null && numberIn(lines[i], picked, old) !== null}
        place={place}
        here={place !== undefined && place === here}
        shown={now !== null && kind === 'ctx' && focus !== null && oldNo === focus}
      />
    )
  }
  const fold = (piece: Fold) => (
    <button
      type="button"
      className="line-fold"
      disabled={!piece.sent}
      onClick={() => {
        setOpened(new Set([...opened, piece.at]))
        setFocus(piece.at)
      }}
    >
      <span>
        {piece.sent ? 'Show ' : ''}
        {manyLines(piece.count)}
        {piece.sent ? ', unchanged' : ' unchanged'}
      </span>
    </button>
  )
  const thin = (i: number) => {
    const { count, replaced } = goneAt(lines, i)
    const open = gone.has(i)
    const place = places.get(i)
    return (
      <button
        type="button"
        className={`line-gone${place === here ? ' line-here' : ''}`}
        data-place={place}
        aria-expanded={open}
        onClick={() => setGone(new Set(open ? [...gone].filter(one => one !== i) : [...gone, i]))}
      >
        <span>
          {manyLines(count)} {replaced ? 'replaced' : 'removed'} here, {open ? 'hide' : 'show'}
        </span>
      </button>
    )
  }
  // (once let go: put under each line dragged over it is laid out anew each time)
  const drawn = (key: number, of: number | null, piece: ReactNode) => (
    <Fragment key={key}>
      {piece}
      {!from && picked && of !== null && numberIn(lines[of], picked) === picked.to && children}
    </Fragment>
  )
  const pieces = whole ? wholeOf(lines, gone) : piecesOf(lines, opened)
  return (
    <>
      {large && <p className="muted diff-note">plain text, file too large to colour</p>}
      <div
        ref={box}
        className={`diff mono${whole ? ' line-whole' : split ? ' diff-split' : ''}`}
        onMouseDown={onMouseDown}
        onMouseOver={onMouseOver}
      >
        {split && !whole
          ? rowsOf(lines, pieces as Piece[]).map((row, key) =>
              Array.isArray(row)
                ? drawn(
                    key,
                    picked?.removed ? row[0] : row[1],
                    <div className="diff-row">
                      {row[0] === null ? <div className="diff-half diff-none" /> : line(row[0], 'half', true)}
                      {row[1] === null ? <div className="diff-half diff-none" /> : line(row[1], 'half')}
                    </div>,
                  )
                : drawn(key, null, fold(row)),
            )
          : pieces.map((piece, key) =>
              typeof piece === 'number'
                ? drawn(key, piece, line(piece))
                : drawn(key, null, 'gone' in piece ? thin(piece.gone) : fold(piece)),
            )}
      </div>
    </>
  )
}
