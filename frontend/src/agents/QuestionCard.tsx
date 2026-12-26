import { PaperPlaneRight, Question as QuestionIcon } from '@phosphor-icons/react'
import { type FormEvent, useState } from 'react'
import { errorText } from '../api/client'
import type { Agent, Question } from '../api/types'
import { cardKey, carry, useCardDraft } from '../chat/cardDrafts'
import { useApp } from '../state/store'
import { titleOf } from './agentStatus'
import { useNow } from './useNow'
import { PARKED_ENDED, READY_FOR_YOU, TEAMS_READY, WENT_ON, shownOption, shownQuestion } from './teamRun'

interface Props {
  question: Question
  /** The chat it is asked in; none: the open one. */
  chat?: string
  onAnswer: (answer: string) => Promise<void>
}

/** A card's option (an old chat's Ask me or Ready for you card) that takes the user's words with it (B-114). */
const CHANGES = 'Ask for changes'

/**
 * KOLONİ's own cards' titles, by the first of their options - words KOLONİ sets, never an agent or a tool (app/agent).
 * Their text, which may quote an agent's or a tool's words, is never made a title: it stands whole under it.
 */
const TITLES: [(option: string) => boolean, string][] = [
  [option => option === 'Allow', 'Allow this?'],
  [option => option === 'Take it in and go on', 'Go on from the kept work?'],
  [option => option === 'Start it', 'Start this MCP server?'],
]

/** An agent as a card says who asks ("Orchestrator", "Coder"); null where there is none, or its name would read as
 *  KOLONİ's (a role an agent made may be named anything): only KOLONİ's own cards say KOLONİ asks. */
export function askerOf(agent: Pick<Agent, 'name' | 'role_name'> | undefined): string | null {
  const name = agent && titleOf(agent.name || agent.role_name)
  return name && !/^\s*kolon[iİı]\s*$/i.test(name) ? name : null
}

/** Who asks on an agent's card, from the chat it is in - the open one, or another chat's on the Work page. */
const useAsker = (agentId: string): string | null =>
  useApp(s =>
    askerOf([s.conv, ...Object.values(s.readyChats)].flatMap(chat => chat?.agents ?? []).find(a => a.id === agentId)),
  )

/**
 * A question card's title and the text under it (sample A). An agent's question is its own title, the card saying who
 * asks. KOLONİ's own (`leave`) has a fixed title, its text whole under it; its Ready for you card is "Teams' work is
 * ready", its fixed "Ready for you: " prefix left out.
 */
export function questionTitle(
  question: Pick<Question, 'question' | 'leave' | 'options'>,
  asker: string | null,
): { who: string; title: string; said: string | null } {
  const text = question.question
  if (!question.leave) return { who: `${asker ?? 'The agent'} asks`, title: text, said: null }
  const who = 'KOLONİ asks'
  if (text.startsWith(READY_FOR_YOU))
    return { who, title: TEAMS_READY, said: text.slice(READY_FOR_YOU.length).replace(/^:\s*/, '') }
  const first = question.options[0] ?? ''
  return { who, title: TITLES.find(([is]) => is(first))?.[1] ?? 'KOLONİ needs your word', said: text }
}

/** The card's head: who asks, its title and the text under it. */
function QuestionHead({ question }: Pick<Props, 'question'>) {
  const { who, title, said } = questionTitle(question, useAsker(question.agent_id))
  return (
    <>
      {/* (Who asks, on every card: an agent's words read as the agent's, KOLONİ's as its own.) */}
      <div className="card-who">{who}</div>
      <div className="kicker cmd-approval-kicker">{title}</div>
      {said && <p className="card-said question-text">{said}</p>}
    </>
  )
}

/** When the Orchestrator goes on without an answer, by the minute; nothing where it does not, or the moment has passed. */
export function GoesOn({ question }: Pick<Props, 'question'>) {
  const now = useNow(10_000)
  const left = question.goes_on_at ? new Date(question.goes_on_at).getTime() - now : 0
  if (left <= 0) return null
  return (
    <p className="card-said muted">
      It goes on by itself in {left < 60_000 ? 'less than a minute' : `${Math.round(left / 60_000)} min`}
    </p>
  )
}

