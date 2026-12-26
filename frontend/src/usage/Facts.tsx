import { Fragment, type ReactNode } from 'react'
import { cached } from '../shell/tokens'
import { count, short, tokensOf } from './usageText'
import { type Row, rowNotes } from './UsageTable'

/** A number with its name, and a line or two under it. */
export type Fact = [name: string, value: ReactNode, ...notes: ReactNode[]]

/** The numbers of a reading, one under the other. */
export function Facts({ facts }: { facts: Fact[] }) {
  return (
    <dl className="usage-facts">
      {facts.map(([name, value, ...notes]) => (
        <div key={name}>
          <dt>{name}</dt>
          <dd>{value}</dd>
          {notes.filter(Boolean).map((note, at) => (
            <dd key={at} className="usage-fact-note">
              {note}
            </dd>
          ))}
        </div>
      ))}
    </dl>
  )
}

/** A token count in short, the whole of it under the pointer. */
export const shortly = (n: number | null, part: boolean) =>
  n === null ? '–' : <span title={`${count(n)} tokens`}>{`${part ? '≥ ' : ''}${short(n)}`}</span>

/** One row's numbers: a chat's, a model's, a day's, those of who started it. `cost`: its words; "plan" where a plan's. */
export function RowFacts({
  row,
  worked,
  cost,
}: {
  row: Omit<Row, 'name' | 'text' | 'key'>
  worked?: string
  cost: string
}) {
  const { numbers: n, requests } = row
  const part = n.unknown_agents > 0
  const cache = [
    [n.cache_read_tokens, 'of it read again from the cache'],
    [n.cache_write_tokens, 'written to the cache'],
  ] as const
  const notes = rowNotes(row).filter(note => note !== cached(n) && !note.endsWith('in no message'))
  return (
    <>
      <Facts
        facts={[
          requests ? ['Requests', count(n.agents), 'in no message'] : ['Answers', count(n.runs), worked],
          [
            'Tokens sent',
            shortly(n.input_tokens, part),
            ...cache.map(
              ([many, what]) => many !== null && <Fragment key={what}>{[shortly(many, part), ' ', what]}</Fragment>,
            ),
          ],
          ['Tokens written', shortly(n.output_tokens, part)],
          cost.startsWith('plan')
            ? ['Cost', 'On a plan', 'A plan has no price for a token.', cost.split(' · ').slice(1).join(' · ')]
            : ['Cost', cost, cost === '–' && tokensOf(n) !== null && 'Nothing here has a price.'],
        ]}
      />
      {notes.map(note => (
        <p key={note} className="usage-note">
          {note}
        </p>
      ))}
    </>
  )
}
