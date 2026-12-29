import { type FormEvent, type ReactNode, useEffect, useId, useRef, useState } from 'react'
import { errorText } from '../api/client'
import type {
  Knowledge,
  KnowledgeItem,
  KnowledgePageOut,
  KnowledgePageText,
  Project,
  ProjectFile,
  Provider,
} from '../api/types'
import { useConfirm } from '../shell/Confirm'
import { Bee } from '../tools/Flower'
import { tabReached } from '../tools/tabKeys'
import { AskIt } from './AskIt'
import { CopyGuide } from './CopyGuide'
import { type Standing, standingOf } from './fresh'
import { hasCode, isCode, kindOf } from './kind'
import { SourceGuide } from './SourceGuide'
import { SourcePages } from './SourcePages'
import { type Changed, SourceSettings, keepLimits, ownOf } from './SourceSettings'
import { costLine, facts, fromWhere, goesOn, learnedLine, missing, readBy, staleLine } from './words'

export interface PanelActions {
  providers: Provider[]
  /** The user's other projects: a guide is copied into one of them. */
  otherProjects: Project[]
  /** Each of these throws ApiError with the server's reason. */
  onSave(knowledgeId: string, body: Knowledge): Promise<void>
  onDelete(knowledgeId: string): Promise<void>
  /** Learn it no more, whether Learn or a chat started it. */
  /** Whether it was still learning. */
  onStop(knowledgeId: string): Promise<boolean>
  onTry(knowledgeId: string, question: string): Promise<string>
  onCopy(knowledgeId: string, toProjectId: string, replace?: boolean): Promise<void>
  /** The pages it read, each with its title - those with these words, where some are given; and the text kept of one. */
  onPages(knowledgeId: string, find: string): Promise<KnowledgePageOut[]>
  onPage(knowledgeId: string, at: number): Promise<KnowledgePageText>
  /** A file of the project: a section of a guide, a file of its code. */
  onReadFile(path: string): Promise<ProjectFile>
}

const removeAsked = ({ project_id, knowledge }: KnowledgeItem) =>
  `${project_id === null ? `${knowledge.topic} is in every project: remove it from all of them?` : `Remove ${knowledge.topic}?`} Its guide stays in the folder${knowledge.sources.some(one => hasCode(kindOf(one))) ? '; the code it keeps is deleted' : ''}.`

/** What its next learning does, on its button. */
function learnWords({ knowledge, state }: KnowledgeItem): string {
  if (isCode(knowledge)) return state.learned ? 'Scan again' : 'Scan the code'
  if (!state.learned) return 'Learn'
  return goesOn(state.learned) ? 'Learn more' : 'Learn again'
}

/** How it stands, under its name: what it read and when, or why it is to be learned again. */
function Stands({ item, standing }: { item: KnowledgeItem; standing: Standing }) {
  const { knowledge, state } = item
  const { learned } = state
  const code = isCode(knowledge)
  const now = {
    learning: null,
    failed: (
      <p role="alert" className="alert">
        {code ? 'Not scanned' : 'Not learned'}: {state.failed}
      </p>
    ),
    new: <p>{code ? 'Not scanned yet.' : 'Not learned yet.'}</p>,
    changed: (
      <p>
        <b className="source-changed">{staleLine(state.stale ?? '')}</b>
      </p>
    ),
    learned: null,
  }[standing]
  return (
    <>
      <div role="status">
        {standing === 'learning' && (
          <p className="source-at-work">
            <Bee />
            {code ? 'Being scanned.' : 'Being read.'} You can go on working.
          </p>
        )}
      </div>
      {now}
      {learned && (
        <p className="muted" title={new Date(learned.learned_at).toLocaleString('en-GB')}>
          {learnedLine(learned, code)}
        </p>
      )}
      {item.project_id === null && <p className="muted">In every project</p>}
      {state.version_warning && <p className="alert">Version: {state.version_warning}.</p>}
      {learned &&
        missing(learned, knowledge.max_pages ?? 500).map(line => (
          <p key={line} className="muted">
            {line}
          </p>
        ))}
    </>
  )
}

