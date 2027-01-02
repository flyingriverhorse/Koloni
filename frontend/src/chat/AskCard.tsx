import { CaretDown, CaretRight, Check, Question as QuestionIcon } from '@phosphor-icons/react'
import {
  type FormEvent,
  type KeyboardEvent,
  type ReactNode,
  useEffect,
  useEffectEvent,
  useLayoutEffect,
  useId,
  useRef,
  useState,
} from 'react'
import { titleOf } from '../agents/agentStatus'
import { GoesOn, QuestionCard } from '../agents/QuestionCard'
import { ON_CARD, WENT_ON, shownOption } from '../agents/teamRun'
import { errorText } from '../api/client'
import type { Question } from '../api/types'
import { when } from '../canvas/turns'
import { askOf } from '../changes/cameIn'
import { useCurrent } from '../ready/useCurrent'
import type { ConvState } from '../state/applyEvent'
import { type ChatTab, useApp } from '../state/store'
import { cardKey, carry, keepOver, useCardDraft } from './cardDrafts'
import { ASK_CARD_ID, firstLine, heldCards, isLeadAsk } from './chatLine'
import { argsOf } from './toolSummary'
import type { Waiting } from './waiting'

interface Props {
  cards?: Waiting[]
  children?: (row: Waiting) => ReactNode
  conv: ConvState | null
  /** The chat is open: closed, its line says what the Orchestrator asks (the card is hidden, not gone). */
  open: boolean
  tab: ChatTab
  onAnswer: (questionId: string, answer: string) => Promise<void>
}

/** Your own answer's choice: the row after the options. */
const OWN = '\u0000own'

const ASKED = 'koloni-ask-question'

const nameOf = (agentId: string) =>
  titleOf(useApp.getState().conv?.agents.find(agent => agent.id === agentId)?.name || 'Agent')

function title(row: Waiting) {
  switch (row.what) {
    case 'question':
      return firstLine(row.item.question)
    case 'plan':
      return row.item.plan?.design ? 'Approve this design?' : 'Approve this plan?'
    case 'secret': {
      const name = argsOf(row.item.arguments)?.name
      return typeof name === 'string' ? `Give a secret (${name})?` : 'Give a secret to its commands?'
    }
    case 'merge':
      return askOf(row.item, nameOf(row.item.agent_id)) ?? 'Look at this work?'
  }
}

/** Keep the same card selected while messages arrive. Only a press in the conversation moves focus. */
function useHeldCard(cards: Waiting[], chat?: string) {
  const { key, keys, pick, picks } = useCurrent(cards)
  const [foldedAt, fold] = useState<{ chat?: string; keys: string[] } | null>(null)
  const folded = !!foldedAt && foldedAt.chat === chat && keys.length > 0 && keys.every(id => foldedAt.keys.includes(id))
  if (foldedAt && !folded) fold(null)
  const box = useRef<HTMLDivElement>(null)
  const wanted = useRef<string | null>(null)
  const go = useEffectEvent((event: Event) => {
    const id = (event as CustomEvent<string>).detail
    if (!keys.includes(id)) return
    wanted.current = id
    pick(id)
    fold(null)
  })
  useEffect(() => {
    document.addEventListener(ASKED, go)
    return () => document.removeEventListener(ASKED, go)
  }, [])
  useLayoutEffect(() => {
    if (!wanted.current || key !== wanted.current) return
    wanted.current = null
    const here = box.current?.querySelector<HTMLElement>('.ask-page:not([hidden])')
    const field = here?.querySelector<HTMLElement>('input[type=radio], input[type=password], textarea')
    const target = field ?? here
    target?.focus()
  }, [picks, key])
  return {
    current: cards.find(row => row.key === key),
    keys,
    pick,
    box,
    folded,
    toggle: () => fold(folded ? null : { chat, keys }),
  }
}

