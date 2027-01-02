import { type Edge, MarkerType, type Node, type NodeChange } from '@xyflow/react'
import { type KeyboardEvent, useEffect, useMemo, useRef, useState } from 'react'
import { asksNow } from '../agents/agentParts'
import { api, errorText } from '../api/client'
import type { CanvasDrawn, CanvasThing } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import type { GraphNode } from './deriveGraph'
import { agentOf } from './foldGraph'
import {
  DRAWN,
  type Point,
  across,
  arrange,
  firstWords,
  freeIn,
  groupAt,
  isArrow,
  isDrawn,
  isGroupOf,
  isOfWork,
  laidNow,
  leastOf,
  MOST,
  sidesOf,
  takesAll,
} from './drawn'
import type { DrawnData } from './DrawnNodes'
import { sketchOf } from './sketch'
import type { Rect, Size } from './viewport'
import { type CanvasPut, boxSize, boxesIn } from './work'

/** What of the Canvas is shown: the work and the drawings, or one of them. */
export type Shown = 'both' | 'work' | 'drawings'

const NONE: ReadonlySet<string> = new Set()
const NOTHING: CanvasDrawn = { seq: 0, things: [], undo: false, redo: false }
/** About a note's size, until it is measured. */
const ABOUT: Size = { width: 240, height: 88 }
const CHART: Size = { width: 322, height: 280 }
/** A box to draw with: a note made this big, which the user resizes. */
const BOX: [number, number] = [200, 120]
/** How big a new one is while its words are written: the box, or a note's field (canvas.css). */
export const newSize = (box?: 'box'): Size => (box ? { width: BOX[0], height: BOX[1] } : { width: 360, height: 156 })
/** Arrow keys move a thing a little each: kept once they rest. */
export const REST_MS = 300
/** With Alt they make it wider, narrower, higher, lower. */
const STEP = 20
const SIZES: Record<string, [number, number]> = {
  ArrowRight: [STEP, 0],
  ArrowLeft: [-STEP, 0],
  ArrowDown: [0, STEP],
  ArrowUp: [0, -STEP],
}
/** A group lies under the work's lines and boxes: those in it are drawn on it. Picked, React Flow lifts it by 1,000. */
const UNDER = -2000
/** Of two notes that were given a size the bigger lies under the other - between a group and the rest -, picked too: small
 *  boxes stay in sight on the big one they were drawn on. */
const depth = ({ width, height }: Size, picked: boolean) => -Math.ceil((width * height) / 20_000) - (picked ? 1000 : 0)

/** What a screen reader calls it. */
function calledOf(thing: CanvasThing): string {
  const kind = isGroupOf(thing) ? 'Group' : thing.chart ? 'Chart' : thing.by === 'user' ? 'Your note' : 'Drawing'
  return `${kind}: ${firstWords(thing)}${thing.fold ? ', folded' : ''}`
}
const wordsOf = (thing: CanvasThing) => (isGroupOf(thing) ? 'title' : 'text')

const whole = ([x, y]: [number, number]): [number, number] => [Math.round(x), Math.round(y)]
const same = (a: [number, number], b: [number, number]) => String(whole(a)) === String(whole(b))

interface Patch {
  put?: CanvasPut[]
  remove?: string[]
  laid?: Record<string, number[]>
}

/** Words being written: of which thing as it was when they were opened, and, once let go of, what they are. */
interface Draft {
  thing: CanvasThing
  said?: string
  open: boolean
}

/** The button that adds a note: where the keys go on once a thing is gone. */
export const ADD = 'drawn-add'
const newId = (kind: string) => `${kind}-${Math.random().toString(36).slice(2, 10)}`
const toAdd = () => document.querySelector<HTMLElement>(`.${ADD}`)?.focus({ preventScroll: true })

const BAR = 44 // px, from the canvas's top to under Undo and the switch
/** The part of the canvas something is fitted in: under Undo and the switch, where those are there. */
export const underBar = (part: Rect): Rect =>
  document.querySelector('.drawn-bar') ? { ...part, y: part.y + BAR, height: part.height - BAR } : part

/** The corner of the drawings' area; it stands while one writes there, though the work beside it grows. */
export function useCorner(beside: Point, writing: boolean): Point {
  const [corner, setCorner] = useState(beside)
  if (writing || (corner.x === beside.x && corner.y === beside.y)) return corner
  setCorner(beside)
  return beside
}

