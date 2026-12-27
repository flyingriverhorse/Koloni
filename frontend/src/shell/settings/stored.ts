import type { Storage } from '../../api/types'

/** What the data takes, by what it is; null where a size was not counted in time. */
export const partsOf = (storage: Storage): [name: string, mb: number | null, kind: string][] => [
  ['Chats and records', storage.db_mb, 'db'],
  ['Backups', storage.backups_mb, 'backups'],
  ['Working copies', storage.copies_mb, 'copies'],
  ['Logs', storage.logs_mb, 'logs'],
]

/** All of it in MB; null where a part was not counted. */
export function totalOf(storage: Storage | null) {
  const sizes = storage ? partsOf(storage).map(([, size]) => size) : [null]
  return sizes.includes(null) ? null : Math.round(sizes.reduce<number>((sum, size) => sum + (size ?? 0), 0))
}

/** The cells of its comb. */
export const CELLS = 60

/** The comb of what it takes: each part its share of the cells, one at least where it takes anything. */
export function shares(storage: Storage, all: number) {
  const kinds = partsOf(storage).flatMap(([, size, kind]) =>
    Array<string>(size ? Math.max(1, Math.round((CELLS * size) / all)) : 0).fill(kind),
  )
  while (kinds.length < CELLS) kinds.unshift(kinds[0])
  // (Rounded past its end: the largest gives them.)
  while (kinds.length > CELLS) {
    const most = [...new Set(kinds)].sort(
      (a, b) => kinds.filter(k => k === b).length - kinds.filter(k => k === a).length,
    )[0]
    kinds.splice(kinds.indexOf(most), 1)
  }
  return kinds
}
