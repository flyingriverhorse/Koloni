import { useEffect, useId } from 'react'
import type { Knowledge, Provider } from '../api/types'
import { modelChoices } from '../shell/modelName'
import { putOwn, readOwn, useOwn } from '../shell/settings/now'
import { type Kind, hasCode } from './kind'

/** What a person changed in a source's settings: nothing else is sent. The files and the size are every source's. */
export type Changed = Partial<Pick<Knowledge, 'learn_with' | 'max_pages' | 'max_code_files'>> & {
  max_files?: number
  max_mb?: number
}

/** What is the source's own of it. (A number emptied, in Settings folded since, is not sent.) */
export const ownOf = ({ max_files: _files, max_mb: _mb, ...own }: Changed): Partial<Knowledge> =>
  Object.fromEntries(Object.entries(own).filter(([, value]) => !Number.isNaN(value)))

/** The limits of what is read from a repository or a folder, kept for every source. */
export async function keepLimits({ max_files, max_mb }: Changed) {
  const limits = useOwn.getState().read['/knowledge-limits']
  if (limits && (max_files || max_mb))
    await putOwn('/knowledge-limits', { max_files: max_files || limits.max_files, max_mb: max_mb || limits.max_mb })
}

function Most({
  label,
  unit,
  value,
  low,
  high,
  onChange,
}: {
  label: string
  unit?: string
  value: number
  low: number
  high: number
  onChange: (value: number) => void
}) {
  const id = useId()
  return (
    <span className="source-setting">
      <label htmlFor={id}>{label}</label>
      {/* (Its own limits hold the form: the browser says which.) */}
      <input
        id={id}
        type="number"
        required
        min={low}
        max={high}
        value={Number.isNaN(value) ? '' : value}
        onChange={event => onChange(event.target.valueAsNumber)}
      />
      {unit}
    </span>
  )
}

/** A repository's or a folder's: its code files, and how much is read of any of them. */
function CodeLimits({
  known,
  changed,
  onChange,
}: {
  known: Knowledge | null
  changed: Changed
  onChange: (more: Changed) => void
}) {
  const limits = useOwn(s => s.read['/knowledge-limits'])
  useEffect(() => void readOwn('/knowledge-limits'), [])
  return (
    <>
      <Most
        label="Code files at most"
        low={0}
        high={1000}
        value={changed.max_code_files ?? known?.max_code_files ?? 100}
        onChange={max_code_files => onChange({ max_code_files })}
      />
      {limits && (
        <>
          <Most
            label="Stop at"
            unit="files"
            low={100}
            high={1_000_000}
            value={changed.max_files ?? limits.max_files}
            onChange={max_files => onChange({ max_files })}
          />
          <Most
            label="or"
            unit="MB, for every source"
            low={1}
            high={10_240}
            value={changed.max_mb ?? limits.max_mb}
            onChange={max_mb => onChange({ max_mb })}
          />
        </>
      )}
    </>
  )
}

/** Learn with, and how much is read: under the box for a new source, in the panel for one that is there. */
export function SourceSettings({
  kind,
  known,
  roles = false,
  providers,
  changed,
  onChange,
}: {
  kind: Kind
  /** The source as it is kept; null: a new one. */
  known: Knowledge | null
  /** A role uses it: its model learns it where none is chosen. */
  roles?: boolean
  providers: Provider[]
  changed: Changed
  onChange: (changed: Changed) => void
}) {
  const id = useId()
  const change = (more: Changed) => onChange({ ...changed, ...more })
  const chosen = changed.learn_with === undefined ? known?.learn_with : changed.learn_with
  return (
    <>
      <span className="source-setting">
        <label htmlFor={`${id}-with`}>Learn with</label>
        <select
          id={`${id}-with`}
          value={chosen ? `${chosen.provider_id} ${chosen.model_id}` : ''}
          onChange={event => {
            const [provider_id, ...model] = event.target.value.split(' ')
            change({ learn_with: provider_id ? { provider_id, model_id: model.join(' ') } : null })
          }}
        >
          <option value="">{roles ? 'the model of a role that uses it' : 'the Orchestrator’s model'}</option>
          {modelChoices(providers).map(one => (
            <option key={one.value} value={one.value} disabled={one.off}>
              {one.label}
            </option>
          ))}
        </select>
      </span>
      <Most
        label="Pages at most"
        low={1}
        high={1000}
        value={changed.max_pages ?? known?.max_pages ?? 500}
        onChange={max_pages => change({ max_pages })}
      />
      {hasCode(kind) && <CodeLimits known={known} changed={changed} onChange={change} />}
    </>
  )
}
