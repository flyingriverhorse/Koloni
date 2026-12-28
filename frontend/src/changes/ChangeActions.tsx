import { ArrowCounterClockwise } from '@phosphor-icons/react'
import { useState } from 'react'
import { errorText } from '../api/client'
import type { FileChange } from '../api/types'
import { CHANGE_LABEL, NEVER_MADE, TAKEN_TOGETHER } from './changeLabel'

interface Props {
  change: FileChange
  onRevert: () => Promise<void>
  /** What Revert is called here. */
  back?: string
}

const SETTLED: Partial<Record<FileChange['status'], [text: string, tag: string]>> = {
  proposed: CHANGE_LABEL.proposed,
  approved: CHANGE_LABEL.approved,
  rejected: CHANGE_LABEL.rejected,
  discarded: [NEVER_MADE, 'tag'],
  reverted: ['Reverted', 'tag'],
  conflict: ['Conflict — file changed on disk', 'tag tag-del'],
  failed: ['Not written — the disk refused the write', 'tag tag-del'],
  merged: [TAKEN_TOGETHER, 'tag'],
}

export function ChangeActions({ change, onRevert, back = 'Revert' }: Props) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function revert() {
    setBusy(true)
    setError(null)
    try {
      await onRevert()
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  const settled = SETTLED[change.status]
  return (
    <div className="change-actions">
      {change.status === 'applied' && (
        <button type="button" className="btn btn-small" disabled={busy} onClick={revert}>
          <ArrowCounterClockwise size={13} />
          {back}
        </button>
      )}
      {settled && <span className={settled[1]}>{settled[0]}</span>}
      {/* A file outside the project is on record by its full path. */}
      {/^([a-z]:)?[\\/]/i.test(change.path) && <span className="tag tag-warn">outside the project</span>}
      {error && (
        <div role="alert" className="alert change-actions-error">
          {error}
        </div>
      )}
    </div>
  )
}