/** The work as the canvas draws it now: the turn's nodes, how big they were measured, which way it goes, what is picked. */
interface Work {
  nodes: GraphNode[]
  sizes: Record<string, Size>
  down: boolean
  picked: string | null
  /** The place the user is taken to (tour.ts): a box of the work among the drawings is unfolded, as one picked. */
  taken: string | null
}

/**
 * What the Orchestrator and the user drew on a chat's Canvas (app/canvas.py), and the user's hands on it. Read again when
 * the chat's state knows of a newer change than is held here; a chat with nothing drawn asks for nothing.
 * (One chat's: the canvas is made anew for another, App.tsx.) `touched`: the user picked a drawn thing, or writes.
 * A group may hold boxes of the work too: which, and where in it, is said here (`boxes`, `spot`); they are drawn as the
 * work's nodes (useWork.ts).
 */
export function useDrawn(state: ConvState | null, touched: () => void, work: Work) {
  const path = state ? `/conversations/${state.conversation.id}/canvas` : null
  const [held, setHeld] = useState(NOTHING)
  const [error, setError] = useState<string | null>(null)
  const [shown, setShown] = useState<Shown>('both')
  const [picked, setPicked] = useState<ReadonlySet<string>>(NONE)
  // An arrow being drawn by the keys or a tap: from this thing to the next one picked. And "Do this", open, and for what.
  const [linking, setLinking] = useState<string | null>(null)
  const [making, make] = useState<'picked' | 'all' | null>(null)
  const [measured, setMeasured] = useState<Record<string, Size>>({})
  // On their way: what the user drags or moves, by its node's place; what they resize; the words they write, which
  // nothing that comes meanwhile takes from them.
  const [moved, setMoved] = useState<{ at: Record<string, Point>; rests: boolean } | null>(null)
  const [resized, setResized] = useState<{ id: string; size: Size; from: Size; rests?: boolean } | null>(null)
  const [drafts, setDrafts] = useState<Record<string, Draft>>({})
  // What of the work was put where these are (useWork.ts), from the corner of their area.
  const [inWay, setInWay] = useState<Rect[]>([])
  const writing = Object.values(drafts).some(draft => draft.open)
  // (For what moves the view: read when it is about to.)
  const writes = useRef(false)
  useEffect(() => void (writes.current = writing))

  const take = (got: CanvasDrawn) => setHeld(was => (got.seq >= was.seq ? got : was))
  const newest = state?.canvasSeq ?? 0
  const behind = newest > held.seq
  useEffect(() => {
    if (!path || !behind) return
    const gone = new AbortController()
    api.get<CanvasDrawn>(path, gone.signal).then(
      got => {
        take(got)
        setError(null)
      },
      (err: unknown) => {
        if (!gone.signal.aborted) setError(errorText(err))
      },
    )
    return () => gone.abort()
  }, [path, newest, behind])

  /** One change sent; whether it was taken. What is refused is said, and what stands stays. */
  const sent = async (change: Promise<CanvasDrawn>) => {
    try {
      take(await change)
      setError(null)
      return true
    } catch (err) {
      setError(errorText(err))
      return false
    }
  }
  const save = (patch: Patch) => sent(api.patch<CanvasDrawn>(path!, patch))
  const go = (way: 'undo' | 'redo') => void sent(api.post<CanvasDrawn>(`${path}/${way}`))

  // The words being written stand over what is there - the thing itself gone meanwhile too.
  const stands = (id: string) => held.things.some(one => one.id === id)
  const worded = (one: CanvasThing): CanvasThing => {
    const draft = drafts[one.id]
    return draft ? { ...one, [wordsOf(one)]: draft.said ?? draft.thing[wordsOf(one)] } : one
  }
  const gone = Object.values(drafts).flatMap(({ thing }) => (stands(thing.id) ? [] : [thing]))
  const things = [...held.things.filter(one => !isOfWork(one)), ...gone].map(worded)
  const records = useMemo(() => held.things.filter(isOfWork), [held.things])
  const { nodes: own } = work
  const at = work.picked && agentOf(state, work.picked)
  const { taken } = work
  const agents = state?.agents
  const asking = useMemo(
    () => new Set(state?.agents.filter(one => asksNow(state, one)).map(one => `agent:${one.id}`)),
    [state],
  )
  const boxes = useMemo(
    () => (shown === 'both' ? boxesIn(own, held.things, agents ?? [], asking, [at, taken]) : []),
    [own, held.things, agents, asking, at, taken, shown],
  )
  // (Another box of the work is picked: the thing drawn that was is let go of.)
  const [other, setOther] = useState(work.picked)
  if (other !== work.picked) {
    setOther(work.picked)
    if (work.picked) setPicked(NONE)
  }
  // Folded away with its group: a text all the same while one writes in it.
  const isAway = (one: CanvasThing) => !drafts[one.id]?.open && !!held.things.find(box => box.id === one.in)?.fold
  const away = [...things.filter(isAway), ...boxes.filter(box => box.hidden)]
  const seen = [...things, ...boxes].filter(one => !away.includes(one))
  const nodeBy = new Map(own.map(node => [node.id, node]))
  const sized = (one: CanvasThing): CanvasThing =>
    one.id === resized?.id ? { ...one, size: [resized.size.width, resized.size.height] } : one
  const sizeOf = ({ id, size, chart }: CanvasThing): Size => {
    const node = nodeBy.get(id)
    if (node) return boxSize(node, work.sizes, work.down)
    return size ? { width: size[0], height: size[1] } : (measured[id] ?? (chart ? CHART : ABOUT))
  }
  const places = arrange(seen.map(sized), sizeOf, inWay)
  const laid = (but: string[] = []) => laidNow(seen, places, but)
  const thingOf = (id: string) => things.find(one => one.id === id)

  /** What was sent of a move is no longer on its way: what was moved on since stays so. */
  const arrived = (at: Record<string, Point>) =>
    setMoved(now => {
      const left = Object.entries(now?.at ?? {}).filter(([id, to]) => to !== at[id])
      return now && left.length > 0 ? { ...now, at: Object.fromEntries(left) } : null
    })

  /** What was moved, where it was let go of: in the group it was dropped on, or out of its own. */
  const putDown = async (drop: NonNullable<typeof moved>) => {
    const put = Object.entries(drop.at).flatMap(([id, at]) => {
      const [thing, place, stood] = [thingOf(id), places.get(id), across(things, places, id)]
      if (!thing || !place || !stood) return []
      const here = { ...stood, x: stood.x + at.x - place.x, y: stood.y + at.y - place.y }
      const group = isGroupOf(thing) ? null : (groupAt(things, places, here) ?? null)
      const box = group && places.get(group)
      const to: [number, number] = box ? [here.x - box.x, here.y - box.y] : [here.x, here.y]
      const other = group !== (thing.in ?? null)
      if (!other && same(to, [place.x, place.y])) return []
      return [{ id, at: whole(to), ...(other && { in: group }) }]
    })
    if (put.length > 0) await save({ put, laid: laid(Object.keys(drop.at)) })
    arrived(drop.at)
  }
  useEffect(() => {
    if (!moved?.rests) return
    const rest = window.setTimeout(() => void putDown(moved), REST_MS)
    return () => window.clearTimeout(rest)
    // (As things stood when it came to rest: a change that comes within that moment does not start it anew.)
    // shortcut: a move in the last 300 ms before another chat is opened is not kept; send it on leaving if that is missed.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [moved])

  const keepSize = async (id: string, size: Size) => {
    const from = resized?.id === id ? resized.from : places.get(id)
    if (!from || same([size.width, size.height], [from.width, from.height])) return setResized(null)
    const now = { id, size, from }
    setResized(now)
    await save({ put: [{ id, size: whole([size.width, size.height]) }], laid: laid() })
    setResized(was => (was === now ? null : was))
  }

  useEffect(() => {
    if (!resized?.rests) return
    const rest = window.setTimeout(() => void keepSize(resized.id, resized.size), REST_MS)
    return () => window.clearTimeout(rest)
    // (As a move that rests, above.)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resized])
  /** Made wider or higher by the keys. */
  const grow = (id: string, [wider, higher]: [number, number]) => {
    const [thing, place] = [thingOf(id), places.get(id)]
    if (!thing || !place || thing.fold) return
    const least = leastOf(thing)
    const size = {
      width: Math.min(MOST, Math.max(least.width, place.width + wider)),
      height: Math.min(MOST, Math.max(least.height, place.height + higher)),
    }
    setResized(was => ({ id, size, from: was?.id === id ? was.from : place, rests: true }))
  }

  /** An arrow of the user's, from one drawn thing to another; the one that is there already stands. */
  const connect = (from: string, to: string) => {
    setLinking(null)
    const isThere = things.some(one => one.from === from && one.to === to)
    const [source, target] = [thingOf(from), thingOf(to)]
    if (from === to || isThere || !source || !target || isArrow(source) || isArrow(target)) return
    void save({ put: [{ id: newId('arrow'), from, to }], laid: laid() })
  }

  const edit = (id: string) => {
    const thing = thingOf(id)
    // (A chart has no words of its own: what it is of is the Orchestrator's to change.)
    if (!thing || isArrow(thing) || thing.chart) return
    touched()
    // (Words that were refused, or are on their way, go on from there.)
    setDrafts(all => ({ ...all, [id]: { thing, ...all[id], open: true } }))
  }
  /** The words of `id` as `next` has them, null: done with; given `was`, only while they are still those. */
  const redraft = (id: string, next: Draft | null, was?: Draft) =>
    setDrafts(all => {
      if (was && all[id] !== was) return all
      const { [id]: _done, ...others } = all
      return next ? { ...others, [id]: next } : others
    })
  /** Taken off, the rest where it stands: what was in a group too. */
  const takeOff = (ids: string[]) => {
    if (moved) arrived(Object.fromEntries(ids.map(id => [id, moved.at[id]])))
    return save({ remove: ids, laid: laid() })
  }
  /** Of several picked, all of them. */
  const remove = (id: string) => {
    toAdd()
    void takeOff(picked.has(id) ? [...picked].filter(stands) : [id])
  }
  /** The words written, let go of: kept, or the thing taken off where none are left. Refused, they stay open. */
  const write = async (id: string, said: string) => {
    const draft = drafts[id]
    if (!draft?.open) return
    const { thing } = draft
    const key = wordsOf(thing)
    if (said === thing[key] && stands(id)) return redraft(id, null)
    if (!said.trim()) {
      redraft(id, null)
      if (stands(id)) await takeOff([id])
      return
    }
    const kept = { thing, said, open: false }
    redraft(id, kept)
    const { at, size } = stands(id) ? {} : thing // (new: where it was opened, and a box's size)
    const taken = await save({
      put: [{ id, [key]: said, ...(size && { size }), ...(at && { at }) }],
      ...(at && { laid: laid([id]) }),
    })
    redraft(id, taken ? null : { ...kept, open: true }, kept)
  }

  /** A note of the user's own, or a box to draw with, its words open to be written. It is kept once it has some.
   *  `seen`: what the user sees, and the work there, from the area's corner: it goes where that is free (`freeIn`). */
  const add = (box?: 'box', seen?: { part: Rect; work: Rect[]; left?: number }) => {
    const id = newId('note')
    setShown(was => (was === 'work' ? 'both' : was))
    setPicked(new Set([id]))
    touched()
    const drawn = [...places].flatMap(([own, at]) => (places.has(thingOf(own)?.in ?? '') ? [] : [at]))
    const at = seen && freeIn(seen.part, [...seen.work, ...drawn], newSize(box), seen.left)
    const put = at && { at: whole([at.x, at.y]), placed_by: 'user' as const }
    redraft(id, { thing: { id, text: '', by: 'user', ...(box && { size: BOX }), ...put }, open: true })
  }

  /** The next thing picked gets an arrow from this one; asked again, none does. */
  const link = (id: string) => {
    setLinking(was => (was === id ? null : id))
    document.querySelector<HTMLElement>(`.react-flow__node[data-id="${DRAWN + id}"]`)?.focus({ preventScroll: true })
  }

  /** How big a thing is made: a group always, a text only where it was given a size. */
  const madeBig = (thing: CanvasThing): Size | undefined => {
    const place = places.get(thing.id)
    const made = isGroupOf(thing) || !!sized(thing).size
    return place && made ? { width: place.width, height: place.height } : undefined
  }
  const nodeOf = (thing: CanvasThing, corner: Point): Node<DrawnData> => {
    const { id } = thing
    const at = moved?.at[id] ?? places.get(id)!
    const parent = thing.in && places.has(thing.in) ? DRAWN + thing.in : undefined
    const open = drafts[id]?.open === true
    const size = madeBig(thing)
    return {
      id: DRAWN + id,
      type: isGroupOf(thing) ? 'drawnGroup' : thing.chart ? 'drawnChart' : 'drawnText',
      position: parent ? { x: at.x, y: at.y } : { x: corner.x + at.x, y: corner.y + at.y },
      parentId: parent,
      ...size,
      // (One being written is on the page at once: what is hidden until it is measured takes no focus.)
      measured: size ?? measured[id] ?? (open ? ABOUT : undefined),
      selected: picked.has(id),
      ariaLabel: calledOf(thing),
      ...(isGroupOf(thing) ? { zIndex: UNDER } : size && { zIndex: depth(size, picked.has(id)) }),
      data: {
        thing,
        reading: `${path}/${id}/reading`,
        open,
        sized: !!size,
        alone: picked.size === 1,
        linking: linking === id,
        link: () => link(id),
        make: () => make('picked'),
        edit: () => edit(id),
        remove: () => remove(id),
        away: away.filter(one => one.in === id).length,
        fold: () => void save({ put: [{ id, fold: !thing.fold }], laid: laid() }),
        write: said => void write(id, said),
        drop: () => redraft(id, null),
      },
    }
  }

  /** The nodes and arrows, in their area from `corner` on. */
  const from = (corner: Point): { nodes: Node<DrawnData>[]; edges: Edge[] } => {
    if (shown === 'work') return { nodes: [], edges: [] }
    const standing = things.filter(one => places.has(one.id))
    // (A group before what it holds, as React Flow asks.)
    const nodes = [...standing.filter(isGroupOf), ...standing.filter(one => !isGroupOf(one))].map(one =>
      nodeOf(one, corner),
    )
    const edges = things.filter(isArrow).flatMap((arrow): Edge[] => {
      const [source, target] = [arrow.from!, arrow.to!]
      const ends = [across(things, places, source), across(things, places, target)]
      if (!ends[0] || !ends[1]) return []
      const [out, into] = sidesOf(ends[0], ends[1])
      return [
        {
          id: DRAWN + arrow.id,
          source: DRAWN + source,
          target: DRAWN + target,
          sourceHandle: `out-${out}`,
          targetHandle: `in-${into}`,
          className: 'drawn-arrow',
          ariaLabel: `Arrow from ${firstWords(thingOf(source))} to ${firstWords(thingOf(target))}`,
          // (Over a group: an arrow may go to what is in it.)
          zIndex: 1,
          markerEnd: { type: MarkerType.ArrowClosed, width: 16, height: 16, color: 'var(--tool-team)' },
        },
      ]
    })
    return { nodes, edges }
  }

  /** Where a group's corner is on the canvas now - as it is dragged too -, and a box of the work in one. */
  const cornerOf = (id: string, corner: Point): Point => {
    const at = moved?.at[id] ?? places.get(id) ?? { x: 0, y: 0 }
    return { x: corner.x + at.x, y: corner.y + at.y }
  }
  const spot = (id: string, corner: Point): Rect | undefined => {
    const [box, place] = [boxes.find(one => one.id === id), places.get(id)]
    if (!box || !place) return undefined
    const from = cornerOf(box.in, corner)
    return { ...place, x: from.x + place.x, y: from.y + place.y }
  }
  /** The group a box of the work is over, let go of at `rect`. */
  const groupOver = (rect: Rect, corner: Point) => {
    if (shown !== 'both') return undefined
    const id = groupAt(things, places, { ...rect, x: rect.x - corner.x, y: rect.y - corner.y })
    return id ? { ...thingOf(id)!, place: cornerOf(id, corner) } : undefined
  }

  const grown = (id: string, size: Size, resizing?: boolean) => {
    if (resizing) setResized(was => ({ id, size, from: was?.id === id ? was.from : places.get(id)! }))
    else if (resizing === false) void keepSize(id, size)
    else setMeasured(was => ({ ...was, [id]: size }))
  }
  const select = (id: string, isOn: boolean) => {
    setPicked(was => new Set(isOn ? [...was, id] : [...was].filter(one => one !== id)))
    if (!isOn) return
    if (linking) connect(linking, id)
    touched()
  }
  /** What React Flow says of a node, where it is one of these; false: it is not. */
  const changed = (change: NodeChange, corner: Point): boolean => {
    if (!('id' in change) || !isDrawn(change.id)) return false
    const id = change.id.slice(DRAWN.length)
    if (change.type === 'select') {
      select(id, change.selected)
    } else if (change.type === 'position' && change.position) {
      const thing = thingOf(id)
      const base = thing?.in && places.has(thing.in) ? { x: 0, y: 0 } : corner
      const at = { x: change.position.x - base.x, y: change.position.y - base.y }
      setMoved(was => ({ at: { ...was?.at, [id]: at }, rests: !change.dragging }))
    } else if (change.type === 'dimensions' && change.dimensions) {
      grown(id, change.dimensions, change.resizing)
    }
    return true
  }

  /** What a key does on a drawn thing or arrow; null: nothing. (Ctrl+Enter picks one more: React Flow's.) */
  const doneBy = (event: KeyboardEvent, id: string): (() => void) | null => {
    const { key } = event
    if (event.altKey) return SIZES[key] ? () => grow(id, SIZES[key]) : null
    if (key === 'Delete' || key === 'Backspace') return () => remove(id)
    if (key === 'F2') return () => edit(id)
    if (event.ctrlKey || event.metaKey || !picked.has(id)) return null
    return { Enter: () => edit(id), c: () => link(id) }[key] ?? null
  }
  /** A key on a drawn thing or arrow: Delete takes it off, Enter (once it is picked) or F2 opens its words, C begins an
   *  arrow (Esc leaves it), Alt and an arrow key make it bigger or smaller. Whether it was one. */
  const key = (event: KeyboardEvent): boolean => {
    const target = event.target as Element
    // (In the words themselves every key is theirs; in "Do this" too.)
    if (target.closest('.drawn-edit, .drawn-do')) return true
    if (event.key === 'Escape' && linking) {
      setLinking(null)
      event.stopPropagation()
      return true
    }
    // (Several picked by a drag lie under one frame, which has the keys: its Delete is theirs.)
    const [one] = picked
    const on = target.matches('.react-flow__nodesselection-rect')
      ? one && DRAWN + one
      : target.matches('.react-flow__node, .react-flow__edge') && target.getAttribute('data-id')
    const does = on && isDrawn(on) ? doneBy(event, on.slice(DRAWN.length)) : null
    if (!does) return false
    does()
    event.preventDefault()
    event.stopPropagation()
    return true
  }

  return {
    writing,
    writes,
    shown,
    show: setShown,
    /** Something was drawn here once: there is a switch, and an Undo. */
    used: held.seq > 0,
    /** Nothing is drawn now. */
    none: places.size === 0,
    undo: held.undo ? () => go('undo') : null,
    redo: held.redo ? () => go('redo') : null,
    error,
    /** What is said of boxes of the work, and those of them that stand in a group. */
    records,
    boxes,
    takesAll: takesAll(held.things),
    /** The nodes of the agents that wait for the user. */
    asking,
    spot,
    makeWay: (rects: Rect[]) => {
      if (JSON.stringify(rects) !== JSON.stringify(inWay)) setInWay(rects)
    },
    groupOver,
    /** What the user did with a box of the work. */
    keep: (id: string, one: Omit<CanvasPut, 'id'>, moved: string[] = []) =>
      save({ put: [{ ...one, id }], laid: laid(moved) }),
    add,
    connect,
    /** An arrow waits for the thing it goes to: picked next. */
    linking: linking !== null && stands(linking),
    unlink: () => setLinking(null),
    /** "Do this": what of the drawing it is open for, and what goes of it. */
    making,
    make,
    /** What is picked is a drawing of its own: several things, or a group. One box is the last touched, no more. */
    isPart: picked.size > 1 || [...picked].some(id => things.some(one => one.id === id && isGroupOf(one))),
    sketch: (which: 'picked' | 'all') =>
      sketchOf(
        [...held.things.filter(one => !isOfWork(one)), ...boxes],
        which === 'all' ? null : picked,
        sizeOf,
        inWay,
      ),
    /** Whether a node of these, and each beside it, is as big as it will be: only then is its place the one it stays at. */
    hasSize: (node: string) =>
      places.has(node.slice(DRAWN.length)) &&
      things.every(one => !places.has(one.id) || one.id in measured || !!madeBig(one)),
    /** The node a thing is seen as: its own, or the group's it is folded away in; null: it is not there. */
    standsAs: (node: string | null): string | null => {
      const one = node && isDrawn(node) && thingOf(node.slice(DRAWN.length))
      return one ? DRAWN + (isAway(one) ? one.in : one.id) : null
    },
    from,
    changed,
    key,
  }
}
