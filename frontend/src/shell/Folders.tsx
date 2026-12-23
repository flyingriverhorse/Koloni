import type { Folders } from '../api/types'
import { GUIDE } from './guide'
import { Hint } from './Hint'

export type Access = 'read' | 'write'
export interface FolderRow {
  path: string
  access: Access
}

/** A list's rows from its two lists as the server keeps them; and back. */
export const rowsOf = (write: string[], read: string[]): FolderRow[] => [
  ...write.map(path => ({ path, access: 'write' as const })),
  ...read.map(path => ({ path, access: 'read' as const })),
]
export const listsOf = (rows: FolderRow[]) => ({
  also_in: rows.filter(r => r.access === 'write').map(r => r.path),
  read_in: rows.filter(r => r.access === 'read').map(r => r.path),
})

/** A path as it is compared: any case, either slash, no slash at its end. */
const plain = (path: string) => path.toLowerCase().replaceAll('\\', '/').replace(/\/+$/, '')
export const holds = (folder: string, path: string) =>
  plain(path) === plain(folder) || plain(path).startsWith(`${plain(folder)}/`)

export const WIDE = 'Every project under it becomes writable by agents. Read is enough to look things up.'
// (A CLI is given no folder that holds a place never opened: `_add_dirs`.)
export const HOLDS = 'KOLONİ’s tools only: it holds KOLONİ’s own folder, which stays closed'

interface Props {
  /** The places never opened as the server says them; null while they are read, or when they could not be. */
  shared: Folders | null
  /** Why they could not be read, if they could not. */
  sharedError: string | null
}

/** What a CLI is given of the folders a chat may also use (`_add_dirs`): said where those folders are set. */
export const GIVEN =
  'A CLI run as a session uses these with KOLONİ’s tools, as set here. Run Native, it is told of them, and its own check, not KOLONİ, holds it to them: Claude Code is handed the read and write ones, Codex and agy too at Full auto, Copilot none; no CLI is handed a folder to Read, nor any folder on a branch of its own. At Full access nothing holds a Native CLI to them.'

/** Settings › Your data: the places KOLONİ's own file tools never open at Full auto, in every project. */
export function FoldersSection({ shared, sharedError }: Props) {
  return (
    <>
      {sharedError && (
        <div role="alert" className="alert">
          The places never opened could not be read: {sharedError}
        </div>
      )}
      {shared && (
        <>
          <h3 className="kicker">Always blocked</h3>
          <details className="more">
            <summary>
              {shared.never.length} places KOLONİ’s own file tools never open at Full auto: where your secrets are kept
              and KOLONİ itself; a file step in the system’s folders goes to its judge
            </summary>
            <ul className="folder-rows folder-never" aria-label="Always blocked">
              {shared.never.map(place => (
                <li key={place.path} className="muted">
                  <span className="mono">{place.path}</span> - {place.why}
                </li>
              ))}
            </ul>
          </details>
          <span className="choice-note">
            Nor any folder that holds one of them, your home folder or a drive’s root.{' '}
            <Hint doc={GUIDE.neverOpened}>
              A folder that holds KOLONİ (the Desktop, say) can still be listed: KOLONİ stays closed in it, and only
              KOLONİ’s own tools work there - no CLI is given the folder. At Full auto KOLONİ’s file tools never open a
              secret (.env, keys, credentials) outside the project; one inside it goes to Full auto’s judge, each time -
              no card. At Full access only KOLONİ’s own places, shares, devices and the running system’s folders stay
              closed. A script that does not name a secret is not seen, and a CLI run Native goes by its own check, not
              by this list. The list is KOLONİ’s own and cannot be changed here.
            </Hint>
          </span>
        </>
      )}
    </>
  )
}
