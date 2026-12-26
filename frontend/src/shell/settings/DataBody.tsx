import type { Folders, Storage } from '../../api/types'
import { Backup } from '../Backup'
import { FoldersSection } from '../Folders'
import { KeptCopies } from '../KeptCopies'
import { OldBackups } from '../OldBackups'
import { PageLink } from '../PageLink'
import { nameOf } from '../sectionNames'
import { Title } from './Body'
import { SENTENCES } from './words'

/** Settings › Your data: the link, a backup, the old ones, the work kept for your word, and the places never opened. */
export function DataBody({
  storage,
  onStorage,
  shared,
  sharedError,
  secrets,
  onSecrets,
  open,
  onOpen,
}: {
  storage: Storage | null
  /** Something of it went: counted again. */
  onStorage: () => Promise<Storage | null>
  shared: Folders | null
  sharedError: string | null
  secrets: boolean
  onSecrets: (on: boolean) => void
  open: boolean
  onOpen: (open: boolean) => void
}) {
  return (
    <section aria-label={nameOf('data')}>
      <Title name={nameOf('data')}>{SENTENCES.data}</Title>
      <PageLink />
      <Backup secrets={secrets} onSecrets={onSecrets} />
      {storage && <OldBackups storage={storage} onChanged={onStorage} />}
      {storage && <KeptCopies storage={storage} onChanged={onStorage} />}
      <FoldersSection shared={shared} sharedError={sharedError} open={open} onOpen={onOpen} />
    </section>
  )
}
