import { useState } from 'react'
import type { Project } from '../../api/types'
import { useApp } from '../../state/store'
import { MiddleCut } from '../MiddleCut'
import { Marked, part } from './part'

/** The Project page › Memory (22c; This project's Memory and web › More before 0.1.11): the other projects
 *  whose memory an agent's recall also looks in - the whole list sent, only when changed. */
export function useMemoryLinks(project: Project) {
  // (A server older than the page has no such field yet.)
  const savedLinks = project.memory_links ?? []
  const [links, setLinks] = useState(savedLinks)
  const changed = links.length !== savedLinks.length || links.some(id => !savedLinks.includes(id))
  return part(
    changed ? { memory_links: links } : {},
    true,
    <OtherMemories project={project} links={links} setLinks={setLinks} changed={changed} />,
  )
}

function OtherMemories({
  project,
  links,
  setLinks,
  changed,
}: {
  project: Project
  links: string[]
  setLinks: (ids: string[]) => void
  changed: boolean
}) {
  // (The store's order is the server's, oldest first: no order of the user's.) The ones it looks in first, then by
  // name - by what is saved, so a row does not jump away under the pointer when ticked.
  const saved = project.memory_links ?? []
  const otherProjects = useApp(s => s.projects)
    .filter(p => p.id !== project.id)
    .sort((a, b) => Number(saved.includes(b.id)) - Number(saved.includes(a.id)) || a.name.localeCompare(b.name))
  const many = otherProjects.length > MANY
  return (
    <>
      <Marked from={changed ? 'dirty' : links.length ? 'here' : 'usual'}>
        <h4>Also look in the memory of</h4>
      </Marked>
      <span className="choice-note">
        An agent’s recall also finds their notes, learned sentences and earlier messages, each tagged with the project
        and not checked here: their files are not in this folder. Nothing of theirs is given to an agent at its start,
        and nothing is written there.
      </span>
      {otherProjects.length === 0 && <p className="muted">There is no other project yet.</p>}
      {many && (
        <span className="choice-note">
          {otherProjects.filter(p => links.includes(p.id)).length} of {otherProjects.length} chosen
        </span>
      )}
      <div className={`memory-links${many ? ' memory-links-many' : ''}`}>
        {otherProjects.map(other => (
          <label key={other.id} className="choice memory-link">
            <input
              type="checkbox"
              aria-label={`Also look in the memory of ${other.name}`}
              checked={links.includes(other.id)}
              onChange={e => setLinks(e.target.checked ? [...links, other.id] : links.filter(id => id !== other.id))}
            />
            <span className="memory-link-name" title={other.name}>
              {other.name}
            </span>
            <MiddleCut text={other.root_path} className="mono memory-link-path" />
          </label>
        ))}
      </div>
    </>
  )
}

/** Past this many other projects the list scrolls in a box of its own, with how many are chosen over it. */
const MANY = 8
