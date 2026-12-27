import { type CSSProperties, useId } from 'react'
import { TIERS, type Availability, type ModelsKnown, type Provider, type Tier } from '../api/types'
import { TIER_NAMES } from '../agents/liveLine'
import { paidOf } from './cards'
import { type LoadFacts, useModelFacts } from './levels'
import type { ModelChange } from './ModelsPage'
import type { WebSays } from './Research'
import { goodFor, type Look, type Model, tokens, usableOf } from './modelText'

const HEX = 'M50 2 93 26.5V75.5L50 100 7 75.5V26.5Z'

/** Beside a state's word: full, full in the warning colour, hollow (not known) or dashed (off). The word says it. */
export const Mark = ({ look }: { look: Look }) => (
  <svg className={`mp-mark mp-mark-${look}`} viewBox="-4 -4 108 110" aria-hidden="true">
    <path d={HEX} />
  </svg>
)

/** A model's tier, changed where it stands. Named by its model: it is in a cell, or alone in a list. */
export function TierSelect({
  label,
  id,
  value,
  onChange,
}: {
  label?: string
  id?: string
  value: Tier | null | undefined
  onChange: (tier: Tier | null) => void
}) {
  return (
    <span className={`mp-tier${value ? ` tier-${value}` : ''}`}>
      <select
        id={id}
        aria-label={label}
        title="How strong this model is"
        value={value ?? ''}
        onChange={e => onChange((e.target.value || null) as Tier | null)}
      >
        {[...TIERS].reverse().map(tier => (
          <option key={tier} value={tier}>
            {TIER_NAMES[tier]}
          </option>
        ))}
        <option value="">No tier</option>
      </select>
    </span>
  )
}

/** The row a cell starts on where its frame has two columns, and three: every second column stands half a cell lower. */
const rowsOf = (at: number) =>
  ({
    '--two': Math.floor(at / 2) * 2 + 1 + (at % 2),
    '--three': Math.floor(at / 3) * 2 + 1 + ((at % 3) % 2),
  }) as CSSProperties

const AGENTS = 'On: the Orchestrator and agents may pick it. Off: only you, in a chat.'

interface Props {
  provider: Provider
  model: Model
  avail: Availability | null | undefined
  known: ModelsKnown | null
  /** What the web says of it; a research reads about it now. */
  says?: WebSays
  reading?: boolean
  /** Which cell of its frame it is, from 0. */
  at: number
  /** It is the one being read, beside. */
  shown: boolean
  onOpen: () => void
  onChange: (what: Omit<ModelChange, 'name'>) => void
  onFacts?: LoadFacts
}

/** A cell drawn quieter: a model that cannot be used now, or that agents may not pick. */
const isQuiet = (look: Look, provider: Provider, model: Model) =>
  look === 'no' || look === 'off' || !(provider.for_agents && model.agents)

/** One model of a provider: whether it can be used now, what it is good for, its tier, its context window and whether
 *  agents may use it - all without a click; its name opens it beside. */
export function ModelCell(props: Props) {
  const { provider, model, avail, known, says, reading, at, shown, onOpen, onChange, onFacts } = props
  const id = useId()
  const [look, word] = usableOf(provider, model, avail)
  const good = goodFor(provider, model, known, avail, says)
  const said = known?.models.find(m => m.provider_id === provider.id && m.name === model.name)
  // (A server on this machine says its own window; nobody else is asked for a cell.)
  const facts = useModelFacts(paidOf(provider) === 'this machine' ? onFacts : undefined, provider.id, model.name)
  const size = facts?.context_window ?? said?.window ?? null
  const retired = said?.retired || avail?.models.find(m => m.name === model.name)?.retired
  const looks = [
    good.from === 'you' && 'mp-cell-yours',
    isQuiet(look, provider, model) && 'mp-cell-quiet',
    shown && 'mp-cell-shown',
  ]
  return (
    <li style={rowsOf(at)} className={['mp-cell', ...looks].filter(Boolean).join(' ')}>
      <div className="mp-cell-name">
        <Mark look={look} />
        <button
          type="button"
          aria-pressed={shown}
          aria-describedby={`${id}-use ${id}-good`}
          title={`${model.name}: ${good.text}`}
          onClick={onOpen}
        >
          {model.name}
        </button>
        <span id={`${id}-use`} className={`mp-use mp-use-${look}`}>
          {word}
          {retired && ', being retired'}
        </span>
      </div>
      <p id={`${id}-good`} className={`mp-good mp-good-${good.from}`}>
        {reading ? 'Reading about it on the web…' : good.text}
      </p>
      <CellFoot provider={provider} model={model} size={size} onChange={onChange} />
    </li>
  )
}

/** Its tier, its window and its agents' switch: set where they stand, the model beside not opened by them. */
function CellFoot({
  provider,
  model,
  size,
  onChange,
}: Pick<Props, 'provider' | 'model' | 'onChange'> & { size: number | null }) {
  const context = model.context === 'long_context' ? 'long' : size ? tokens(size) : '?'
  return (
    <div className="mp-cell-foot">
      <TierSelect label={`Tier of ${model.name}`} value={model.tier} onChange={tier => onChange({ tier })} />
      <span
        className="mp-context"
        title={`Context window: ${size ? `${size.toLocaleString('en-US')} tokens` : 'not known'}`}
      >
        {context}
        <span> context</span>
      </span>
      <label title={AGENTS}>
        Agents
        <input
          type="checkbox"
          role="switch"
          className="switch"
          aria-label={`Agents may use ${model.name}`}
          checked={provider.for_agents && model.agents}
          onChange={e => onChange({ agents: e.target.checked })}
        />
      </label>
    </div>
  )
}
