import { CaretDown, CaretRight, ListChecks } from '@phosphor-icons/react'
import { type ReactNode, useId } from 'react'
import type { ListedConversation } from '../api/types'
import { count } from '../board/columns'
import { CELL } from '../ready/cells'
import { Cell } from './Cell'
import { type SaidOf, dayOf, marksOf } from './chatsNow'
import { CHAT_WORD } from './chatStands'

function when(at: number): string {
  return new Date(at).toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/** What every row of the list needs. */
export interface RowsProps {
  said: SaidOf
  lastAt: (c: ListedConversation) => number
  currentId: string | null
  onOpen: (id: string) => void
  onArchive: (c: ListedConversation, away: boolean) => void
  /** Those ticked, while chats are selected; null: no boxes. */
  picked: string[] | null
  onPick: (id: string, picked: boolean) => void
  /** Its folder, on a row that does not stand under it. */
  folderOf?: (c: ListedConversation) => string
}

/** A chat's row: its cell, its name and marks, one line of how it stands, when; Archive over its end. */
function Row({ c, archived, ...props }: RowsProps & { c: ListedConversation; archived: boolean }) {
  const said = props.said.get(c.id)
  const marks = marksOf(c, said?.[0]).filter(([words]) => !archived || words !== 'archived')
  return (
    <li className="conv-item">
      {props.picked && (
        <input
          type="checkbox"
          aria-label={`Select ${c.title}`}
          checked={props.picked.includes(c.id)}
          onChange={e => props.onPick(c.id, e.target.checked)}
        />
      )}
      {/* (Beside its button, not in it: the button is named by the chat's name. A blank where the Board has no row of it.) */}
      {said ? <Cell {...CELL[said[0]]} label={CHAT_WORD[said[0]]} /> : <span className="conv-cell-none" aria-hidden />}
      <button
        type="button"
        className="conv-row"
        aria-current={c.id === props.currentId ? 'true' : undefined}
        onClick={() => props.onOpen(c.id)}
      >
        <span className="conv-row-main">
          <span className="conv-row-name">
            <span className="conv-row-title" title={c.title}>
              {c.backlog_task && (
                <>
                  <span
                    className="muted conv-row-todo"
                    role="img"
                    aria-label="From the to-do list"
                    title="From the to-do list"
                  >
                    <ListChecks size={14} aria-hidden />
                  </span>{' '}
                </>
              )}
              {c.title}
            </span>{' '}
            {marks.map(([words, tone]) => (
              <span key={words} className={`tag ${tone}`}>
                {words}
              </span>
            ))}
          </span>{' '}
          {said && (
            <span className="conv-row-said">
              <span className={`conv-is-${said[0]}`}>{said[1]}</span>
              {said[2] && ` · ${said[2]}`}
              {props.folderOf && ` · ${props.folderOf(c)}`}
            </span>
          )}
        </span>
        <span className="muted conv-row-when">{when(props.lastAt(c))}</span>
      </button>
      {!props.picked && (
        <button
          type="button"
          className="btn btn-small conv-row-away"
          aria-label={`${c.archived_at ? 'Unarchive' : 'Archive'} ${c.title}`}
          onClick={() => props.onArchive(c, !c.archived_at)}
        >
          {c.archived_at ? 'Unarchive' : 'Archive'}
        </button>
      )}
    </li>
  )
}

export const Rows = ({
  list,
  archived = false,
  ...props
}: RowsProps & { list: ListedConversation[]; archived?: boolean }) => (
  <ul className="conv-list">
    {list.map(c => (
      <Row key={c.id} c={c} archived={archived} {...props} />
    ))}
  </ul>
)

/** The chats under Today, Last 7 days and Older; `level`: the headings', under a folder's or not. */
export function Days({ list, level, ...props }: RowsProps & { list: ListedConversation[]; level: 3 | 4 }) {
  const id = useId()
  const Heading = `h${level}` as const
  return (['Today', 'Last 7 days', 'Older'] as const).map((day, at) => {
    const under = list.filter(c => dayOf(props.lastAt(c)) === day)
    return (
      under.length > 0 && (
        <section key={day} aria-labelledby={`${id}-${at}`}>
          <Heading id={`${id}-${at}`} className="conv-day">
            {day}
          </Heading>
          <Rows list={under} {...props} />
        </section>
      )
    )
  })
}

/** A part of the list that opens and closes: a folder's chats, or those archived. `aside`: at its heading's end. */
export function Fold({
  name,
  icon,
  size,
  open,
  onToggle,
  aside,
  children,
}: {
  name: string
  icon?: ReactNode
  size: number
  open: boolean
  onToggle: () => void
  aside?: ReactNode
  children: ReactNode
}) {
  const id = useId()
  return (
    <section aria-labelledby={id}>
      {/* (What is at its end stands beside the heading, not in it: the heading reads as the name and the count.) */}
      <div className="conv-folder-row">
        <h3 className="conv-folder">
          <button type="button" id={id} className="conv-folder-button" aria-expanded={open} onClick={onToggle}>
            {open ? <CaretDown size={12} aria-hidden /> : <CaretRight size={12} aria-hidden />}
            {icon}
            {name}
          </button>{' '}
          {size > 0 && <span className="muted conv-folder-count">{count(size, 'chat')}</span>}
        </h3>
        {aside}
      </div>
      {open && children}
    </section>
  )
}
