import { useEffect, useRef } from 'react'
import { heightOf, type Honey, honeyOf, type JarShape, next, pushed, shapeOf, still } from './honey'

/** One jar as the shelf draws it. */
export interface JarProps {
  large: boolean
  /** How full it is, 0 to 100; null: not known - no honey, its glass a dashed line. */
  left: number | null
  /** Its label: the number (or a dash) and the limit's name. */
  big: string
  word: string
  /** What is left where the plan's picks go a tier lower: a dashed line across it. */
  mark?: number | null
}

const calm = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false

/** The bubbles in the honey: how far across and how high (0 its floor, 1 full), and how large. */
const BUBBLES = [
  [-0.62, 0.2, 2],
  [0.3, 0.82, 1.6],
  [0.66, 0.42, 2.4],
  [-0.3, 0.9, 1.3],
  [0.12, 0.12, 1.8],
]

/** Draws the honey as it stands: its faces, its lit rim (the top's own line), its film, and the bubbles under it. */
function draw(honey: SVGGElement, jar: JarShape, is: Honey) {
  honey.style.display = is.now > 0.4 ? '' : 'none'
  const faces = honeyOf(jar, is)
  honey.querySelectorAll('path').forEach((path, at) => path.setAttribute('d', faces[at]))
  const under = heightOf(jar, is.now) + jar.d + 4
  honey.querySelectorAll('circle').forEach(bubble => {
    bubble.style.opacity = Number(bubble.getAttribute('cy')) > under ? '1' : '0'
  })
}

/**
 * The honey's movement: it runs in to its level once, and leans as the pointer goes over its plan's jars; still, nothing
 * is drawn. With reduced motion it stands at its level at once, and stays.
 */
function useHoney(jar: JarShape, to: number) {
  const honey = useRef<SVGGElement>(null)
  const is = useRef(still(0))
  useEffect(() => {
    const g = honey.current!
    if (calm()) {
      is.current = still(to)
      draw(g, jar, is.current)
      return
    }
    let frame = 0
    let last = 0
    const step = (at: number) => {
      // (A tab come back to goes on from where it was.)
      const then = next(jar, is.current, to, last ? Math.min(0.05, (at - last) / 1000) : 0.016)
      is.current = then ?? still(to)
      draw(g, jar, is.current)
      last = then ? at : 0
      frame = then ? requestAnimationFrame(step) : 0
    }
    const stir = (event: PointerEvent) => {
      is.current = pushed(is.current, event.movementX)
      frame ||= requestAnimationFrame(step)
    }
    const over = g.closest('button')
    over?.addEventListener('pointermove', stir)
    draw(g, jar, is.current)
    frame = requestAnimationFrame(step)
    return () => {
      cancelAnimationFrame(frame)
      over?.removeEventListener('pointermove', stir)
    }
  }, [jar, to])
  return honey
}

const LARGE = shapeOf(true)
const SMALL = shapeOf(false)

/** The glass: its outline (dashed where nothing is known), the edges of its front face, and where light falls on it. */
function Glass({ jar, known }: { jar: JarShape; known: boolean }) {
  const { s, cx, top, shoulder, floor, d } = jar
  const neck = s * 0.72
  return (
    <>
      <path
        className={known ? 'jar-pane' : 'jar-pane jar-unread'}
        d={`M${cx - neck} ${top}C${cx - neck} ${top + 9} ${cx - s} ${top + 5} ${cx - s} ${shoulder + 3}V${floor}L${cx - s / 2} ${floor + d}H${cx + s / 2}L${cx + s} ${floor}V${shoulder + 3}C${cx + s} ${top + 5} ${cx + neck} ${top + 9} ${cx + neck} ${top}Z`}
      />
      <path
        className="jar-fold"
        d={`M${cx - s / 2} ${floor + d}V${shoulder + d}Q${cx - s / 2} ${top + 8} ${cx - neck / 2} ${top + 3}M${cx + s / 2} ${floor + d}V${shoulder + d}Q${cx + s / 2} ${top + 8} ${cx + neck / 2} ${top + 3}`}
      />
      {known && (
        <>
          <path className="jar-light" strokeWidth={s * 0.09} d={`M${cx - s * 0.78} ${shoulder + 12}V${floor - 14}`} />
          <path
            className="jar-light"
            strokeWidth={2.4}
            d={`M${cx - s * 0.4} ${shoulder + 10}V${shoulder + 26}M${cx + s * 0.82} ${shoulder + 14}V${floor - 24}`}
          />
        </>
      )}
    </>
  )
}

