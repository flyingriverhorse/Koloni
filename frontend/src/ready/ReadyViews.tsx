import {
  type FocusEvent,
  type KeyboardEvent as KeyEvent,
  type ReactNode,
  useEffect,
  useLayoutEffect,
  useRef,
} from 'react'
import { titleOf } from '../agents/agentStatus'
import { count, since } from '../board/columns'
import { type RequestHandlers, WaitingCard } from '../chat/MessageList'
import { koloniAbout } from '../chat/waiting'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { Decisions, type LoadDecisions, useDecisions } from './Decisions'
import { Cell } from '../shell/Cell'
import { AtWorkNow, Finished, type OpenWork, asks, standing } from './WorkNow'
import { CELL } from './cells'
import { type ReadyItem, WORK_HEAD, kindWord, readyId } from './ready'
import type { useReady } from './useReady'
import { sinceSentence, useLastLook, useWork } from './work'

type OpenChat = (conversationId: string) => Promise<void>

/**
 * A chat's cards' words, as the chat's own take them. Another chat sends no events here: once one of its cards is
 * answered, it is read again (`loadReadyChats`); a diff of it opens in its chat.
 */
function handlersOf(
  state: ConvState,
  openChat: OpenChat,
): RequestHandlers & { onDecidePlan: ReturnType<typeof useApp.getState>['decidePlan'] } {
  const s = useApp.getState()
  const id = state.conversation.id
  const then =
    <A extends unknown[]>(act: (...args: A) => Promise<void>) =>
    (...args: A) =>
      act(...args).finally(() => {
        if (useApp.getState().conv?.conversation.id !== id) void useApp.getState().loadReadyChats(id)
      })
  return {
    onOpenChange: changeId => void openChat(id).then(() => useApp.getState().openChange(changeId)),
    onDecide: then(s.decide),
    onSelectAgent: agentId => s.select(`agent:${agentId}`),
    onDecideMerge: then(s.decideMerge),
    onAnswer: then(s.answerQuestion),
    onDecidePlan: then(s.decidePlan),
  }
}

/** The name of a card's agent. */
function nameOf({ state, row }: ReadyItem): string | undefined {
  const agent = state.agents.find(a => a.id === row.agentId)
  return agent && titleOf(agent.name || agent.role_name)
}

/** Whom a card is of: who asks - or, KOLONİ's own card about an agent (`koloniAbout`), whom it is for. */
function whoseOf(item: ReadyItem): string | undefined {
  const name = nameOf(item)
  return name && (koloniAbout(item.row) ? `for ${name}` : `${name} asks`)
}

/** A chat's card, with its chat's words. */
function ChatCard({ item: { state, row }, openChat }: { item: ReadyItem; openChat: OpenChat }) {
  const on = handlersOf(state, openChat)
  return <WaitingCard state={state} row={row} on={on} onDecidePlan={on.onDecidePlan} />
}

/** One thing that stops you: what it is, whose and since when, over its card - or, `end`, in place of the card, a way to it. */
function Stop(props: {
  id?: string
  kind: string
  from: string
  at?: string
  chat?: () => void
  end?: ReactNode
  children?: ReactNode
}) {
  const { id, kind, from, at, chat, end, children } = props
  return (
    // (Each a group named by what it is and whose: their buttons told apart.)
    <li id={id} tabIndex={-1} className="ready-item" role="group" aria-label={`${kind}: ${from}`}>
      <div className="ready-item-head">
        <Cell {...CELL.yours} label="waits for your word" hidden />
        <span className="ready-item-kind">{kind}</span>
        <span className="ready-item-from">{from}</span>
        {at && <span className="mono muted">{since(at)}</span>}
        {end}
        {chat && (
          <button type="button" className="btn btn-small" onClick={chat}>
            Open chat
          </button>
        )}
      </div>
      {children}
    </li>
  )
}

function StopCard({ item, openChat }: { item: ReadyItem; openChat: OpenChat }) {
  const { id, title, project_id } = item.state.conversation
  // (Another project's, where every project's are shown: its name too.)
  const folder = useApp(s =>
    project_id !== s.projectId ? s.projects.find(project => project.id === project_id)?.name : undefined,
  )
  return (
    <Stop
      id={readyId(item.key)}
      kind={kindWord(item)}
      from={[whoseOf(item), `“${title}”`, folder].filter(Boolean).join(' · ')}
      at={item.at}
      chat={() => void openChat(id)}
    >
      <ChatCard item={item} openChat={openChat} />
    </Stop>
  )
}

