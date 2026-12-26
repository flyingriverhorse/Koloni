import {
  Certificate,
  CheckCircle,
  FileText,
  GitMerge,
  type Icon,
  Key,
  ListChecks,
  Question as QuestionMark,
} from '@phosphor-icons/react'
import { type FocusEvent, type FormEvent, type ReactNode, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { titleOf } from '../agents/agentStatus'
import { askerOf, questionTitle } from '../agents/QuestionCard'
import { shownOption } from '../agents/teamRun'
import type { Work, WorkAgent, WorkDone } from '../api/types'
import { count, since } from '../board/columns'
import { type Range, lf, sentRanges, shifted, typedInput } from '../chat/pastedMarks'
import { StopButton } from '../chat/StopButton'
import { type RequestHandlers, WaitingCard } from '../chat/MessageList'
import { koloniAbout } from '../chat/waiting'
import { SecretWanted } from '../commands/SecretWanted'
import { Cell } from '../shell/Cell'
import { useApp } from '../state/store'
import { asks, stopOf } from './AtWork'
import { CELL } from './cells'
import { Report } from './Report'
import { type ReadyItem, WORK_HEAD, kindWord, readyId } from './ready'
import type { useReady } from './useReady'
import { CHANGED, usePressGuard } from './usePressGuard'

export type OpenChat = (conversationId: string) => Promise<void>
type Waits = ReturnType<typeof useReady>
/** Your word on the card of this key: on its way (`sent`), gone through - `words`: what it was -, or refused. */
export interface Told {
  sent: (key: string) => void
  done: (key: string, words: string) => void
  failed: (key: string) => void
}

/**
 * A chat's cards' words, as the chat's own take them. Another chat sends no events here: once one of its cards is
 * answered, it is read again (`loadReadyChats`); a diff of it opens in its chat.
 */
function handlersOf(
  { state, row, key }: ReadyItem,
  openChat: OpenChat,
  told: Told,
): RequestHandlers & { onDecidePlan: ReturnType<typeof useApp.getState>['decidePlan'] } {
  const s = useApp.getState()
  const id = state.conversation.id
  const then =
    <A extends unknown[]>(act: (...args: A) => Promise<void>, words: (...args: A) => string) =>
    async (...args: A) => {
      told.sent(key)
      try {
        await act(...args)
        told.done(key, words(...args))
      } catch (err) {
        told.failed(key)
        throw err
      } finally {
        readAgain(id)
      }
    }
  const leave = row.what === 'question' && row.item.leave
  return {
    onOpenChange: changeId => void openChat(id).then(() => useApp.getState().openChange(changeId)),
    onDecide: then(
      s.decide,
      (_, decision) =>
        `${decision === 'reject' ? 'Rejected' : 'Approved'}: ${row.what === 'change' ? row.item.path : ''}`,
    ),
    onSelectAgent: agentId => s.select(`agent:${agentId}`),
    onDecideMerge: then(s.decideMerge, () => 'Your word on it went through.'),
    onAnswer: then(s.answerQuestion, (_, answer) => `Answered: ${shownOption(answer, leave)}`),
    onDecidePlan: then(s.decidePlan, (_, decision) =>
      decision === 'approve' ? 'Approved: its work starts as a new answer.' : 'Rejected.',
    ),
  }
}

const readAgain = (chat: string) => {
  if (useApp.getState().conv?.conversation.id !== chat) void useApp.getState().loadReadyChats(chat)
}

/** A chat's card, with its chat's words. */
export function ChatCard({ item, openChat, told }: { item: ReadyItem; openChat: OpenChat; told: Told }) {
  const { state, row, key } = item
  if (row.what === 'secret')
    return (
      <SecretWanted
        call={row.item}
        who={agentOf(item)?.name || 'Agent'}
        onSent={given => {
          told.done(key, given ? 'Given to its commands, for this message only.' : 'Rejected: no secret was given.')
          readAgain(state.conversation.id)
        }}
      />
    )
  const on = handlersOf(item, openChat, told)
  return <WaitingCard state={state} row={row} on={on} onDecidePlan={on.onDecidePlan} />
}

const agentOf = ({ state, row }: ReadyItem) => state.agents.find(a => a.id === row.agentId)

/** What a card says under the finger that presses it: another text is another card. */
export const signatureOf = ({ row }: ReadyItem) => JSON.stringify(row.what === 'plan' ? row.item.plan : row.item)

/** Whom a card is of, over it: finished work, who asks - or KOLONİ, and about whom. */
function fromOf(item: ReadyItem): [who: string, of: string | null] {
  const { row } = item
  const agent = agentOf(item)
  const name = agent ? titleOf(agent.name || agent.role_name) : null
  if (row.what === 'merge') return ['Finished work', name && `by ${name}`]
  if (row.what !== 'question') return [`${askerOf(agent) ?? 'The agent'} asks`, null]
  return [questionTitle(row.item, askerOf(agent)).who, koloniAbout(row) ? name && `for ${name}` : null]
}

/** What a card is of, in a line: a question's words, a finished piece's task. */
function titleOfItem(item: ReadyItem, taskOf: (item: ReadyItem) => string | null): string {
  const { row } = item
  if (row.what === 'question') return questionTitle(row.item, null).title
  if (row.what === 'merge') return taskOf(item) ?? 'Finished work'
  if (row.what === 'change') return row.item.path
  if (row.what === 'secret') return 'A secret for its commands'
  return row.item.plan?.design ? 'A design to approve' : 'A plan to approve'
}

const ICON: Record<ReadyItem['row']['what'], Icon> = {
  question: QuestionMark,
  change: FileText,
  secret: Key,
  plan: ListChecks,
  merge: GitMerge,
}
const iconOf = ({ row }: ReadyItem) => (row.what === 'question' && row.item.leave ? Certificate : ICON[row.what])

/** A six-sided sign, honey-rimmed: what kind of thing waits. */
function Sign({ of: Of, small }: { of: Icon; small?: boolean }) {
  return (
    <span className={`wk-sign${small ? ' wk-sign-small' : ''}`} aria-hidden="true">
      <Of size={small ? 13 : 26} />
    </span>
  )
}

/**
 * Which card is shown: the one picked or, answered or gone, the one after it. One that arrives never takes its place.
 * `picks`: how often the user chose.
 */
function useCurrent(items: ReadyItem[], asked?: string | null) {
  const keys = items.map(item => item.key)
  const [at, setAt] = useState<{ key: string | null; order: string[]; picks: number }>({
    key: null,
    order: [],
    picks: 0,
  })
  const wanted = keys.find(key => readyId(key) === asked)
  let next = at
  if (wanted && wanted !== at.key) next = { key: wanted, order: keys, picks: at.picks + 1 }
  else if (!at.key || !keys.includes(at.key)) {
    const later = at.order.slice(at.order.indexOf(at.key ?? '') + 1)
    next = { ...at, key: later.find(key => keys.includes(key)) ?? keys[0] ?? null, order: keys }
  } else if (at.order.join() !== keys.join()) next = { ...at, order: keys }
  if (next !== at && (next.key !== at.key || next.order.join() !== at.order.join())) setAt(next)
  const pick = (key: string) => setAt(was => ({ ...was, key, picks: was.picks + 1 }))
  return { key: next.key, picks: next.picks, pick }
}

/** Bring an element of the page into view, with the focus; false: it is not there. */
export function goTo(id: string): boolean {
  const at = document.getElementById(id)
  at?.focus({ preventScroll: true })
  at?.scrollIntoView?.({ block: id === WORK_HEAD ? 'end' : 'nearest' })
  return at !== null
}

/** What is typed in a card's field, and what of it was pasted (`chat/pastedMarks`). */
type Typed = { value: string; ranges: Range[] }

/** Words of a card put after what is in its chat's message box: what was pasted stays marked as pasted. */
function toBox(chat: string, { value, ranges }: Typed) {
  const { setDraft } = useApp.getState()
  let box = useApp.getState().drafts[chat] ?? ''
  const add = (text: string, typed: boolean) => text && setDraft(chat, (box += text), typed)
  if (!box.trim()) setDraft(chat, (box = ''), true)
  else if (!box.endsWith('\n')) add('\n', true)
  const words = Array.from(value.trim())
  let at = 0
  for (const [start, end] of sentRanges(value, ranges)) {
    add(words.slice(at, start).join(''), true)
    add(words.slice(start, end).join(''), false)
    at = end
  }
  add(words.slice(at).join(''), true)
}

/**
 * Once a card is gone: the focus it held goes to the card shown now, else to the page's heading - never to the top of the
 * document -, and an answer half typed on a question nobody waits for any more goes to its chat's message box, as the
 * chat's own card does it. `onKept`: that is the newest to say.
 */
function useGone(items: ReadyItem[], shown: string | null, onKept: () => void) {
  const held = useRef<string | null>(null)
  // (An answer on its way: its card may go before the server's word comes back.)
  const sent = useRef(new Map<string, ReadyItem>())
  const typed = useRef<Record<string, Typed>>({})
  // (A paste's text arrives as the input after it, sometimes as typing.)
  const pasting = useRef(false)
  const was = useRef(items)
  const [kept, setKept] = useState<string | null>(null)
  const keep = (item: ReadyItem) => {
    const words = typed.current[item.key]
    delete typed.current[item.key]
    if (!words?.value.trim() || item.row.what !== 'question') return
    const { id, title } = item.state.conversation
    toBox(id, words)
    onKept()
    setKept(`It no longer waits for an answer. What you typed is in the message box of “${title}”.`)
  }
  useLayoutEffect(() => {
    const gone = was.current.filter(item => !items.some(one => one.key === item.key))
    was.current = items
    for (const item of gone) {
      if (!sent.current.has(item.key)) keep(item)
      if (held.current === item.key) {
        held.current = null
        if (document.activeElement === document.body) goTo(shown ? readyId(shown) : WORK_HEAD)
      }
    }
  })
  const keyAt = (event: { target: EventTarget }) =>
    (event.target as Element).closest<HTMLElement>('[data-card]')?.dataset.card ?? null
  return {
    kept,
    clear: () => setKept(null),
    sent: (key: string) => {
      const item = was.current.find(one => one.key === key)
      if (item) sent.current.set(key, item)
    },
    /** Its answer came back: refused with its card gone, what was typed is kept. */
    back: (key: string, refused: boolean) => {
      const item = sent.current.get(key)
      sent.current.delete(key)
      if (item && refused && !was.current.some(one => one.key === key)) keep(item)
    },
    on: {
      onFocus: (event: FocusEvent<HTMLElement>) => void (held.current = keyAt(event)),
      // (To nothing - its button is off while the answer goes, or it is gone - it still holds the focus.)
      onBlur: (event: FocusEvent<HTMLElement>) => {
        if (event.relatedTarget) held.current = null
      },
      onPasteCapture: () => void (pasting.current = true),
      onKeyDownCapture: () => void (pasting.current = false),
      onInput: (event: FormEvent<HTMLElement>) => {
        const byHand = !pasting.current && typedInput((event.nativeEvent as InputEvent).inputType)
        pasting.current = false
        const field = event.target as HTMLInputElement
        const key = keyAt(event)
        // (A secret is kept nowhere.)
        if (!key || field.type === 'password') return
        const was = typed.current[key] ?? { value: '', ranges: [] }
        const value = lf(field.value)
        typed.current[key] = { value, ranges: shifted(was.value, value, was.ranges, !byHand) }
      },
    },
  }
}

interface Props {
  waits: Waits
  openChat: OpenChat
  /** The project's work as read; null: not read, or no project. */
  work: Pick<Work, 'finished' | 'at_work'> | null
  /** An element of the page asked for (`openWork`): a card's is shown. */
  asked?: string | null
  /** An agent that waited was stopped: the work is read again. */
  onStopped?: () => void
}

/** Where a piece of finished work went by your word, from its record; '': the record does not say yet. */
const WENT: Partial<Record<NonNullable<WorkDone['where']>, string>> = {
  project: 'in the project now.',
  pull_request: 'its pull request is open.',
  discarded: 'discarded.',
}

/**
 * What waits for you, one card at a time, large: answered, the next one comes and a line says what was done. Every card
 * stays drawn - hidden, not gone -, so an answer half typed on one stays as others come and go. The small cells in the
 * bar, one a card, bring the one pressed.
 */
export function WaitsForYou({ waits, openChat, work, asked, onStopped }: Props) {
  const { items, unread } = waits
  const { key, picks, pick } = useCurrent(items, asked)
  const current = items.find(item => item.key === key)
  const stamp = useMemo(() => (current ? `${current.key}:${signatureOf(current)}` : ''), [current])
  const guard = usePressGuard(stamp, picks)
  // (What was said of a card is shown once it is gone: a merge git refuses leaves its card, with why.)
  const [said, setSaid] = useState<{ key: string; words: string; task: string | null } | null>(null)
  const taskOf = (item: ReadyItem) =>
    work?.finished.find(done => done.merge_id === item.key)?.task ?? agentOf(item)?.task ?? null
  const gone = useGone(items, key, () => setSaid(null))
  const told: Told = {
    sent: gone.sent,
    done: (of, words) => {
      const item = items.find(one => one.key === of)
      gone.back(of, false)
      gone.clear()
      setSaid({ key: of, words, task: item?.row.what === 'merge' ? taskOf(item) : null })
    },
    failed: of => gone.back(of, true),
  }
  const went = work?.finished.find(done => done.merge_id === said?.key)?.where
  const waiting = (work?.at_work ?? []).filter(asks)
  const done = said && !items.some(item => item.key === said.key) ? wordsOf(said, went) : null
  return (
    <section className="wk-frame wk-waits" aria-label="Waits for you now">
      <div className="wk-bar">
        <h3>Waits for you now</h3>
        {waits.count > 0 && <span>{waits.count}</span>}
        {items.length > 1 && (
          <div className="wk-pips" role="group" aria-label="What waits, one each">
            {items.map(item => (
              <button
                key={item.key}
                type="button"
                title={titleOfItem(item, taskOf)}
                aria-label={`${kindWord(item)}: ${titleOfItem(item, taskOf)}`}
                aria-current={item.key === key ? 'true' : undefined}
                onClick={() => {
                  setSaid(null)
                  gone.clear()
                  pick(item.key)
                }}
              >
                <Sign of={iconOf(item)} small />
              </button>
            ))}
          </div>
        )}
      </div>
      <div className="wk-now" {...guard.on} aria-busy={guard.settling}>
        <p role="status" className="wk-told wk-told-kept">
          {done ?? gone.kept}
        </p>
        {guard.refused && (
          <p role="alert" className="wk-refused">
            {CHANGED}
          </p>
        )}
        <ul className="wk-cards" {...gone.on}>
          {items.map(item => (
            <Card
              key={item.key}
              item={item}
              shown={item.key === key}
              task={item.row.what === 'merge' ? taskOf(item) : null}
              openChat={openChat}
              told={told}
              agent={waiting.find(one => one.id === item.row.agentId)}
              onStopped={onStopped}
            />
          ))}
        </ul>
        {items.length === 0 && (
          <div className="wk-calm">
            <Sign of={CheckCircle} />
            <b>{unread.length > 0 ? 'No question waits' : 'Nothing waits for you'}</b>
            <span>The next question, design or finished work comes here.</span>
          </div>
        )}
      </div>
      <Unread
        chats={unread}
        agents={waiting}
        // (The card over it is longer or shorter than the one before: this list moves with it.)
        over={stamp}
        picks={picks}
        openChat={openChat}
        onStopped={onStopped}
      />
    </section>
  )
}

/** The Stop of an agent that waits for your word: a quiet one, beside its chat's. */
function StopWaiting({ agent, onStopped }: { agent: WorkAgent; onStopped: () => void }) {
  const stop = stopOf(agent)
  return stop && <StopButton {...stop} className="usage-open" onStopped={onStopped} />
}

/** The chats not read here in which something waits: how much, the way to each, and a Stop of each agent that waits in it. */
function Unread(props: {
  chats: Waits['unread']
  agents: WorkAgent[]
  over: string
  picks: number
  openChat: OpenChat
  onStopped?: () => void
}) {
  const { chats, agents, over, picks, openChat, onStopped } = props
  const inIt = (chat: string) => agents.filter(agent => agent.conversation_id === chat)
  const stamp = JSON.stringify([over, chats.map(chat => [chat.id, inIt(chat.id).map(agent => agent.id)])])
  const guard = usePressGuard(chats.length > 0 ? stamp : '', picks)
  if (chats.length === 0) return null
  return (
    <div {...guard.on} aria-busy={guard.settling}>
      <ul className="wk-unread" aria-label="What waits in chats not open here">
        {chats.map(chat => (
          <li key={chat.id}>
            <Cell {...CELL.yours} label="waits for your word" hidden />
            <span>
              <b>{count(chat.count, 'thing')}</b> {chat.count === 1 ? 'waits' : 'wait'} in “{chat.title}”
            </span>
            {inIt(chat.id).map((agent, _, all) => (
              <span key={agent.id} data-guarded>
                {all.length > 1 && `${titleOf(agent.name)} `}
                <StopWaiting
                  agent={agent}
                  onStopped={() => {
                    readAgain(chat.id)
                    onStopped?.()
                  }}
                />
              </span>
            ))}
            <button
              type="button"
              className="btn btn-small"
              aria-label={`Open chat “${chat.title}”`}
              onClick={() => void openChat(chat.id)}
            >
              Open chat
            </button>
          </li>
        ))}
      </ul>
      {guard.refused && (
        <p role="alert" className="wk-refused">
          The list changed while you were pressing: nothing was stopped.
        </p>
      )}
    </div>
  )
}

/** What was done, once its card is gone: your word - and, of finished work, where its record says it is. */
const wordsOf = ({ words, task }: { words: string; task: string | null }, where: WorkDone['where'] | undefined) =>
  where && WENT[where] ? `${task ?? 'The work'}: ${WENT[where]}` : words

/** Whose a card is, since when, its chat with the way to it, and `stop`: its agent's Stop. */
function From(props: {
  who: string
  of: string | null
  item: ReadyItem
  folder?: string
  openChat: OpenChat
  stop: ReactNode
}) {
  const { who, of, item, folder, openChat, stop } = props
  const { id, title } = item.state.conversation
  return (
    <p className="wk-from">
      <b>{who}</b> {of && <span>{of}</span>} {item.at && <span>{since(item.at)} ago</span>}
      <span>
        in “{title}”{folder && `, ${folder}`}
      </span>
      <button type="button" className="usage-open" onClick={() => void openChat(id)}>
        Open chat
      </button>
      {stop && <span data-guarded>{stop}</span>}
    </p>
  )
}

/** One card, large: whose it is and since when, then the card itself, as its chat has it. */
function Card(props: {
  item: ReadyItem
  shown: boolean
  task: string | null
  openChat: OpenChat
  told: Told
  /** Its agent, where it waits at work: it can be stopped here. */
  agent?: WorkAgent
  onStopped?: () => void
}) {
  const { item, shown, task, openChat, told, agent, onStopped } = props
  const { title, project_id } = item.state.conversation
  // (Another project's, where every project's are shown: its name too.)
  const folder = useApp(s =>
    project_id !== s.projectId ? s.projects.find(project => project.id === project_id)?.name : undefined,
  )
  const [who, of] = fromOf(item)
  const { row } = item
  // (A long question is read, not shouted.)
  const long = (row.what === 'question' ? questionTitle(row.item, null).title : (task ?? '')).length > 110
  const name = [who, of, `“${title}”`, folder].filter(Boolean).join(' · ')
  return (
    // (A group named by what it is and whose: the buttons of two are told apart.)
    <li
      id={readyId(item.key)}
      data-card={item.key}
      tabIndex={-1}
      role="group"
      aria-label={`${kindWord(item)}: ${name}`}
      className={`wk-card wk-card-${row.what}${task ? ' wk-card-titled' : ''}${long ? ' wk-card-long' : ''}`}
      hidden={!shown}
    >
      <Sign of={iconOf(item)} />
      <From
        who={who}
        of={of}
        item={item}
        folder={folder}
        openChat={openChat}
        stop={
          agent && (
            <StopWaiting
              agent={agent}
              onStopped={() => {
                told.done(item.key, `${titleOf(agent.name)} was stopped.`)
                readAgain(item.state.conversation.id)
                onStopped?.()
              }}
            />
          )
        }
      />
      {task && <h4>{task}</h4>}
      {row.what === 'change' && <h4>Change this file?</h4>}
      {row.what === 'merge' && project_id && shown && (
        <Report projectId={project_id} agentId={row.item.agent_id} lead={agentOf(item)?.depth === 0} />
      )}
      <div data-guarded>
        <ChatCard item={item} openChat={openChat} told={told} />
      </div>
      {row.what === 'merge' && <p className="muted">The Orchestrator may take it in too.</p>}
    </li>
  )
}
