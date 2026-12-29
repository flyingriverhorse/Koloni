import {
  ArrowsDownUp,
  Bell,
  ChatCircle,
  Check,
  Clock,
  CrownSimple,
  FileText,
  Globe,
  House,
  type Icon,
  ListChecks,
  Microphone,
  Prohibit,
  ShieldCheck,
  SpeakerHigh,
  Terminal,
  User,
  X,
} from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import type { Storage } from '../../api/types'
import { nowOf as modelNow } from '../../models/ModelPicker'
import { useApp } from '../../state/store'
import { several } from '../../usage/budgetText'
import { ready } from '../../voice/voice'
import type { AppSection } from '../sectionNames'
import { times } from '../sections/said'
import { Hex } from './Hex'
import { hexPath } from './hexPath'
import { gone, split } from './newChat'
import type { Around, Now } from './now'
import { change } from './saves'
import { judging, SETTINGS } from './list'
import type { Values } from './setting'
import { CELLS, partsOf, shares, totalOf } from './stored'

export interface PictureProps {
  values: Values
  now: Now
  around: Around
  /** To a setting's row. */
  go: (key: string) => void
  /** The setting looked at in the middle: its cell is lit. */
  hot: string | null
  storage: Storage | null
  /** The export's box: the keys go with it. */
  secrets: boolean
}

type Look = 'rim' | 'off' | 'ok' | 'no'
type Go = Pick<PictureProps, 'go' | 'hot'>

/** A step of a way: what happens there; of a setting, a press goes to its row. */
function Step({
  of,
  icon,
  title,
  look,
  children,
  go,
  hot,
}: { of?: string; icon: Icon; title: ReactNode; look?: Look; children?: ReactNode } & Go) {
  const inside = (
    <>
      <Hex icon={icon} />
      <span>
        <b>{title}</b>
        <small>{children}</small>
      </span>
    </>
  )
  const name = `st-step${look ? ` st-${look}` : ''}${of && hot === of ? ' st-hot' : ''}`
  return of ? (
    <button type="button" className={name} onClick={() => go(of)}>
      {inside}
    </button>
  ) : (
    <div className={name}>{inside}</div>
  )
}

const Head = ({ title, children }: { title: string; children: ReactNode }) => (
  <>
    <h3>{title}</h3>
    <p>{children}</p>
  </>
)

/** Who the Orchestrator of a new chat runs on: its role's own model goes before the chat's. */
function useLeadModel({ values, now: { providers } }: PictureProps) {
  const lead = useApp(s => s.roles).find(role => role.name === 'Lead')
  if (lead?.provider_id) return modelNow(providers, lead.provider_id, lead.model_id ?? null).rest
  const chosen = String(values.new_chat_model ?? '')
  if (!chosen || gone(providers, chosen)) return modelNow(providers, null, null).rest
  return modelNow(providers, ...split(chosen)).rest
}

const PLAN = {
  off: { title: 'No plan first', look: 'off', says: 'It starts at once' },
  plan: { title: 'You approve a plan', look: 'rim', says: 'Nothing changes before that' },
  spec: { title: 'You talk it over, then approve', look: 'rim', says: 'A design and a plan are written' },
} as const

const JUDGED = {
  looks: 'A risky command is not run',
  off: 'No judge looks at them',
  none: 'The judge has no model to ask, so none looks at them',
}

function Agents(props: PictureProps) {
  const { values, now, go, hot } = props
  const at = { go, hot }
  const model = useLeadModel(props)
  const plan = PLAN[values.new_chat_plan_first as keyof typeof PLAN]
  const { answer_in: language } = values
  return (
    <>
      <Head title="When you write in a new chat">
        It changes as you change a setting. Click a cell to go to its setting.
      </Head>
      <Step {...at} icon={User} title="You write" look="rim">
        In your own words
      </Step>
      <Step {...at} of="new_chat_plan_first" icon={ListChecks} title={plan.title} look={plan.look}>
        {plan.says}
      </Step>
      <Step {...at} of="new_chat_model" icon={CrownSimple} title="The Orchestrator works">
        On {model}
      </Step>
      {values.new_chat_mode === 'full_access' ? (
        <Step {...at} of="new_chat_mode" icon={Prohibit} title="Everything runs" look="no">
          Nobody looks first, nothing asks you
        </Step>
      ) : (
        <Step {...at} of="new_chat_mode" icon={ShieldCheck} title="Changes and commands run">
          {JUDGED[judging(values, now)]}
        </Step>
      )}
      <Step
        {...at}
        of="answer_in"
        icon={ChatCircle}
        title={language === undefined ? 'It answers' : `It answers in ${language || 'your language'}`}
      >
        {language === undefined
          ? 'Its language is not read yet'
          : language
            ? 'Whatever you write in'
            : 'The one you write in'}
      </Step>
    </>
  )
}

