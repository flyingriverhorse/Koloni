import { ArrowClockwise, FolderSimple, Plus } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { errorText } from '../api/client'
import type { Board, ConversationsDeleted, ListedConversation, Project } from '../api/types'
import { CELL } from '../ready/cells'
import { ProjectsChoice } from '../ready/ProjectsChoice'
import { type ReadyItem, inScope } from '../ready/ready'
import { waitingIn } from '../board/waiting'
import { Cell } from './Cell'
import { ChatComb } from './ChatComb'
import {
  type OnBoard,
  type SaidOf,
  isAway,
  lastAt,
  marksOf,
  nowSaid,
  placesOf,
  useHeld,
  useWidth,
  walkRows,
} from './chatsNow'
import { Days, Fold, Rows, type RowsProps } from './ChatRows'
import { type ChatStands, chatStands } from './chatStands'
import { useConfirm } from './Confirm'
import { GitHubIssue } from './GitHubIssue'
import { tabOf } from './openTabs'

interface Props {
  /** Every chat, of every folder and of none. */
  conversations: ListedConversation[]
  /** The folders, by which the chats are grouped. */
  projects?: Project[]
  currentId: string | null
  onOpen: (id: string) => void
  /** A new chat, in the open chat's folder. */
  onNew: () => void
  /** Put a conversation away (true), or bring it back; rejects with the server's reason. */
  onArchive: (id: string, archived: boolean) => Promise<void>
  /** Delete archived conversations for good; answers which were, and why the others were not. */
  onDelete?: (ids: string[]) => Promise<ConversationsDeleted>
  /** The project's Board as last read: how each conversation stands. */
  board?: Board | null
  /** Read the list again: by hand, as the page comes back into view, and every 30 s while it is shown. */
  onRefresh?: () => Promise<void>
  /** What waits for your word anywhere, as the Work page has it: each chat's own in its cell or on its row. */
  waiting?: ReadyItem[]
  /** The chats whose cards are read: what these do not list does not wait, whatever the Board still says. */
  readChats?: string[]
  /** The comb's way to the Work page. */
  onReady?: () => void
  /** A folder's Project page, from its heading: through this chat of it, opened first where it is not the open one.
   *  Its failure is said over the list. */
  onProjectPage?: (chatId: string) => Promise<void> | void
  /** The project shown (`scopeOf`): its chats only; null: every folder. */
  scope?: string | null
}

/** A chat made or changed elsewhere (another window, the To-do list) shows up without a click. */
function useRefreshing(onRefresh: (() => Promise<void>) | undefined, onError: (said: null) => void) {
  useEffect(() => {
    if (!onRefresh) return
    // (The page read the list as it opened.)
    let last = Date.now()
    let timer: ReturnType<typeof setInterval> | undefined
    const read = () => {
      if (document.visibilityState !== 'visible' || Date.now() - last < 5000) return
      last = Date.now()
      void onRefresh().then(
        () => onError(null),
        () => {},
      ) // (a failed one by itself waits for the next; the button says one)
    }
    // No timer while the page is hidden.
    const shown = () => {
      clearInterval(timer)
      timer = document.visibilityState === 'visible' ? setInterval(read, 30_000) : undefined
      read()
    }
    shown()
    window.addEventListener('focus', read)
    document.addEventListener('visibilitychange', shown)
    return () => {
      clearInterval(timer)
      window.removeEventListener('focus', read)
      document.removeEventListener('visibilitychange', shown)
    }
  }, [onRefresh, onError])
}

/** A chat the Board names and the list does not have, just made elsewhere: the list is read again, once for each. */
function useUnlisted(board: Board | null | undefined, listed: ListedConversation[], onRefresh?: () => Promise<void>) {
  const asked = useRef(new Set<string>())
  useEffect(() => {
    if (!board || !onRefresh) return
    const known = new Set(listed.map(c => c.id))
    const fresh = board.conversations.filter(
      c => !known.has(c.conversation_id) && !asked.current.has(c.conversation_id),
    )
    if (fresh.length === 0) return
    for (const c of fresh) asked.current.add(c.conversation_id)
    void onRefresh().catch(() => {}) // (the read by the clock is the next try)
  }, [board, listed, onRefresh])
}

const Alert = ({ said }: { said: string | null }) =>
  said && (
    <p role="alert" className="alert">
      {said}
    </p>
  )

