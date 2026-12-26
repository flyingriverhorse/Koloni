import { useRef, useState } from 'react'
import { errorText } from '../api/client'
import type { Role } from '../api/types'
import type { RoleChange } from './roleValues'

interface Said {
  text: string
  /** Puts back what the last change moved; none after a change was taken back. */
  back?: () => Promise<Role>
  /** The role as that change left it: changed since, it is not taken back (that would undo the later one too). */
  at?: string
}

/**
 * A role's changes, each saved at once: shown as clicked while it saves, as saved after a failure, and taken back by
 * Undo. They go one after another - a list of tools sent later never lands first.
 */
export function useRoleSaves(saved: Role, onPatch: (roleId: string, change: RoleChange) => Promise<Role>) {
  const [laid, setLaid] = useState<Partial<Role>>({})
  const [said, setSaid] = useState<Said | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [saving, setSaving] = useState(0)
  // (Two clicks before a drawing: the second builds on the first.)
  const over = useRef<Partial<Role>>({})
  const line = useRef(Promise.resolve())
  const waiting = useRef(0)
  const failures = useRef(0)
  const role: Role = { ...saved, ...laid }

  /** Does `work` and says `words`; `back`, given the role before and after it, takes it back. Answers whether it is saved. */
  const save = (
    shown: Partial<Role>,
    words: string | ((after: Role, before: Role) => string),
    work: () => Promise<Role>,
    back?: (before: Role, after: Role) => Promise<Role>,
  ): Promise<boolean> => {
    const before: Role = { ...saved, ...over.current }
    over.current = { ...over.current, ...shown }
    setLaid(over.current)
    setError(null)
    setSaid(null)
    waiting.current += 1
    setSaving(waiting.current)
    const seen = failures.current
    const done = line.current.then(async () => {
      try {
        // (One before it was refused: what was built on that is not sent.)
        if (seen !== failures.current) return false
        const after = await work()
        setSaid({
          text: typeof words === 'string' ? words : words(after, before),
          back: back && (() => back(before, after)),
          at: after.updated_at,
        })
        return true
      } catch (err) {
        failures.current += 1
        setSaid(null)
        setError(errorText(err))
        return false
      } finally {
        waiting.current -= 1
        setSaving(waiting.current)
        if (waiting.current === 0) {
          over.current = {}
          setLaid({})
        }
      }
    })
    line.current = done.then(() => undefined)
    return done
  }
  const change = (next: RoleChange, words: string) =>
    save(
      next,
      `${words}, saved.`,
      () => onPatch(saved.id, next),
      before => {
        const was = Object.keys(next).map(key => [key, before[key as keyof RoleChange]])
        return onPatch(saved.id, Object.fromEntries(was) as RoleChange)
      },
    )
  const back = said?.back
  return {
    role,
    said: said?.text ?? null,
    error,
    setError,
    save,
    change,
    /** Undefined where there is nothing to take back, or the role was changed since. */
    undo: back && saving === 0 && said.at === saved.updated_at ? () => save({}, 'Taken back.', back) : undefined,
  }
}
