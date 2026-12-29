import type { DragEvent } from 'react'
import { type Category, type Colour, type Provider, type Role, TIERS } from '../api/types'
import { modelName } from '../shell/modelName'

/** The palette a category's colour is picked from (schemas.Colour, slice 63b): each theme draws it its own way. */
export const COLOURS: Colour[] = ['violet', 'amber', 'green', 'blue', 'rose', 'teal', 'brown', 'olive']
export const colourVar = (colour: Colour) => `var(--cat-${colour})`
/** KOLONİ's four categories (app/api/categories.py): renamed and recoloured, never deleted. */
export const BUILT_IN_CATEGORIES = ['plan', 'build', 'check', 'write']
/** KOLONİ's, with the three its roles of before 0.2.4 were in: not shown while no role is in one. */
export const OUR_CATEGORIES = [...BUILT_IN_CATEGORIES, 'data', 'ml', 'ops']
/** A role's colour and its category's name ("brown" and the key itself for a kind no category has). */
export const kindColour = (categories: Category[], kind: string) =>
  colourVar(categories.find(one => one.key === kind)?.colour ?? 'brown')
export const kindName = (categories: Category[], kind: string) => categories.find(one => one.key === kind)?.name ?? kind

/** The library's groups: the categories in their order, then any kind a role has that no category is (shown, not changed). */
export interface CategoryGroup {
  key: string
  name: string
  colour: Colour
  roles: Role[]
  /** A category of the list (false: a kind no category has). */
  listed: boolean
}
export function groupsOf(roles: Role[], categories: Category[]): CategoryGroup[] {
  const keys = new Set(categories.map(one => one.key))
  const loose = [...new Set(roles.map(role => role.kind).filter(kind => !keys.has(kind)))]
  return [
    ...categories.map(one => ({ ...one, roles: roles.filter(role => role.kind === one.key), listed: true })),
    ...loose.map(kind => ({
      key: kind,
      name: kind,
      colour: 'brown' as const,
      roles: roles.filter(role => role.kind === kind),
      listed: false,
    })),
  ]
}

/** What a drag of a role from the library carries: read by a category's heading. */
export const FROM_LIBRARY = 'library'
/** Where a dragged role is from and its id: "<from> <role id>". */
export const draggedRole = (event: DragEvent) => event.dataTransfer.getData('text/plain').split(' ')

/** What opens a role - its card's button, the Orchestrator's Open: the focus goes back to it as the role is closed. */
export const openerId = (roleId: string) => `role-open-${roleId}`
/** The New role button. */
export const NEW_ROLE = 'agents-new-role'

const isBuiltin = (role: Role, name: string) => role.builtin && role.name === name
/** The roles drawn under the Lead: all but the Lead itself. */
export const drawn = (roles: Role[]) => roles.filter(role => !isBuiltin(role, 'Lead'))
/** The Lead is always there: no switch. */
export const canSwitch = (role: Role) => !role.builtin || role.name !== 'Lead'

/** Which model a role uses, in a few words (mockup B), wherever it is said: "Orchestrator · fast–strongest",
 *  "Always balanced", "Claude Code · opus", "As the chat". */
export function ruleText(
  role: Pick<Role, 'provider_id' | 'model_id' | 'tier' | 'tier_min' | 'tier_max'>,
  providers: Pick<Provider, 'id' | 'name'>[],
  isLead = false,
): string {
  if (role.provider_id)
    return `${providers.find(p => p.id === role.provider_id)?.name ?? 'a provider'} · ${role.model_id ? modelName(role.model_id) : 'its default'}`
  // (The Lead's own "none" is the conversation's model.)
  if (role.tier === 'conversation' || (!role.tier && isLead)) return 'As the chat'
  if (role.tier) return `Always ${role.tier}`
  const [from, to] = [role.tier_min ?? TIERS[0], role.tier_max ?? TIERS[TIERS.length - 1]]
  return from === to ? `Always ${from}` : `Orchestrator · ${from}–${to}`
}
