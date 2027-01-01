import { type Edge, MarkerType, type Node, type NodeChange } from '@xyflow/react'
import { type KeyboardEvent, useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import type { CanvasDrawn, CanvasThing } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { DRAWN, type Point, across, arrange, groupAt, isArrow, isDrawn, isGroupOf, laidNow, sidesOf } from './drawn'
import type { DrawnData } from './DrawnNodes'
import type { Size } from './viewport'

/** What of the Canvas is shown: the work and the drawings, or one of them. */
export type Shown = 'both' | 'work' | 'drawings'

const NOTHING: CanvasDrawn = { seq: 0, things: [], undo: false, redo: false }
/** About a note's size, until it is measured. */
const ABOUT: Size = { width: 240, height: 88 }
/** Arrow keys move a thing a little each: kept once they rest. */
const REST_MS = 300

/** What a screen reader calls it. */
function calledOf(thing: CanvasThing): string {
  if (isGroupOf(thing)) return `Group: ${thing.title}`
  return thing.by === 'user' ? 'Your note' : 'Drawing'
}
const wordsOf = (thing: CanvasThing) => (isGroupOf(thing) ? 'title' : 'text')

interface Patch {
  put?: (Partial<CanvasThing> & { id: string })[]
  remove?: string[]
  laid?: Record<string, number[]>
}

/**
 * What the Orchestrator and the user drew on a chat's Canvas (app/canvas.py), and the user's hands on it. Read again when
 * the chat's state knows of a newer change than is held here; a chat with nothing drawn asks for nothing.
 * (One chat's: the canvas is made anew for another, App.tsx.)
 */
export function useDrawn(state: ConvState | null) {
  const path = state ? `/conversations/${state.conversation.id}/canvas` : null
  const [held, setHeld] = useState(NOTHING)
  const [error, setError] = useState<string | null>(null)
  const [shown, setShown] = useState<Shown>('both')
  const [picked, setPicked] = useState<string | null>(null)
  const [measured, setMeasured] = useState<Record<string, Size>>({})
  // On their way: what the user drags or moves, by its node's place; what they resize; the words they write, which
  // nothing that comes meanwhile takes from them.
  const [moved, setMoved] = useState<{ at: Record<string, Point>; rests: boolean } | null>(null)
  const [resized, setResized] = useState<{ id: string; size: Size } | null>(null)
  const [draft, setDraft] = useState<{ thing: CanvasThing; said?: string; open: boolean } | null>(null)

  const take = (got: CanvasDrawn) => setHeld(was => (got.seq >= was.seq ? got : was))
  const newest = state?.canvasSeq ?? 0
  const behind = newest > held.seq
  useEffect(() => {
    if (!path || !behind) return
    const gone = new AbortController()
    api.get<CanvasDrawn>(path, gone.signal).then(take, (err: unknown) => {
      if (!gone.signal.aborted) setError(errorText(err))
    })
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
  const worded = (one: CanvasThing): CanvasThing =>
    draft && one.id === draft.thing.id ? { ...one, [wordsOf(one)]: draft.said ?? draft.thing[wordsOf(one)] } : one
  const gone = draft && !held.things.some(one => one.id === draft.thing.id)
  const things = [...held.things, ...(gone ? [draft.thing] : [])].map(worded)
  const sized = (one: CanvasThing): CanvasThing =>
    one.id === resized?.id ? { ...one, size: [resized.size.width, resized.size.height] } : one
  const places = arrange(things.map(sized), ({ id, size }) =>
    size ? { width: size[0], height: size[1] } : (measured[id] ?? ABOUT),
  )
  const thingOf = (id: string) => things.find(one => one.id === id)

  /** What was moved, where it was let go of: in the group it was dropped on, or out of its own. */
  const putDown = async (drop: NonNullable<typeof moved>) => {
    const put = Object.entries(drop.at).flatMap(([id, at]) => {
      const [thing, place] = [thingOf(id), places.get(id)]
      if (!thing || !place) return []
      const was = places.get(thing.in ?? '')
      const here = { ...place, x: at.x + (was?.x ?? 0), y: at.y + (was?.y ?? 0) }
      const group = isGroupOf(thing) ? undefined : groupAt(things, places, here)
      const box = group && places.get(group)
      const to = box ? { x: here.x - box.x, y: here.y - box.y } : here
      return [
        {
          id,
          at: [Math.round(to.x), Math.round(to.y)] as [number, number],
          ...(group !== (thing.in ?? undefined) && { in: group ?? null }),
        },
      ]
    })
    if (put.length > 0) await save({ put, laid: laidNow(things, places, Object.keys(drop.at)) })
    setMoved(now => (now === drop ? null : now))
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
    const now = { id, size }
    setResized(now)
    const whole: [number, number] = [Math.round(size.width), Math.round(size.height)]
    await save({ put: [{ id, size: whole }], laid: laidNow(things, places, []) })
    setResized(was => (was === now ? null : was))
  }

  const edit = (id: string) => {
    const thing = thingOf(id)
    if (thing && !isArrow(thing)) setDraft({ thing, open: true })
  }
  /** The words written, let go of: kept, or the thing taken off where none are left. Refused, they stay open. */
  const write = async (said: string) => {
    if (!draft?.open) return
    const { thing } = draft
    const key = wordsOf(thing)
    const stands = held.things.some(one => one.id === thing.id)
    if (said === thing[key] && stands) return setDraft(null)
    if (!said.trim()) {
      setDraft(null)
      if (stands) await save({ remove: [thing.id] })
      return
    }
    const kept = { thing, said, open: false }
    setDraft(kept)
    const taken = await save({ put: [{ id: thing.id, [key]: said }] })
    setDraft(now => (now !== kept ? now : taken ? null : { ...kept, open: true }))
  }
  const remove = (id: string) => void save({ remove: [id] })

  /** A note of the user's own, its words open to be written; its node's id. It is kept once it has some. */
  const add = () => {
    const id = `note-${Math.random().toString(36).slice(2, 10)}`
    setShown(was => (was === 'work' ? 'both' : was))
    setPicked(id)
    setDraft({ thing: { id, text: '', by: 'user' }, open: true })
    return DRAWN + id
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
    const open = draft?.open === true && draft.thing.id === id
    const size = madeBig(thing)
    return {
      id: DRAWN + id,
      type: isGroupOf(thing) ? 'drawnGroup' : 'drawnText',
      position: parent ? { x: at.x, y: at.y } : { x: corner.x + at.x, y: corner.y + at.y },
      parentId: parent,
      ...size,
      // (One being written is on the page at once: what is hidden until it is measured takes no focus.)
      measured: size ?? measured[id] ?? (open ? ABOUT : undefined),
      selected: picked === id,
      ariaLabel: calledOf(thing),
      data: {
        thing,
        open,
        sized: !!size,
        edit: () => edit(id),
        remove: () => remove(id),
        write,
        drop: () => setDraft(null),
      },
    }
  }

  /** The nodes and arrows, in their area from `corner` on. */
  const from = (corner: Point): { nodes: Node<DrawnData>[]; edges: Edge[] } => {
    if (shown === 'work') return { nodes: [], edges: [] }
    const boxes = things.filter(one => places.has(one.id))
    // (A group before what it holds, as React Flow asks.)
    const nodes = [...boxes.filter(isGroupOf), ...boxes.filter(one => !isGroupOf(one))].map(one => nodeOf(one, corner))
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
          ariaLabel: `Arrow from ${source} to ${target}`,
          // (Over a group: an arrow may go to what is in it.)
          zIndex: 1,
          markerEnd: { type: MarkerType.ArrowClosed, width: 16, height: 16, color: 'var(--tool-team)' },
        },
      ]
    })
    return { nodes, edges }
  }

  /** What React Flow says of a node, where it is one of these; false: it is not. */
  const changed = (change: NodeChange, corner: Point): boolean => {
    if (!('id' in change) || !isDrawn(change.id)) return false
    const id = change.id.slice(DRAWN.length)
    if (change.type === 'select') setPicked(was => (change.selected ? id : was === id ? null : was))
    else if (change.type === 'position' && change.position) {
      const thing = thingOf(id)
      const base = thing?.in && places.has(thing.in) ? { x: 0, y: 0 } : corner
      const at = { x: change.position.x - base.x, y: change.position.y - base.y }
      setMoved(was => ({ at: { ...was?.at, [id]: at }, rests: !change.dragging }))
    } else if (change.type === 'dimensions' && change.dimensions) {
      const size = change.dimensions
      if (change.resizing) setResized({ id, size })
      else if (change.resizing === false) void keepSize(id, size)
      else setMeasured(was => ({ ...was, [id]: size }))
    }
    return true
  }

  /** A key on a drawn thing or arrow: Delete takes it off, Enter (once it is picked) or F2 opens its words. Whether it was one. */
  const key = (event: KeyboardEvent): boolean => {
    const target = event.target as Element
    // (In the words themselves every key is theirs.)
    if (target.closest('.drawn-edit')) return true
    const on = target.matches('.react-flow__node, .react-flow__edge') && target.getAttribute('data-id')
    if (!on || !isDrawn(on)) return false
    const id = on.slice(DRAWN.length)
    if (event.key === 'Delete' || event.key === 'Backspace') remove(id)
    else if (event.key === 'F2' || (event.key === 'Enter' && picked === id)) edit(id)
    else return false
    event.preventDefault()
    event.stopPropagation()
    return true
  }

  return {
    shown,
    show: setShown,
    /** Something was drawn here once: there is a switch, and an Undo. */
    used: held.seq > 0,
    undo: held.undo ? () => go('undo') : null,
    redo: held.redo ? () => go('redo') : null,
    error,
    add,
    from,
    changed,
    key,
  }
}
