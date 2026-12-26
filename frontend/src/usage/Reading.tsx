import type { Budget, Provider, Usage } from '../api/types'
import { RowFacts } from './Facts'
import { pricedModels } from './PriceForm'
import type { Plan } from './plans'
import {
  BudgetReading,
  HowReading,
  ModelReading,
  NOT_KNOWN,
  PlanReading,
  type Prices,
  PricesReading,
  Title,
} from './Readings'
import { agentsAnd, agentsIn, restOnPlans, STARTERS } from './usageText'
import { money } from './cost'
import type { useLimits } from './useLimits'
import { capital, type Open, same, type View } from './view'
import { type Spent, spentOf } from './Where'

interface Props {
  view: View
  /** The period's usage and its words; none yet, or it could not be read. */
  usage?: Usage
  nameOf: (projectId: string | null) => string
  when: string
  /** Whether it is every project's usage, not one's. */
  everywhere: boolean
  /** The 30 days of the strip. */
  days?: Usage
  plans: Plan[]
  limits: ReturnType<typeof useLimits>
  budget?: Budget | null
  providers: Provider[]
  prices: Prices
  onOpen: Open
  onOpenChat: (conversationId: string) => void
  onModels?: (providerId: string) => void
  onSettings?: () => void
}

/** A chat's numbers in the period, and the way to it. */
function ChatReading({
  view,
  usage,
  row,
  when,
  onOpenChat,
}: Pick<Props, 'view' | 'usage' | 'when' | 'onOpenChat'> & { row?: Spent }) {
  return (
    <>
      <Title under={`${view.where}. ${capital(when)}`}>{view.name}</Title>
      {row ? (
        <RowFacts row={row} worked={agentsIn(row.numbers.agents)} cost={row.costText} />
      ) : (
        <p className="usage-note">{usage ? 'Nothing ran in it in this period.' : NOT_KNOWN}</p>
      )}
      <div className="usage-acts">
        <button type="button" className="btn btn-primary btn-small" onClick={() => onOpenChat(view.id!)}>
          Open chat
        </button>
      </div>
    </>
  )
}

function DayReading({ id, days, providers }: { id: string; days?: Usage; providers: Provider[] }) {
  const row = days?.by_day.find(day => day.day === id)
  const [year, month, day] = id.split('-').map(Number)
  const plan = days && restOnPlans(days.by_model, providers)
  return (
    <>
      <Title>
        {new Date(year, month - 1, day).toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })}
      </Title>
      {row ? (
        <RowFacts
          row={{ numbers: row, cost: row.cost }}
          worked={agentsAnd(row.agents)}
          cost={row.cost ? money(row.cost) : plan ? 'plan' : '–'}
        />
      ) : (
        <p className="usage-note">{days ? 'Nothing ran on this day.' : 'What ran on this day could not be read.'}</p>
      )}
    </>
  )
}

function WhoReading({ view, usage, row, when }: Pick<Props, 'view' | 'usage' | 'when'> & { row?: Spent }) {
  return (
    <>
      <Title under={capital(when)}>{STARTERS[view.id as keyof typeof STARTERS]}</Title>
      {row ? (
        <RowFacts row={row} worked={agentsIn(row.numbers.agents)} cost={row.costText} />
      ) : (
        <p className="usage-note">{usage ? 'Nothing ran in this period.' : NOT_KNOWN}</p>
      )}
      {view.id === 'koloni' && (
        <p className="usage-note">Requests in no message, such as the day in words or an expert’s guide.</p>
      )}
    </>
  )
}

/** A model's rows in the period: the one pressed, or, from the prices (a model alone), one of each provider it ran on. */
const ranAs = (spent: ReturnType<typeof spentOf> | null | undefined, view: View & { of: 'model' }) =>
  spent?.models.filter(({ view: ran }) =>
    view.provider === undefined ? ran.of === 'model' && ran.model === view.model : same(ran, view),
  )

/** The page's reading place, but for its summary: the one thing chosen. */
export function Reading(props: Props) {
  const { view, usage, nameOf, when, plans, limits, budget, providers, prices, onOpen, onModels } = props
  const spent = usage && spentOf(usage, { by: 'tokens', providers, nameOf })
  const models = () => pricedModels(providers, usage?.by_model ?? [], prices.prices, prices.catalogue)
  switch (view.of) {
    case 'plan':
      return (
        <PlanReading
          plan={plans.find(one => one.provider.id === view.id)}
          at={limits.at}
          rows={
            spent?.models.filter(
              row => 'provider' in row.view && row.view.provider === view.id && row.answered !== false,
            ) ?? []
          }
          everywhere={props.everywhere}
          when={when}
          checking={limits.checking}
          onCheck={limits.check}
          onModels={onModels}
          onOpen={onOpen}
        />
      )
    case 'budget':
      return budget ? (
        <BudgetReading budget={budget} onSettings={props.onSettings} />
      ) : (
        <p className="usage-note">The budget is all of KOLONİ’s: it shows with All projects.</p>
      )
    case 'day':
      return <DayReading id={view.id!} days={props.days} providers={providers} />
    case 'chat':
      return <ChatReading {...props} row={spent?.chats.find(row => same(row.view, view))} />
    case 'who':
      return <WhoReading view={view} usage={usage} row={spent?.who.find(row => same(row.view, view))} when={when} />
    case 'model':
      return (
        <ModelReading
          model={view.model}
          provider={providers.find(p => p.id === view.provider)}
          rows={ranAs(spent, view)}
          when={when}
          priced={models().includes(view.model ?? '')}
          prices={prices}
          onOpen={onOpen}
        />
      )
    case 'prices':
      return <PricesReading models={models()} prices={prices} onOpen={onOpen} />
    default:
      return <HowReading />
  }
}
