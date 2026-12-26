import { type KeyboardEvent, type PointerEvent, type ReactNode, type RefObject, useState } from 'react'
import type { ListedConversation } from '../api/types'
import type { Held, SaidOf } from './chatsNow'
import type { ChatStands } from './chatStands'
import { type CombPlaces, cellAt, hexagon } from './combPlaces'

/** The empty comb behind the cells, one past each edge, and the dashed one of "New chat". */
function Wall({ comb, filled }: { comb: CombPlaces; filled: number }) {
  const places = []
  for (let row = -1; row <= comb.rows; row++)
    for (let column = -2; column <= comb.per + 1; column++) {
      const inside = row >= 0 && row < comb.rows && column >= 0 && column < comb.per
      const nth = inside ? column * comb.rows + row : filled
      if (nth < filled - 1) continue
      const { x, y } = comb.at(row, column)
      const own = nth === filled - 1 ? 'chat-comb-new' : 'chat-comb-wax'
      places.push(<polygon key={`${row}:${column}`} className={own} points={hexagon(x, y, comb.r - 4)} />)
    }
  return (
    <svg className="chat-comb-wall" aria-hidden>
      {places}
    </svg>
  )
}

interface Props {
  /** The chat of each cell, what needs you most first; undefined: gone since the comb is held. */
  cells: (ListedConversation | undefined)[]
  /** How many of now's chats have no cell. */
  more: number
  comb: CombPlaces
  /** The comb as it stood when the pointer or the focus came in: it stands still while they are. */
  held: Held | null
  onHold: (what: 'pointer' | 'focus', as: Held | null) => void
  /** The comb's own width is measured on it. */
  box: RefObject<HTMLDivElement | null>
  said: SaidOf
  /** One sentence that counts them. */
  sentence: string
  /** What a cell says of a chat besides its name, whole: its accessible name's and its title's. */
  about: (c: ListedConversation) => string
  /** Its folder, where every project is shown. */
  folderOf?: (c: ListedConversation) => string
  /** The folder a new chat is in. */
  newIn: string
  /** Those a filter or the search leaves out are dimmed. */
  hit: (c: ListedConversation) => boolean
  currentId: string | null
  onOpen: (id: string) => void
  onNew: () => void
  /** To the chats that have no cell, in the list. */
  onMore: () => void
  /** The way to the Work page, where something waits. */
  onWork?: () => void
}

/**
 * The Chats page's comb: a cell for each chat that matters now - it waits for you, is at work, got stuck or was done
 * while you were away - and one for a new chat. A press opens the chat; what waits is answered on the Work page. The
 * comb is one stop of the Tab key, its cells reached by the arrows. While the pointer or the focus is in it, no cell moves.
 */
export function ChatComb({ cells, more, comb, held, onHold, box, said, folderOf, currentId, ...props }: Props) {
  const [at, setAt] = useState(0)
  const total = cells.length + (comb.more ? 2 : 1)
  const stop = Math.min(at, total - 1)
  const onKey = (event: KeyboardEvent<HTMLButtonElement>, index: number) => {
    const to = cellAt(event.key, index, total, comb.rows)
    if (to === null) return
    event.preventDefault()
    event.currentTarget.parentElement?.querySelector<HTMLButtonElement>(`[data-at="${to}"]`)?.focus()
  }
  /** As it stands, for `onHold`; `on`: the comb. */
  const standing = (on: HTMLElement): Held => ({
    ids: cells.flatMap(c => (c ? [c.id] : [])),
    comb,
    head: on.querySelector('header')!.getBoundingClientRect().height,
  })
  // (A finger does not rest on a cell, and tells of no leaving: it holds nothing.)
  const onPointer = (event: PointerEvent<HTMLElement>) => {
    if (event.pointerType !== 'touch') onHold('pointer', held ?? standing(event.currentTarget))
  }
  const cell = (
    index: number,
    stands: ChatStands | 'more' | 'new',
    inside: ReactNode,
    onClick: () => void,
    chat?: ListedConversation,
  ) => {
    const { x, y } = comb.at(index % comb.rows, Math.floor(index / comb.rows))
    const wide = comb.r * Math.sqrt(3)
    const label = chat && `${chat.title}. ${[props.about(chat), folderOf?.(chat)].filter(Boolean).join(', ')}`
    return (
      <button
        key={chat?.id ?? stands}
        type="button"
        data-at={index}
        className={`chat-cell chat-cell-${stands}${chat && !props.hit(chat) ? ' chat-cell-off' : ''}`}
        style={{ left: x - wide / 2, top: y - comb.r, width: wide, height: 2 * comb.r }}
        aria-label={stands === 'new' ? `New chat in ${props.newIn}` : label}
        title={label}
        aria-current={chat && chat.id === currentId ? 'true' : undefined}
        tabIndex={index === stop ? 0 : -1}
        onFocus={() => setAt(index)}
        onKeyDown={event => onKey(event, index)}
        onClick={onClick}
      >
        <span className="chat-cell-in">{inside}</span>
      </button>
    )
  }
  const chatCell = (c: ListedConversation, index: number) => {
    // (One that left the comb while it is held may have nothing said of it.)
    const [stands, , , word] = said.get(c.id) ?? ['queued', '', '', '']
    const small = [c.id === currentId && 'open now', folderOf?.(c)].filter(Boolean).join(', ')
    return cell(
      index,
      stands,
      <>
        <b>{c.title}</b>
        <span className="chat-cell-word">{word}</span>
        {small && <small>{small}</small>}
      </>,
      () => props.onOpen(c.id),
      c,
    )
  }
  return (
    <section
      className="chat-comb"
      aria-label="Now"
      onPointerEnter={onPointer}
      onPointerMove={onPointer}
      onPointerLeave={() => onHold('pointer', null)}
      onFocus={event => {
        // (The keyboard's: a tap leaves the focus on what it touched.)
        if (event.target.matches(':focus-visible')) onHold('focus', held ?? standing(event.currentTarget))
      }}
      onBlur={event => {
        if (!event.currentTarget.contains(event.relatedTarget)) onHold('focus', null)
      }}
    >
      <header
        style={held ? { height: held.head, overflow: 'hidden' } : undefined}
        title={held ? props.sentence : undefined}
      >
        <h3>{props.sentence}</h3>
        {props.onWork && (
          <button type="button" className="link-btn" onClick={props.onWork}>
            Go to Work
          </button>
        )}
      </header>
      <div ref={box} className="chat-comb-cells" style={{ height: comb.height }}>
        <Wall comb={comb} filled={total} />
        {cells.map((c, index) => c && chatCell(c, index))}
        {comb.more &&
          cell(
            cells.length,
            'more',
            <>
              <b>{more} more</b> <span className="chat-cell-word">in the list below</span>
            </>,
            props.onMore,
          )}
        {cell(
          total - 1,
          'new',
          <>
            <b>New chat</b>
            {folderOf && <small>in {props.newIn}</small>}
          </>,
          props.onNew,
        )}
      </div>
    </section>
  )
}
