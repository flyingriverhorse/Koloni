import type { Merge } from '../api/types'
import type { GraphNode } from './deriveGraph'
import type { Worker } from './planMap'

/**
 * "Best way" on the map: the ways of a round side by side, each a box of its own, in one frame - and, under it, those opened
 * to look at them or to mend, in none. Grouped by what is on record of each (`try_round`), whatever plan was written.
 */

/** One the Orchestrator opened, as it is grouped. */
export interface Opened {
  id: string
  /** The step it was opened for; 0: none. */
  step: number
  run: string
  from: string
  /** When it was over; null: it is not. */
  to: string | null
  /** The round it is a way of; null: it is none. */
  round: number | null
  /** When its work was taken in. */
  taken: string | null
}
export interface Crew extends Pick<CrewData, 'round'> {
  steps: number[]
  ids: string[]
}

type Tried = NonNullable<Merge['taken']>['tried']

/** One thing KOLONİ measured of a way, as it stood at one time ("Search time", "1.8 s"). */
export interface Stood {
  what: string
  value: string
}
export const stood = (tried: Tried | undefined, when: 'before' | 'now'): Stood[] =>
  (tried?.values ?? []).flatMap(one => (one[when] ? [{ what: one.what, value: one[when] }] : []))
export const told = (all: Stood[]) => all.map(({ what, value }) => `${what}: ${value}`)

/** How much of what the Orchestrator looks for holds of a way, by its own word: "3/4", and in full. */
export interface Holds {
  short: string
  whole: string
  misses: string[]
}
export function holdsOf(tried: Tried | undefined, taken: boolean): Holds | null {
  const of = tried?.looked_for
  if (!of || !tried.misses) return null
  const holds = of - tried.misses.length
  return {
    short: `${holds}/${of}`,
    // (A mend after that is on no record as one of these.)
    whole: `${holds} of ${of} things looked for hold, by the Orchestrator${taken && holds < of ? ' as it chose; what was mended since is not counted' : ''}`,
    misses: tried.misses.map(({ what, why }) => (why ? `${what} - ${why}` : what)),
  }
}

/** Of a way: what was measured of it, how much holds, whether it was taken - and why, in the Orchestrator's words - or left for another. */
export interface WayMark {
  /** What way it is: the job its opener gave it; null: not named. */
  what: string | null
  now: Stood[]
  /** Of these the one its round is told by. */
  seen?: Stood
  holds: Holds | null
  taken: boolean
  why: string | null
  left: boolean
}
/** Those that stand side by side, right under each those it opened. */
export interface CrewData {
  /** The round they are the ways of, in its frame; null: no ways, no frame. */
  round: number | null
  /** What the frame says at its right; `whole`: all of it, where more was measured than one thing. */
  note: string
  whole: string
  team: Worker[]
  /** The steps that are only its ways, one each: it stands in their place, and says their words. */
  hidden: GraphNode[]
  row: number
  running: boolean
  /** Something comes after them: they join. */
  joins: boolean
}

/** Whether what these are is over before `next` is opened: one of them was taken by then, or an answer after theirs opens it.
 *  shortcut: two jobs of one answer whose first took none are one frame - nothing on record parts them. */
function isPast(team: Opened[], next: Opened): boolean {
  if (team.some(one => one.taken !== null && one.taken <= next.from)) return true
  return team.every(one => one.to !== null && one.to <= next.from) && (next.round === null || team[0].run !== next.run)
}

/** `all`, in the order they were opened, as they stand under their steps - or, of no step, under the Orchestrator. Of those
 *  that are no way only the ones after a round: none without one. */
export function crewsOf(all: Opened[]): Crew[] {
  const crews: (Crew & { team: Opened[] })[] = []
  for (const one of all) {
    const last = crews.findLast(crew => (one.round === null ? crew.steps.includes(one.step) : crew.round !== null))
    if (!last && one.round === null) continue
    if (!last || last.round !== one.round || isPast(last.team, one)) {
      crews.push({ round: one.round, steps: [one.step], ids: [one.id], team: [one] })
      continue
    }
    last.team.push(one)
    last.ids.push(one.id)
    // (Of several steps where the plan has one for each way; of none only where none of them has any.)
    last.steps = [...new Set([...last.steps, one.step])].filter((n, _, steps) => n || steps.length === 1)
  }
  return crews
}

