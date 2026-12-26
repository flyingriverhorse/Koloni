import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { ChatRules } from '../../api/types'
import { ProjectRules } from '../../commands/ProjectRules'
import { ProjectSites } from '../../commands/Sites'
import { noSubmit, Row } from './part'

/**
 * Runs without asking, as a row (0.1.10; on the Project page since 0.1.11): what it is, and the project's sites and
 * each chat's commands and requests a click away, read once shown (a host half typed there goes when they are hidden).
 * Each is removed there at once, not by Save.
 * `asked`: shown (Ctrl+K's Project › Runs without asking), each time with a new count.
 */
export function Rules({
  projectId,
  chat,
  asked,
}: {
  projectId: string
  chat?: { id: string; title: string }
  asked?: number
}) {
  // The project's sites, counted into each chat's "run without asking" on the Project page.
  const [siteCount, setSiteCount] = useState(0)
  const [open, setOpen] = useState(asked !== undefined)
  const [seen, setSeen] = useState(asked)
  if (asked !== seen) {
    setSeen(asked)
    if (asked !== undefined) setOpen(true)
  }
  const rules = useRuleCount(projectId, open)
  return (
    <>
      {/* (No cell: a list of its own, each removed at once - its place keeps the row in line with those that have one.) */}
      <Row
        label="Runs without asking"
        from={null}
        warn={
          <span className="choice-note">
            {rules !== null && `${rules} rule${rules === 1 ? '' : 's'}: `}The project’s sites, for every chat, and each
            chat’s own requests: each is removed there at once.
          </span>
        }
      >
        <button
          type="button"
          className="btn btn-small"
          aria-expanded={open}
          aria-controls={open ? 'rules-without-asking' : undefined}
          onClick={() => setOpen(!open)}
        >
          {open ? 'Hide the rules' : 'Show the rules'}
        </button>
      </Row>
      {open && (
        // (Saved rule by rule: Enter in a field or on a box of theirs sends nothing of the section's Save. No control of
        // its own - its fields' Enter stops here on its way to the form.)
        <div id="rules-without-asking" role="presentation" className="set-rules" onKeyDown={noSubmit}>
          <ProjectSites projectId={projectId} onCount={setSiteCount} />
          <ProjectRules projectId={projectId} chat={chat} sites={siteCount} />
        </div>
      )}
    </>
  )
}

/**
 * How many rules run without asking here - the project's sites and each chat's requests - read without
 * opening them, and again each time they are shown or hidden (a rule removed there). null until read.
 */
function useRuleCount(projectId: string, open: boolean) {
  const [count, setCount] = useState<number | null>(null)
  useEffect(() => {
    let live = true
    Promise.all([
      api.get<unknown[]>(`/projects/${projectId}/sites`),
      api.get<ChatRules[]>(`/projects/${projectId}/allowed`),
    ]).then(
      ([sites, chats]) =>
        live &&
        Array.isArray(sites) &&
        Array.isArray(chats) &&
        setCount(sites.length + chats.reduce((sum, one) => sum + one.web.length, 0)),
      () => undefined,
    )
    return () => {
      live = false
    }
  }, [projectId, open])
  return count
}