/** Its own failed read is said with the list's other alerts, and gone once a read works; theirs are not touched. */
function RefreshButton({
  onRefresh,
  onError,
}: {
  onRefresh?: () => Promise<void>
  onError: (said: string | null) => void
}) {
  const [busy, setBusy] = useState(false)
  useRefreshing(onRefresh, onError)
  if (!onRefresh) return null
  async function now() {
    setBusy(true)
    try {
      await onRefresh()
      onError(null)
    } catch (err) {
      onError(`The conversations could not be read again: ${errorText(err)}`)
    } finally {
      setBusy(false)
    }
  }
  return (
    <button
      type="button"
      className="icon-btn"
      aria-label="Refresh conversations"
      title="Refresh conversations"
      aria-busy={busy}
      disabled={busy}
      onClick={() => void now()}
    >
      <ArrowClockwise size={14} className={busy ? 'spin' : undefined} aria-hidden />
    </button>
  )
}

/** Whether Work has what waits: a card, not a question in a message, nor work at its plan's limit. */
const onCards = (waiting: ReadyItem[], now: ListedConversation[], board: Board | null = null) =>
  waiting.length > 0 || now.some(c => waitingIn(board, c.id))

/** How each chat stands (`chatStands`), by its id: what of the waiting cards is its own, and its row on the Board. */
function saidOf(conversations: ListedConversation[], on: OnBoard, waiting: ReadyItem[], read: string[]): SaidOf {
  const mine = new Map<string, ReadyItem[]>()
  for (const item of waiting) {
    const id = item.state.conversation.id
    mine.set(id, [...(mine.get(id) ?? []), item])
  }
  return new Map(
    conversations.map(c => [c.id, chatStands(on.get(c.id), mine.get(c.id) ?? [], c.backlog_task, read.includes(c.id))]),
  )
}

type Show = 'all' | ChatStands

/** The filter's words, of one chat and of more: they say what the cells mean, too. */
const SHOW: [stands: ChatStands, one: string, many: string][] = [
  ['yours', 'waits for you', 'wait for you'],
  ['running', 'at work', 'at work'],
  ['stuck', 'stuck', 'stuck'],
  ['done', 'done', 'done'],
  ['queued', 'idle', 'idle'],
]

/** The chats by how they stand: a number and a cell each, pressed to see those alone; pressed again, all. */
function Filter({
  show,
  onShow,
  many,
}: {
  show: Show
  onShow: (show: Show) => void
  many: (stands: ChatStands) => number
}) {
  return (
    <div className="conv-filter" role="group" aria-label="Show">
      <button type="button" className="conv-chip" aria-pressed={show === 'all'} onClick={() => onShow('all')}>
        All
      </button>
      {/* (The one pressed stays, at 0 too: it is what hides the others.) */}
      {SHOW.filter(([stands]) => show === stands || many(stands) > 0).map(([stands, one, more]) => (
        <button
          key={stands}
          type="button"
          className="conv-chip"
          aria-pressed={show === stands}
          onClick={() => onShow(show === stands ? 'all' : stands)}
        >
          <Cell {...CELL[stands]} label={one} hidden />
          {many(stands)} {many(stands) === 1 ? one : more}
        </button>
      ))}
    </div>
  )
}

/** Why the list under the comb is empty. */
function noneSaid(inComb: number, searched: boolean, filtered: boolean, scoped: boolean): string {
  if (inComb > 0) return inComb === 1 ? 'It is in the comb above.' : 'They are all in the comb above.'
  if (!searched) return 'None now.'
  if (filtered) return 'None of them has that in its name.'
  // (Scoped, another folder may hold it.)
  return scoped
    ? 'No chat of this project has that in its name. All projects looks in every folder.'
    : 'No chat has that in its name.'
}

/** What is done with several chats at once: those ticked are archived, or - archived ones only - brought back, or deleted
 *  after a yes. */
