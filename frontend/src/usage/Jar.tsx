import { useId } from 'react'
import { GLASS, GlassJar } from '../shell/GlassJar'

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

/** How far down the honey's top is with so many percent left: from the glass's foot to a little under the lid. */
const levelOf = (percent: number) => 162 - 1.04 * percent

/** The honey at its level, within the glass. Its top is a wave wider than the jar: it moves by half its length. */
function Honey({ left }: { left: number }) {
  const glass = useId()
  return (
    <>
      <clipPath id={glass}>
        <path d={GLASS} />
      </clipPath>
      <g clipPath={`url(#${glass})`}>
        <g className="jar-level" style={{ transform: `translateY(${levelOf(left)}px)` }}>
          <g className="jar-wave">
            <path
              className="jar-film"
              d="M-60 0Q-35 -7 -10 0T40 0T90 0T140 0T190 0T240 0V9Q215 16 190 9T140 9T90 9T40 9T-10 9T-60 9Z"
            />
            <path d="M-60 9Q-35 2 -10 9T40 9T90 9T140 9T190 9T240 9V190H-60Z" />
          </g>
        </g>
      </g>
    </>
  )
}

/** Its paper label: the number, and under it the limit's name. Narrower than the glass: the honey is seen beside it. */
function Label({ large, big, word }: Pick<JarProps, 'large' | 'big' | 'word'>) {
  // (The small jar is drawn smaller: its letters are larger here, to be read there.)
  const [width, bigSize, wordSize] = large ? [72, 22, 12] : [86, 25, 17]
  // (A long one in smaller letters: it stays on the label.)
  const fit = (text: string, most: number) => Math.min(most, (1.5 * width) / text.length)
  return (
    <>
      <rect className="jar-paper" x={65 - width / 2} y={92} width={width} height={50} rx={3} />
      <text className="jar-big" x={65} y={115} fontSize={fit(big, bigSize)}>
        {big}
      </text>
      <text className="jar-word" x={65} y={134} fontSize={fit(word, wordSize)}>
        {word}
      </text>
    </>
  )
}

/** A jar of what is left. A picture alone: its plan's button says all of it in words. */
export function Jar({ large, left, big, word, mark }: JarProps) {
  return (
    <GlassJar
      className={`${large ? 'jar-large' : 'jar-small'}${left === null ? ' jar-unread' : ''}`}
      viewBox="10 0 110 162"
      honey={!!left && <Honey left={left} />}
    >
      {mark != null && (
        <g className="jar-mark">
          <path d={`M15 ${levelOf(mark)}H115`} />
          <path d={`M15 ${levelOf(mark)}H115`} />
        </g>
      )}
      <Label large={large} big={big} word={word} />
    </GlassJar>
  )
}