/** An agent's box - one at work has a line more, what it did before, from its start: it does not grow as that comes - and
 *  the gap to the next one under it (canvas.css `.step-agent`, `.step-crew`). */
const BOX_H = 50
const BEFORE_H = 17
const BETWEEN = 8
export const agentHigh = ({ look }: Pick<Worker, 'look'>) => BOX_H + (look === 'run' ? BEFORE_H : 0)
/** How far down the box of `team[at]` stands, one under the other; of as many as there are, how high they all are. */
export const agentTop = (team: Pick<Worker, 'look'>[], at = team.length) =>
  team.slice(0, at).reduce((sum, one) => sum + agentHigh(one) + BETWEEN, 0)

/** A way's box, the height of two lines under its name, and the gap between two of them. */
const WAY_W = 246
const WHY_H = 18
const GAP = 36
const IN = 26
/** How many letters of why it was taken fit on one of its two lines. */
const WHY_LINE = 30

export const saidOf = (way: WayMark) => (way.why ? `Taken: ${way.why}` : 'Taken')
const heightOf = (one: Worker) => {
  const { way } = one
  const why = way?.taken ? Math.min(2, Math.ceil(saidOf(way).length / WHY_LINE)) * WHY_H : 0
  return agentHigh(one) + (way?.what ? WHY_H : 0) + why
}

/** Where the lines to them part and join, from the frame's edges; and the room before, after and beside its boxes. */
const FORK = 17
const JOIN = 13
const roomOf = (round: number | null, count: number) =>
  round !== null
    ? { before: 38, after: 26, side: 20 }
    : count > 1
      ? { before: 24, after: 26, side: 0 }
      : { before: 0, after: 0, side: 0 }

/** Where each of them stands from the corner of their place, how big that is, and the lines that part to them and join after
 *  them: side by side where the work goes down, one under the other where it goes to the right. */
export function placesOf({ round, team, joins }: Pick<CrewData, 'round' | 'team' | 'joins'>, down: boolean) {
  const columns: Worker[][] = []
  for (const one of team) {
    if (one.under) columns.at(-1)!.push(one)
    else columns.push([one])
  }
  const { before, after, side } = roomOf(round, columns.length)
  const high = Math.max(...columns.map(([way]) => heightOf(way)))
  const deep = (column: Worker[]) => high + agentTop(column.slice(1))
  let at = side
  const boxes = columns.flatMap(column => {
    const [x, y] = down ? [at, before] : [before, at]
    at += (down ? WAY_W : deep(column)) + GAP
    return column.map((one, i) => {
      const inset = Math.min(one.under, 3) * IN
      const top = i ? y + high + BETWEEN + agentTop(column.slice(1), i - 1) : y
      return { id: one.id, x: x + inset, y: top, width: WAY_W - inset, height: i ? agentHigh(one) : high }
    })
  })
  const wide = at - GAP + side
  const foot = before + (down ? Math.max(...columns.map(deep)) : WAY_W)
  const long = foot + after
  const lines = columns.flatMap(column => {
    const { x, y } = boxes.find(box => box.id === column[0].id)!
    const middle = down ? x + WAY_W / 2 : y + high / 2
    const line = (...corners: [along: number, across: number][]) =>
      `M${corners.map(([a, b]) => (down ? `${b} ${a}` : `${a} ${b}`)).join('L')}`
    const [fork, join, end] = [before - FORK, foot + JOIN, before + (down ? deep(column) : WAY_W)]
    return [
      line([0, wide / 2], [fork, wide / 2], [fork, middle], [before, middle]),
      ...(joins ? [line([end, middle], [join, middle], [join, wide / 2], [long, wide / 2])] : []),
    ]
  })
  return {
    boxes,
    lines: before ? lines : [],
    size: down ? { width: wide, height: long } : { width: long, height: wide },
  }
}