function Picking({
  visible,
  picked,
  onPicked,
  onArchive,
  onDelete,
  onRefused,
}: {
  /** The chats whose rows are on screen: a tick acts only while its row is (B-395). */
  visible: ListedConversation[]
  picked: string[]
  onPicked: (change: (was: string[]) => string[]) => void
  onArchive: (c: ListedConversation, away: boolean) => Promise<void>
  onDelete?: (ids: string[]) => Promise<ConversationsDeleted>
  onRefused: (said: string | null) => void
}) {
  const chosen = visible.filter(c => picked.includes(c.id))
  const toArchive = chosen.filter(c => !c.archived_at)
  const toDelete = chosen.filter(c => c.archived_at)
  async function archive(chats: ListedConversation[], away: boolean) {
    for (const c of chats) await onArchive(c, away)
    onPicked(() => [])
  }
  const confirm = useConfirm()
  function deleteChosen() {
    const n = toDelete.length
    const ids = toDelete.map(c => c.id)
    // (Not "for good": backups and a CLI's own transcripts may still hold copies.)
    const asked = `Delete ${n} archived ${n === 1 ? 'chat' : 'chats'} from KOLONİ? This cannot be undone in KOLONİ.`
    const more =
      'Their messages, their agents’ work and what they spent on Usage go too; the project’s files and git are not touched.'
    confirm.ask(`${asked} ${more}`, 'Delete', () => void deleteNow(ids), 'Cancel')
  }
  async function deleteNow(ids: string[]) {
    onRefused(null)
    try {
      const told = await onDelete!(ids)
      onPicked(was => was.filter(id => !told.deleted.includes(id)))
      if (told.refused.length)
        onRefused(told.refused.map(one => `${one.title ?? 'A chat'} was not deleted: ${one.why}`).join('; '))
    } catch (err) {
      onRefused(`Nothing was deleted: ${errorText(err)}`)
    }
  }
  return (
    <>
      <div className="conv-bulk">
        <label className="conv-bulk-all">
          <input
            type="checkbox"
            aria-label="Select all shown"
            checked={visible.length > 0 && visible.every(c => picked.includes(c.id))}
            onChange={e => onPicked(() => (e.target.checked ? visible.map(c => c.id) : []))}
          />
          Select all
        </label>
        <button
          type="button"
          className="btn btn-small"
          disabled={toArchive.length === 0}
          onClick={() => void archive(toArchive, true)}
        >
          Archive selected ({toArchive.length})
        </button>
        <button
          type="button"
          className="btn btn-small"
          disabled={toDelete.length === 0}
          onClick={() => void archive(toDelete, false)}
        >
          Unarchive selected ({toDelete.length})
        </button>
        {onDelete && (
          <>
            <button type="button" className="btn btn-small" disabled={toDelete.length === 0} onClick={deleteChosen}>
              Delete selected ({toDelete.length})
            </button>
            <span className="muted">Only archived chats can be deleted.</span>
          </>
        )}
      </div>
      {confirm.shown()}
    </>
  )
}

/** The key of the archived chats' fold, beside the folders' (`tabOf`). */
const ARCHIVED = 'archived'

