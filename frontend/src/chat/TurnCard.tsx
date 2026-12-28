import { Check, Copy, Eyeglasses } from '@phosphor-icons/react'
import { type ReactNode, useState } from 'react'
import { WAITS, titleOf } from '../agents/agentStatus'
import type { Agent, Message, Run } from '../api/types'
import { when } from '../canvas/turns'
import { autoPicked, modelName, pickedWhy } from '../shell/modelName'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { ReadAloud } from '../voice/VoiceControls'
import { useVoice } from '../voice/voice'
import { appendDraft } from './askAbout'
import type { wokeBy } from './woken'

interface Props {
  state: ConvState
  run: Run
  lead: Agent | undefined
  /** The turn's answer, its last message of the Lead's with the words of all its parts (`answersOf`): once the turn is over the foot copies it and reads it. */
  answer: Message | undefined
  children: ReactNode
  /** What the turn did (TurnSummary), once it is over; null while it runs. */
  summary: ReactNode | null
  /** Something in it waits for your word: said where its time would be. */
  waits: boolean
  /** The chat's newest turn: its Copy and Read aloud are always in sight. */
  latest?: boolean
  /** It goes on its request's talk (`goesOnFrom`): the line of what woke it, in place of who answered. */
  goesOn?: ReactNode
  /** It ends with its answer's words: hidden, its foot of only those stands over their end, taking no room. */
  wordsEnd?: boolean
}

/**
 * When the turn last said something: its last message of the Lead's or of KOLONİ's (a sub-agent's are not in the chat) -
 * not a night's closing line, which KOLONİ puts on the last turn there was, hours later.
 */
function lastAt(state: ConvState, run: Run, lead: Agent | undefined) {
  return (
    state.messages.findLast(
      m => m.run_id === run.id && m.role !== 'away' && m.role !== 'checked' && (!m.agent_id || m.agent_id === lead?.id),
    )?.created_at ?? run.created_at
  )
}

/**
 * What woke an answer, a small line of its own with a dot (red: an agent of them failed): "Researcher reported · 06:07 PM".
 * Where the answer goes on the talk (`TurnCard.goesOn`) it stands in the head's place, and says its Lead's model where
 * that changed, and that it waits for you.
 */
export function WokeLine({
  woke,
  lead,
  before,
  waits = false,
}: {
  woke: NonNullable<ReturnType<typeof wokeBy>>
  lead?: Agent
  /** The Lead of the answer it goes on from. */
  before?: Agent
  waits?: boolean
}) {
  const { model, why } = modelOf(lead)
  const changed = before && model && model !== modelOf(before).model
  return (
    <div className={`turn-woke${woke.failed ? ' turn-woke-failed' : ''}`} role="note">
      <b>{woke.who}</b> {woke.did} · <time dateTime={woke.at}>{when(woke.at)}</time>
      {changed && <span title={why ?? undefined}> · {model}</span>}
      {waits && <span className="tag tag-warn">{WAITS}</span>}
    </div>
  )
}

/** Its Lead's model as the head says it ("fusion → gpt-6-luna" where Copilot's routing picked it), and Copilot's reason for that pick. */
function modelOf(lead: Agent | undefined) {
  if (!lead?.model_id) return { model: null, why: null }
  const routed = autoPicked(lead.model_from)
  return { model: routed + modelName(lead.model_id), why: pickedWhy(lead.effort_note, lead.model_from, lead.model_id) }
}

/** Who answered: the Lead's name opens its window - where Tell reaches it at work, since none opens by itself (21 Nov). */
function TurnName({ lead, name }: { lead: Agent | undefined; name: string }) {
  if (!lead) return <span className="turn-name">{name}</span>
  return (
    <button
      type="button"
      className="turn-name"
      title="Open its window"
      onClick={() => useApp.getState().openAgentWindow(lead.id)}
    >
      {name}
    </button>
  )
}

/** Who answered, with what model and when - or that it waits for you. */
function TurnHead({ lead, name, waits, at }: { lead: Agent | undefined; name: string; waits: boolean; at: string }) {
  const { model, why } = modelOf(lead)
  return (
    <>
      <div className="turn-head">
        <span className="turn-avatar" aria-hidden>
          {name.charAt(0)}
        </span>
        <TurnName lead={lead} name={name} />
        {model && <span className="turn-model">{model}</span>}
        {waits ? <span className="tag tag-warn">{WAITS}</span> : <time dateTime={at}>{when(at)}</time>}
      </div>
      {why && (
        <div className="turn-why" title={why}>
          {why}
        </div>
      )}
    </>
  )
}

