import { create } from 'zustand'
import { OPEN_CANVAS, makeWay, useScm } from '../git/scm'
import { onPhone } from '../shell/phone'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { CANVAS, MAP, NO_TABS, SPACE, lastAsked, tabShown } from '../views/tabs'
import { keyOf } from '../views/views'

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
/** `asked`: during which answer it came - what comes in the same one goes on at its end. */
interface Places {
  places: Place[]
  asked?: string
}
interface TourState {
  /** What the user is walked through, and where they are; `n` counts each going to a place. */
  tour: (Places & { at: number; n: number; gone?: boolean }) | null
  /** What they would be taken to, were they not at something else: a line with a button. */
  offer: Places | null
  /** What was drawn anew and lies out of sight (`unseen`, once that was looked at). */
  drawn: (Places & { unseen: boolean }) | null
}
/** One chat's, and kept nowhere: after a reload, or in another chat, nothing opens. */
export const useTour = create<TourState>(() => ({ tour: null, offer: null, drawn: null }))
export const leaveTour = () => useTour.setState({ tour: null, offer: null, drawn: null })

const after = (was: Places | null, places: Place[], asked?: string): Places => ({
  places: [...(was && was.asked === asked ? was.places : []), ...places],
  asked,
})

/** The answer during which the user moved the Canvas's view: it is theirs until they ask for something else. */
let moved: string | undefined
export const viewMoved = (conv: ConvState | null) => void (moved = lastAsked(conv))

const onCanvasTab = () => (onPhone() ? MAP : CANVAS)
const isFile = (id: string) => id.startsWith('file:')
/** The tab a place is on. */
const tabOf = (id: string) => (id === 'changes' ? SPACE : isFile(id) ? id.slice(5) : onCanvasTab())
/** Whether the Canvas's tab is the one shown. */
export const onShow = (conv: ConvState | null) => {
  const { middles, projectId } = useApp.getState()
  return tabShown(middles[projectId ?? ''] ?? NO_TABS, conv, onPhone()) === onCanvasTab()
}
/** The place on the Canvas the user is taken to now; null where it is no place there. */
export const onCanvas = ({ tour }: TourState) => {
  const id = tour?.places[tour.at].id
  return id && tabOf(id) === onCanvasTab() ? id : null
}

/** The user writes, has something marked, drags a box or answers a window. */
function handsFull(): boolean {
  const on = document.activeElement
  const words = on instanceof HTMLInputElement || on instanceof HTMLTextAreaElement ? on.value : ''
  return Boolean(
    words.trim() ||
    on?.closest('.drawn-edit, [contenteditable="true"]') ||
    window.getSelection()?.toString().trim() ||
    document.querySelector('.react-flow__node.dragging, [aria-modal="true"]'),
  )
}

/** An agent, a discussion or Source control is open beside or over the Canvas. */
function windowOpen(): boolean {
  const { selectedNodeId, agentWindowId, discussionWindowId } = useApp.getState()
  return Boolean(selectedNodeId ?? agentWindowId ?? discussionWindowId) || useScm.getState().open
}

/** The tab the user is on is the Canvas's, or the one the tour took them to. */
function isOnTab(at: string): boolean {
  const { tour } = useTour.getState()
  return at === onCanvasTab() || (tour !== null && keyOf(at) === keyOf(tabOf(tour.places[tour.at].id)))
}

/** Whether the page may go there by itself: the Canvas is before the user, as they left it when they asked. */
function isFree(conv: ConvState | null, to: string): boolean {
  const asked = lastAsked(conv)
  const { middles, projectId } = useApp.getState()
  const middle = middles[projectId ?? ''] ?? NO_TABS
  if (!isOnTab(tabShown(middle, conv, onPhone())) || windowOpen() || handsFull()) return false
  // (Of the Canvas they went to themselves: no file comes in front of it, as with any file shown.)
  const stays = tabOf(to) !== onCanvasTab() && middle.stays === asked
  return !asked || (moved !== asked && !stays)
}

/** What came to show. `here`: the Canvas is the page shown, none of KOLONİ's others. */
export function arrived({ places, drawn }: Shown, conv: ConvState | null, here: boolean) {
  const asked = lastAsked(conv)
  const { tour, offer, drawn: was } = useTour.getState()
  if (places.length === 0) return
  if (drawn) return useTour.setState({ drawn: { ...after(was, places, asked), unseen: false } })
  if (tour && tour.asked === asked) return useTour.setState({ tour: { ...tour, ...after(tour, places, asked) } })
  const all = after(offer, places, asked)
  if (here && isFree(conv, places[0].id)) start(all)
  else useTour.setState({ offer: all })
}

export function start({ places, asked }: Places) {
  useTour.setState({
    tour: { places, asked, at: 0, n: (useTour.getState().tour?.n ?? 0) + 1 },
    offer: null,
    drawn: null,
  })
  visit(places[0].id)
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
  const open = () => (id === 'changes' ? openFiles() : isFile(id) ? openFiles(tabOf(id)) : showTab(onCanvasTab()))
  if (useScm.getState().open) return makeWay(open)
  window.dispatchEvent(new Event(OPEN_CANVAS))
  open()
}
