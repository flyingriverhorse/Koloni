/**
 * The conversation's views (slice 39): the files agents wrote, or put before the user with
 * `show`, previewed in the Workspace (42c) and new there till opened. The list is read from
 * the server, and read again when a change is made or decided or a file is shown (a screenshot of the
 * agent's browser too, slice 51). While the window is open it also checks every 2 s for changes on disk.
 */
import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import type { Command, View } from '../api/types'
import { CHANGE_LABEL } from '../changes/changeLabel'
import type { ConvState } from '../state/applyEvent'

/** How a view's state reads: as its change's does (one word for one state), and a file only shown. */
export const STATUS_WORDS: Record<View['status'], string> = {
  proposed: CHANGE_LABEL.proposed[0],
  approved: CHANGE_LABEL.approved[0],
  in_copy: CHANGE_LABEL.in_copy[0],
  applied: CHANGE_LABEL.applied[0],
  shown: 'Shown',
}

/** A time as the clock says it here. */
export const clock = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
/** A path outside the project. */
export const outside = (key: string) => /^([a-z]:)?\//i.test(key)
/** K-dallar: what a question about the project's files adds to read a branch instead. */
export const onBranch = (branch: string | null) => (branch ? `&ref=${encodeURIComponent(branch)}` : '')

export const fileName = (path: string) => path.split('/').at(-1) ?? path

/**
 * A file's key in the Workspace (42c): its path, by '/' - and on Windows in one case, as the
 * system opens it (`Hello.py` is `hello.py`). shortcut: the browser's system is taken for the
 * server's (KOLONİ answers on loopback only); a folder written in two cases is still two folders.
 */
/** A folder asked for in the Workspace - opened there, with the folders over it - not a file's key. */
export const FOLDER = 'folder:'
/** K-belge-ciktilari: a file asked for on its preview (an output on the canvas), not on its diff. */
export const PREVIEW_OF = 'preview-of:'

export function keyOf(path: string) {
  const key = path.replaceAll('\\', '/')
  return /Windows/.test(globalThis.navigator?.userAgent ?? '') ? key.toLowerCase() : key
}

/** How a file is previewed, by its name (as the server's `views.KINDS`, but a document it lists unpreviewed); null: it is not. */
export function kindOf(path: string): View['kind'] | null {
  if (/\.(drawio\.xml|drawio|dio)$/i.test(path)) return 'drawio'
  const ending = path.split('.').at(-1)?.toLowerCase() ?? ''
  if (['html', 'htm', 'svg', 'md'].includes(ending)) return ending === 'htm' ? 'html' : (ending as View['kind'])
  if (ending === 'pdf') return 'pdf'
  return ['png', 'jpg', 'jpeg', 'gif', 'webp'].includes(ending) ? 'image' : null
}

/**
 * The suffixes Open is offered for: PDF, Word, Excel, PowerPoint and pictures, which run nothing by being opened. The
 * server's `opening.OPENED` decides - hiding the button is not the protection. Not .svg, .html or .xml (a browser
 * runs their script), ODF (no macro-free suffix), .csv (formulas worked out on opening), .md, .json, .yaml, .toml
 * (whatever program the user installed), .txt or .log (shown here already), nor a macro or old Office file, a program,
 * a script or an archive: a file an agent wrote could be a program.
 */
const OPENED = new Set('.pdf .docx .xlsx .pptx .png .jpg .jpeg .gif .webp .bmp'.split(' '))

/** Whether Open is offered for a file: its last suffix, in any case, is a document's. */
export const opensAsDocument = (path: string) => OPENED.has(/\.[^./\\]+$/.exec(path)?.[0].toLowerCase() ?? '')

/** In KOLONİ's own folders or git's; and a picture its browser saved for you there. */
const KEPT_APART = /(^|\/)(\.git|\.koloni\/(worktrees|copies|browser))(\/|$)/i
const ownShot = (path: string) =>
  /^\.koloni\/browser\/shots\/[^/]+$/.test(path) && /\.(png|jpe?g|gif|webp|bmp)$/i.test(path)
/** Whether Show in folder and Open are offered for a file: one the server hands on (`app/workspace/opening.py` `located`
 *  decides; a name with a comma, or a file with a second name, it refuses there, with why). */
export const handedOn = (path: string) => !outside(path) && (!KEPT_APART.test(path) || ownShot(path))

/** A server an agent's command keeps running (slice 42b): its page, live, under Previews. */
export interface Served {
  id: string
  /** Its name in the tree and on its tab: its address's host and port, or its command till it says one. */
  path: string
  kind: 'server'
  command: Command
}
/** What the Workspace previews: a file an agent wrote or showed, or a server it keeps running. */
export type Item = View | Served

/** The conversation's servers, once started, newest first. */
export const servedOf = (conv: ConvState): Served[] =>
  conv.commands
    .filter(c => c.keep_running && c.started_at !== null)
    .map(c => ({
      id: c.id,
      path: c.preview_url ? new URL(c.preview_url).host : c.command.replaceAll('/', ' '),
      kind: 'server' as const,
      command: c,
    }))
    .reverse()

/** The files its agents put before the user with `show`, oldest first, as each result names it. */
export const shownIn = (conv: ConvState | null): string[] =>
  (conv?.toolCalls ?? [])
    .filter(c => c.name === 'show' && c.status === 'succeeded')
    .flatMap(c => /^shown: (.+) is in the view/.exec(c.result ?? '')?.[1] ?? [])