function Judge({ values, now, go, hot }: PictureProps) {
  const at = { go, hot }
  const judge = now.own['/judge']
  const looks = judging(values, now)
  if (looks === 'off')
    return (
      <Step {...at} of="full_auto_judge" icon={ShieldCheck} title="No judge looks" look="off">
        It runs
      </Step>
    )
  if (looks === 'none')
    return (
      <Step {...at} of="judge" icon={ShieldCheck} title="No model to ask" look="no">
        It runs on its agent’s own reading
      </Step>
    )
  return (
    <>
      <Step {...at} of="judge" icon={ShieldCheck} title={`${judge?.now?.model_id ?? 'The judge'} looks at it`}>
        One request for each such command
      </Step>
      <div className="st-fork">
        <Step {...at} icon={Check} title="Fine" look="ok">
          It runs
        </Step>
        <Step {...at} icon={Prohibit} title="Risky" look="no">
          Refused, you see why
        </Step>
      </div>
    </>
  )
}

function Asking(props: PictureProps) {
  const { values, around, go, hot } = props
  const at = { go, hot }
  const told = values.notify_desktop && around.desktop
  const minutes = Number(values.away_minutes)
  return (
    <>
      <Head title="A command at Full auto">Reads and ordinary work, such as tests, run at once.</Head>
      <Step {...at} icon={Terminal} title="Another command" look="rim">
        For example, one that deletes or sends
      </Step>
      <Judge {...props} />
      <h4>A question to you</h4>
      <Step
        {...at}
        of="notify_desktop"
        icon={Bell}
        title={told ? 'A desktop notification' : 'It waits on Work'}
        look={told ? undefined : 'rim'}
      >
        {told
          ? 'And on Work, in KOLONİ'
          : around.desktop
            ? 'No desktop notification'
            : 'This system shows no notification'}
      </Step>
      {values.when_away === 'lead' ? (
        <>
          <Step
            {...at}
            of="away_minutes"
            icon={Clock}
            title={minutes ? `${minutes} min with no answer` : 'At once'}
            look="rim"
          >
            {minutes ? 'Answer sooner and yours counts' : 'It does not wait for you'}
          </Step>
          <Step {...at} of="when_away" icon={CrownSimple} title="The Orchestrator decides">
            What can be undone; the rest waits
          </Step>
        </>
      ) : (
        <Step {...at} of="when_away" icon={Clock} title="It waits" look="rim">
          Until you answer
        </Step>
      )}
    </>
  )
}

