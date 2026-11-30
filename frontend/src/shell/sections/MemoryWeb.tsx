import { useState } from 'react'
import type { AppSettings, AppSettingsPatch, Project } from '../../api/types'
import { useExperimentalClis } from '../../models/experimental'
import { useApp } from '../../state/store'
import { GUIDE } from '../guide'
import { Hint } from '../Hint'
import { MiddleCut } from '../MiddleCut'
import { type AppRows, WholeRow } from './AppRows'
import { fromOf, Legend, Marked, More, part, Row, Said, useField } from './part'
import { memorySaid } from './said'
import { USUAL } from './usual'

/** What noting by itself costs, holds up and does not do, in sight under its box; how it is made, behind ⓘ. */
const NOTES_SHOWN =
  'After each message’s work, a fast model writes at most three notes of what it found. That is one more model request after every message, on your plan or your bill; Usage shows it under that model. While it runs (at most 90 seconds) it holds a place like any model step, so the next message may wait for one. Nothing goes into the core by itself: that stays your decision.'
const NOTES_REST =
  'It is the first model you gave the fast tier in the team guide, with no tools. It is given your message, the Orchestrator’s answer, the agents’ reports and the names of the changed files. Its notes go into the journal, signed as that model’s; they never replace an agent’s note or a fact on the same subject. The Memory page shows how the last one went.'

/** Settings › Memory and web (This project's before 0.1.11): what is noted by itself, and how agents search - in
 *  every project, and a chat with no folder searches so too; under More, how much knowledge reads at most (The app's
 *  Agents before 0.1.11). (Where recall also looks is the Project page's: `useMemoryLinks`.) */
export function useMemoryWeb(settings: AppSettings, rows: AppRows) {
  const [autoNotes, setAutoNotes] = useField(settings.auto_notes)
  const web = useWeb(settings)
  const { treeFiles, treeMb } = rows
  const patch: AppSettingsPatch = {
    ...(autoNotes !== settings.auto_notes && { auto_notes: autoNotes }),
    ...web.patch,
  }
  const now = { auto_notes: autoNotes, ...web.now }
  return part(
    patch,
    true,
    <>
      <Said title="Memory and web">{memorySaid(now)}</Said>
      <h3>Memory</h3>
      <Marked from={fromOf(autoNotes, settings.auto_notes, USUAL.auto_notes)}>
        <label className="choice">
          <input
            type="checkbox"
            aria-label={`Note what the work found, by itself ${NOTES_SHOWN} ${NOTES_REST}`}
            checked={autoNotes}
            onChange={e => setAutoNotes(e.target.checked)}
          />
          <span>
            Note what the work found, by itself
            <span className="choice-note">
              {NOTES_SHOWN} <Hint doc={GUIDE.memoryWho}>{NOTES_REST}</Hint>
            </span>
          </span>
        </label>
      </Marked>
      {web.view}
      <More count={2} set={[treeFiles.set, treeMb.set].filter(one => one !== null)} bad={treeFiles.bad || treeMb.bad}>
        <WholeRow setting={treeFiles} />
        <WholeRow setting={treeMb} />
      </More>
      <Legend />
    </>,
    { others: [treeFiles.other, treeMb.other] },
  )
}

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
        An agent’s recall also finds their notes, facts and earlier messages, each tagged with the project and not
        checked here: their files are not in this folder. Nothing of theirs is given to an agent at its start, and
        nothing is written there.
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

/** Where an agent's web search goes. */
function useWeb(settings: AppSettings) {
  const [searchUrl, setSearchUrl] = useField(settings.search_url ?? '')
  const [searchOrder, setSearchOrder] = useField(settings.search_order)
  const [searchAgy, setSearchAgy] = useField(settings.search_agy)
  // agy is experimental (0.1.8): offered with experimental CLIs shown, or where it is already let search.
  const agyShown = useExperimentalClis() || settings.search_agy
  const patch: AppSettingsPatch = {
    ...(searchUrl.trim() !== (settings.search_url ?? '') && { search_url: searchUrl.trim() }),
    ...(searchOrder !== settings.search_order && { search_order: searchOrder }),
    ...(searchAgy !== settings.search_agy && { search_agy: searchAgy }),
  }
  return {
    patch,
    now: { search_url: searchUrl, search_order: searchOrder },
    view: (
      <>
        <h3>Web search</h3>
        <Row
          label="Search address (SearXNG)"
          htmlFor="search-url"
          doc={GUIDE.settingsMemoryWeb}
          from={fromOf(searchUrl.trim(), settings.search_url ?? '', '')}
          why="Your own SearXNG. An agent’s web search asks it first (turn on its JSON format). Empty: none."
        >
          <input
            id="search-url"
            className="input mono"
            value={searchUrl}
            maxLength={500}
            placeholder="http://localhost:8888"
            onChange={e => setSearchUrl(e.target.value)}
          />
        </Row>
        <Row
          label="Otherwise search with"
          htmlFor="search-order"
          from={fromOf(searchOrder, settings.search_order, USUAL.search_order)}
          warn={
            <span className="choice-note">
              <span id="search-order-note">
                The built-in search sends the query to DuckDuckGo. It is not an official service and can stop working.
              </span>{' '}
              <span id="search-order-more">
                A CLI is your Codex or Claude Code provider (and agy, reading only, if you let it below); a search with
                it uses your plan.
              </span>
            </span>
          }
        >
          <select
            id="search-order"
            className="input"
            value={searchOrder}
            aria-describedby="search-order-note search-order-more"
            onChange={e => setSearchOrder(e.target.value as AppSettings['search_order'])}
          >
            <option value="builtin">The built-in search first, then a CLI</option>
            <option value="cli">A CLI first, then the built-in search</option>
          </select>
        </Row>
        {agyShown && (
          <Marked from={fromOf(searchAgy, settings.search_agy, USUAL.search_agy)}>
            <label className="choice">
              <input type="checkbox" checked={searchAgy} onChange={e => setSearchAgy(e.target.checked)} />
              <span>
                Let agy search too
                <span className="choice-note">
                  While it searches, agy is not held to its search tool: it may read files on this machine or open pages
                  unasked. Codex and Claude Code are held to it.
                </span>
              </span>
            </label>
          </Marked>
        )}
      </>
    ),
  }
}
