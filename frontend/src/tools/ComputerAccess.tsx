import { useEffect, useState } from 'react'
import { api, errorText } from '../api/client'
import type { ComputerAccess as Access } from '../api/types'

/** The button for each of macOS' two permissions, by the server's name for it. */
const OPENS: Record<string, string> = {
  accessibility: 'Open Accessibility settings',
  screen: 'Open Screen Recording settings',
}

/** Under the Computer tools on a Mac: that they are experimental there, and which of macOS' permissions KOLONİ has not,
 * each with the page of System Settings where the user gives it. Nothing on another system. */
export function ComputerAccess() {
  const [access, setAccess] = useState<Access | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    // (Asked again as the window is come back to: from System Settings, say.)
    const ask = () => void api.get<Access>('/builtin-tools/computer/access').then(setAccess, () => {})
    ask()
    window.addEventListener('focus', ask)
    return () => window.removeEventListener('focus', ask)
  }, [])
  const open = (permission: string) => {
    setError(null)
    api.post(`/builtin-tools/computer/settings/${permission}`).catch(err => setError(errorText(err)))
  }
  if (!access?.experimental) return null
  return (
    <div className="tools-access">
      <p>
        <span className="tag">Experimental</span> On a Mac these tools are new, and not yet tried on one in daily use.
      </p>
      {access.lacks === null && <p>KOLONİ could not ask macOS what it lets it do.</p>}
      {access.lacks?.map(({ permission, why }) => (
        <div key={permission}>
          <p>On this Mac {why}.</p>
          <button type="button" className="btn btn-small" onClick={() => open(permission)}>
            {OPENS[permission] ?? 'Open System Settings'}
          </button>
        </div>
      ))}
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
    </div>
  )
}
