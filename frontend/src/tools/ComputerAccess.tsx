import { useEffect, useState, type ReactNode } from 'react'
import { api, errorText } from '../api/client'
import type { ComputerAccess as Access } from '../api/types'

/** The button for each of macOS' two permissions, by the server's name for it. */
const OPENS: Record<string, string> = {
  accessibility: 'Open Accessibility settings',
  screen: 'Open Screen Recording settings',
}

/** Under the Computer tools on a Mac: that they are experimental there, and which of macOS' permissions KOLONİ has not,
 * each with the page of System Settings where the user gives it. Nothing on another system. `children`: the choice of
 * where agents work, left out where macOS lets them press and write nowhere, so that it would do nothing. */
export function ComputerAccess({ children }: { children?: ReactNode }) {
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
  if (!access?.experimental) return <>{children}</>
  const pressesNowhere = access.lacks?.some(one => one.permission === 'accessibility')
  return (
    <>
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
      {pressesNowhere ? (
        <p className="choice-note">
          Where agents work, behind your windows or in front, can be chosen once macOS allows Accessibility.
        </p>
      ) : (
        children
      )}
    </>
  )
}
