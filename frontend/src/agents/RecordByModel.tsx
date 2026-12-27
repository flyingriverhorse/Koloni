import type { ReactNode } from 'react'
import type { RecordRow } from '../api/types'
import { money } from '../usage/cost'
import { recordSummary, rediscoveryLine, round, time, where } from './record'

const UNKNOWN = 'not every agent reported it'

/** One line of a model's record; one it has no number for says so - never a zero. */
const Line = ({ name, children, missing }: { name: string; children?: ReactNode; missing?: string }) => (
  <>
    <dt>{name}</dt>
    <dd>
      {missing ? (
        <>
          –<small>{missing}</small>
        </>
      ) : (
        children
      )}
    </dd>
  </>
)

/** A middle value: the record has none unless every agent reported it. */
const Middle = ({ name, value, say }: { name: string; value: number | null; say: (n: number) => string }) => (
  <Line name={name} missing={value === null ? UNKNOWN : undefined}>
    {value !== null && say(value)}
  </Line>
)

function OneModel({ row }: { row: RecordRow }) {
  const compared = row.compared.chosen + row.compared.not_chosen
  return (
    <section>
      <h3>{where(row)}</h3>
      <dl className="ag-record">
        <Line name="Ran">{row.agents}</Line>
        <Line name="Done">{row.ended.done}</Line>
        <Line name="Failed">{row.ended.failed}</Line>
        <Line name="Stopped, by KOLONİ / by you">
          {row.ended.stopped_by_koloni} / {row.ended.stopped_by_user}
        </Line>
        <Line name="Interrupted">{row.ended.interrupted}</Line>
      </dl>
      <details className="more">
        <summary>Steps, tokens and cost</summary>
        <dl className="ag-record">
          <Middle name="Steps" value={row.steps} say={round} />
          <Middle name="Time" value={row.seconds} say={time} />
          <Middle name="Sent" value={row.input_tokens} say={round} />
          <Middle name="Written" value={row.output_tokens} say={round} />
          <Line name="Changes taken / rejected">
            {row.changes.taken} / {row.changes.rejected}
          </Line>
          <Line name="Chosen in comparisons" missing={compared ? undefined : 'in none'}>
            {row.compared.chosen} of {compared}
          </Line>
          {/* K-model-puan: jobs done with nothing turned down; turned down as a whole; the middle cost as Usage prices it. */}
          <Line name="Taken in">{row.taken_in}</Line>
          <Line name="Turned down">{row.turned_down}</Line>
          <Line name="Cost" missing={row.cost ? undefined : 'not priced, or not every agent’s cost is whole'}>
            {money(row.cost)}
          </Line>
        </dl>
      </details>
    </section>
  )
}

/** A role's record of the last 30 days, model by model: measured, not judged. */
export function RecordByModel({ role, record }: { role: string; record: RecordRow[] | string }) {
  if (typeof record === 'string')
    return (
      <p role="alert" className="alert">
        The record could not be read: {record}
      </p>
    )
  const rows = record.filter(row => row.role_name === role)
  if (!rows.length) return <p className="muted">No agent of this role ended in the last 30 days.</p>
  // K-devir-0: how much its agents read before writing; nothing where none has it on record.
  const reads = rediscoveryLine(rows)
  return (
    <>
      <p className="muted">
        The last 30 days, model by model: {recordSummary(rows)}. Middle values: half the agents took more, half less.
      </p>
      {reads && <p className="muted">{reads}</p>}
      {rows.map(row => (
        <OneModel key={`${row.provider_name} ${row.model_id}`} row={row} />
      ))}
    </>
  )
}
