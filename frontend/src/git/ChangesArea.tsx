import { CaretLeft, CaretRight, ChatCircle, MagnifyingGlass, Trash } from '@phosphor-icons/react'
import { useRef, useState } from 'react'
import { titleOf } from '../agents/agentStatus'
import { when } from '../canvas/turns'
import { useSplit } from '../changes/split'
import { fold } from '../shell/fold'
import { useApp } from '../state/store'
import { keyOf } from '../views/views'
import { Act } from './Act'
import { CommitBox, WriteForMe } from './CommitBox'
import { FileDiff } from './Diff'
import { FileRow, TickAll } from './Files'
import { shownOf, staged, type Repo } from './repo'
import { makeWay, quotedNames, useScm } from './scm'
import { Conflict, NothingChanged } from './SmallWindow'
import { busyWhy, byChat, filesOf, many, type ChangedFile } from './words'

/** More files than this, and one can be looked for by its name. */
const FEW = 4

/** A chat's title over the files its agents changed last; what stands there for no agent, and for a chat not listed. */
function useChatName() {
  const chats = useApp(s => s.conversations)
  return (chat: string | null) =>
    chat === null
      ? 'Not by an agent, as far as KOLONİ knows'
      : (chats.find(one => one.id === chat)?.title ?? 'A chat that is not in your list')
}

/**
 * Changes: the commit being written and the changed files at the left, by the chat whose agents changed them last, as
 * far as KOLONİ's record knows; the chosen file's lines at the right.
 */
export function ChangesArea({ repo }: { repo: Repo }) {
  const [words, setWords] = useState('')
  const wanted = useScm(s => s.file)
  const card = useRef<HTMLDivElement>(null)
  const all = filesOf(repo.git)
  const looked = all.length > FEW ? fold(words.trim()) : ''
  const groups = byChat(all.filter(one => fold(one.path).includes(looked)))
  const shown = groups.flatMap(one => one.files)
  // (none chosen yet, or the one chosen has nothing left: the first)
  const chosen = all.find(one => one.path === wanted) ?? shown[0] ?? all[0]
  const choose = (path: string) => {
    useScm.setState({ file: path })
    // (in one column its lines are under the list)
    if (window.matchMedia?.('(max-width: 1000px)').matches)
      requestAnimationFrame(() => card.current?.scrollIntoView?.({ block: 'start' }))
  }
  return (
    <div className="scm-two">
      <div className="scm-col">
        <section className="scm-card" aria-label="The commit">
          <div className="scm-card-head">
            <h2>{repo.draft.words.amend ? 'Change the last commit' : `Commit on ${repo.git.branch ?? 'no branch'}`}</h2>
            <WriteForMe repo={repo} />
          </div>
          <CommitBox repo={repo} full />
        </section>
        <ChangedFiles
          repo={repo}
          count={all.length}
          groups={groups}
          chosen={chosen?.path}
          words={words}
          onWords={setWords}
          onChoose={choose}
        />
      </div>
      <div ref={card}>
        {chosen ? (
          <FileCard repo={repo} one={chosen} order={shown} onChoose={choose} />
        ) : (
          <section className="scm-card scm-empty">
            <b>Nothing to look at</b>
            <p>A changed file shows here, line by line.</p>
          </section>
        )}
      </div>
    </div>
  )
}

/** The changed files, each once, under the chat that changed it last; a name to look for where there are more than a few. */
function ChangedFiles({
  repo,
  count,
  groups,
  chosen,
  words,
  onWords,
  onChoose,
}: {
  repo: Repo
  count: number
  groups: ReturnType<typeof byChat>
  chosen: string | undefined
  words: string
  onWords: (words: string) => void
  onChoose: (path: string) => void
}) {
  const { git, actions } = repo
  const nameOf = useChatName()
  // (a file looked for: what is done to all is done to those shown, and says so)
  const some = words.trim() !== '' && count > FEW
  const shown = some ? shownOf(repo, new Set(groups.flatMap(one => one.files.map(file => file.path)))) : repo
  const { changes } = shown
  return (
    <section className="scm-card" aria-label="Changed files">
      <Conflict repo={repo} />
      <div className="scm-card-head">
        <h2>{count ? many(count, 'changed file') : 'Changed files'}</h2>
        <TickAll repo={shown} some={some} />
        {changes.rest.length > 0 && (
          <Act
            className="icon-btn"
            label={some ? 'Throw away the shown' : 'Throw all away'}
            title={`Throw away ${some ? 'what is shown and' : 'all that is'} not ticked`}
            why={busyWhy(git)}
            working={actions.working}
            onClick={changes.discardAll}
          >
            <Trash size={16} />
          </Act>
        )}
      </div>
      {count > FEW && (
        <div className="scm-find">
          <MagnifyingGlass size={15} aria-hidden />
          <input
            className="input"
            type="search"
            aria-label="Find a file"
            placeholder="Find a file"
            value={words}
            onChange={event => onWords(event.target.value)}
          />
        </div>
      )}
      {groups.map(({ chat, agents, files }) => (
        <Group
          key={chat ?? ''}
          repo={repo}
          name={nameOf(chat)}
          agents={agents}
          files={files}
          chosen={chosen}
          onChoose={onChoose}
        />
      ))}
      {groups.length === 0 && (count ? <NoneNamed /> : <NothingChanged born={git.born} />)}
    </section>
  )
}

