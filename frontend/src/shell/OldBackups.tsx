import { useRef, useState } from 'react'
import { api, errorText } from '../api/client'
import type { BackupsDeleted, OldBackupsOut, Storage } from '../api/types'
import { when } from '../canvas/turns'
import { useConfirm } from './Confirm'
import { useSaid } from './useSaid'

/** The day too where that is today, which `when` leaves out. */
const made = (iso: string) =>
  `${new Date(iso).toDateString() === new Date().toDateString() ? 'today, ' : ''}${when(iso)}`
const mb = (size: number) => `${size.toLocaleString('en')} MB`
/** The one that stays, by its size and time: the newest is not always the one that holds the most. */
const stays = (old: OldBackupsOut) => `The newest (${mb(old.kept_mb)}), made ${made(old.kept_at)}, stays.`
const less = (old: OldBackupsOut) =>
  old.kept_mb * 2 < old.largest_mb
    ? ` It is much smaller than the largest one that goes (${mb(old.largest_mb)}): it may hold less.`
    : ''
const backups = (count: number) => (count === 1 ? '1 old backup' : `${count} old backups`)

/** How it went, in words; null: the list is another one now, and is asked about again. */
function wentHow({ refused, deleted = 0, left = 0 }: BackupsDeleted, keptAt: string) {
  if (refused === 'not_sound')
    return `Nothing was deleted: the newest backup, made ${made(keptAt)}, is damaged, not KOLONİ’s, or made by a newer KOLONİ than this one, so the older ones stay.`
  if (refused) return null
  if (left)
    return `${backups(deleted)} deleted. ${left} could not be deleted: another program has ${left === 1 ? 'it' : 'them'} open, or KOLONİ may not delete ${left === 1 ? 'it' : 'them'}.`
  return `${backups(deleted)} deleted. The newest, made ${made(keptAt)}, stays.`
}

/**
 * Settings › Your data: the backups KOLONİ made of its own database, all but the newest deleted for good. Asked
 * once, with the numbers the server told; it deletes that very list (`mark`) or nothing.
 */
export function OldBackups({ storage, onChanged }: { storage: Storage; onChanged: () => Promise<Storage | null> }) {
  const confirm = useConfirm()
  const button = useRef<HTMLButtonElement>(null)
  const [busy, setBusy] = useState(false)
  const { say, shown } = useSaid()
  const old = storage.old_backups

  function ask(those: OldBackupsOut, first = '') {
    confirm.ask(
      `${first}Delete ${backups(those.count)} (${mb(those.mb)}) for good? ${stays(those)}${less(those)} The others cannot be brought back.`,
      'Delete them',
      () => {
        button.current?.focus()
        void drop(those)
      },
      'Keep them',
      true,
    )
  }
  async function drop(those: OldBackupsOut) {
    setBusy(true)
    say(`Deleting ${backups(those.count)}…`)
    try {
      const went = wentHow(await api.post('/storage/delete-old-backups', { mark: those.mark }), those.kept_at)
      const now = await onChanged()
      if (went) say(went)
      else if (now?.old_backups) {
        say(null)
        ask(now.old_backups, 'The backups have changed, and nothing was deleted yet. ')
      } else say('Nothing was deleted: the backups have changed, and no old one is there now.')
    } catch (err) {
      say(errorText(err), true)
    } finally {
      setBusy(false)
    }
  }

  if (!old && !shown) return null
  return (
    <section className="st-card" aria-label="Old backups" aria-busy={busy}>
      <h3>Old backups</h3>
      {old && (
        <div className="st-row">
          <p>
            {backups(old.count)} of KOLONİ’s database ({mb(old.mb)}). {stays(old)}
          </p>
          <div className="st-control">
            <button
              ref={button}
              type="button"
              className="btn"
              aria-disabled={busy}
              onClick={() => !busy && !confirm.asking && ask(old)}
            >
              {busy ? 'Deleting…' : 'Delete old backups'}
            </button>
          </div>
        </div>
      )}
      {confirm.shown()}
      {shown}
    </section>
  )
}
