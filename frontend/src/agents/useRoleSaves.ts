import { useEffect, useRef, useState } from 'react'
import { ApiError, errorText } from '../api/client'
import type { Role } from '../api/types'
import type { RoleTool } from './roleTools'
import { backFrom, type RoleChange } from './roleValues'
import { withTools } from './sides'

/** A change over a role, as it is when the change's turn comes. */
type Over<T> = (now: Role) => T

interface Said {
  text: string
  /** Puts back what the last change moved, on the role as it is then; none after a change was taken back. */
  back?: Over<Promise<Role>>
  /** The role as that change left it: changed since, it is not taken back (that would undo the later one too). */
  at?: string
}

/** Saves a change of a role; `seen` is the `updated_at` of the role it was built on: changed since, it is refused (409). */
export type PatchRole = (roleId: string, change: RoleChange, seen?: string) => Promise<Role>
/** The role as it is on the server now; undefined: gone. */
export type ReadRole = (roleId: string) => Promise<Role | undefined>

const CHANGED = 'It was changed somewhere else meanwhile, so it is left as it is now.'

/**
 * A role's changes, each saved at once: shown as clicked while it saves, as saved after a failure, and taken back by
 * Undo. They go one after another, each built on the role as the server last answered it - what was drawn at the click
 * may hold what the one before it (an Undo, a reset) is taking away. Where the role was changed somewhere else since
 * (another window), the server refuses the change: it is read again and the change done once more, over what it is now.
 */
export function useRoleSaves(saved: Role, onPatch: PatchRole, onRead?: ReadRole) {
  const [laid, setLaid] = useState<Over<Partial<Role>>[]>([])
  const [said, setSaid] = useState<Said | null>(null)
  const [error, setError] = useState<string | null>(null)
  const latest = useRef(saved)
  const line = useRef(Promise.resolve())
  const failures = useRef(0)
  useEffect(() => {
    latest.current = saved
  }, [saved])
  const role = laid.reduce<Role>((now, show) => ({ ...now, ...show(now) }), saved)

  /** The role as it is now, where `err` says it was changed since `before`; undefined for any other refusal. */
  const changedSince = async (err: unknown, before: Role) => {
    if (!(err instanceof ApiError) || err.status !== 409) return undefined
    const now = await onRead?.(saved.id)
    return now?.updated_at === before.updated_at ? undefined : now
  }

  /** Does `work` and says `words`; `back`, given the role before and after it, takes it back. `again`: whether it may be done
   *  over the role as it is `now`, where that was changed since `before`. Answers whether it is saved. */
  const save = (
    show: Over<Partial<Role>>,
    words: string | ((after: Role, before: Role) => string),
    work: Over<Promise<Role>>,
    back?: (before: Role, after: Role, now: Role) => Promise<Role>,
    again: (before: Role, now: Role) => boolean = () => true,
  ): Promise<boolean> => {
    setLaid(all => [...all, show])
    setError(null)
    setSaid(null)
    const seen = failures.current
    const done = line.current.then(async () => {
      try {
        // (One before it was refused: what was clicked after that is not sent.)
        if (seen !== failures.current) return false
        let before = latest.current
        const after = await work(before).catch(async err => {
          const now = await changedSince(err, before)
          if (!now) throw err
          const mayRepeat = again(before, now)
          // (What its Undo is measured by, too: not a permission taken away meanwhile.)
          latest.current = before = now
          if (!mayRepeat) throw new Error(CHANGED)
          return work(now)
        })
        latest.current = after
        setSaid({
          text: typeof words === 'string' ? words : words(after, before),
          back: back && (now => back(before, after, now)),
          at: after.updated_at,
        })
        return true
      } catch (err) {
        failures.current += 1
        setSaid(null)
        setError(errorText(err))
        return false
      } finally {
        setLaid(all => all.filter(one => one !== show))
      }
    })
    line.current = done.then(() => undefined)
    return done
  }
  const send = (next: Over<RoleChange>, words: string, again?: (before: Role, now: Role) => boolean) =>
    save(
      next,
      `${words}, saved.`,
      now => onPatch(saved.id, next(now), now.updated_at),
      (before, after, now) =>
        onPatch(
          saved.id,
          backFrom(before, after, now, Object.keys(next(before)) as (keyof RoleChange)[]),
          now.updated_at,
        ),
      again,
    )
  const back = said?.back
  return {
    role,
    said: said?.text ?? null,
    error,
    setError,
    save,
    /** (These fields set whole: not over another's change of the same ones.) */
    change: (next: RoleChange, words: string) =>
      send(
        () => next,
        words,
        (before, now) =>
          (Object.keys(next) as (keyof RoleChange)[]).every(
            key => JSON.stringify(before[key]) === JSON.stringify(now[key]),
          ),
      ),
    /** These tools given or taken, whatever others the role has by then. */
    moveTools: (moved: RoleTool[], on: boolean, words: string) =>
      send(now => ({ tools: withTools(now.tools, moved, on) }), words),
    /** Undefined where there is nothing to take back, or the role was changed since. */
    undo:
      back && laid.length === 0 && said.at === saved.updated_at
        ? () =>
            save(
              () => ({}),
              'Taken back.',
              back,
              undefined,
              () => false,
            )
        : undefined,
  }
}