/** A thing in the view and how often an agent showed it: a file shown again is new again, though it was there before. */
export const asShown = (conv: ConvState | null, v: Item): string =>
  `${v.id} ${v.kind === 'server' ? 0 : shownIn(conv).filter(path => keyOf(path) === keyOf(v.path)).length}`

/** What the list is read again for: a change made or decided, a file shown, a command over (it may have deleted one). */
export function viewsStamp(conv: ConvState): string {
  return [
    ...conv.fileChanges.map(f => f.id + f.status),
    ...conv.toolCalls
      .filter(c => /^(show|browser_screenshot|view_image|computer_.*|diagram_image)$/.test(c.name))
      .map(c => c.id + c.status),
    String(conv.commands.filter(c => c.ended_at).length),
    // (R161: what a command made is put there with no call of its own.)
    String(conv.shown),
  ].join(' ')
}

/** Where the frame, the picture or the note is loaded from: anew whenever what is there changed. */
export const srcOf = (view: View) => `${view.url}?v=${view.sha ?? 'none'}-${view.status}`

export const AT_MOST = 1000
const POLL = 2000

type Reader = (views: View[]) => void
const active = new Map<string, ViewList>()
// Across rapid Canvas remounts retain only the last request's identity and start time.
let lastRead: { key: string; stamp: string; started: number } | undefined

/** One list while this conversation and project have readers. A poll updates both screens. */
class ViewList {
  readers = new Set<Reader>()
  views?: View[]
  stamp?: string
  started = -Infinity
  asked = 0
  private completed = 0

  async load(cid: string, key: string, stamp: string) {
    const request = ++this.asked
    this.stamp = stamp
    this.started = performance.now()
    lastRead = { key, stamp, started: this.started }
    const views = await api.get<View[]>(`/conversations/${cid}/views`).catch(() => null)
    // Let earlier answers establish what was already there while newer reads are pending.
    if (!this.readers.size || request < this.completed) return
    this.completed = request
    if (!Array.isArray(views)) {
      // Keep the last good list. A reader joining after a failed attempt can try again.
      if (request === this.asked) this.stamp = undefined
      return
    }
    this.views = views
    for (const read of this.readers) read(views)
  }
}

export function useViewList(conv: ConvState | null, source: 'workspace' | 'open' | 'canvas', read: Reader) {
  const cid = conv?.conversation.id
  const key = JSON.stringify([cid, conv?.conversation.project_id])
  const stamp = conv ? viewsStamp(conv) : ''
  const canvas = source === 'canvas'
  const poll = source === 'open'
  useEffect(() => {
    if (!cid) return
    const list = active.get(key) ?? new ViewList()
    active.set(key, list)
    list.readers.add(read)
    if (list.views) read(list.views)
    return () => {
      list.readers.delete(read)
      if (!list.readers.size) {
        active.delete(key)
        list.views = undefined
      }
    }
  }, [cid, key, read])

  useEffect(() => {
    const list = active.get(key)
    if (!cid || !list || list.stamp === stamp) return
    const asked = list.asked
    const started =
      lastRead?.key === key && lastRead.stamp === stamp ? lastRead.started : canvas ? -Infinity : list.started
    const elapsed = performance.now() - started
    const delay = elapsed < 0 ? 0 : Math.max(0, Math.ceil(AT_MOST - elapsed))
    // The other reader may have started (and even finished) this read before our timer fires.
    const timer = setTimeout(() => {
      if (list.asked === asked) void list.load(cid, key, stamp)
    }, delay)
    return () => clearTimeout(timer)
  }, [cid, key, stamp, canvas])

  useEffect(() => {
    const list = active.get(key)
    if (!cid || !list || !poll) return
    const timer = setInterval(() => {
      if (performance.now() - list.started >= AT_MOST) void list.load(cid, key, stamp)
    }, POLL)
    return () => clearInterval(timer)
  }, [cid, key, stamp, poll])
}

/**
 * The views of the conversation on screen, its servers first, and which of them are new: come
 * since the list was first read, and not yet opened (`see`). `open`: the window is, and reads it
 * every 2 s.
 */
export function useViews(conv: ConvState | null, open: boolean) {
  const cid = conv?.conversation.id ?? null
  const projectId = conv?.conversation.project_id
  const [read, setRead] = useState<{ cid: string; projectId: string | null; views: View[]; seen: Set<string> } | null>(
    null,
  )
  const served = conv ? servedOf(conv) : []
  const now = useRef({ conv, served })
  useEffect(() => {
    now.current = { conv, served }
  })
  const receive = useCallback(
    (views: View[]) => {
      if (!cid || projectId === undefined) return
      // What was already there when the list was first read is not new.
      const { conv, served } = now.current
      setRead(was =>
        was?.cid === cid && was.projectId === projectId
          ? { ...was, views }
          : { cid, projectId, views, seen: new Set([...views, ...served].map(v => asShown(conv, v))) },
      )
    },
    [cid, projectId],
  )
  useViewList(conv, open ? 'open' : 'workspace', receive)
  const listed = read?.cid === cid && read.projectId === projectId ? read : null
  const views: Item[] = [...served, ...(listed?.views ?? [])]
  const fresh = listed ? views.filter(v => !listed.seen.has(asShown(conv, v))).map(v => v.id) : []
  /** These were seen: no longer new. */
  const see = useCallback(
    (ids: string[]) =>
      setRead(was => {
        if (!was) return was
        const { conv, served } = now.current
        const these = [...served, ...was.views].filter(v => ids.includes(v.id))
        return { ...was, seen: new Set([...was.seen, ...these.map(v => asShown(conv, v))]) }
      }),
    [],
  )
  return { views, fresh, see }
}