/** A card's options, as buttons. None: a free answer alone. */
function QuestionOptions({
  question,
  options,
  busy,
  onPick,
}: Pick<Props, 'question'> & { options: string[]; busy: boolean; onPick: (option: string) => void }) {
  if (question.options.length === 0) return null
  return (
    <div className="question-options">
      {options.map(option => (
        <button key={option} type="button" className="btn btn-small" disabled={busy} onClick={() => onPick(option)}>
          {shownOption(option, question.leave)}
        </button>
      ))}
    </div>
  )
}

/**
 * A question an agent is waiting on: pick an option or answer in your own words. One that
 * asks leave for a tool (`leave`) is KOLONİ's own, not the agent's, and its options are all
 * there is to say: any other answer would be a no, so none is offered. Ask for changes first
 * asks what to change - optional - and sends it with it. What is typed is kept while another page is shown.
 */
export function QuestionCard({ question, chat, onAnswer }: Props) {
  const open = useApp(s => s.conv?.conversation.id ?? '')
  const box = cardKey(chat ?? open, question.id)
  const { value: draft, on } = useCardDraft(box)
  // (An answer half written under Ask for changes is there again, its box with it.)
  const [asking, setAsking] = useState(question.leave && question.options.includes(CHANGES) && !!draft)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  /** `typed`: the box's own words go with it. (An option pressed over them leaves them unsent.) */
  async function answer(text: string, typed = false) {
    setBusy(true)
    setError(null)
    try {
      await carry(typed ? [box] : [], () => onAnswer(text))
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (asking) void answer(draft.trim() ? `${CHANGES}: ${draft.trim()}` : CHANGES, true)
    else if (draft.trim()) void answer(draft.trim(), true)
  }

  return (
    <form className="cmd-approval" onSubmit={submit}>
      <QuestionHead question={question} />
      <QuestionOptions
        question={question}
        options={question.options}
        busy={busy}
        onPick={option => (option === CHANGES ? setAsking(true) : void answer(option))}
      />
      {asking && (
        <div className="question-free">
          <input
            className="input"
            aria-label="What to change"
            placeholder="What to change (optional)…"
            value={draft}
            disabled={busy}
            {...on}
            // (Pressed for, not when it is there again with what was typed.)
            autoFocus={!draft}
          />
          <button type="submit" className="btn btn-small btn-primary" disabled={busy}>
            Send
          </button>
        </div>
      )}
      {!question.leave && !asking && (
        <div className="question-free">
          <input
            className="input"
            aria-label="Your answer"
            placeholder={question.options.length > 0 ? 'Or answer in your own words…' : 'Your answer…'}
            value={draft}
            disabled={busy}
            {...on}
          />
          <button
            type="submit"
            className="btn btn-small btn-primary"
            aria-label="Send answer"
            disabled={busy || !draft.trim()}
          >
            <PaperPlaneRight size={13} />
          </button>
        </div>
      )}
      <GoesOn question={question} />
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </form>
  )
}

const ENDED: Record<Exclude<Question['status'], 'pending' | 'answered'>, string> = {
  cancelled: 'not answered',
  interrupted: 'not answered',
  // (G5.4: its files changed after your answer - the card was asked again.)
  superseded: 'asked again: its files changed since',
  parked: PARKED_ENDED,
  went_on: WENT_ON,
}

/** A question that is over: what was asked and what you said. */
export function QuestionRow({ question }: { question: Question }) {
  return (
    <div className="question-row">
      <span className="question-icon">
        <QuestionIcon size={13} />
      </span>
      <div className="question-body">
        <div className="question-text">{shownQuestion(question)}</div>
        {question.answer !== null && question.status !== 'pending' && (
          <div className="question-answer">{shownOption(question.answer, question.leave)}</div>
        )}
        {question.status !== 'pending' && question.status !== 'answered' && (
          <div className="mono muted question-ended">{ENDED[question.status]}</div>
        )}
      </div>
    </div>
  )
}
