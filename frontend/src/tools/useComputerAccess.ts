import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { ComputerAccess } from '../api/types'

/** What macOS lets the computer tools do; null until it is known, and never asked where there are none (`here`). */
export function useComputerAccess(here: boolean) {
  const [access, setAccess] = useState<ComputerAccess | null>(null)
  useEffect(() => {
    if (!here) return
    // (Asked again as the window is come back to: from System Settings, say.)
    const ask = () => void api.get<ComputerAccess>('/builtin-tools/computer/access').then(setAccess, () => {})
    ask()
    window.addEventListener('focus', ask)
    return () => window.removeEventListener('focus', ask)
  }, [here])
  return access
}