export function AskCard({ conv, cards = heldCards(conv), open, tab, children, onAnswer }: Props) {
  const { current, keys, pick, box, folded, toggle } = useHeldCard(cards, conv?.conversation.id)
  useOverKept(conv)
  if (!conv || !current) return null
  const question = current.what === 'question' ? current.item : null
  return (
    <div
      id={ASK_CARD_ID}
      ref={box}
      role={question ? 'form' : 'group'}
      aria-label={question ? 'Orchestrator asks' : 'Waiting for you'}
      className="ask-card"
      hidden={!open || tab !== 'Chat'}
    >
      <div className="ask-head">
        {question && !folded ? (
          <AskedBy conv={conv} question={question} />
        ) : (
          <span className="ask-who">{folded ? title(current) : 'Waiting for you'}</span>
        )}
        <Pager keys={keys} index={keys.indexOf(current.key)} onGo={pick} />
        <button
          type="button"
          className="icon-btn ask-fold"
          aria-label={folded ? 'Show the card' : 'Fold the card'}
          aria-expanded={!folded}
          onClick={toggle}
        >
          {folded ? <CaretRight size={13} /> : <CaretDown size={13} />}
        </button>
      </div>
      {/* A secret stays in its own input, never in the store. */}
      {cards.map(row => (
        <div key={row.key} className="ask-page" tabIndex={-1} hidden={folded || row !== current}>
          {row.what === 'question' ? (
            <AskForm
              question={row.item}
              box={cardKey(conv.conversation.id, row.key)}
              onAnswer={answer => onAnswer(row.key, answer)}
            />
          ) : (
            children?.(row)
          )}
        </div>
      ))}
    </div>
  )
}

function Pager({ keys, index, onGo }: { keys: string[]; index: number; onGo: (key: string) => void }) {
  if (keys.length < 2) return null
  const go = (by: number) => onGo(keys[(index + by + keys.length) % keys.length])
  return (
    <span className="ask-pager">
      <button type="button" className="icon-btn" aria-label="Previous card" onClick={() => go(-1)}>
        ‹
      </button>
      <span className="mono" aria-live="polite">
        {index + 1} of {keys.length}
      </span>
      <button type="button" className="icon-btn" aria-label="Next card" onClick={() => go(1)}>
        ›
      </button>
    </span>
  )
}

/**
 * Your own words typed on a card of the chat that is over with them not sent - its minutes ended, it was answered
 * elsewhere, or by an option -: moved into the chat's message box, after what is there, so sending them is your next
 * message to the Orchestrator - not lost.
 */
function useOverKept(conv: ConvState | null) {
  useEffect(() => keepOver(conv), [conv])
}

/** "Orchestrator asks · 10:42": who asks, and when its turn began. */
function AskedBy({ conv, question }: { conv: ConvState; question: Question }) {
  const asker = conv.agents.find(a => a.id === question.agent_id)
  const turn = conv.runs.find(r => r.id === question.run_id)
  return (
    <span className="ask-who">
      {titleOf(asker?.name || 'Lead')} asks{turn && ` · ${when(turn.created_at)}`}
    </span>
  )
}

export function PanelQuestion({
  conv,
  question,
  onAnswer,
}: {
  conv: ConvState
  question: Question
  onAnswer: Props['onAnswer']
}) {
  const answer = (words: string) => onAnswer(question.id, words)
  if (!isLeadAsk(conv, question)) return <QuestionCard question={question} onAnswer={answer} />
  return (
    <div className="ask-card" role="form" aria-label="Orchestrator asks">
      <div className="ask-head">
        <AskedBy conv={conv} question={question} />
      </div>
      <AskForm question={question} box={cardKey(conv.conversation.id, question.id)} onAnswer={answer} />
    </div>
  )
}