/** Bring an element of the page into view, with the focus; false: it is not there. */
function goTo(id: string): boolean {
  const at = document.getElementById(id)
  at?.focus({ preventScroll: true })
  at?.scrollIntoView?.({ block: id === WORK_HEAD ? 'end' : 'start' })
  return at !== null
}

/** Work whose card is under Finished: said here in a line, which leads to it - never the same card twice. */
function StopBelow({ item }: { item: ReadyItem }) {
  const onBranch = item.row.what === 'merge' && item.row.item.branch
  return (
    <Stop
      kind={onBranch ? 'Work on its branch' : 'Work in its copy'}
      from={[nameOf(item), `“${item.state.conversation.title}”`].filter(Boolean).join(' · ')}
      at={item.at}
      end={
        <button type="button" className="btn btn-small" onClick={() => goTo(readyId(item.key))}>
          Show it below
        </button>
      }
    />
  )
}

/** What was asked for on the page (`openWork`), brought into view once it is drawn. */
function useAsked(asked?: string | null, onAsked?: () => void) {
  useEffect(() => {
    if (asked && goTo(asked)) onAsked?.()
  })
}

type Waits = ReturnType<typeof useReady>

/** Once the card with the focus is answered and gone, the focus goes to the next card, else to the page's heading: never to
 *  the top of the document. `ids`: the cards', in order; returns what their list hears. */
function useFocusKept(ids: string[]) {
  const held = useRef<string | null>(null)
  const was = useRef(ids)
  useLayoutEffect(() => {
    const at = held.current
    if (at && !ids.includes(at)) {
      held.current = null
      const later = was.current.slice(was.current.indexOf(at) + 1)
      if (document.activeElement === document.body) [...later, WORK_HEAD].some(goTo)
    }
    was.current = ids
  })
  return {
    onFocus: (event: FocusEvent<HTMLElement>) => {
      held.current = event.target.closest('.ready-item')?.id || null
    },
    // (To nothing - its button is off while the answer goes, or it is gone - it still holds the focus.)
    onBlur: (event: FocusEvent<HTMLElement>) => {
      if (event.relatedTarget) held.current = null
    },
  }
}

/** What stops you, first on the page and only where something does: each on its card - one of a chat not read, a way to it. */
function Stops({ waits, below, openChat }: { waits: Waits; below: (item: ReadyItem) => boolean; openChat: OpenChat }) {
  const heard = useFocusKept(waits.items.map(item => readyId(item.key)))
  if (waits.count === 0) return null
  return (
    <section aria-label="Waits for you" {...heard}>
      <ul className="ready-items">
        {waits.items.map(item =>
          below(item) ? (
            <StopBelow key={item.key} item={item} />
          ) : (
            <StopCard key={item.key} item={item} openChat={openChat} />
          ),
        )}
        {waits.unread.map(chat => (
          <Stop
            key={chat.id}
            kind={count(chat.count, 'thing')}
            from={`“${chat.title}”`}
            chat={() => void openChat(chat.id)}
          />
        ))}
      </ul>
    </section>
  )
}

interface PageProps {
  /** The open project; null: a chat with none. */
  projectId: string | null
  waits: Waits
  openChat: OpenChat
  onOpen: OpenWork
  onDecisions: LoadDecisions
  /** How often the work is read while the page is shown, in ms. */
  every: number
  /** Another page lies over it (Settings). */
  covered?: boolean
  /** An element of the page asked for (`openWork`), and `onAsked` once it is in view. */
  asked?: string | null
  onAsked?: () => void
}

/**
 * Agents' work (0.2.3): what stops you; what happened since you last looked, with what was decided for you; who is at
 * work now; and what finished - its card, where it still waits on its branch, in its own row.
 */