const money = (value: number) => value.toLocaleString('en', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

/** This month against the budget, in words; what is not known is not said. */
function monthSaid(budget: number | null, spend: Around['spend']) {
  const spent = spend?.spent ?? null
  const currency = spend?.currency ? ` ${spend.currency}` : ''
  const nearest = spend && several(spend) ? ', the nearest of your currencies' : ''
  if (spent === null)
    return {
      big: budget === null ? 'No budget' : `${money(budget)} a month`,
      lines: ['What is spent is not known'],
    }
  const least = !!spend?.at_least
  const so = `${least ? 'At least ' : ''}${money(spent)}${currency} spent`
  if (budget === null) return { big: 'No budget', lines: [`${so} so far${nearest}`] }
  const [big, then] = leftSaid(budget, spent, currency, least)
  return { big, lines: [`${so} of ${money(budget)}${nearest}`, then], share: Math.max(0, 1 - spent / budget) }
}

function leftSaid(budget: number, spent: number, currency: string, least: boolean) {
  const left = budget - spent
  return left > 0
    ? [`${least ? 'At most ' : ''}${money(left)}${currency} left`, `You are told at ${money(budget * 0.8)}`]
    : [`Over by ${least ? 'at least ' : ''}${money(-left)}${currency}`, 'New work asks you first']
}

function Month({ values, around: { spend }, go, hot }: PictureProps) {
  const budget = values.monthly_budget as number | null
  const { big, lines, share } = monthSaid(budget, spend)
  const top = 120 - 112 * (share ?? 0)
  return (
    <button
      type="button"
      className={`st-month${hot === 'monthly_budget' ? ' st-hot' : ''}`}
      onClick={() => go('monthly_budget')}
    >
      <svg viewBox="0 0 112 128" aria-hidden="true">
        <clipPath id="st-jar">
          <path d={hexPath(112, 128, 8)} />
        </clipPath>
        {!!share && <rect className="st-honey" x="0" y={top} width="112" height="128" clipPath="url(#st-jar)" />}
        <path
          className="st-glass"
          d={hexPath(112, 128, 6)}
          strokeLinejoin="round"
          strokeDasharray={share === undefined ? '6 6' : undefined}
        />
      </svg>
      <span>
        <b>{big}</b>
        {lines.map(line => (
          <small key={line}>{line}</small>
        ))}
      </span>
    </button>
  )
}

/** The first `count` cells of a comb, ring by ring around its middle one, as where each stands. */
function comb(count: number): [number, number][] {
  const cells: [number, number][] = [[0, 0]]
  const sides = [
    [1, 0],
    [0, 1],
    [-1, 1],
    [-1, 0],
    [0, -1],
    [1, -1],
  ]
  for (let ring = 1; cells.length < count; ring++) {
    let [q, r] = [0, -ring]
    for (const [dq, dr] of sides)
      for (let i = 0; i < ring; i++) {
        cells.push([q, r])
        q += dq
        r += dr
      }
  }
  return cells.slice(0, count).map(([q, r]) => [(q + r / 2) * 64, r * 55])
}

function Team({ values }: PictureProps) {
  const [per, most] = [values.spawn_max_agents, values.spawn_max_parallel] as (number | null)[]
  const depth = Number(values.spawn_max_depth)
  // (No limit: one ring of them, or as many as may work at once.)
  const drawn = per ?? Math.max(6, most ?? 0)
  const cells = comb(drawn + 1)
  const [xs, ys] = [cells.map(([x]) => x), cells.map(([, y]) => y)]
  const [left, top] = [Math.min(...xs) - 40, Math.min(...ys) - 44]
  const width = Math.max(330, Math.max(...xs) + 40 - left)
  const middle = (Math.max(...xs) + Math.min(...xs)) / 2
  const together = Math.min(drawn, most ?? drawn)
  return (
    <div className="st-team">
      <svg viewBox={`${middle - width / 2} ${top} ${width} ${Math.max(...ys) + 44 - top}`} aria-hidden="true">
        {cells.map(([x, y], i) => (
          <g
            key={`${x} ${y}`}
            className={i === 0 ? 'st-lead' : i <= together ? 'st-at-work' : undefined}
            transform={`translate(${x - 30} ${y - 34})`}
          >
            <path className="st-wall" d={hexPath(60, 68)} />
            {i === 0 ? (
              <CrownSimple x={17} y={21} size={26} />
            ) : (
              Array.from({ length: depth - 1 }, (_, dot) => (
                <circle key={dot} cx={30 - (depth - 2) * 7 + dot * 14} cy={34} r={4.5} />
              ))
            )}
          </g>
        ))}
      </svg>
      <p>
        {per === null ? (
          <b>As many sub-agents as the job needs</b>
        ) : (
          <>
            At most <b>{times(per, 'sub-agent')}</b>
          </>
        )}
        {(per !== null || most !== null) && (
          <>
            , <b>{together}</b> at the same time
          </>
        )}
        {depth > 1 && '. A dot is a level of its own sub-agents'}.
      </p>
    </div>
  )
}

const Limits = (props: PictureProps) => (
  <>
    <Head title="This month">The honey is what is left.</Head>
    <Month {...props} />
    <h4>The team in one answer</h4>
    <Team {...props} />
  </>
)

const CLIS = ['claude_cli', 'codex_cli', 'agy_cli']

function Web({ values, now: { providers }, go, hot }: PictureProps) {
  const at = { go, hot }
  const agy = values.search_agy === true
  const clis = providers.filter(
    one => one.enabled !== false && !one.off_why && CLIS.includes(one.kind) && (agy || one.kind !== 'agy_cli'),
  )
  const cli = (
    <Step
      {...at}
      key="cli"
      of="search_order"
      icon={Terminal}
      title={clis.length ? clis.map(one => one.name).join(' or ') : 'A CLI'}
      look={clis.length ? undefined : 'off'}
    >
      {clis.length ? 'One run on your plan' : 'None is set up on Models'}
    </Step>
  )
  const builtin = (
    <Step {...at} key="builtin" of="search_order" icon={Globe} title="The built-in search">
      DuckDuckGo, no plan used
    </Step>
  )
  const order = SETTINGS.find(one => one.key === 'search_order')!
  const first = values.search_order === 'cli'
  return (
    <>
      <Head title="Where a search goes">The next one is asked when one gives nothing.</Head>
      <Step {...at} icon={ChatCircle} title="An agent needs the web" look="rim">
        “the latest version of …”
      </Step>
      {values.search_url ? (
        <Step {...at} of="search_url" icon={House} title="Your SearXNG">
          {values.search_url}
        </Step>
      ) : (
        <Step {...at} of="search_url" icon={House} title="Your own search" look="off">
          Not set
        </Step>
      )}
      {first ? [cli, builtin] : [builtin, cli]}
      <button type="button" className="btn btn-small st-swap" onClick={() => change(order, first ? 'builtin' : 'cli')}>
        <ArrowsDownUp size={14} aria-hidden /> Swap the last two
      </button>
    </>
  )
}

const WAVE = [0.3, 0.7, 1, 0.5, 0.8, 0.35, 0.6, 0.95, 0.4, 0.75, 0.5, 0.25]

function Voice({ values, now: { voice }, go, hot }: PictureProps) {
  const at = { go, hot }
  const { models } = voice
  const unknown = models === null
  return (
    <>
      <Head title="When you talk">No sound leaves this computer, and KOLONİ keeps none.</Head>
      <Step {...at} of="mic" icon={Microphone} title="You talk" look="rim">
        Press Talk beside the message box
      </Step>
      {ready(voice, 'listening') ? (
        <Step {...at} of="writer" icon={FileText} title="It is written down">
          {models?.writer?.by === 'card' ? 'By the graphics card' : 'By the processor'}
        </Step>
      ) : (
        <Step {...at} icon={FileText} title="Nothing writes it down yet" look="off">
          {unknown ? 'Which models are here is not known yet' : 'Download “Writes down what you say”'}
        </Step>
      )}
      <Step {...at} of="pause" icon={Clock} title={`You pause for ${values.pause} s`}>
        What you said is sent
      </Step>
      {ready(voice, 'reading') ? (
        <Step
          {...at}
          of="voice"
          icon={SpeakerHigh}
          title={`Voice ${Number(values.voice) + 1} reads ${values.mode === 'summary' ? 'a summary' : 'the whole answer'}`}
        >
          At {values.rate}×{values.interrupt ? ', and you can cut in' : ''}
          <span className="st-wave" aria-hidden="true">
            {WAVE.map((high, i) => (
              <i key={i} style={{ height: 4 + 22 * high }} />
            ))}
          </span>
        </Step>
      ) : (
        <Step {...at} icon={SpeakerHigh} title="Nothing is read" look="off">
          {unknown ? 'Which models are here is not known yet' : 'Download “Reads aloud”'}
        </Step>
      )}
    </>
  )
}

const mb = (value: number | null) => (value === null ? '–' : `${value.toLocaleString('en')} MB`)

function Stored({ storage }: { storage: Storage | null }) {
  const all = totalOf(storage)
  if (!storage) return <Head title="KOLONİ’s data">What it takes on this computer is not counted yet.</Head>
  return (
    <>
      <Head title={all === null ? 'KOLONİ’s data' : `${mb(all)} on this computer`}>
        {all ? `A cell is about ${Math.max(1, Math.round(all / CELLS))} MB.` : '– is a size not counted in time.'}
      </Head>
      {!!all && (
        <svg className="st-store" viewBox="0 0 358 142" aria-hidden="true">
          {shares(storage, all).map((kind, i) => {
            const [row, at] = [Math.floor(i / 12), i % 12]
            return (
              <path
                key={i}
                className={`st-of-${kind}`}
                d={hexPath(30, 35, 1.5)}
                transform={`translate(${at * 28.5 + (row % 2) * 14} ${row * 26})`}
              />
            )
          })}
        </svg>
      )}
      <ul className="st-legend">
        {partsOf(storage).map(([name, size, kind]) => (
          <li key={kind}>
            <i className={`st-of-${kind}`} aria-hidden="true" />
            <span>{name}</span>
            <b>{mb(size)}</b>
          </li>
        ))}
      </ul>
    </>
  )
}

const Data = ({ storage, secrets, go, hot }: PictureProps) => (
  <>
    <Stored storage={storage} />
    <h4>In an export</h4>
    <Step go={go} hot={hot} icon={Check} title="Goes with it" look="ok">
      Chats, agents, providers, memory, skills, attachments
      {secrets && (
        <>
          , <strong>API keys and secrets</strong>
        </>
      )}
    </Step>
    <Step go={go} hot={hot} icon={X} title="Stays here" look="off">
      Project folders, working copies, logs, the CLIs’ own folders{!secrets && ', API keys and secrets'}
    </Step>
  </>
)

const PICTURES: Record<AppSection, (props: PictureProps) => ReactNode> = {
  agents: Agents,
  asking: Asking,
  limits: Limits,
  memory: Web,
  voice: Voice,
  data: Data,
}

/** Beside a section's settings: what they do, drawn from what they are. */
export function Picture({ section, ...rest }: PictureProps & { section: AppSection }) {
  const Drawn = PICTURES[section]
  return (
    <aside className="st-picture" aria-label="What it does now">
      <Drawn {...rest} />
    </aside>
  )
}