/** The turn's message read aloud now, if one is. */
const saidOf = (state: ConvState, run: Run, speaking: string | null) =>
  state.messages.find(m => m.id === speaking && m.run_id === run.id)

/**
 * One Lead turn in the chat (0.1.5: no frame): who answered, with what model and when; the turn's groups as the chat draws
 * them; and once it is over a quiet foot - Copy and Read aloud, what it did at their right. A turn at work has none - only
 * the ■ of what of it Auto-read reads.
 */
export function TurnCard({
  state,
  run,
  lead,
  answer,
  children,
  summary,
  waits,
  latest = false,
  wordsEnd = false,
  goesOn,
}: Props) {
  // (Whole answer reads a step's words while the next step is written: the ■ stays with the step still heard.)
  const said = useVoice(s => saidOf(state, run, s.speaking))
  const name = titleOf(lead?.name || 'Agent')
  const at = lastAt(state, run, lead)
  const label = waits ? WAITS : when(at)
  const over = summary !== null
  return (
    <article
      className={['turn', latest && 'turn-latest', wordsEnd && 'turn-words-end', goesOn && 'turn-goes-on']
        .filter(Boolean)
        .join(' ')}
      data-run={run.id}
      aria-label={`${name}, ${label}`}
    >
      {goesOn ?? <TurnHead lead={lead} name={name} waits={waits} at={at} />}
      {children}
      {(over || said) && (
        // Its parts in fixed places: at the turn's end the ■ the keyboard is on stays the same button.
        <footer className="turn-foot">
          {answer && (
            <AnswerActions message={answer} said={said} over={over}>
              {run.status === 'completed' && <AskAnother state={state} lead={lead} answer={answer} latest={latest} />}
            </AnswerActions>
          )}
          {summary}
        </footer>
      )}
    </article>
  )
}

/**
 * Under a turn's answer: Copy its words as written (markdown), once the turn is over and it is whole, and Read aloud -
 * of it, or of the turn's message read now (`said`), with its ■. Icons only: no words of theirs join the answer's.
 */
export function AnswerActions({
  message,
  said = message,
  over,
  children,
}: {
  message: Message
  said?: Message
  over: boolean
  children?: ReactNode
}) {
  const [copied, setCopied] = useState(false)
  const finished = over && message.status === 'complete'
  return (
    <span className="turn-actions">
      {finished && (
        <>
          {/* (As a message's ⋯ copies: no clipboard here, or the browser refused, and it stays "Copy".) */}
          <button
            type="button"
            className="icon-btn"
            aria-label={copied ? 'Copied' : 'Copy'}
            title={copied ? 'Copied' : 'Copy'}
            onClick={() =>
              void navigator.clipboard?.writeText(message.content).then(
                () => setCopied(true),
                () => {},
              )
            }
            onBlur={() => setCopied(false)}
          >
            {copied ? <Check size={14} /> : <Copy size={14} />}
          </button>
          {/* "Copied" said once, by a region of its own: emptied as the focus leaves, which a screen reader does not say. */}
          <span className="visually-hidden" aria-live="polite">
            {copied ? 'Copied' : ''}
          </span>
        </>
      )}
      <ReadAloud id={said.id} content={said.content} written={said.status === 'complete'} />
      {finished && children}
    </span>
  )
}

const CHECK =
  'Have an agent on a model from another company check your last answer: what is wrong in it, and what is missing? It should look at the files and the facts itself, not take your word. Tell me what it found, in the language we speak here.'

function checkWords(answer: string, latest: boolean) {
  if (latest) return CHECK
  const first = Array.from(answer.trim().replace(/\s+/g, ' ')).slice(0, 80).join('').trimEnd()
  return CHECK.replace('last answer', () => `answer that begins "${first}"`)
}

function AskAnother({
  state,
  lead,
  answer,
  latest,
}: Pick<Props, 'state' | 'lead'> & { answer: Message; latest: boolean }) {
  const { id, archived_at } = state.conversation
  const open = useApp(s => s.conv?.conversation.id === id && (!s.chatOpening || s.chatOpening === id))
  if (!open || archived_at || lead?.role_name !== 'Lead' || lead.depth !== 0 || answer.agent_id !== lead.id) return null
  return (
    <button
      type="button"
      className="icon-btn"
      aria-label="Ask another model"
      title="Ask another model"
      onClick={() => appendDraft(checkWords(answer.content, latest), id, true)}
    >
      <Eyeglasses size={14} />
    </button>
  )
}
