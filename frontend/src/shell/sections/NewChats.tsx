import { X } from '@phosphor-icons/react'
import { useState } from 'react'
import type { Project } from '../../api/types'
import { type FolderRow, GIVEN, listsOf, rowsOf } from '../Folders'
import { fromOf, part, Row } from './part'

const same = (a: FolderRow[], b: FolderRow[]) =>
  a.length === b.length && a.every((row, at) => row.path === b[at].path && row.access === b[at].access)

/**
 * The Project page › New chats here start with (0.1.11; This project's How agents work before): the other folders a
 * new chat of it starts with. A chat sets its own folders; "Keep for this project" there puts them here too - while the page is open: what is shown follows them where it was
 * not changed here, so that the page's one Save does not send the lists it had before back.
 */
export function useNewChats(project: Project) {
  const kept = rowsOf(project.also_in, project.read_in)
  const [folders, setFolders] = useFollowed(kept, same)
  const patch = {
    ...(!same(folders, kept) && listsOf(folders)),
  }
  return part(
    patch,
    true,
    <>
      <p className="choice-note">A new chat of this project starts with these; each chat then sets its own.</p>
      <Row label="Other folders" from={fromOf(folders, kept, [])}>
        {folders.length === 0 && <span className="muted">None.</span>}
        <ul className="folder-rows" aria-label="New chats’ other folders">
          {folders.map(row => (
            <li key={row.path}>
              <span className="mono">{row.path}</span>{' '}
              <span className="muted">{row.access === 'read' ? 'read only' : 'read and write'}</span>
              <button
                type="button"
                className="icon-btn"
                aria-label={`Remove ${row.path} from new chats`}
                onClick={() => setFolders(folders.filter(one => one !== row))}
              >
                <X size={12} />
              </button>
            </li>
          ))}
        </ul>
        <span className="choice-note">
          A folder is added from the project’s tab, in a chat: “Keep for this project”. {GIVEN}
        </span>
      </Row>
    </>,
  )
}

/** A value typed over what is saved: while it is not changed here it follows what is saved, changed elsewhere (a chat's
 *  "Keep for this project"); changed here, it stays as typed - marked, as any change not saved. */
function useFollowed<T>(saved: T, equal: (a: T, b: T) => boolean) {
  const [value, setValue] = useState(saved)
  const [seen, setSeen] = useState(saved)
  if (!equal(seen, saved)) {
    setSeen(saved)
    if (equal(value, seen)) setValue(saved)
  }
  return [value, setValue] as const
}
