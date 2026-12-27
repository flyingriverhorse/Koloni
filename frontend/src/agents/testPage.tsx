import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { vi } from 'vitest'
import { ApiError } from '../api/client'
import type { Category, Provider, Role } from '../api/types'
import { AgentsPage, type Props } from './AgentsPage'
import type { RoleChange, RoleValues } from './roleValues'

// The Agents page as the app shows it, for its tests: what it saves comes back to it as the server's answer.

export const role = (over: Partial<Role>): Role => ({
  id: 'r1',
  name: 'Reviewer',
  description: 'Reviews changes',
  instructions: 'Be strict.',
  tools: ['list_dir', 'read_file', 'search'],
  builtin: true,
  created_by_agent: false,
  models: null,
  provider_id: null,
  model_id: null,
  tier: null,
  tier_min: null,
  tier_max: null,
  kind: 'build',
  enabled: true,
  pick_from: null,
  max_tokens: null,
  effort: null,
  max_effort: null,
  mcp: [],
  skills: [],
  inside_cli: false,
  knows: [],
  created_at: 't',
  updated_at: 't0',
  ...over,
})

export const provider = (id: string, name: string, over: Partial<Provider> = {}): Provider =>
  ({
    id,
    name,
    kind: 'openai_compat',
    base_url: 'http://x/v1',
    default_model: null,
    executable: null,
    mode: null,
    options: null,
    for_agents: true,
    note: null,
    models: [],
    only_listed: false,
    max_running: null,
    plan: false,
    step_down_at: null,
    day_limit: null,
    month_limit: null,
    has_key: false,
    position: 0,
    created_at: 't',
    updated_at: 't',
    ...over,
  }) as Provider

/** Shows the page over these roles. `kept` is the roles as saved now; `asBuilt`, what a reset puts back. */
export function show(roles: Role[], { onPatch, ...props }: Partial<Props> = {}, asBuilt: Partial<Role> = {}) {
  const kept = { now: roles }
  let changes = 0
  let shown: (roles: Role[]) => void = () => {}
  const categories = { put: (_: Category[]) => {} }
  const put = (next: Role[]) => {
    kept.now = next
    shown(next)
  }
  const write = (id: string, change: Partial<Role>): Role => {
    const next = { ...kept.now.find(one => one.id === id)!, ...change, updated_at: `t${++changes}` }
    put(kept.now.map(one => (one.id === id ? next : one)))
    return next
  }
  const h = {
    onPatch: vi.fn(async (id: string, change: RoleChange) => write(id, change)),
    onReset: vi.fn(async (id: string) => write(id, asBuilt)),
    onCreate: vi.fn(async (values: RoleValues) => {
      const made = role({ ...values, id: 'new', builtin: false })
      put([...kept.now, made])
      return made
    }),
    onDelete: vi.fn(async (id: string) => put(kept.now.filter(one => one.id !== id))),
  }
  // Changed since the page read it, a role is not changed (`updated_at`): as the server has it.
  const stamps: (string | undefined)[] = []
  const check = (id: string, seen?: string) => {
    stamps.push(seen)
    if (seen !== undefined && seen !== kept.now.find(one => one.id === id)?.updated_at)
      throw new ApiError(409, 'It was changed somewhere else meanwhile')
  }
  const patch = onPatch ?? h.onPatch
  function Page() {
    const [now, setNow] = useState(roles)
    shown = setNow
    const [named, setNamed] = useState(props.categories)
    categories.put = setNamed
    return (
      <AgentsPage
        {...h}
        onPatch={async (id, change, seen) => {
          check(id, seen)
          return patch(id, change)
        }}
        onReset={async (id, seen) => {
          check(id, seen)
          return h.onReset(id)
        }}
        onRead={async id => {
          shown(kept.now)
          return kept.now.find(one => one.id === id)
        }}
        {...props}
        roles={now}
        categories={named}
      />
    )
  }
  /** Another window's change: on the server, and not on this page. */
  const elsewhere = (id: string, change: Partial<Role>) => {
    kept.now = kept.now.map(one => (one.id === id ? { ...one, ...change, updated_at: `t${++changes}` } : one))
  }
  return { ...render(<Page />), ...h, kept, write, elsewhere, stamps, categories }
}

export const hive = () => screen.getByRole('region', { name: 'Roles' })
/** A role's cell: its button, named by the role, whether it is on, and what it can do. */
export const cell = (name: string) =>
  within(hive()).getByRole('button', { name: new RegExp(`^${name.replace(/[()]/g, '\\$&')}, (on|off)\\.`) })
export const panel = (name: string) => screen.getByRole('complementary', { name: `Role ${name}` })
/** Opens a role from its cell, on one of its tabs. */
export async function open(name: string, tab = 'Overview') {
  await userEvent.click(cell(name))
  await userEvent.click(screen.getByRole('tab', { name: tab }))
  return panel(name)
}
/** One question of a role's model, opened (what it stands on is its line's second part). */
export function answer(title: string) {
  const line = screen.getByText(title, { selector: 'summary > span' }).closest('summary')!
  const box = line.closest('details')!
  box.open = true
  return Object.assign(within(box), { box, now: line.lastElementChild!.textContent })
}
