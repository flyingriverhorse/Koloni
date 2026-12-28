import { type CSSProperties, type FormEvent, useRef, useState } from 'react'
import { errorText } from '../api/client'
import { type Category, type Provider, type Role, TIERS } from '../api/types'
import type { LoadFacts } from '../models/levels'
import type { LoadModels } from '../models/ModelNameInput'
import { modelName } from '../shell/modelName'
import { kindColour, kindName } from './chart'
import { ModelCards } from './ModelCards'
import type { WindowsProps } from './ReadsAnswer'
import { RoleWords } from './RoleWords'
import { EMPTY, type RoleValues, valuesOf } from './roleValues'
import { canWords, type Here, type MoveTools, SIDES, withTools } from './sides'
import { SixSides } from './SixSides'
import { ToolTiles } from './ToolTiles'

/** Where a role runs, in the summary's words: by who picks its model. */
function runsOn(values: RoleValues, providers: Provider[]): string {
  if (values.provider_id)
    return `${providers.find(p => p.id === values.provider_id)?.name ?? 'a provider'} · ${values.model_id ? modelName(values.model_id) : 'its default model'}`
  if (values.tier === 'conversation') return 'the chat’s model'
  if (values.tier) return `the first ${values.tier} model of your team guide`
  return `the model the Orchestrator picks for each job, ${values.tier_min ?? TIERS[0]} to ${values.tier_max ?? TIERS[TIERS.length - 1]}`
}

/** What it may do, in a line: its sides in words, and how many tools it has beside them. */
function mayText(tools: string[], here: Here): string {
  if (!tools.length) return 'do nothing yet: give it at least one tool'
  const sided = SIDES.flatMap(side => side.tools.map(tool => tool.name))
  const rest = tools.filter(name => !sided.includes(name)).length
  return `${canWords(tools, here)}${rest ? `, and use ${rest} more tool${rest === 1 ? '' : 's'}` : ''}`
}

/** A new role, blank or a copy of one: its words, what it may do, its model; nothing is kept before Create. */
export function NewRole({
  copyOf,
  kind,
  categories,
  providers,
  here,
  draft,
  onDraft,
  onModels,
  onFacts,
  onCreate,
  onCancel,
  ...windows
}: WindowsProps & {
  copyOf?: Role
  kind: string
  categories: Category[]
  providers: Provider[]
  here: Here
  /** The form as it was left, not made yet; and what keeps it. */
  draft?: RoleValues
  onDraft: (next: (was: RoleValues | undefined) => RoleValues) => void
  onModels?: LoadModels
  onFacts?: LoadFacts
  onCreate: (values: RoleValues) => Promise<void>
  onCancel: () => void
}) {
  const [start] = useState<RoleValues>(() =>
    copyOf
      ? { ...valuesOf(copyOf), name: `${copyOf.name} copy` }
      : // (Its category, where the user has not deleted it; else the first.)
        { ...EMPTY, kind: categories.some(one => one.key === kind) ? kind : (categories[0]?.key ?? kind) },
  )
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const form = useRef<HTMLFormElement>(null)
  const values = draft ?? start
  const set = (change: Partial<RoleValues>) => onDraft((was = start) => ({ ...was, ...change }))
  const onTools: MoveTools = (moved, on) =>
    onDraft((was = start) => ({ ...was, tools: withTools(was.tools, moved, on) }))
  const on = providers.find(one => one.id === values.provider_id)
  const missing = [!values.name.trim() && 'a name', !values.tools.length && 'at least one tool'].filter(Boolean)
  const submit = (event: FormEvent) => {
    event.preventDefault()
    // (A number typed that is none is not left behind unsaid.)
    const wrong = form.current?.querySelector<HTMLElement>('[aria-invalid=true]')
    if (wrong) {
      const closed = wrong.closest('details')
      if (closed) closed.open = true
      wrong.focus()
      return
    }
    setBusy(true)
    setError(null)
    onCreate(values).catch(err => {
      setError(errorText(err))
      setBusy(false)
    })
  }
  return (
    <form
      ref={form}
      className="ag-new"
      style={{ '--c': kindColour(categories, values.kind) } as CSSProperties}
      onSubmit={submit}
    >
      <RoleWords words={values} onType={set} />
      <div className="field">
        <label htmlFor="role-kind">Category</label>
        <select id="role-kind" className="input" value={values.kind} onChange={e => set({ kind: e.target.value })}>
          {!categories.some(one => one.key === values.kind) && <option value={values.kind}>{values.kind}</option>}
          {categories.map(one => (
            <option key={one.key} value={one.key}>
              {one.name}
            </option>
          ))}
        </select>
      </div>
      <section>
        <h3>It may</h3>
        <SixSides
          role={{ name: values.name, builtin: false, knows: null, tools: values.tools }}
          here={here}
          onTools={onTools}
        />
        <details className="more">
          <summary>Pick tools one by one</summary>
          <ToolTiles tools={values.tools} here={here} onTools={onTools} />
        </details>
      </section>
      <section>
        <h3>Model</h3>
        <ModelCards
          role={null}
          values={values}
          set={set}
          isLead={false}
          providers={providers}
          onModels={onModels}
          onFacts={onFacts}
          {...windows}
        />
      </section>
      <section>
        <h3>This role will</h3>
        <ul className="ag-will" aria-live="polite">
          <li>
            be called <b>{values.name.trim() || '…'}</b>, in <b>{kindName(categories, values.kind)}</b>
          </li>
          <li>
            run on <b>{runsOn(values, providers)}</b>
          </li>
          <li>{mayText(values.tools, here)}</li>
          <li>
            use its tools with no card:{' '}
            {on?.mode === 'native'
              ? `${on.name}’s own check looks at its own tools, Full auto’s judge at KOLONİ’s`
              : 'Full auto’s judge looks at what leaves the ordinary'}
          </li>
          {values.max_tokens && <li>stop one agent at {values.max_tokens.toLocaleString('en-US')} tokens</li>}
        </ul>
      </section>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      <div className="ag-buttons">
        <button
          type="submit"
          className="btn btn-primary"
          disabled={busy || missing.length > 0}
          aria-describedby={missing.length ? 'role-create-why' : undefined}
        >
          Create role
        </button>
        <button type="button" className="btn" disabled={busy} onClick={onCancel}>
          Cancel
        </button>
        {missing.length > 0 && (
          <span id="role-create-why" className="muted">
            Give it {missing.join(' and ')} first.
          </span>
        )}
      </div>
    </form>
  )
}