/** Its guide and its pages, a tab each. */
function Tabs({
  item,
  busy,
  actions,
  onLeaveOut,
}: {
  item: KnowledgeItem
  busy: boolean
  actions: PanelActions
  onLeaveOut: (source: string) => void
}) {
  const id = useId()
  const [tab, setTab] = useState(0)
  const { knowledge, state } = item
  const { learned } = state
  const code = isCode(knowledge)
  if (!learned) return null
  const tabs: { name: string; shown: ReactNode }[] = [
    {
      name: 'The guide',
      shown: (
        <>
          <SourceGuide
            key={learned.learned_at}
            item={item}
            busy={busy}
            onReadFile={actions.onReadFile}
            onLeaveOut={onLeaveOut}
          />
          <p className="muted source-foot">
            Kept in <code>{state.folder}</code>. {facts(learned)}
            {code &&
              ' The Python and JS/TS files here, as the agents’ file tools see them: no secret, no node_modules or build output.'}
          </p>
        </>
      ),
    },
    {
      name: `${code ? 'Files' : 'Pages'} ${readBy(learned)}`,
      shown: (
        <SourcePages
          item={item}
          busy={busy}
          onPages={find => actions.onPages(item.id, find)}
          onPage={at => actions.onPage(item.id, at)}
          onReadFile={actions.onReadFile}
          onLeaveOut={onLeaveOut}
        />
      ),
    },
  ]
  return (
    <>
      <div
        role="tablist"
        aria-label={knowledge.topic}
        className="tabs source-tabs"
        onKeyDown={event => {
          const to = tabReached(event, tab, tabs.length)
          if (to === undefined) return
          setTab(to)
          document.getElementById(`${id}-${to}`)?.focus()
        }}
      >
        {tabs.map(({ name }, at) => (
          <button
            key={at}
            id={`${id}-${at}`}
            type="button"
            role="tab"
            className="tab"
            aria-selected={tab === at}
            aria-controls={`${id}-${at}-panel`}
            tabIndex={tab === at ? 0 : -1}
            onClick={() => setTab(at)}
          >
            {name}
          </button>
        ))}
      </div>
      {tabs.map(({ shown }, at) => (
        <div key={at} id={`${id}-${at}-panel`} role="tabpanel" aria-labelledby={`${id}-${at}`} hidden={tab !== at}>
          {tab === at && shown}
        </div>
      ))}
    </>
  )
}

/** Held over the month's budget: go on, or not. It takes the focus as it asks. */
function Over({ said, onGoOn, onNot }: { said: string; onGoOn: () => void; onNot: () => void }) {
  const goOn = useRef<HTMLButtonElement>(null)
  useEffect(() => goOn.current?.focus(), [])
  return (
    <div role="group" aria-label={said} className="composer-warning composer-budget">
      <span role="alert">{said}. Learn anyway?</span>
      <button ref={goOn} type="button" className="btn btn-small" onClick={onGoOn}>
        Go on anyway
      </button>
      <button type="button" className="btn btn-small" onClick={onNot}>
        Cancel
      </button>
    </div>
  )
}

/** Its settings. */
function Settings({
  item,
  providers,
  busy,
  onSave,
}: {
  item: KnowledgeItem
  providers: Provider[]
  busy: boolean
  /** Whether it was saved: what was refused stays typed. */
  onSave: (changed: Changed) => Promise<boolean>
}) {
  const { knowledge, state, used_by } = item
  const [changed, setChanged] = useState<Changed>({})
  const save = (event: FormEvent) => {
    event.preventDefault()
    void onSave(changed).then(saved => saved && setChanged({}))
  }
  return (
    <form className="source-settings" onSubmit={save}>
      <SourceSettings
        kind={kindOf(knowledge.sources[0])}
        known={knowledge}
        roles={used_by.length > 0}
        providers={providers}
        changed={changed}
        onChange={setChanged}
      />
      <button type="submit" className="btn btn-small" disabled={busy || Object.keys(changed).length === 0}>
        Save
      </button>
      {/* (A section is kept by its pages, whatever model wrote it.) */}
      {state.guide?.includes('\n## Sections\n') && (
        <p className="muted">Another model writes only the guide’s first part again: its sections are kept.</p>
      )}
    </form>
  )
}

type Unfolded = 'settings' | 'copy' | null

/** Learn, and Stop while it learns: one button, so that the focus stays on it. A scan of the code ends by itself. */
function LearnOrStop({
  item,
  calls,
  busy,
  onLearn,
  onStop,
}: {
  item: KnowledgeItem
  calls: boolean
  busy: boolean
  onLearn: () => void
  onStop: () => void
}) {
  if (!item.state.learning || isCode(item.knowledge))
    return (
      <button
        type="button"
        className={calls ? 'btn btn-primary' : 'link-btn'}
        disabled={busy || item.state.learning}
        // (Not the second click of a double one on Stop.)
        onClick={event => event.detail < 2 && onLearn()}
      >
        {learnWords(item)}
      </button>
    )
  return (
    <button
      type="button"
      className="btn"
      disabled={busy}
      title="It is learned no more; a guide that was there before stays as it was"
      // (Not the second click of a double one on Learn.)
      onClick={event => event.detail < 2 && onStop()}
    >
      Stop
    </button>
  )
}

