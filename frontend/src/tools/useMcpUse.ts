import { useEffect, useState } from 'react'
import { api } from '../api/client'
import type { McpInUse, McpLastUse } from '../api/types'

/** Between two looks at who works with a server: a call is often over in seconds. */
const EVERY = 2_000

/** Which agents have a call open to each server right now, by its id: read while the tab is shown. */
export function useInUse(shown: boolean): Record<string, string[]> {
  const [used, setUsed] = useState<Record<string, string[]>>({})
  useEffect(() => {
    if (!shown) return
    let live = true
    const read = () =>
      api.get<McpInUse[]>('/mcp-servers/in-use').then(
        now => live && setUsed(Object.fromEntries(now.map(one => [one.server_id, one.agents]))),
        // Not known: nobody is said to use it.
        () => live && setUsed({}),
      )
    void read()
    const timer = setInterval(() => document.hidden || void read(), EVERY)
    return () => {
      live = false
      clearInterval(timer)
      setUsed({})
    }
  }, [shown])
  return used
}

/** The last call of a server on record: null where there is none, undefined while it is not known. Read again when
 *  `after` changes: an agent that worked with it is done. */
export function useLastUse(serverId: string, after: string): McpLastUse | null | undefined {
  const [last, setLast] = useState<McpLastUse | null>()
  useEffect(() => {
    let live = true
    api.get<McpLastUse | null>(`/mcp-servers/${serverId}/last-use`).then(
      got => live && setLast(got),
      () => live && setLast(undefined),
    )
    return () => {
      live = false
    }
  }, [serverId, after])
  return last
}
