import { create } from 'zustand'
import { OPEN_CANVAS, makeWay, useScm } from '../git/scm'
import { onPhone } from '../shell/phone'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { CANVAS, MAP, NO_TABS, SPACE, lastAsked, tabShown } from '../views/tabs'
import { PREVIEW_OF, keyOf } from '../views/views'

/** A place the Orchestrator takes the user to, and what it says of it: `drawn:<id>` or a box of the work, by its node;
 *  `file:<path>`; `changes`. */
export interface Place {
  id: string
  say: string
}
/** What came of one `canvas.show` (app/agent/canvas_tool.py). `drawn`: nobody was to be taken there; it was drawn anew. */
export interface Shown {
  places: Place[]
  drawn?: boolean
}
/** `at`: the one the user is at, or would be taken to. `asked`: during which answer it came - what comes in the same one
 *  goes on at its end, and there first: what came before lies behind Back. */
interface Places {
  places: Place[]
  at: number
  asked?: string
}
interface TourState {
  /** What the user is walked through, and where they are; `n` counts each going to a place. */
  tour: (Places & { n: number; gone?: boolean }) | null
  /** What they would be taken to, were they not at something else: a line with a button. */
  offer: Places | null
  /** What was drawn anew and lies out of sight (`unseen`, once that was looked at). */
  drawn: (Places & { unseen: boolean }) | null
}
/** One chat's, and kept nowhere: after a reload, or in another chat, nothing opens. */
export const useTour = create<TourState>(() => ({ tour: null, offer: null, drawn: null }))
export const leaveTour = () => useTour.setState({ tour: null, offer: null, drawn: null })

const after = (was: Places | null, { places, at, asked }: Places): Places => {
  const before = was && was.asked === asked ? was.places : []
  return { places: [...before, ...places], at: before.length + at, asked }
}

/** The answer during which the user moved the Canvas's view: it is theirs until they ask for something else. */
let moved: string | undefined
export const viewMoved = (conv: ConvState | null) => void (moved = lastAsked(conv))

const onCanvasTab = () => (onPhone() ? MAP : CANVAS)
const isFile = (id: string) => id.startsWith('file:')
/** The tab a place is on. */
const tabOf = (id: string) => (id === 'changes' ? SPACE : isFile(id) ? id.slice(5) : onCanvasTab())
const tabNow = (conv: ConvState | null) => {
  const { middles, projectId } = useApp.getState()
  return tabShown(middles[projectId ?? ''] ?? NO_TABS, conv, onPhone())
}
/** Whether the Canvas's tab is the one shown. */
export const onShow = (conv: ConvState | null) => tabNow(conv) === onCanvasTab()

/** The tab a tour opened, closed since or not, until the user leaves it: there they are where they were taken. */
let opened: string | null = null
const isOpened = (at: string) => opened !== null && keyOf(at) === keyOf(opened)
export const tabLeft = (conv: ConvState | null) => {
  if (!conv || !isOpened(tabNow(conv))) opened = null
}
/** The place on the Canvas the user is taken to now; null where it is no place there. */
export const onCanvas = ({ tour }: TourState) => {
  const id = tour?.places[tour.at].id
  return id && tabOf(id) === onCanvasTab() ? id : null
}

/** The user writes on the Canvas: nothing comes in front of it, though there are no words yet - what they type is lost. */
export const writesOnCanvas = () => !!document.activeElement?.closest('.drawn-edit, .drawn-do')

/** The user writes, has something marked, walks a tour, drags a box or answers a window. */
function handsFull(): boolean {
  const on = document.activeElement
  const words = on instanceof HTMLInputElement || on instanceof HTMLTextAreaElement ? on.value : ''
  return Boolean(
    words.trim() ||
    writesOnCanvas() ||
    on?.closest('.tour, [contenteditable="true"]') ||
    window.getSelection()?.toString().trim() ||
    document.querySelector('.react-flow__node.dragging, [aria-modal="true"]'),
  )
}

/** An agent, a discussion or Source control is open beside or over the Canvas. */
function windowOpen(): boolean {
  const { selectedNodeId, agentWindowId, discussionWindowId } = useApp.getState()
  return Boolean(selectedNodeId ?? agentWindowId ?? discussionWindowId) || useScm.getState().open
}

/** Whether the page may go there by itself: the Canvas is before the user, as they left it when they asked. */
function isFree(conv: ConvState | null, to: string): boolean {
  const asked = lastAsked(conv)
  const { middles, projectId } = useApp.getState()
  const middle = middles[projectId ?? ''] ?? NO_TABS
  const at = tabNow(conv)
  if ((at !== onCanvasTab() && !isOpened(at)) || windowOpen() || handsFull()) return false
  // (Of the Canvas they went to themselves: no file comes in front of it, as with any file shown.)
  const stays = tabOf(to) !== onCanvasTab() && middle.stays === asked
  return !asked || (moved !== asked && !stays)
}

/** What came to show. `here`: the Canvas is the page shown, none of KOLONİ's others. */
export function arrived({ places, drawn }: Shown, conv: ConvState | null, here: boolean) {
  const now = { places, at: 0, asked: lastAsked(conv) }
  const { offer, drawn: was } = useTour.getState()
  if (places.length === 0) return
  // (Of several drawings out of sight the first is the one named.)
  if (drawn) return useTour.setState({ drawn: { ...after(was, now), at: 0, unseen: false } })
  const all = after(offer, now)
  if (here && isFree(conv, places[0].id)) start(all)
  else useTour.setState({ offer: all })
}

export function start(shown: Places) {
  const was = useTour.getState().tour
  const tour = { ...after(was, shown), n: (was?.n ?? 0) + 1 }
  useTour.setState({ tour, offer: null, drawn: null })
  visit(tour.places[tour.at].id)
}

export function step(by: number) {
  const { tour } = useTour.getState()
  const at = (tour?.at ?? 0) + by
  if (!tour?.places[at]) return
  useTour.setState({ tour: { ...tour, at, n: tour.n + 1, gone: false } })
  visit(tour.places[at].id)
}

/** The page on the place's tab. Where on the Canvas it is, the Canvas itself goes (useTaken.ts). */
function visit(id: string) {
  const { openFiles, showTab } = useApp.getState()
  const open = () => {
    if (id === 'changes') openFiles()
    // (To be read: on its preview, where it has one.)
    else if (isFile(id)) openFiles(PREVIEW_OF + tabOf(id))
    else showTab(onCanvasTab())
    opened = tabOf(id)
  }
  if (useScm.getState().open) return makeWay(open)
  window.dispatchEvent(new Event(OPEN_CANVAS))
  open()
}
