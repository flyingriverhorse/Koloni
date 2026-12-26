import { useEffect, useRef, useState } from 'react'
import { errorText } from '../api/client'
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

/**
 * A role's changes, each saved at once: shown as clicked while it saves, as saved after a failure, and taken back by
 * Undo. They go one after another, each built on the role as the server last answered it - what was drawn at the click
 * may hold what the one before it (an Undo, a reset) is taking away.
 */
export function useRoleSaves(saved: Role, onPatch: (roleId: string, change: RoleChange) => Promise<Role>) {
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

  /** Does `work` and says `words`; `back`, given the role before and after it, takes it back. Answers whether it is saved. */
  const save = (
    show: Over<Partial<Role>>,
    words: string | ((after: Role, before: Role) => string),
    work: Over<Promise<Role>>,
    back?: (before: Role, after: Role, now: Role) => Promise<Role>,
  ): Promise<boolean> => {
    setLaid(all => [...all, show])
    setError(null)
    setSaid(null)
    const seen = failures.current
    const done = line.current.then(async () => {
      try {
        // (One before it was refused: what was clicked after that is not sent.)
        if (seen !== failures.current) return false
        const before = latest.current
        const after = await work(before)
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
  const send = (next: Over<RoleChange>, words: string) =>
    save(
      next,
      `${words}, saved.`,
      now => onPatch(saved.id, next(now)),
      (before, after, now) =>
        onPatch(saved.id, backFrom(before, after, now, Object.keys(next(before)) as (keyof RoleChange)[])),
    )
  const back = said?.back
  return {
    role,
    said: said?.text ?? null,
    error,
    setError,
    save,
    change: (next: RoleChange, words: string) => send(() => next, words),
    /** These tools given or taken, whatever others the role has by then. */
    moveTools: (moved: RoleTool[], on: boolean, words: string) =>
      send(now => ({ tools: withTools(now.tools, moved, on) }), words),
    /** Undefined where there is nothing to take back, or the role was changed since. */
    undo:
      back && laid.length === 0 && said.at === saved.updated_at
        ? () => save(() => ({}), 'Taken back.', back)
        : undefined,
  }
}
