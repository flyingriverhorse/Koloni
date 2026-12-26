import { Article, CaretDown, ClockCountdown, DotsThree, PaperPlaneRight } from '@phosphor-icons/react'
import {
  type ClipboardEvent,
  type KeyboardEvent,
  type ReactNode,
  type RefObject,
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
} from 'react'
import { ApiError, errorText, overWhat } from '../api/client'
import type { PermissionMode } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { type ChatTab, useApp } from '../state/store'
import { AutoRead, Dictate, ReadFailed } from '../voice/VoiceControls'
import { stopDictating } from '../voice/listen'
import { useTalk } from '../voice/Talk'
import { keep, stored } from '../views/TwoPane'
import { stopReading, useVoice } from '../voice/voice'
import { AttachMenu, Chips } from './Attach'
import { linksIn, MAX_BYTES, sizeText } from './attachments'
import { leadQuestion } from './chatLine'
import { candidatesArgs, candidatesWrong } from './candidates'
import { ComposerStatus, OPENING } from './ComposerStatus'
import { asCode } from './pastedCode'
import { type Range, sentRanges, typedInput } from './pastedMarks'
import { type PlanFirst, RUNS_UNASKED } from './levels'
import { LevelMenu } from './LevelMenu'
import { type SlashCommand, talkWrong, useSlash } from './slashCommands'
import { useAttach } from './useAttach'

/** The topic a message would go on with, as the line above the message box names it. */
export interface ComposerTopic {
  title: string
  /** A trigger's topic: its turns are started with nobody watching. */
  scheduled?: boolean
}

interface Props {
  running: boolean
  /** null: not known yet (before the first chat, Settings not read). */
  permissionMode: PermissionMode | null
  /**
   * `fresh`: the message starts a new topic. Otherwise it goes on with the one `topic` names. `overBudget`: the user's word to
   * start it over the month's budget. `files`: the files added to it (slice 85b), and whether they go into the project too.
   * `pasted`: what of `content` was pasted (`pastedMarks`; none: nothing). `onSaid`: the user said it (Talk), and hears
   * which turn it went into.
   */
  onSend: (
    content: string,
    fresh: boolean,
    overBudget?: boolean,
    files?: { attachments: string[]; save_to_project: boolean },
    now?: boolean,
    pasted?: Range[],
    onSaid?: (run: string) => void,
    goesOn?: boolean,
  ) => Promise<string | null | void>
  /**
   * The topic the next message goes on with; 'new' when there are turns but no topic of
   * the user's to go on with; null in a conversation with no turn yet (nothing is said).
   */
  topic?: ComposerTopic | 'new' | null
  /**
   * One other place the message could go instead, offered under the line: a trigger's
   * topic to write into, or the way back from one. Picking it changes `topic`.
   */
  other?: { label: string; onPick: () => void } | null
  /** What the choice of a new topic belongs to (the conversation): it is not kept for another. */
  scope?: string
  /** `scope` is chosen and its record still on its way: what is written is its draft, and nothing is sent or set yet. */
  opening?: boolean
  onStop: () => void
  /** Its failure is said over the box. */
  onPermissionMode: (mode: PermissionMode) => Promise<void> | void
  /** Each new message starts with a plan to approve first (slice 49). */
  planFirst?: PlanFirst
  /** Choose Off, Plan first or Spec and plan; without it there is nothing to set it on. Its failure is said over the box. */
  onPlanFirst?: (to: PlanFirst) => Promise<void> | void
  /** Full auto's judge (0.1.9), the app's; without its setter (a plain chat) the level menu has no switch. */
  judge?: boolean
  /** Who looks at Full auto, where the chat's model is on its own CLI's check (`levels.whoLooks`). */
  ownCheck?: string
  onJudge?: (on: boolean) => void
  /** The conversation's model: its button, first under the message box. */
  model?: ReactNode
  /** Why the conversation's model will not be shown a picture, said on its chip before it is sent (B-119). */
  unseen?: string | null
  /** A message's Candidates (`/candidates`, `/evolve`, More): why not here (null: they may be asked for), Settings' bounds. */
  candidates?: { off: string | null; most: number | null; rounds: number | null }
  /** The Workspace window's button, at the end of the model's line (slice 42d). */
  workspace?: ReactNode
  /** What waits for you outside this chat (tek-ev §1): its count under the box, and what opens the Work page. */
  waits?: { count: number; onOpen: () => void }
  /**
   * The closed chat's small box (slice 38e): the message box alone, one line, Enter sends.
   * The rest is hidden, not gone: a choice half made under More stays.
   */
  compact?: boolean
}

/**
 * What the empty box says. While the Orchestrator's question is open in the open chat, on its Chat tab, that words sent
 * now answer it, as its card does (the server's: `_as_answer`); closed, the chat's line says what it asks, and the Talk
 * and Notes tabs, over which the same box stands, do not show it.
 */