function AgentsWork(props: PageProps & { projectId: string; shown: boolean }) {
  const { projectId, waits, openChat, onOpen, onDecisions, every, shown, asked, onAsked } = props
  const last = useLastLook(projectId, shown)
  const { merges } = waits
  const { work, error, reread } = useWork(projectId, last, shown, every, merges.map(item => item.key).join())
  const stopping = new Set(waits.items.map(item => item.key))
  const decisions = useDecisions(onDecisions, last)
  const finished = work?.finished ?? []
  const held = new Set(finished.filter(standing).map(done => done.merge_id))
  // (Not read yet: a card of this project's is not drawn here first, to jump down a moment later.)
  const reading = !work && !error
  const below = (item: ReadyItem) =>
    item.row.what === 'merge' && (held.has(item.key) || (reading && item.state.conversation.project_id === projectId))
  useAsked(asked, onAsked)
  return (
    <>
      <Stops waits={waits} below={below} openChat={openChat} />
      {last && work && work.landed !== null && decisions.read && (
        <p className="work-since">
          <b>Since you last looked:</b>{' '}
          {sinceSentence(work.landed, decisions.read.fresh, work.at_work.filter(agent => !asks(agent)).length)}
        </p>
      )}
      <Decisions
        log={decisions.read?.shown ?? null}
        error={decisions.error}
        onDone={decisions.reread}
        onOpenChat={id => void openChat(id)}
      />
      {error && (
        <div role="alert" className="alert">
          The work could not be read: {error}
        </div>
      )}
      {work && (
        <>
          <AtWorkNow agents={work.at_work} watches={work.watches} onOpen={onOpen} onStopped={reread} />
          <Finished
            projectId={projectId}
            work={work}
            waits={id => stopping.has(id)}
            cardOf={id => {
              const item = merges.find(one => one.key === id)
              return item && <ChatCard item={item} openChat={openChat} />
            }}
            onOpen={onOpen}
          />
        </>
      )}
    </>
  )
}

/** The same in a chat with no project: what waits in every chat, what was decided for you in those with none, and nothing of a project's. */
function NoProject({ waits, openChat, onDecisions, asked, onAsked }: PageProps) {
  const decisions = useDecisions(onDecisions, null)
  useAsked(asked, onAsked)
  return (
    <>
      <Stops waits={waits} below={() => false} openChat={openChat} />
      <Decisions
        log={decisions.read?.shown ?? null}
        error={decisions.error}
        onDone={decisions.reread}
        onOpenChat={id => void openChat(id)}
      />
      <p className="muted">Open a chat of a project to see its agents’ work here.</p>
    </>
  )
}

type WorkTab = 'ready' | 'todo'

/** The Work page's two tabs, To-do with its open tasks (none until its list is read). The keys as Memory's tabs take them. */
function WorkTabs({ tab, open }: { tab: WorkTab; open: number | null }) {
  const pick = (to: WorkTab) => useApp.setState({ readyTab: to })
  // Two tabs: either arrow goes to the other, Home to the first, End to the last - on the tab that has the focus.
  const onKey = (event: KeyEvent<HTMLButtonElement>) => {
    const other = tab === 'ready' ? 'todo' : 'ready'
    const to = ({ ArrowRight: other, ArrowLeft: other, Home: 'ready', End: 'todo' } as Record<string, WorkTab>)[
      event.key
    ]
    if (!to) return
    event.preventDefault()
    pick(to)
    document.getElementById(`work-tab-${to}`)?.focus()
  }
  const one = (to: WorkTab, words: string, n: number | null) => (
    <button
      id={`work-tab-${to}`}
      type="button"
      role="tab"
      className="tab"
      aria-selected={to === tab}
      aria-controls={`work-panel-${to}`}
      tabIndex={to === tab ? 0 : -1}
      onClick={() => pick(to)}
      onKeyDown={onKey}
    >
      {n ? `${words} · ${n}` : words}
    </button>
  )
  return (
    <div role="tablist" aria-label="Work’s parts" className="tabs work-tabs">
      {one('ready', 'Agents’ work', null)}
      {one('todo', 'To-do', open)}
    </div>
  )
}

/**
 * The Work page: Agents' work (`AgentsWork`) and To-do, `todo`, with `todoOpen` its open tasks. The tab shown is the
 * store's; both stay drawn, so what is typed or open in one stays as the other is shown.
 */
export function ReadyPage(props: PageProps & { todo?: ReactNode; todoOpen?: number | null }) {
  const { projectId, todo, todoOpen = null, covered = false } = props
  const tab = useApp(s => s.readyTab)
  const panelOf = (of: WorkTab) => ({
    id: `work-panel-${of}`,
    role: 'tabpanel',
    'aria-labelledby': `work-tab-${of}`,
    hidden: of !== tab,
  })
  return (
    <div className="ready-page">
      <div className="work-top">
        <h2 id={WORK_HEAD} tabIndex={-1}>
          Work
        </h2>
        <WorkTabs tab={tab} open={todoOpen} />
      </div>
      <div {...panelOf('ready')} className="ready-left">
        {projectId ? (
          <AgentsWork key={projectId} {...props} projectId={projectId} shown={tab === 'ready' && !covered} />
        ) : (
          <NoProject {...props} />
        )}
      </div>
      <div {...panelOf('todo')} className="ready-right">
        {todo}
      </div>
    </div>
  )
}