const NoneNamed = () => (
  <div className="scm-empty">
    <b>No file has this name</b>
  </div>
)

/** The files one chat's agents changed last - or that no agent is on record for -, ticked together. */
function Group({
  repo,
  name,
  agents,
  files,
  chosen,
  onChoose,
}: {
  repo: Repo
  name: string
  agents: string[]
  files: ChangedFile[]
  chosen: string | undefined
  onChoose: (path: string) => void
}) {
  const { actions } = repo
  const able = files.filter(one => !one.secret && one.tone !== 'conflict')
  const left = able.filter(one => one.tick !== 'true')
  const some = left.length > 0
  return (
    <section aria-label={name}>
      <div className="scm-group">
        <h3>{name}</h3>
        {agents.length > 0 && <small>{agents.map(titleOf).join(', ')}</small>}
        {able.length > 0 && (
          <Act
            label={`${some ? 'Tick' : 'Untick'} these: ${name}`}
            working={actions.working}
            onClick={() => (some ? actions.stage(left.map(one => one.path)) : actions.unstage(staged(able)))}
          >
            {some ? 'Tick these' : 'Untick these'}
          </Act>
        )}
      </div>
      <ul className="scm-files">
        {files.map(one => (
          <FileRow
            key={one.path}
            one={one}
            repo={repo}
            chosen={one.path === chosen}
            onOpen={() => onChoose(one.path)}
          />
        ))}
      </ul>
    </section>
  )
}

/** The chosen file: who changed it last on record, what can be done with it, and its lines. */
function FileCard({
  repo,
  one,
  order,
  onChoose,
}: {
  repo: Repo
  one: ChangedFile
  order: ChangedFile[]
  onChoose: (path: string) => void
}) {
  const [split, chooseSplit] = useSplit()
  const conflict = one.tone === 'conflict'
  const lines = !one.secret && !conflict
  // (a new or deleted file has one side only)
  const sides = lines && one.tone === 'changed'
  return (
    <section className="scm-card scm-lines-card" aria-label={one.path}>
      <header>
        <div className="scm-lines-title">
          <h2>{one.path}</h2>
          <Who one={one} />
        </div>
        {order.length > 1 && <Beside one={one} order={order} onChoose={onChoose} />}
        {sides && (
          <Act className="btn btn-small scm-split" onClick={chooseSplit}>
            {split ? 'One column' : 'Side by side'}
          </Act>
        )}
        {lines && <Explain repo={repo} path={one.path} />}
        <OpenFile one={one} />
        {!conflict && <ThrowAway repo={repo} one={one} />}
      </header>
      {one.secret && (
        <div className="scm-empty">
          <b>KOLONİ never shows a secret</b>
          <p>Leave it out of git: once committed, it stays in the history.</p>
        </div>
      )}
      {conflict && <Settle repo={repo} path={one.path} />}
      {lines && <Sides key={one.path} repo={repo} one={one} split={split && sides} />}
    </section>
  )
}

/** The whole file, in the Workspace; not a secret's, nor one that is deleted. */
function OpenFile({ one }: { one: ChangedFile }) {
  if (one.secret || one.tone === 'deleted') return null
  return (
    <Act
      title="The whole file, in the Workspace on the canvas"
      onClick={() => makeWay(() => useApp.getState().openFiles(keyOf(one.path)))}
    >
      Open file
    </Act>
  )
}