function placeholderOf(
  conv: ConvState | null,
  projectId: string | null,
  compact: boolean,
  tab: ChatTab,
  running: boolean,
  opening: boolean,
): string {
  if (opening) return OPENING
  if (!compact && tab === 'Chat' && conv && leadQuestion(conv)) return 'Answer the question above…'
  if (running) return 'Write to the Orchestrator - it reads it while it answers…'
  return projectId
    ? 'Ask about this project or request a change…'
    : 'Ask anything - pick a folder with the folder button to work on files'
}

/** `send`'s call: without the word, as before - two arguments; with files, four; sent now (D2), five; with a paste, six. */
function sendWith(
  onSend: Props['onSend'],
  content: string,
  fresh: boolean,
  overBudget: boolean,
  added: { attachments: string[]; save_to_project: boolean } | undefined,
  now: boolean,
  pasted: Range[],
) {
  if (pasted.length) return onSend(content, fresh, overBudget || undefined, added, now || undefined, pasted)
  if (now) return onSend(content, fresh, overBudget || undefined, added, true)
  if (added) return onSend(content, fresh, overBudget, added)
  return overBudget ? onSend(content, fresh, true) : onSend(content, fresh)
}

export function Composer({
  running,
  permissionMode,
  onSend,
  onStop,
  onPermissionMode,
  planFirst = 'off',
  onPlanFirst,
  judge = true,
  onJudge,
  ownCheck,
  model,
  unseen = null,
  candidates = { off: null, most: 3, rounds: 4 },
  workspace,
  waits,
  topic = null,
  other = null,
  scope = '',
  opening = false,
  compact = false,
}: Props) {
  const { projectId, key, draft, setDraft } = useDraft(scope)
  const [error, setError] = useState<string | null>(null)
  // The server said KOLONİ is over this month's budget: the message waits for the user's word, kept in the box.
  // (Kept by the draft's key: another conversation's message is not the one asked about.)
  // The message is sent again by `send`, as the box holds it then.
  const [over, setOver] = useState<{ key: string; said: string } | null>(null)
  // The drafts (their chats) whose message is on its way: another chat's box is not held by one.
  const [sending, setSending] = useState<string[]>([])
  const input = useRef<HTMLTextAreaElement>(null)
  const { fresh, setFreshIn } = useFresh(topic, scope)
  const conv = useApp(s => (scope && s.conv?.conversation.id === scope ? s.conv : null))
  const tab = useApp(s => s.chatTab)
  // Plan first, from the menu, `/plan` or `/spec`: what failed is said over the box, as for the level.
  const planFirstSet = failureSaid(onPlanFirst, setError)
  // Where the `/` menu's commands press their buttons; the level's chooser.
  const row = useRef<HTMLDivElement>(null)
  const slash = useSlash({
    opening,
    draft,
    setDraft,
    compact,
    running,
    onStop,
    noTopic: topic === null,
    fresh,
    startTopic: () => setFreshIn(scope),
    model: Boolean(model),
    candidates,
    planFirst,
    onPlanFirst: planFirstSet,
    row,
  })
  const { role, head, text, menu } = slash
  const { files, frames, pending, setPending, dropRefused, noFrames, going, dropping, drop, add, addFromProject } =
    useAttach({ conv, scope, draftKey: key, draft })
  const { save, setSave } = useSave(conv)
  const links = linksIn(text)
  const canSend = sendable(text, files.length, sending.includes(key) || going || opening)
  // D2: where a message sent now waits in the queue instead, why (the server's words).
  const [queued, setQueued] = useState<{ key: string; said: string } | null>(null)
  const { noted, setPasted, asPlain, caret } = usePasted(key, draft, input)
  // A paste's text comes as the next change of the box - from the fence below as typing is (`pastedMarks`).
  const pasting = useRef(false)
  // Read aloud while the user dictated (`Dictate`): from then on, what is dictated counts as pasted.
  // shortcut: else dictation counts as typed whatever sound the microphone heard (another voice in the room too).
  const heard = useRef(false)

  function onPaste(event: ClipboardEvent<HTMLTextAreaElement>) {
    // A screenshot, or files copied (slice 85b): added to the message. (Cells copied from a sheet bring a
    // picture of themselves too: text that comes with it is pasted as text.)
    const copied = Array.from(event.clipboardData.files ?? [])
    if (copied.length && !event.clipboardData.getData('text/plain')) {
      event.preventDefault()
      return void add(copied)
    }
    const raw = event.clipboardData.getData('text/plain').replace(/\r\n?/g, '\n')
    pasting.current = true
    const code = asCode(raw)
    const before = text.slice(0, event.currentTarget.selectionStart)
    // Into a fence the user opened, it goes as it is.
    if (!code || (before.match(/^ {0,3}(```|~~~)/gm) ?? []).length % 2 === 1) return
    event.preventDefault()
    const after = text.slice(event.currentTarget.selectionEnd)
    // A fence on lines of its own.
    const fence = `${before && !before.endsWith('\n') ? '\n' : ''}${code.text}${after && !after.startsWith('\n') ? '\n' : ''}`
    // Put in as typing is (onChange takes it), so Ctrl+Z takes it out again; where the browser cannot, set.
    if (!document.execCommand?.('insertText', false, fence)) {
      stopReading()
      stopDictating()
      caret.current = before.length + fence.length
      setDraft(head + before + fence + after)
    }
    // (after the insert: onChange clears it)
    setPasted({
      key,
      done: head + before + fence + after,
      plain: head + before + raw + after,
      at: before.length + raw.length,
      language: code.language,
    })
  }

  /** `now` (D2, 0.1.11): while a turn runs, into it - Send now, Enter's - else After this turn, into the queue. */
  async function send(overBudget = false, now = running) {
    // (Nothing written: what is being said in a talk goes at once.)
    if (!canSend) return talk.waits ? talk.now() : undefined
    const { content, pasted } = sentOf(draft, head, role, useApp.getState().pastes[key] ?? [])
    const { wrong, into } = wishIn(role ? '' : content, candidates.most, now, files.length, planFirst)
    if (wrong) return setError(wrong)
    const from = key // the user may be in another conversation by the time it has gone
    stopReading()
    stopDictating() // (what it hears after this would put the sent words back)
    setSending(was => [...was, from])
    setError(null)
    setOver(null)
    setQueued(null)
    try {
      const added = files.length ? { attachments: files.map(one => one.id), save_to_project: save } : undefined
      const why = await sendWith(onSend, content, fresh, overBudget, added, into, pasted)
      if (typeof why === 'string') setQueued({ key: from, said: `Queued: ${why}` })
      clearSent(from, draft) // (The files go with their message.)
      setFreshIn(null)
      dropRefused()
    } catch (err) {
      const said = overBudget ? null : overWhat(err)
      if (said) setOver({ key: keptIn(from, draft), said })
      else setError(errorText(err))
    } finally {
      setSending(was => was.filter(one => one !== from))
    }
  }

  // Talk: what the user says goes as a message of its own, past the box - its draft stays; what did not go is put after it.
  const talk = useTalk({
    scope,
    running,
    asks: conv !== null && leadQuestion(conv) !== undefined,
    onStop,
    onError: setError,
    async onSay(words, over, goesOn) {
      stopReading()
      const pasted: Range[] = over ? [[0, [...words].length]] : []
      let turn = ''
      const went = (run: string) => void (turn = run)
      // (Always into the turn at work, where one is: this page may not know of it yet.)
      const why = await onSend(words, fresh, undefined, undefined, true, pasted, went, goesOn)
      setQueued(typeof why === 'string' ? { key, said: `Queued: ${why}` } : null)
      setFreshIn(null)
      return turn
    },
    onStopTurn(turn) {
      // (409: it is over already, as where the word went into the turn that was stopped.)
      const failed = (err: unknown) => (err instanceof ApiError && err.status === 409 ? null : setError(errorText(err)))
      useApp.getState().cancelRun(turn).catch(failed)
    },
    onKeep(words, over, err) {
      const was = useApp.getState().drafts[key] ?? ''
      setDraft(`${was}${was && !/\s$/.test(was) ? ' ' : ''}${words}`, !over)
      const said = overWhat(err)
      if (said) setOver({ key, said })
      else if (err) setError(errorText(err))
    },
  })

  const list = useId()
  const voice = (
    <Dictate
      key={key} // (another chat ends it)
      // Written where the cursor is: what is said takes the place of what was selected.
      onStart={() => {
        heard.current = useVoice.getState().speaking !== null
        const at = input.current
        return {
          before: text.slice(0, at?.selectionStart ?? text.length),
          after: text.slice(at?.selectionEnd ?? text.length),
        }
      }}
      // (what the microphone took while KOLONİ read aloud may be its own voice: pasted, not typed)
      onText={(said, over) => {
        heard.current ||= over || useVoice.getState().speaking !== null
        setDraft(head + said, !heard.current)
      }}
      onError={setError}
    />
  )

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    pasting.current = false
    if (event.nativeEvent.isComposing) return
    if (menu && slash.menuKey(event)) return
    // At the chip's edge Backspace takes the chip away.
    if (
      event.key === 'Backspace' &&
      head &&
      event.currentTarget.selectionStart === 0 &&
      event.currentTarget.selectionEnd === 0
    ) {
      event.preventDefault()
      return setDraft(text)
    }
    if (event.key !== 'Enter') return
    // (In the small box there is one line: Shift+Enter makes none, and sends nothing.)
    if (event.shiftKey && !compact) return
    event.preventDefault()
    if (!event.shiftKey) void send()
  }

  // Full auto and Full access: commands run on this machine unasked - said on the permission level and, in the small box,
  // which does not show the level, in a line of its own.
  const unasked = permissionMode !== null
  return (
    <div className={compact ? 'composer composer-compact' : 'composer'} {...drop}>
      <Notes
        dropping={dropping}
        error={error}
        budget={over?.key === key ? over : null}
        asked={over}
        onGoOn={() => void send(true)}
        onCancel={() => {
          setOver(null)
          input.current?.focus()
        }}
        warn={unasked}
        compact={compact}
        goes={goesOf(compact, topic, fresh)}
      />
      {talk.line}
      {/* One framed box (0.1.5, "Kovan konsolu"): what the chat does now, the message, one row; under it, quiet words. */}
      <div className="composer-row" ref={row}>
        <div className="composer-box">
          {/* What the chat does now, over the box: ready (its model chosen there), at work with Stop, or waiting for your answer. */}
          <ComposerStatus
            conv={conv}
            opening={opening}
            compact={compact}
            running={running}
            onStop={onStop}
            model={model}
          />
          <Attached
            files={files}
            frames={frames}
            noFrames={noFrames}
            links={links}
            pending={pending}
            unseen={unseen}
            dropRefused={dropRefused}
            onError={setError}
            onDismiss={dismissed => setPending(was => was.filter(one => one.key !== dismissed))}
            save={conv?.conversation.project_id ? { on: save, set: setSave } : null}
          />
          <Field
            list={list}
            slash={slash}
            text={text}
            compact={compact}
            input={input}
            onText={(value, inputType) => {
              // Writing, the user is no longer listening - nor dictating: what is typed would be written over.
              stopReading()
              stopDictating()
              setDraft(head + value, !pasting.current && typedInput(inputType))
              pasting.current = false
              setPasted(null)
            }}
            onPaste={onPaste}
            onKeyDown={onKeyDown}
            placeholder={placeholderOf(conv, projectId, compact, tab, running, opening)}
          />
          <PastedNote
            noted={noted}
            asPlain={asPlain}
            onPlain={plain => {
              caret.current = plain.at
              setPasted(null)
              setDraft(plain.plain)
              input.current?.focus()
            }}
            onLeave={() => setPasted(null)}
          />
          <ComposerBar
            hidden={compact}
            opening={opening}
            attach={
              <AttachMenu
                projectId={scope ? (conv?.conversation.project_id ?? null) : projectId}
                onFiles={chosen => void add(chosen)}
                onProject={path => void addFromProject(path)}
                onError={setError}
                onType={() => input.current?.focus()}
              />
            }
            mode={permissionMode}
            onMode={mode => void Promise.resolve(onPermissionMode(mode)).catch(err => setError(errorText(err)))}
            planFirst={planFirst}
            onPlanFirst={planFirstSet}
            judge={judge}
            onJudge={onJudge}
            ownCheck={ownCheck}
            warn={unasked}
            dictate={
              <>
                {talk.button}
                {voice}
              </>
            }
            running={running}
            canSend={canSend}
            says={talk.waits}
            onSend={() => void send()}
            onLater={() => void send(false, false)}
          />
          {queued?.key === key && (
            <div role="status" className="composer-queued muted">
              {queued.said}
            </div>
          )}
        </div>
        <ComposerBelow
          hidden={compact}
          opening={opening}
          workspace={workspace}
          topic={topic}
          fresh={fresh}
          onFresh={() => setFreshIn(fresh ? null : scope)}
          other={topic === 'new' || !fresh ? other : null}
          waits={waits}
        >
          <Wishes
            off={candidates.off}
            onFill={fill => {
              setDraft(fill, true)
              input.current?.focus()
            }}
          />
        </ComposerBelow>
      </div>
    </div>
  )
}

/** The conversation's own draft, from the store: it outlives this box. Before there is a conversation, the project's: one written for a project does not turn up in another. */
function useDraft(scope: string) {
  const projectId = useApp(s => s.projectId)
  const key = scope || `new in ${projectId ?? ''}`
  const draft = useApp(s => s.drafts[key] ?? '')
  const setDraft = (text: string, typed?: boolean) => useApp.getState().setDraft(key, text, typed)
  return { projectId, key, draft, setDraft }
}

/** "New topic", chosen for the next message of one conversation (`freshIn`; null while not chosen): what the line says is what is sent - a new topic by choice, or for want of one to go on with. */
function useFresh(topic: ComposerTopic | 'new' | null, scope: string) {
  const [freshIn, setFreshIn] = useState<string | null>(null)
  return { fresh: topic === 'new' || (topic !== null && freshIn === scope), setFreshIn }
}

/** "Save these to the project too" (slice 23): remembered for each project, ticked or not. */
function useSave(conv: ConvState | null) {
  const saveKey = `koloni-save-attachments:${conv?.conversation.project_id}`
  const [saves, setSaves] = useState<Record<string, boolean>>({})
  const save = saves[saveKey] ?? stored(saveKey, false, read => typeof read === 'boolean')
  const setSave = (on: boolean) => {
    keep(saveKey, on)
    setSaves(was => ({ ...was, [saveKey]: on }))
  }
  return { save, setSave }
}

/**
 * A message's Candidates (`/candidates`, `/evolve`): a number the server would refuse, said here and nothing sent; and
 * whether it goes into the turn at work - never: Candidates start a turn of their own. And `/grill` or `/explain` with Plan first on.
 */
function wishIn(content: string, most: number | null, now: boolean, files: number, planFirst: PlanFirst) {
  return {
    wrong: candidatesWrong(content, most, files) ?? talkWrong(content, planFirst),
    into: now && !candidatesArgs(content),
  }
}

/**
 * What the box sends: its words trimmed - with a role, KOLONİ's words asking for it before them, `head` (the chip) not sent -
 * and what of that was pasted (`pastedMarks`: KOLONİ's own words count too). By those words the server knows a role's
 * job from an answer to an open question (`conversations.FOR_A_ROLE`): change both.
 */
function sentOf(draft: string, head: string, role: { name: string } | null | undefined, marks: Range[]) {
  const task = draft.slice(head.length).trim()
  // A fence that opens the task starts a line of its own: one after "do this: " would be no fence.
  const wrapper = role
    ? `Ask a sub-agent in the ${role.name} role to do this:${/^(```|~~~)/.test(task) ? '\n' : ' '}`
    : ''
  return { content: wrapper + task, pasted: sentRanges(draft, marks, head, wrapper) }
}

/** Words or files to send, and nothing on its way (a send, a file going up, a video's frames). */
const sendable = (text: string, files: number, busy: boolean) => (text.trim().length > 0 || files > 0) && !busy

type Pasted = { key: string; done: string; plain: string; at: number; language: string | null }

/**
 * Code just pasted, put in the box fenced (slice 85a): the box then, and as it was pasted, for the way back. Its note is
 * shown till the box changes, or a few seconds on - kept while its link has the focus. `caret`: where the cursor goes
 * once the box holds what was put in it.
 */
function usePasted(key: string, draft: string, input: RefObject<HTMLTextAreaElement | null>) {
  const [pasted, setPasted] = useState<Pasted | null>(null)
  const noted = pasted?.key === key && pasted.done === draft ? pasted : null
  const asPlain = useRef<HTMLButtonElement>(null)
  const caret = useRef<number | null>(null)
  useLayoutEffect(() => {
    if (caret.current === null) return
    input.current?.setSelectionRange(caret.current, caret.current)
    caret.current = null
  })
  useEffect(() => {
    if (!noted) return
    const gone = setTimeout(() => document.activeElement !== asPlain.current && setPasted(null), 8000)
    return () => clearTimeout(gone)
  }, [noted])
  return { noted, setPasted, asPlain, caret }
}

/** Closed, where the message goes is said only where it is not the usual. */
function goesOf(compact: boolean, topic: ComposerTopic | 'new' | null, fresh: boolean): string | null {
  if (!compact || topic === null || topic === 'new' || !(fresh || topic.scheduled)) return null
  return fresh ? 'Goes to a new topic' : `Goes to ${topic.title}, a trigger’s topic`
}

/** The message box, with the chosen role's chip at its start and the `/` menu over it (slice 46). */
function Field(p: {
  list: string
  slash: ReturnType<typeof useSlash>
  text: string
  compact: boolean
  input: RefObject<HTMLTextAreaElement | null>
  onText: (text: string, inputType?: string) => void
  onPaste: (event: ClipboardEvent<HTMLTextAreaElement>) => void
  onKeyDown: (event: KeyboardEvent<HTMLTextAreaElement>) => void
  placeholder: string
}) {
  const { menu, shown, active, choose, role } = p.slash
  const { input } = p
  return (
    <div className="composer-field">
      {menu && <SlashMenu id={p.list} shown={shown} active={active} onChoose={choose} />}
      {/* The sign as well as the colour says it is a command. */}
      {role && (
        <span id={`${p.list}-chip`} className="tag tag-accent composer-chip">
          /{role.name}
          <span className="visually-hidden">
            : the Orchestrator is asked to hand this to the {role.name} role; Backspace at the start takes it away
          </span>
        </span>
      )}
      <textarea
        aria-label="Message"
        // A textbox, not a combobox: a textarea keeps its lines (ARIA in HTML allows it no role).
        aria-haspopup="listbox"
        aria-controls={menu ? p.list : undefined}
        aria-autocomplete="list"
        aria-activedescendant={menu ? `${p.list}-${active}` : undefined}
        aria-describedby={role ? `${p.list}-chip` : undefined}
        className="input composer-input"
        rows={p.compact ? 1 : Math.min(6, Math.max(1, p.text.split('\n').length))}
        ref={input}
        value={p.text}
        onChange={e => {
          p.onText(e.target.value, (e.nativeEvent as InputEvent).inputType)
          p.slash.setAt(0)
          p.slash.setShut(null)
        }}
        onPaste={p.onPaste}
        onKeyDown={p.onKeyDown}
        // (Gone with the focus; written in again, it is back.)
        onBlur={() => p.slash.setShut(p.slash.head + p.text)}
        placeholder={p.placeholder}
      />
    </div>
  )
}

/** Under the message, after code was pasted (slice 85a): on the page before it says anything - a region that comes already filled is often not read out. */
function PastedNote({
  noted,
  asPlain,
  onPlain,
  onLeave,
}: {
  noted: Pasted | null
  asPlain: RefObject<HTMLButtonElement | null>
  onPlain: (pasted: Pasted) => void
  onLeave: () => void
}) {
  return (
    <div role="status" className="composer-pasted muted">
      {noted && (
        <>
          Pasted as code{noted.language && ` (${noted.language})`} ·{' '}
          <button type="button" ref={asPlain} className="link-btn" onClick={() => onPlain(noted)} onBlur={onLeave}>
            Paste as plain text
          </button>
        </>
      )}
    </div>
  )
}

/** Over the box: files dropped on it, an error, the month's budget asked about, a reading that failed, Full auto's warning, where the message goes. */
function Notes(p: {
  dropping: boolean
  error: string | null
  budget: { said: string } | null
  /** The budget's question as it was asked, whichever chat is shown: one box serves every chat. */
  asked: object | null
  onGoOn: () => void
  onCancel: () => void
  warn: boolean
  compact: boolean
  goes: string | null
}) {
  // The question takes the focus when it is asked, not each time its chat is shown again.
  const goOn = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    goOn.current?.focus()
  }, [p.asked])
  return (
    <>
      {p.dropping && (
        <div className="att-drop" aria-hidden="true">
          Drop files here to add them to your message
          <div className="att-drop-sub">
            code, images, PDF, Word, video · up to {MAX_BYTES / 2 ** 20} MB each; a larger video goes as its frames only
          </div>
        </div>
      )}
      {p.error && (
        <div role="alert" className="alert">
          {p.error}
        </div>
      )}
      {p.budget && (
        <div role="group" aria-label={p.budget.said} className="composer-warning composer-budget">
          <span role="alert">{p.budget.said}. Send it anyway?</span>
          {/* (The question is where the focus goes, when it is asked; Cancel gives it back to the message.) */}
          <button ref={goOn} type="button" className="btn btn-small" onClick={p.onGoOn}>
            Go on anyway
          </button>
          <button type="button" className="btn btn-small" onClick={p.onCancel}>
            Cancel
          </button>
        </div>
      )}
      <ReadFailed />
      {/* (In the small box too: a message sent from it starts a turn as well. The open box says it on its permission
          level, which the small one does not show - 0.1.11.) */}
      {p.warn && p.compact && (
        <div role="note" className="composer-warning">
          {RUNS_UNASKED}
        </div>
      )}
      {p.goes && <div className="composer-topic muted">{p.goes}</div>}
    </>
  )
}

/** A switch of the box whose failure is said over it (`say`). */
const failureSaid = (set: Props['onPlanFirst'], say: (why: string) => void) =>
  set && ((to: PlanFirst) => void Promise.resolve(set(to)).catch(err => say(errorText(err))))

/** Only what was sent is cleared: words written meanwhile stay, and a card's that came under it (`cardDrafts.toBox`). */
function clearSent(key: string, sent: string) {
  const { drafts, setDraft } = useApp.getState()
  const left = drafts[key] ?? ''
  if (left === sent || left.startsWith(`${sent}\n`)) setDraft(key, left.slice(sent.length + 1), true)
}

/** Where the words of a message that did not go are now: the box they were written in, else - written before the first
 *  chat - the box of the chat made for them, open now (`firstChat` carries them there). */
function keptIn(from: string, words: string) {
  const { drafts, conv } = useApp.getState()
  const open = conv?.conversation.id
  return open && drafts[from] !== words && drafts[open] === words ? open : from
}

/** In the box, over the message: the files added to it, how many and how big, and whether they go into the project too. */
function Attached({
  files,
  save,
  dropRefused,
  onError,
  ...chips
}: Omit<Parameters<typeof Chips>[0], 'onRemove'> & {
  dropRefused: () => void
  onError: (error: string) => void
  save: { on: boolean; set: (on: boolean) => void } | null
}) {
  return (
    <>
      <Chips
        files={files}
        {...chips}
        onRemove={id => {
          dropRefused()
          void useApp
            .getState()
            .detach(id)
            .catch(err => onError(errorText(err)))
        }}
      />
      {/* (Under the chips, not beside Send: there it pushed Send off the level's line.) */}
      {files.length > 0 && (
        <span className="muted att-count">
          {files.length} attached · {sizeText(files.reduce((sum, one) => sum + one.size, 0))}
        </span>
      )}
      {files.length > 0 && save && (
        <label className="att-save muted">
          <input type="checkbox" checked={save.on} onChange={e => save.set(e.target.checked)} />
          Save these to the project too{' '}
          <span className="att-save-where">
            (into <span className="mono">docs/attachments/</span>, without asking; Revert on its row takes one back)
          </span>
        </label>
      )}
    </>
  )
}

/** The `/` menu over the message (slice 46): its rows the palette's; the focus stays in the box. */
function SlashMenu({
  id,
  shown,
  active,
  onChoose,
}: {
  id: string
  shown: SlashCommand[]
  active: number
  onChoose: (command: SlashCommand) => void
}) {
  return (
    <ul
      id={id}
      role="listbox"
      aria-label="Commands"
      className="palette-list composer-commands"
      // The focus stays in the box: a click or its scrollbar, and Shift+Tab, do not take it here.
      tabIndex={-1}
      onMouseDown={event => event.preventDefault()}
    >
      {shown.map((command, index) => (
        <li
          key={index}
          id={`${id}-${index}`}
          role="option"
          aria-selected={index === active}
          aria-disabled={command.off ? true : undefined}
          className="palette-row"
          ref={index === active ? item => item?.scrollIntoView?.({ block: 'nearest' }) : undefined}
          onClick={() => onChoose(command)}
        >
          <span className="palette-name mono">/{command.name}</span>{' '}
          <span className="muted palette-kind">
            {command.what}
            {command.off && ` - ${command.off}`}
          </span>
        </li>
      ))}
    </ul>
  )
}

/**
 * The box's one row (0.1.5): 📎, the level's comb (Plan first and Spec and plan are in its menu), then Auto-read, Dictate and Send - while a
 * turn runs (D2, 0.1.11) Send now, Enter's, into the turn, and After this turn, into the queue.
 */
function ComposerBar(p: {
  hidden: boolean
  /** What it shows is still the chat before: not to be pressed. */
  opening: boolean
  attach: ReactNode
  mode: PermissionMode | null
  onMode: (mode: PermissionMode) => void
  planFirst: PlanFirst
  onPlanFirst?: (to: PlanFirst) => void
  judge: boolean
  ownCheck?: string
  onJudge?: (on: boolean) => void
  warn: boolean
  dictate: ReactNode
  running: boolean
  canSend: boolean
  /** Words said in a talk wait to go. */
  says: boolean
  onSend: () => void
  onLater: () => void
}) {
  const say = p.running ? 'Send now' : 'Send'
  return (
    <div className="composer-bar" hidden={p.hidden} inert={p.opening}>
      {p.attach}
      <LevelMenu
        mode={p.mode}
        onMode={p.onMode}
        planFirst={p.planFirst}
        onPlanFirst={p.onPlanFirst}
        judge={p.judge}
        onJudge={p.onJudge}
        ownCheck={p.ownCheck}
        warn={p.warn}
      />
      <span className="composer-actions">
        <AutoRead />
        {p.dictate}
        {p.running && (
          <button
            type="button"
            className="btn composer-later"
            title="After this answer: it waits in the queue and gets an answer of its own"
            disabled={!p.canSend}
            onClick={p.onLater}
          >
            <ClockCountdown size={14} className="composer-icon" aria-hidden />
            <span className="composer-words">After this answer</span>
          </button>
        )}
        <button
          type="button"
          className="btn btn-primary composer-send"
          title={p.running ? 'Send now: the Orchestrator reads it while it answers' : say}
          disabled={!p.canSend && !p.says}
          onClick={p.onSend}
        >
          <PaperPlaneRight size={14} />
          <span className="composer-say">{say}</span>
        </button>
      </span>
    </div>
  )
}

/**
 * Under the box, quiet words (0.1.5): Workspace first, New topic, the other place a message could go, More - Candidates
 * and Evolve -, and at the right what waits for you elsewhere. (No settings: since 0.1.11 a chat's own are
 * where they are used, and ⚙ beside the folder button opens the Project page.)
 */
function ComposerBelow(p: {
  hidden: boolean
  opening: boolean
  workspace?: ReactNode
  topic: ComposerTopic | 'new' | null
  fresh: boolean
  onFresh: () => void
  other: Props['other']
  waits?: Props['waits']
  children: ReactNode
}) {
  const named = p.topic !== null && p.topic !== 'new' ? p.topic : null
  const row = useTight()
  return (
    <div ref={row} className="composer-below" hidden={p.hidden} inert={p.opening}>
      {p.workspace}
      {/* The next message goes on with the topic it is in; pressed, it starts a new one (pressed again: it goes on). */}
      {named && (
        <button
          type="button"
          className="btn btn-small composer-new-topic"
          aria-pressed={p.fresh}
          title={
            p.fresh
              ? `Your next message starts a new topic: press again to go on with ${named.title}`
              : `Your next message goes on with ${named.title}${named.scheduled ? ', a trigger’s topic' : ''}: press to start a new topic`
          }
          onClick={p.onFresh}
        >
          <Article size={14} className="composer-icon" aria-hidden />
          <span className="composer-words">New topic</span>
        </button>
      )}
      {/* Not while "New topic" is pressed: one choice is undone at a time. */}
      {p.other && (
        <button type="button" className="btn btn-small composer-other" title={p.other.label} onClick={p.other.onPick}>
          {p.other.label}
        </button>
      )}
      <More>{p.children}</More>
      <Waits waits={p.waits} />
    </div>
  )
}

/**
 * While the row under the box has no room for all its words, it is `data-tight`: what waits is "2 wait". Measured, not guessed from its width: after each render (what is in it may have changed) and as it is
 * resized. (Only the row is watched: its fewer words do not change its own size.)
 */
function useTight() {
  const row = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => fit(row.current))
  useLayoutEffect(() => {
    const at = row.current
    if (!at || typeof ResizeObserver === 'undefined') return
    const watch = new ResizeObserver(() => fit(at))
    watch.observe(at)
    return () => watch.disconnect()
  }, [])
  return row
}

function fit(row: HTMLElement | null) {
  if (!row) return
  delete row.dataset.tight
  if (row.scrollWidth > row.clientWidth) row.dataset.tight = ''
}

/** What waits for you outside this chat (tek-ev §1): its number and a few words, which open the Work page. */
function Waits({ waits }: { waits?: Props['waits'] }) {
  if (!waits || waits.count <= 0) return null
  const verb = waits.count === 1 ? 'waits' : 'wait'
  return (
    <button
      type="button"
      className="link-btn composer-waits"
      aria-label={`Open Work: ${waits.count} more ${verb} elsewhere`}
      onClick={waits.onOpen}
    >
      <b>{waits.count}</b> <span className="composer-waits-long">more {verb} elsewhere</span>
      <span className="composer-waits-short">{verb}</span>
    </button>
  )
}

/**
 * What else can be done with a message, folded under one button: Candidates and Evolve. Each opens its own panel over the
 * row; Esc there closes that panel, and the next Esc, the button or a click elsewhere
 * closes More, the focus back on its button - unless a panel in it stays open, keeping a
 * change not saved. (Hidden, not gone: a form half written in it stays.)
 */
function More({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const id = useId()
  // Once a panel open in it has had its say on the same click (B-95: it may keep a change not saved,
  // and folded away with More it seemed saved): More folds only if that panel closed.
  const fold = useCallback(
    () => setTimeout(() => !box.current?.querySelector('.allow-list-panel') && setOpen(false)),
    [],
  )

  useEffect(() => {
    if (!open) return
    const onClick = (event: MouseEvent) => {
      if (!box.current?.contains(event.target as Node)) fold()
    }
    document.addEventListener('click', onClick, true)
    return () => document.removeEventListener('click', onClick, true)
  }, [open, fold])

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key !== 'Escape' || !open) return
    // (Only More: the chat it is in stays open.)
    event.stopPropagation()
    setOpen(false)
    button.current?.focus()
  }

  return (
    <div className="composer-more" ref={box} onKeyDown={onKeyDown}>
      <button
        ref={button}
        type="button"
        className="btn btn-small"
        aria-expanded={open}
        aria-controls={id}
        title="More"
        onClick={() => (open ? fold() : setOpen(true))}
      >
        <DotsThree size={14} weight="bold" className="composer-icon" />
        <span className="composer-words">More</span>
        <CaretDown size={12} className="composer-words" />
      </button>
      <div id={id} className="composer-more-panel" hidden={!open}>
        {children}
      </div>
    </div>
  )
}

/**
 * More's Candidates and Evolve: each puts its command in the box (`/candidates `, `/evolve `), the task written after it -
 * as the `/` menu does; off with why where a message's Candidates cannot be asked for.
 */
function Wishes({ off, onFill }: { off: string | null; onFill: (fill: string) => void }) {
  return (
    <span className="composer-wishes">
      {(['Candidates', 'Evolve'] as const).map(name => (
        <button
          key={name}
          type="button"
          className="btn btn-small"
          disabled={off !== null}
          title={off ?? `${name}: write the task after /${name.toLowerCase()} and send`}
          onClick={() => onFill(`/${name.toLowerCase()} `)}
        >
          {name}
        </button>
      ))}
    </span>
  )
}