/** The card's form: the question, its options and your own answer, and Submit. */
function AskForm(p: {
  question: Question
  /** Where your own words for it are kept. */
  box: string
  onAnswer: (answer: string) => Promise<void>
}) {
  const { question, onAnswer } = p
  const [chosen, setChoice] = useState<string>()
  const { value: own, on } = useCardDraft(p.box)
  const choice = chosen ?? (own ? OWN : null)
  const name = useId()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const answer = choice === OWN ? own.trim() : choice
  const title = firstLine(question.question)
  const more = question.question.trim().slice(title.length).trim()

  async function submit(event?: FormEvent) {
    event?.preventDefault()
    if (!answer || busy) return
    setBusy(true)
    setError(null)
    try {
      const focused = document.activeElement
      await carry(choice === OWN ? [p.box] : [], () => onAnswer(answer))
      if (document.activeElement === focused || document.activeElement === document.body)
        document.querySelector<HTMLElement>('.composer-input')?.focus()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  // 1-9 pick an option (not while your own answer is written, nor mid-composition); Enter sends.
  function onKeyDown(event: KeyboardEvent<HTMLFormElement>) {
    // (A button of its own - Submit - keeps its own Enter; a digit with Ctrl, Alt or Meta is the browser's.)
    if (event.nativeEvent.isComposing || (event.target as HTMLElement).closest('button')) return
    if (event.ctrlKey || event.altKey || event.metaKey) return
    if (event.key === 'Enter') {
      event.preventDefault()
      void submit()
      return
    }
    const n = Number(event.key)
    const typing = (event.target as HTMLElement).matches('input[type=text], input:not([type])')
    if (typing || !Number.isInteger(n) || n < 1 || n > question.options.length + 1) return
    event.preventDefault()
    // (The number after the options is your own answer's: its words are written then.)
    if (n > question.options.length)
      return event.currentTarget.querySelector<HTMLInputElement>('input[type=text]')?.focus()
    setChoice(question.options[n - 1])
    event.currentTarget.querySelectorAll<HTMLInputElement>('input[type=radio]')[n - 1]?.focus()
  }

  return (
    <form className="ask-form" onSubmit={submit} onKeyDown={onKeyDown}>
      <div className="ask-body">
        <div className="ask-title">{title}</div>
        {more && <p className="ask-more">{more}</p>}
        <div role="radiogroup" aria-label={title} className="ask-options">
          {question.options.map((option, i) => (
            <label key={option} className="ask-option">
              <input
                type="radio"
                name={name}
                checked={choice === option}
                disabled={busy}
                onChange={() => setChoice(option)}
              />
              <span className="ask-n" aria-hidden>
                {i + 1}
              </span>
              <span className="ask-label">{shownOption(option, false)}</span>
              {choice === option && <Check size={14} className="ask-check" aria-hidden />}
            </label>
          ))}
          <div className="ask-option ask-own">
            <input
              type="radio"
              name={name}
              aria-label="Answer in your own words"
              checked={choice === OWN}
              disabled={busy}
              onChange={() => setChoice(OWN)}
            />
            <span className="ask-n" aria-hidden>
              {question.options.length + 1}
            </span>
            <input
              type="text"
              className="input"
              aria-label="Your answer"
              placeholder={question.options.length > 0 ? 'Or answer in your own words…' : 'Your answer…'}
              value={own}
              disabled={busy}
              {...on}
              onChange={e => {
                setChoice(OWN)
                on.onChange(e)
              }}
            />
          </div>
        </div>
        {error && (
          <div role="alert" className="alert">
            {error}
          </div>
        )}
        <div className="ask-foot">
          <GoesOn question={question} />
          <button type="submit" className="btn btn-small btn-primary" disabled={!answer || busy}>
            Submit
          </button>
        </div>
      </div>
    </form>
  )
}

/** In its turn, the Orchestrator's open question as one line: a click goes to its question on the card over the message box. */
export function AskLine({ question, who }: { question: Question; who: string }) {
  return <CardLine id={question.id} words={`${who} asks: ${firstLine(question.question)}`} />
}

export function HeldLine({ row }: { row: Waiting }) {
  return <CardLine id={row.key} words={title(row)} />
}

function CardLine({ id, words }: { id: string; words: string }) {
  return (
    <button
      type="button"
      className="ask-line"
      onClick={() => document.dispatchEvent(new CustomEvent(ASKED, { detail: id }))}
    >
      <QuestionIcon size={13} aria-hidden />
      <span className="ask-line-words">{words}</span> <span className="ask-line-waits">· waits for you</span>
    </button>
  )
}

const ENDED: Partial<Record<Question['status'], string>> = {
  cancelled: 'not answered',
  interrupted: 'not answered',
  superseded: 'asked again: its files changed since',
  went_on: WENT_ON,
  on_card: ON_CARD,
}

/** In its turn, the Orchestrator's question once it is over: "Question: … / Answered: …"; opened, its options, the one given ticked. */
export function AskedRow({ question }: { question: Question }) {
  const given = question.status === 'answered' ? question.answer : null
  return (
    <details className="asked-row">
      <summary>
        <span className="asked-q">
          <b>Question:</b> <span>{firstLine(question.question)}</span>
        </span>
        <span className="asked-a">
          {given === null ? (
            <span>{ENDED[question.status] ?? 'not answered'}</span>
          ) : (
            <>
              Answered: <span>{given}</span>
            </>
          )}
        </span>
      </summary>
      <ul className="asked-options">
        {question.options.map(option => (
          <li key={option} aria-label={option === given ? `${option}, your answer` : option}>
            {option === given ? <Check size={12} aria-hidden /> : <span className="asked-none" aria-hidden />}
            {option}
          </li>
        ))}
        {given !== null && !question.options.includes(given) && (
          <li aria-label={`${given}, your answer`}>
            <Check size={12} aria-hidden />
            {given}
          </li>
        )}
      </ul>
    </details>
  )
}