/** The file before and the next one, as the list has them. */
function Beside({
  one,
  order,
  onChoose,
}: {
  one: ChangedFile
  order: ChangedFile[]
  onChoose: (path: string) => void
}) {
  const at = order.findIndex(file => file.path === one.path)
  const [before, next] = [order[at - 1], order[at + 1]]
  return (
    <>
      <Act
        className="icon-btn"
        label="The file before"
        title={before?.path}
        why={before ? undefined : 'This is the first one.'}
        onClick={() => onChoose(before.path)}
      >
        <CaretLeft size={16} />
      </Act>
      <Act
        className="icon-btn"
        label="The next file"
        title={next?.path}
        why={next ? undefined : 'This is the last one.'}
        onClick={() => onChoose(next.path)}
      >
        <CaretRight size={16} />
      </Act>
    </>
  )
}

function Explain({ repo, path }: { repo: Repo; path: string }) {
  const text = `Explain the change in ${quotedNames([path])}: what it does, and what could go wrong with it.`
  return (
    <Act
      title={`Writes into the chat's message box, for you to send: “${text}”`}
      onClick={() => repo.actions.askChat(text)}
    >
      <ChatCircle size={14} aria-hidden />
      Explain it
    </Act>
  )
}

/** What is not ticked of it goes back to how it was - kept, to bring back, or asked about first where that cannot be. */
function ThrowAway({ repo: { git, actions }, one }: { repo: Repo; one: ChangedFile }) {
  return (
    <Act
      label={`Throw away ${one.path}`}
      why={one.tick === 'true' ? 'It is in the next commit: untick it first.' : busyWhy(git)}
      title={
        one.tick === 'mixed'
          ? 'What changed since it was ticked goes back; what is ticked stays'
          : 'The file goes back to how it was. KOLONİ keeps this, to bring back - or asks first'
      }
      working={actions.working}
      onClick={() => actions.discard([one.path])}
    >
      <Trash size={14} aria-hidden />
      Throw away
    </Act>
  )
}

/** Who changed it last, as KOLONİ has on record - not who wrote what is in it now - and the way to that chat. */
function Who({ one }: { one: ChangedFile }) {
  const chatName = useChatName()
  const by = one.by
  const known = useApp(s => s.conversations.some(chat => chat.id === by?.conversation_id))
  if (!by) return <p>No agent is on record for this change</p>
  return (
    <p title="The last agent KOLONİ has on record of changing this file - not who wrote every line of it">
      {titleOf(by.agent)}, {when(by.at)}, in “{chatName(by.conversation_id)}”.{' '}
      {known && (
        <button
          type="button"
          className="scm-link"
          onClick={() => makeWay(() => void useApp.getState().openConversation(by.conversation_id))}
        >
          Open chat
        </button>
      )}
    </p>
  )
}

/** The file's lines: what goes in the next commit and what does not, each under its own words where there are both. */
function Sides({ repo, one, split }: { repo: Repo; one: ChangedFile; split: boolean }) {
  const { projectId, stamp } = repo
  const sides: [string, string][] = [
    ...(one.tick === 'false' ? [] : [['staged', 'In the next commit'] as [string, string]]),
    ...(one.tick === 'true' ? [] : [['worktree', 'Not in the next commit yet'] as [string, string]]),
  ]
  return sides.map(([side, name]) => (
    // (Selected code here can be asked about, by its path and lines: slice 80)
    <div key={side} data-ask={one.path}>
      <h3 className="scm-side">{name}</h3>
      <FileDiff projectId={projectId} path={one.path} of={`side=${side}`} stamp={stamp} split={split} />
    </div>
  ))
}

/** A file both sides changed: settled in an editor, or by the Orchestrator - then said here, and it goes in the commit. */
function Settle({ repo, path }: { repo: Repo; path: string }) {
  return (
    <div className="scm-empty">
      <b>Both sides changed the same lines</b>
      <p>
        Git wrote both into the file, between lines that start with &lt;&lt;&lt;&lt;&lt;&lt;&lt; and
        &gt;&gt;&gt;&gt;&gt;&gt;&gt;. Keep what is right in your editor and take those lines out, or let the
        Orchestrator do it. Then say that it is settled.
      </p>
      <Act
        className="btn"
        label={`It is settled: ${path}`}
        working={repo.actions.working}
        title="git add"
        onClick={() => repo.actions.stage([path])}
      >
        It is settled
      </Act>
    </div>
  )
}
