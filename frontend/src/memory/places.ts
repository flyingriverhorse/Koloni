import type { MemoryRecord } from '../api/types'

/** Where a sentence that rests on no file, or on one at the project's top, stands. */
export const WHOLE = 'Whole project'
/** Where the folders past the most stand together. */
export const OTHER = 'Other folders'
/** The most cells that open, and the most lights in one of them; the number in it and the list say the rest. */
export const MOST_PLACES = 15
export const MOST_LIGHTS = 42

const DAY = 86_400_000
export const daysOld = (iso: string, now: number) => Math.max(0, (now - new Date(iso).getTime()) / DAY)
/** How bright a sentence's light is, from 1: it dims over a month. */
export const glow = (days: number) => Math.max(0.38, 1 - days / 50)

/** What a light tells of its sentence: learned; written by you; not given until you look; or not in the project yet. */
export type LightKind = 'learned' | 'yours' | 'look' | 'away'

export function kindOf(record: Pick<MemoryRecord, 'source_state' | 'not_in_project' | 'origin'>): LightKind {
  if (record.not_in_project) return 'away'
  if (record.source_state === 'changed' || record.source_state === 'moved') return 'look'
  return record.origin === 'user' ? 'yours' : 'learned'
}

/** The folder of the file a sentence rests on. */
export function folderOf(record: Pick<MemoryRecord, 'source'>): string {
  const parts = (record.source?.path ?? '').split(/[\\/]+/).filter(part => part && part !== '.')
  return parts.slice(0, -1).join('/') || WHOLE
}

/** One cell of the hive: a folder, and what was learned there, the newest first. */
export interface Place {
  name: string
  records: MemoryRecord[]
}

/**
 * The project's folders that something was learned in. A folder whose last sentence went stays, empty (`past`): its
 * cell is dark, and no other one moves. In the order of their names; more than the most, those with the most sentences.
 */
export function placesOf(records: MemoryRecord[], past: MemoryRecord[] = []): Place[] {
  const by = new Map<string, MemoryRecord[]>(past.map(record => [folderOf(record), []]))
  for (const record of records) {
    const name = folderOf(record)
    by.set(name, [...(by.get(name) ?? []), record])
  }
  const whole = { name: WHOLE, records: by.get(WHOLE) ?? [] }
  by.delete(WHOLE)
  const folders = [...by].map(([name, records]) => ({ name, records })).sort((a, b) => (a.name < b.name ? -1 : 1))
  const room = MOST_PLACES - 1
  if (folders.length <= room) return [whole, ...folders]
  const fullest = [...folders].sort((a, b) => b.records.length - a.records.length).slice(0, room - 1)
  const rest = new Set(folders.filter(place => !fullest.includes(place)).flatMap(place => place.records))
  return [
    whole,
    ...folders.filter(place => fullest.includes(place)),
    { name: OTHER, records: records.filter(record => rest.has(record)) },
  ]
}

/**
 * Which sentences of a place get a light, and so its seat: first those to look at again, then the newest. Which light
 * sits where never depends on what is chosen; only a chosen one past the most takes one of the last seats.
 */
export function seated(records: MemoryRecord[], most: number, chosen: Set<string>): MemoryRecord[] {
  const look = (record: MemoryRecord) => Number(kindOf(record) === 'look')
  const sorted = [...records].sort((a, b) => look(b) - look(a))
  const seats = sorted.slice(0, most)
  let last = seats.length - 1
  for (const record of sorted.slice(most)) if (chosen.has(record.id) && last >= 0) seats[last--] = record
  return seats
}

/** One sentence's light, its place in the cell from -0.5 to 0.5, up and to the right. */
export interface Light {
  id: string
  kind: LightKind
  /** How bright, and how many days old. */
  glow: number
  days: number
  x: number
  y: number
  /** The chosen one, or one it goes with. */
  mark: 'chosen' | 'near' | null
  dim: boolean
}

/** One cell as it is drawn. */
export interface CellView {
  name: string
  count: number
  /** How many of them have what is typed. */
  hits: number
  chosen: boolean
  dim: boolean
  /** How high its honey stands, and how bright it is. */
  level: number
  bright: number
  lights: Light[]
}

export interface Look {
  /** The chosen sentence, those it goes with, and the chosen place. */
  open: string | null
  near: string[]
  place: string | null
  /** Whether a sentence has what is typed. */
  hit: (record: MemoryRecord) => boolean
  now: number
  most: number
}

/** The cells, for what is chosen and typed now. */
export function cellsOf(places: Place[], { open, near, place, hit, now, most }: Look): CellView[] {
  const fullest = Math.max(1, ...places.map(({ records }) => records.length))
  const chosen = new Set([open, ...near].filter(id => id !== null))
  return places.map(({ name, records }, at) => {
    const shown = seated(records, most, chosen)
    const step = Math.min(0.24, 0.5 / Math.sqrt(shown.length + 0.2))
    const count = records.length
    const hits = records.filter(hit).length
    const youngest = Math.min(...records.map(record => daysOld(record.observed_at, now)))
    const lights = shown.map((record, i): Light => {
      // (Round a spiral from the middle; each cell's is turned a little.)
      const far = shown.length === 1 ? 0 : step * Math.sqrt(i + 0.4)
      const angle = i * 2.39996 + at
      const days = daysOld(record.observed_at, now)
      const mark = record.id === open ? 'chosen' : chosen.has(record.id) ? 'near' : null
      return {
        id: record.id,
        kind: kindOf(record),
        glow: glow(days),
        days,
        x: far * Math.cos(angle) * 1.05,
        y: far * Math.sin(angle) * 0.92 - 0.1,
        mark,
        dim: mark === null && (open !== null || !hit(record)),
      }
    })
    return {
      name,
      count,
      hits,
      chosen: open === null ? place === name : records.some(record => record.id === open),
      dim: count > 0 && hits === 0,
      level: count ? 0.3 + 0.7 * Math.sqrt(count / fullest) : 0,
      bright: count ? Math.min(1, 0.3 + count * 0.045) * glow(youngest) : 0,
      lights,
    }
  })
}

/** The sentences a sentence goes with that are here, and why. */
export function connectedOf(record: MemoryRecord | null, records: MemoryRecord[]) {
  return (record?.connected ?? []).flatMap(({ id, why }) => {
    const other = records.find(one => one.id === id)
    return other ? [{ record: other, why }] : []
  })
}