/** What can be done with it, in one line over its name. */
function Does({
  item,
  standing,
  busy,
  copies,
  unfolded,
  onUnfold,
  onLearn,
  onStop,
  onRemove,
}: {
  item: KnowledgeItem
  standing: Standing
  busy: boolean
  copies: boolean
  unfolded: Unfolded
  onUnfold: (what: Unfolded) => void
  onLearn: () => void
  onStop: () => void
  onRemove: () => void
}) {
  const link = (what: 'settings' | 'copy', name: string) => (
    <button
      type="button"
      className="link-btn"
      aria-expanded={unfolded === what}
      onClick={() => onUnfold(unfolded === what ? null : what)}
    >
      {name}
    </button>
  )
  const { learning } = item.state
  const calls = standing !== 'learned' && !learning
  const cost = costLine(item.state)
  return (
    <div className="source-does">
      <LearnOrStop item={item} calls={calls} busy={busy} onLearn={onLearn} onStop={onStop} />
      {cost && !learning && <span className="muted source-cost">{cost}</span>}
      {!isCode(item.knowledge) && link('settings', 'Settings')}
      {copies && link('copy', 'Copy to a project')}
      <button type="button" className="link-btn source-remove" disabled={busy} onClick={onRemove}>
        Remove
      </button>
    </div>
  )
}

/** One source: what can be done with it, a question to it, how it stands, and what it read. */
export function SourcePanel({
  item,
  over,
  onLearn,
  onNotOver,
  ...actions
}: PanelActions & {
  item: KnowledgeItem
  /** Its learning is held over the month's budget (or a provider's limit), in words: the person is asked to go on. */
  over: string | null
  onNotOver: () => void
  /** Throws with the server's reason. */
  onLearn: (knowledgeId: string, overBudget?: boolean) => Promise<void>
}) {
  const { knowledge, state } = item
  const code = isCode(knowledge)
  const standing = standingOf(state)
  const confirm = useConfirm()
  const [unfolded, setUnfolded] = useState<Unfolded>(null)
  const [busy, setBusy] = useState(false)
  const [said, setSaid] = useState<{ text: string; refused?: boolean } | null>(null)
  const run = async (what: () => Promise<string | void>, done?: string) => {
    setBusy(true)
    setSaid(null)
    try {
      const text = (await what()) || done
      if (text) setSaid({ text })
      return true
    } catch (err) {
      setSaid({ text: errorText(err), refused: true })
      return false
    } finally {
      setBusy(false)
    }
  }
  const learn = (overBudget?: boolean) => void run(() => onLearn(item.id, overBudget))
  const stop = () =>
    void run(async () =>
      (await actions.onStop(item.id))
        ? `Stopped by you.${state.guide ? ' Its guide is as it was.' : ''}`
        : 'It had ended already.',
    )
  const save = (changed: Partial<Knowledge>) => actions.onSave(item.id, { ...knowledge, ...changed })
  const leaveOut = (source: string) =>
    void run(() => save({ removed: [...(knowledge.removed ?? []), source] }), 'Left out from the next learning on.')
  return (
    <article className="source-panel" aria-label={knowledge.topic}>
      <Does
        item={item}
        standing={standing}
        busy={busy}
        copies={!!state.guide && !code && actions.otherProjects.length > 0}
        unfolded={unfolded}
        onUnfold={setUnfolded}
        onLearn={() => learn()}
        onStop={stop}
        onRemove={() =>
          confirm.ask(removeAsked(item), 'Remove', () => void run(() => actions.onDelete(item.id)), 'Cancel')
        }
      />
      {confirm.shown()}
      {over && <Over said={over} onGoOn={() => learn(true)} onNot={onNotOver} />}
      {said && (
        <p role={said.refused ? 'alert' : 'status'} className={said.refused ? 'alert' : 'muted'}>
          {said.text}
        </p>
      )}
      {unfolded === 'settings' && (
        <Settings
          item={item}
          providers={actions.providers}
          busy={busy}
          onSave={changed =>
            run(async () => {
              await save(ownOf(changed))
              await keepLimits(changed)
            }, 'Saved.')
          }
        />
      )}
      {unfolded === 'copy' && (
        <CopyGuide
          topic={knowledge.topic}
          projects={actions.otherProjects}
          onCopy={(to, replace) => actions.onCopy(item.id, to, replace)}
        />
      )}
      {(state.guide || (code && state.learned)) && (
        <AskIt state={state} onTry={question => actions.onTry(item.id, question)} />
      )}
      <h3>{knowledge.topic}</h3>
      {knowledge.sources.map(fromWhere).map(({ words, address }) => (
        <p key={words} className="muted">
          {address ? <code>{words}</code> : words}
        </p>
      ))}
      <Stands item={item} standing={standing} />
      <Tabs item={item} busy={busy} actions={actions} onLeaveOut={leaveOut} />
    </article>
  )
}