export function ConversationList({
  conversations: every,
  projects = [],
  currentId,
  onOpen,
  onNew,
  onArchive,
  onDelete,
  board,
  onRefresh,
  waiting: waitingEverywhere = [],
  readChats = [],
  onReady,
  onProjectPage,
  scope = null,
}: Props) {
  // The project's chats, once, for everything below.
  const conversations = every.filter(c => inScope(c.project_id, scope))
  const waiting = waitingEverywhere.filter(item => inScope(item.state.conversation.project_id, scope))
  const [by, setBy] = useState<'date' | 'name'>('date')
  const [show, setShow] = useState<Show>('all')
  const [query, setQuery] = useState('')
  const [refused, setRefused] = useState<string | null>(null)
  const [stale, setStale] = useState<string | null>(null)
  // The rows ticked (slice 76); null: none is being selected.
  const [picked, setPicked] = useState<string[] | null>(null)
  const list = useRef<HTMLDivElement>(null)

  const on: OnBoard = new Map(board?.conversations.map(c => [c.conversation_id, c]))
  const said = saidOf(conversations, on, waiting, readChats)
  const stands = (c: ListedConversation) => said.get(c.id)?.[0]
  const away = (c: ListedConversation) => isAway(c, stands(c))
  const at = (c: ListedConversation) => lastAt(c, on)
  const words = query.trim().toLowerCase()
  const finding = words !== '' || show !== 'all'
  const named = (c: ListedConversation) => c.title.toLowerCase().includes(words)
  const hit = (c: ListedConversation) => (show === 'all' || stands(c) === show) && named(c)
  useUnlisted(board, every, onRefresh)

  const { box, width } = useWidth(1120)
  const { held, hold } = useHeld()
  const asked = { hit, by, held, selecting: picked !== null }
  const { now, comb, cells, more, waits, kept, archived } = placesOf(conversations, said, on, width, asked)

  // Each folder's chats under its name (slice 86a): the open tab's folder first and open, the others closed (86e) - the
  // one used last first, the chats with no folder last; with no chat open, all of them open.
  const keyOf = (c: ListedConversation) => tabOf(c.project_id)
  const current = conversations.find(c => c.id === currentId)
  const here = current ? keyOf(current) : null
  const nameOf = (key: string) =>
    key === 'none' ? 'No folder' : (projects.find(p => p.id === key)?.name ?? 'A folder')
  /** The folder's chat used last: an archived one only where it has no other. */
  const lastOf = (key: string) =>
    conversations
      .filter(c => keyOf(c) === key)
      .sort((a, b) => Number(away(a)) - Number(away(b)) || at(b) - at(a))
      .at(0)
  // (Nothing looked for: each folder has its heading, and there its Project page, also where none of its chats is under it.)
  const folders = [...new Set((finding ? kept : conversations).map(keyOf))].sort(
    (a, b) =>
      Number(b === here) - Number(a === here) ||
      Number(a === 'none') - Number(b === 'none') ||
      at(lastOf(b)!) - at(lastOf(a)!),
  )
  // What was opened or closed by hand; while something is looked for, everything is open at first, and what is closed
  // then is not closed after, nor in the next search.
  const [folds, setFolds] = useState<Record<string, boolean>>({})
  const foldOf = (key: string) => (finding ? `find:${show}:${words}:${key}` : key)
  const spilled = new Set(more.map(keyOf))
  const isOpen = (key: string) =>
    folds[foldOf(key)] ?? (finding || (key !== ARCHIVED && (here === null || key === here || spilled.has(key))))
  const toggle = (key: string) => setFolds(was => ({ ...was, [foldOf(key)]: !isOpen(key) }))
  // B-395: the rows on screen - not those under a closed folder.
  const visible = [
    ...waits,
    ...kept.filter(c => scope !== null || isOpen(keyOf(c))),
    ...archived.filter(() => isOpen(ARCHIVED)),
  ]

  async function projectPage(id: string, name: string) {
    setRefused(null)
    try {
      await onProjectPage?.(id)
    } catch (err) {
      setRefused(`${name}’s Project page could not be opened: ${errorText(err)}`)
    }
  }

  async function archive(c: ListedConversation, away: boolean) {
    setRefused(null)
    try {
      await onArchive(c.id, away)
    } catch (err) {
      setRefused(`${c.title} could not be ${away ? 'archived' : 'brought back'}: ${errorText(err)}`)
    }
  }

  /** A folder's Project page is the open chat's project's: reached through the open chat where it is of that folder,
   *  else through the folder's last one. */
  const pageButton = (key: string) => {
    const through = key === here ? current : lastOf(key)
    if (key === 'none' || !onProjectPage || !through) return null
    const page = `Project page of ${nameOf(key)}`
    return (
      <button
        type="button"
        className="link-btn conv-folder-page"
        aria-label={page}
        title={key === here ? page : `Opens ${nameOf(key)}’s last chat and its Project page`}
        onClick={() => void projectPage(through.id, nameOf(key))}
      >
        Project page
      </button>
    )
  }

  const folderOf = scope === null ? (c: ListedConversation) => nameOf(keyOf(c)) : undefined
  const onPicked = (change: (was: string[]) => string[]) => setPicked(was => was && change(was))
  const rows: RowsProps = {
    said,
    lastAt: at,
    currentId,
    onOpen,
    onArchive: (c, away) => void archive(c, away),
    picked,
    onPick: (id, ticked) => onPicked(was => (ticked ? [...was, id] : was.filter(one => one !== id))),
  }
  const grouped = (chats: ListedConversation[], level: 3 | 4) =>
    by === 'name' ? <Rows list={chats} {...rows} /> : <Days list={chats} level={level} {...rows} />

  function toMore() {
    setShow('all')
    setQuery('')
    list.current?.scrollIntoView?.({ block: 'start' })
    list.current?.focus({ preventScroll: true })
  }

  function select() {
    setPicked(picked ? null : [])
    // (Only archived chats can be deleted: their rows are there to tick.)
    if (!picked) setFolds(was => ({ ...was, [ARCHIVED]: true }))
  }

  /** Under the comb: the filter, what is done with several, and every chat that has no cell. */
  const otherChats = () => (
    <div ref={list} className="conv-main" tabIndex={-1} role="group" aria-label="The other chats" onKeyDown={walkRows}>
      <div className="conv-bar">
        <Filter
          show={show}
          onShow={setShow}
          many={as => conversations.filter(c => stands(c) === as && !away(c) && named(c)).length}
        />
        <select
          className="input"
          aria-label="Sort by"
          value={by}
          onChange={e => setBy(e.target.value as 'date' | 'name')}
        >
          <option value="date">Last activity</option>
          <option value="name">Name</option>
        </select>
        {scope !== null && pageButton(scope)}
        <button type="button" className="link-btn" onClick={select}>
          {picked ? 'Cancel' : 'Select'}
        </button>
      </div>
      {picked && (
        <Picking
          visible={visible}
          picked={picked}
          onPicked={onPicked}
          onArchive={archive}
          onDelete={onDelete}
          onRefused={setRefused}
        />
      )}
      {waits.length + kept.length + archived.length === 0 && (finding || scope !== null) && (
        <p className="muted">
          {noneSaid(cells.filter(c => c && hit(c)).length, words !== '', show !== 'all', scope !== null)}
        </p>
      )}
      {waits.length > 0 && (
        <section aria-labelledby="conv-waits">
          <h3 id="conv-waits" className="conv-day">
            Waiting for you
          </h3>
          <Rows list={waits} {...rows} folderOf={folderOf} />
        </section>
      )}
      {scope !== null
        ? grouped(kept, 3)
        : folders.map(key => {
            const chats = kept.filter(c => keyOf(c) === key)
            return (
              <Fold
                key={key}
                name={nameOf(key)}
                icon={key !== 'none' && <FolderSimple size={14} weight="fill" className="folder-icon" aria-hidden />}
                size={chats.length}
                open={isOpen(key)}
                onToggle={() => toggle(key)}
                aside={pageButton(key)}
              >
                {chats.length > 0 ? grouped(chats, 4) : <p className="muted">Its chats are above, or archived.</p>}
              </Fold>
            )
          })}
      {archived.length > 0 && (
        <Fold name="Archived" size={archived.length} open={isOpen(ARCHIVED)} onToggle={() => toggle(ARCHIVED)}>
          <Rows list={archived} archived {...rows} />
        </Fold>
      )}
    </div>
  )

  const newIn = here ?? scope ?? 'none'
  const sentence =
    conversations.length === 0
      ? `No chats ${scope === null ? '' : 'in this project '}yet. Start the first one.`
      : nowSaid(now, said, !!board)
  const about = (c: ListedConversation) => {
    const [as, lead, rest] = said.get(c.id) ?? ['queued', '', '']
    const line = [as === 'running' && lead !== 'At work' ? `At work: ${lead}` : lead, rest].filter(Boolean).join(' · ')
    return [line, ...marksOf(c, as).map(([words]) => words)].join(', ')
  }

  return (
    <div className="conv-page">
      <div className="conv-head conv-head-chats">
        <h2>Chats</h2>
        <RefreshButton onRefresh={onRefresh} onError={setStale} />
        <div className="conv-toolbar">
          <input
            type="search"
            className="input"
            aria-label="Search conversations"
            placeholder="Search by name"
            value={query}
            onChange={e => setQuery(e.target.value)}
          />
          <ProjectsChoice />
          <GitHubIssue onStarted={onOpen} />
          <button type="button" className="btn btn-primary" title="A new chat in this chat’s folder" onClick={onNew}>
            <Plus size={14} />
            New chat
          </button>
        </div>
      </div>
      <Alert said={refused} />
      <Alert said={stale} />
      <ChatComb
        cells={cells}
        more={more.length}
        comb={comb}
        held={held}
        onHold={(what, as) => board && hold(what, as)}
        box={box}
        said={said}
        sentence={sentence}
        about={about}
        folderOf={folderOf}
        newIn={newIn === 'none' ? 'no folder' : nameOf(newIn)}
        hit={hit}
        currentId={currentId}
        onOpen={onOpen}
        onNew={onNew}
        onMore={toMore}
        onWork={onCards(waiting, now, board) ? onReady : undefined}
      />
      {conversations.length > 0 && otherChats()}
    </div>
  )
}
