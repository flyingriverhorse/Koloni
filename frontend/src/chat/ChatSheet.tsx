import { useContext, useState } from 'react'
import { errorText } from '../api/client'
import type { Project } from '../api/types'
import { AllowList } from '../commands/AllowList'
import { CloseMore } from '../shell/usePanel'
import { useApp } from '../state/store'

const TEAMS = { lead: 'Orchestrator decides', manual: 'Manual', none: 'No teams' } as const

/** A panel of the chat's own, opened as its own button opens it (the Teams button over the canvas, the folder button). */
const press = (id: string) => document.getElementById(id)?.click()

/**
 * This chat's own settings, under ⚙ beside the message box (sample C's sheet): its teams, its folders, its pages'
 * scripts and what runs without asking in it. Its level, Plan first and model stay under the message box; everything
 * else is Settings', the same in every chat (0.1.11) - a link away.
 */
export function ChatSheet() {
  const conv = useApp(s => s.conv)
  const project = useApp(s => s.projects.find(p => p.id === s.conv?.conversation.project_id)) ?? null
  const teams = useApp(s => s.teams)
  // (Under ⚙: what goes elsewhere closes it first.)
  const close = useContext(CloseMore)
  if (!conv) return null
  const chat = conv.conversation
  const ask = (place: Parameters<ReturnType<typeof useApp.getState>['askSettings']>[0]) => {
    close()
    useApp.getState().askSettings(place)
  }
  // The panel's own button is pressed, where it is there; elsewhere, where it is is said.
  const opens = (id: string) =>
    document.getElementById(id)
      ? () => {
          close()
          press(id)
        }
      : undefined
  return (
    <div className="chat-sheet">
      <Elsewhere
        label="Teams"
        value={teamsSaid(chat, teams)}
        button="Change teams…"
        where="Set with the Teams button over the canvas."
        open={opens('chat-teams-button')}
      />
      <Elsewhere
        label="Folders"
        value={foldersSaid(chat, project)}
        button="Change folders…"
        where="Set with the folder button."
        open={opens('folder-button')}
      />
      <PageScripts on={chat.page_scripts} />
      <Runs inProject={chat.project_id !== null} onRules={() => ask('rules')} />
      <p className="choice-note">
        Everything else is in{' '}
        <button type="button" className="link-btn" onClick={() => ask('agents')}>
          Settings
        </button>
        .
      </p>
    </div>
  )
}

type Chat = NonNullable<ReturnType<typeof useApp.getState>['conv']>['conversation']

/** Who picks the chat's teams, and the ones picked. */
function teamsSaid(chat: Chat, teams: { id: string; name: string }[]): string {
  const picked = chat.teams.map(row => teams.find(team => team.id === row.team_id)?.name ?? 'a team deleted since')
  return `${TEAMS[chat.teams_mode]}${picked.length > 0 ? `: ${picked.join(', ')}` : ''}`
}

/** Where its agents work, and how many other folders it has. */
function foldersSaid(chat: Chat, project: Project | null): string {
  const more = chat.also_in.length + chat.read_in.length
  return `${project ? `${project.name} · ${chat.part ?? 'the whole project'}` : 'No folder'}${more > 0 ? ` · and ${more} more` : ''}`
}

/** A row set in a panel of the chat's own: a button opens that panel where it is there; elsewhere, where it is is said. */
function Elsewhere({
  label,
  value,
  button,
  where,
  open,
}: {
  label: string
  value: string
  button: string
  where: string
  open?: () => void
}) {
  return (
    <div className="set-row">
      <span className="set-name">{label}</span>
      <span className="set-value">
        {value}
        {open ? (
          <button type="button" className="link-btn" onClick={open}>
            {button}
          </button>
        ) : (
          <span className="choice-note">{where}</span>
        )}
      </span>
    </div>
  )
}

/** "Always run in this chat", also offered over a page's preview. */
function PageScripts({ on }: { on: boolean }) {
  const [error, setError] = useState<string | null>(null)
  const choose = (always: boolean) => {
    setError(null)
    useApp
      .getState()
      .setPageScripts(always)
      .catch(err => setError(errorText(err)))
  }
  return (
    <div className="set-row">
      <label className="set-name" htmlFor="page-scripts">
        Page scripts
      </label>
      <span className="set-value">
        <select
          id="page-scripts"
          className="input"
          value={on ? 'always' : 'ask'}
          onChange={e => choose(e.target.value === 'always')}
        >
          <option value="ask">Ask each time</option>
          <option value="always">Always run in this chat</option>
        </select>
        <span className="choice-note">
          A page an agent shows in the Workspace. A page’s script can reach outside KOLONİ.
        </span>
        {error && (
          <span role="alert" className="alert">
            {error}
          </span>
        )}
      </span>
    </div>
  )
}

/** What runs without asking: a project's chat's are kept on the Project page; a plain chat keeps its own here. */
function Runs({ inProject, onRules }: { inProject: boolean; onRules: () => void }) {
  const conv = useApp(s => s.conv)
  if (!conv) return null
  const id = conv.conversation.id
  const store = useApp.getState()
  return (
    <div className="set-row">
      <span className="set-name">Runs without asking</span>
      <span className="set-value">
        {inProject ? (
          <button type="button" className="btn btn-small" onClick={onRules}>
            {conv.allowedCommands.length + conv.allowedWeb.length} run without asking →
          </button>
        ) : (
          // (A plain chat's own: it has no project to keep them in.)
          <AllowList
            rules={conv.allowedCommands}
            web={conv.allowedWeb}
            onRemove={ruleId => void store.removeRule(ruleId)}
            onRemoveWeb={ruleId => void store.removeWebRule(ruleId)}
            onAllowHost={host => store.allowHost(id, host)}
            onAskFirst={(ruleId, askFirst) => void store.setAskFirst(ruleId, askFirst)}
            onAllowSite={(host, askFirst) => store.allowSite(id, host, askFirst)}
          />
        )}
      </span>
    </div>
  )
}
