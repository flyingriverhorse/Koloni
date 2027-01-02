import { vi } from 'vitest'
import type { CanvasThing } from '../api/types'

/** What the server holds of a chat's Canvas (app/canvas.py, tested there), as much as the page sees of it: `put`, and what
 *  was asked of it. A test that uses it calls `vi.unstubAllGlobals` at its end. */
export function canvasServer(things: CanvasThing[] = []) {
  const held = {
    things,
    seq: things.length ? 1 : 0,
    put: [] as Record<string, unknown>[],
    undone: [] as CanvasThing[][],
  }
  vi.stubGlobal('fetch', async (path: string, init: RequestInit = {}) => {
    if (!path.includes('/canvas')) return new Response('{}', { status: 404 })
    if (init.method === 'POST') {
      held.things = held.undone.pop()!
      held.seq += 1
    } else if (init.method === 'PATCH') {
      const { put = [] } = JSON.parse(init.body as string) as { put?: CanvasThing[] }
      held.undone.push(held.things)
      for (const one of put) {
        held.put.push({ ...one })
        const was = held.things.find(other => other.id === one.id)
        const now = Object.fromEntries(
          Object.entries({ ...was, ...one, placed_by: 'user' }).filter(([, value]) => value !== null),
        )
        held.things = [...held.things.filter(other => other !== was), now as CanvasThing]
      }
      held.seq += 1
    }
    const body = { seq: held.seq, things: held.things, undo: held.undone.length > 0, redo: false }
    return new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } })
  })
  return held
}
