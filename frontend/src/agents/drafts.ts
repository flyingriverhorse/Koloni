import { create } from 'zustand'
import type { RoleValues } from './roleValues'
import type { Words } from './RoleWords'

/** What a new role starts from. */
export type Start = 'blank' | 'expert' | 'copy'

/** A new role being made: the kind of work it is added in, and what it starts from. */
export interface Making {
  kind: string
  start: Start
  copyId: string
}

interface RoleDrafts {
  /** By role: its words typed and not saved. */
  typed: Record<string, Partial<Words>>
  /** The New role panel as it was left open. */
  making: Making | null
  /** By what it starts from (`madeFrom`): a new role filled in and not made. */
  made: Record<string, RoleValues>
  /** An expert not made: what it knows, and its sources. */
  expert: { topic: string; sources: string }
}

const NONE: RoleDrafts = { typed: {}, making: null, made: {}, expert: { topic: '', sources: '' } }

/** What is typed on the Agents page and not saved: kept here, as the chats' drafts are in theirs, so that it is still there
 *  after another page was looked at. Gone once it is saved or cancelled, or the app is closed. */
export const useRoleDrafts = create<RoleDrafts>()(() => NONE)

/** Which of `made` this one is. */
export const madeFrom = ({ start, copyId }: Making) => (start === 'copy' ? copyId : start)

const without = <T>(all: Record<string, T>, key: string) =>
  Object.fromEntries(Object.entries(all).filter(([one]) => one !== key))

/** A role's words as typed now; none left: nothing of it is kept. */
export const typeWords = (roleId: string, next: (was: Partial<Words>) => Partial<Words>) =>
  useRoleDrafts.setState(({ typed }) => {
    const now = next(typed[roleId] ?? {})
    return { typed: Object.keys(now).length ? { ...without(typed, roleId), [roleId]: now } : without(typed, roleId) }
  })

/** A new role as filled in now; null: made, or thrown away. */
export const draftRole = (from: string, next: ((was: RoleValues | undefined) => RoleValues) | null) =>
  useRoleDrafts.setState(({ made }) => ({
    made: next ? { ...made, [from]: next(made[from]) } : without(made, from),
    ...(from === 'expert' && !next ? { expert: NONE.expert } : {}),
  }))

/** Whether anything was typed in it. */
export const hasDraft = ({ made, expert }: RoleDrafts, making: Making) =>
  making.start === 'expert' ? !!(expert.topic || expert.sources) : madeFrom(making) in made
