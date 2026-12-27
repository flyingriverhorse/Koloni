import { useEffect, useState } from 'react'
import { errorText } from '../api/client'

/** What `read` answers, read again as `read` or `again` changes (until then the last one stands): null while it is
 *  first read, words where it could not be. */
export function useRead<T extends object>(read: (() => Promise<T>) | undefined, again?: unknown): T | string | null {
  const [got, setGot] = useState<T | string | null>(null)
  useEffect(() => {
    let latest = true
    read?.().then(
      value => latest && setGot(value),
      err => latest && setGot(errorText(err)),
    )
    return () => {
      latest = false
    }
  }, [read, again])
  return got
}
