import { useId, useState } from 'react'
import { ApiError, errorText } from '../api/client'
import type { Project } from '../api/types'
import { useConfirm } from '../shell/Confirm'

/** Its guide copied into another of the user's projects; a guide there already is replaced only on the user's yes. */
export function CopyGuide({
  topic,
  projects,
  onCopy,
}: {
  topic: string
  projects: Project[]
  onCopy: (toProjectId: string, replace?: boolean) => Promise<void>
}) {
  const id = useId()
  const [to, setTo] = useState('')
  // B-131: said beside its button.
  const [said, setSaid] = useState<string | null>(null)
  const confirm = useConfirm()
  const copy = () => {
    const target = projects.find(one => one.id === to)
    if (!target) return
    setSaid(null)
    const copied = () => setSaid(`Guide copied to ${target.name}.`)
    onCopy(target.id).then(copied, err => {
      // One there already: replaced, with the pages read there, only on the user's yes.
      if (err instanceof ApiError && err.status === 409 && err.detail.startsWith('there is a guide there already')) {
        const replace = () => onCopy(target.id, true).then(copied, again => setSaid(errorText(again)))
        confirm.ask(
          `${target.name} has a guide of ${topic} already. Replace it? The pages read there are deleted.`,
          'Replace it',
          replace,
          'Cancel',
        )
        return
      }
      setSaid(errorText(err))
    })
  }
  return (
    <div className="source-settings">
      <label htmlFor={id}>Copy the guide to</label>
      <div className="knowledge-copy">
        <select id={id} className="input" value={to} onChange={e => setTo(e.target.value)}>
          <option value="">Another project…</option>
          {projects.map(one => (
            <option key={one.id} value={one.id}>
              {one.name}
            </option>
          ))}
        </select>
        <button type="button" className="btn btn-small" disabled={!to} onClick={copy}>
          Copy guide
        </button>
        <span role="status" className="muted">
          {said}
        </span>
      </div>
      {confirm.shown()}
      <span className="muted">
        The guide and what was learned, not the pages read: learn again there to search them.
      </span>
    </div>
  )
}
