import { type KeyboardEvent as KeyEvent, type ReactNode, useEffect } from 'react'
import type { Work } from '../api/types'
import { useApp } from '../state/store'
import { AtWorkNow, type OpenWork, asks } from './AtWork'
import { Decisions, type LoadDecisions, useDecisions } from './Decisions'
import { stamp } from './decisionLog'
import { Finished } from './Finished'
import { WORK_HEAD } from './ready'
import type { useReady } from './useReady'
import { ChatCard, type OpenChat, type Told, WaitsForYou, goTo, signatureOf } from './Waits'
import { sinceSentence, useLastLook, useWork } from './work'

interface PageProps {
  /** The open project; null: a chat with none. */
  projectId: string | null
  waits: ReturnType<typeof useReady>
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

/** What was asked for on the page (`openWork`), brought into view once it is drawn. */
function useAsked(asked?: string | null, onAsked?: () => void) {
  useEffect(() => {
    if (asked && goTo(asked)) onAsked?.()
  })
}

/** What happened since the last look: '' until both the work and the decisions are read for it, and said where they cannot be. */
function sinceOf(work: Work | null, fresh: number | null | undefined, failed: boolean): string {
  if (!work || work.landed === null || fresh === undefined) return failed ? 'What happened could not be read.' : ''
  return sinceSentence(work.landed, fresh, work.at_work.filter(agent => !asks(agent)).length)
}

/** (A card in its row under Finished: where its work went is what the row says next.) */
const NOT_TOLD: Told = { sent: () => {}, done: () => {}, failed: () => {} }

/**
 * Agents' work (0.2.4): what happened since you last looked, in a sentence; then two columns, each as long as what it
 * holds: what waits for you, one card at a time, with what finished under it; who is at work now, with what was decided
 * for you under it.
 */
function AgentsWork(props: PageProps & { projectId: string; shown: boolean }) {
  const { projectId, waits, openChat, onOpen, onDecisions, every, shown, asked, onAsked } = props
  const last = useLastLook(projectId, shown)
  const { merges } = waits
  const { work, error, reread } = useWork(projectId, last, shown, every, merges.map(item => item.key).join())
  const stopping = new Set(waits.items.map(item => item.key))
  const decisions = useDecisions(onDecisions, last)
  const since = sinceOf(work, decisions.read?.fresh, !!(error || decisions.error))
  useAsked(asked, onAsked)
  return (
    <>
      {/* (Its place is kept from the start: nothing under it moves as it comes, or changes.) */}
      {last && (
        <p className="wk-since">
          <span>Since you last looked, {stamp(last)}</span> <span className="wk-since-said">{since}</span>
        </p>
      )}
      <div className="wk-cols">
        <div className="wk-col">
          <WaitsForYou waits={waits} openChat={openChat} work={work} asked={asked} onStopped={reread} />
          {work && (
            <Finished
              projectId={projectId}
              work={work}
              waits={id => stopping.has(id)}
              cardOf={id => {
                const item = merges.find(one => one.key === id)
                return item
                  ? { card: <ChatCard item={item} openChat={openChat} told={NOT_TOLD} />, signature: signatureOf(item) }
                  : null
              }}
              onOpen={onOpen}
              asked={asked}
            />
          )}
        </div>
        <div className="wk-col">
          {(work || !error) && (
            <AtWorkNow
              agents={work?.at_work ?? null}
              watches={work?.watches ?? []}
              onOpen={onOpen}
              onStopped={reread}
            />
          )}
          {error && (
            <div role="alert" className="alert wk-unreadable">
              The work could not be read: {error}
            </div>
          )}
          <Decisions
            log={decisions.read?.shown ?? null}
            error={decisions.error}
            onDone={decisions.reread}
            onOpenChat={id => void openChat(id)}
          />
        </div>
      </div>
    </>
  )
}

/** The same in a chat with no project: what waits in every chat, what was decided for you in those with none, and nothing of a project's. */
function NoProject({ waits, openChat, onDecisions, asked, onAsked }: PageProps) {
  const decisions = useDecisions(onDecisions, null)
  useAsked(asked, onAsked)
  return (
    <>
      <p className="muted">Open a chat of a project to see its agents’ work here.</p>
      <div className="wk-cols">
        <div className="wk-col">
          <WaitsForYou waits={waits} openChat={openChat} work={null} asked={asked} />
        </div>
        <div className="wk-col">
          <Decisions
            log={decisions.read?.shown ?? null}
            error={decisions.error}
            onDone={decisions.reread}
            onOpenChat={id => void openChat(id)}
          />
        </div>
      </div>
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
  const { projectId, waits, todo, todoOpen = null, covered = false } = props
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
        {waits.count > 0 && (
          <span className="muted">
            {waits.count} {waits.count === 1 ? 'waits' : 'wait'} for you
          </span>
        )}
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