/** The mouth: the large jar's wooden lid, the small one's open rim. */
function Mouth({ jar, large }: { jar: JarShape; large: boolean }) {
  const { cx, top, s } = jar
  const neck = s * 0.72
  if (!large) return <ellipse className="jar-mouth" cx={cx} cy={top} rx={neck} ry={4.4} />
  return (
    <>
      <path
        fill="url(#jar-lid)"
        d={`M${cx - neck - 4} 9V${top + 1}A${neck + 4} 6 0 0 0 ${cx + neck + 4} ${top + 1}V9Z`}
      />
      <ellipse className="jar-lid-top" cx={cx} cy={9} rx={neck + 4} ry={6} />
      <ellipse className="jar-lid-ring" cx={cx} cy={9} rx={neck - 5} ry={3.8} />
    </>
  )
}

/** Its paper label: the number, and under it the limit's name. */
function Label({ jar, large, big, word }: { jar: JarShape; large: boolean; big: string; word: string }) {
  const { s, cx, floor } = jar
  const [width, height, up] = large ? [s * 1.22, 41, 20] : [s * 1.62, 34, 9]
  const y = floor - height - up
  // (A long amount in smaller figures: it stays on the label.)
  const size = !large ? 15 : big.length > 7 ? 12 : big.length > 4 ? 17 : 20
  return (
    <>
      <rect className="jar-tag" x={cx - width / 2} y={y} width={width} height={height} rx={4} />
      <text className="jar-big" x={cx} y={y + (large ? 20 : 15)} fontSize={size}>
        {big}
      </text>
      <text className="jar-word" x={cx} y={y + height - 6}>
        {word}
      </text>
    </>
  )
}

/** A jar of what is left. A picture alone: its plan's button says all of it in words. */
export function Jar({ large, left, big, word, mark }: JarProps) {
  const jar = large ? LARGE : SMALL
  const honey = useHoney(jar, left ?? 0)
  const { s, cx, d } = jar
  const at = mark == null ? 0 : heightOf(jar, mark)
  return (
    <svg width={jar.width} height={jar.height} viewBox={`0 0 ${jar.width} ${jar.height}`} aria-hidden="true">
      <g ref={honey} style={{ display: 'none' }}>
        <path fill="url(#jar-left)" />
        <path fill="url(#jar-right)" />
        <path fill="url(#jar-front)" />
        <path fill="url(#jar-light)" />
        <path fill="url(#jar-top)" className="jar-surface" />
        <path fill="url(#jar-front)" className="jar-film" />
        {large &&
          BUBBLES.map(([x, y, r]) => (
            <circle key={x} className="jar-bubble" cx={cx + x * s * 0.8} cy={heightOf(jar, y * 100)} r={r} />
          ))}
      </g>
      <Glass jar={jar} known={left !== null} />
      {mark != null && (
        <path className="jar-mark" d={`M${cx - s} ${at}L${cx - s / 2} ${at + d}H${cx + s / 2}L${cx + s} ${at}`} />
      )}
      <Mouth jar={jar} large={large} />
      <Label jar={jar} large={large} big={big} word={word} />
    </svg>
  )
}

/** The colours the jars share, once on the shelf: each is a gradient, which only an SVG of the page can name. */
export function JarColours() {
  const stops = (...all: [number, string][]) =>
    all.map(([at, name]) => <stop key={at} offset={at} className={`jar-stop-${name}`} />)
  return (
    <svg width={0} height={0} className="jar-colours" aria-hidden="true">
      <defs>
        <linearGradient id="jar-front" x1={0} y1={0} x2={0} y2={1}>
          {stops([0, 'bright'], [0.55, 'honey'], [1, 'deep'])}
        </linearGradient>
        <linearGradient id="jar-left" x1={0} y1={0} x2={1} y2={1}>
          {stops([0, 'honey'], [1, 'deep'])}
        </linearGradient>
        <linearGradient id="jar-right" x1={1} y1={0} x2={0} y2={1}>
          {stops([0, 'honey'], [1, 'dark'])}
        </linearGradient>
        <radialGradient id="jar-light" cx={0.5} cy={0.62} r={0.55}>
          {stops([0, 'glow'], [1, 'none'])}
        </radialGradient>
        <linearGradient id="jar-top" x1={0} y1={0} x2={1} y2={1}>
          {stops([0, 'light'], [1, 'bright'])}
        </linearGradient>
        <linearGradient id="jar-lid" x1={0} y1={0} x2={1} y2={0}>
          {stops([0, 'wood-dark'], [0.3, 'wood-light'], [0.55, 'wood'], [1, 'wood-dark'])}
        </linearGradient>
      </defs>
    </svg>
  )
}
