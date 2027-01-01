import { ArrowDown, ArrowUp, CaretDown } from '@phosphor-icons/react'
import { type KeyboardEvent, useState } from 'react'
import { api, errorText } from '../api/client'
import { isBeside } from '../changes/copies'
import type { DiffLine } from '../changes/parseDiff'
import { showPage } from '../git/scm'
import { type Entry, MenuButton } from '../git/ScmMenu'
import { GIT_SAYS, LIVE, didOf } from './changeGroups'
import { ahead } from './reading'
import type { ViewerProps } from './Viewer'
import { clock, handedOn, opensAsDocument, outside } from './views'

/** A file of more lines than this has a box to go to one by its number. */
const SHORT = 12

export type Mode = 'changes' | 'file' | 'preview'
const MODE: Record<Mode, string> = { changes: 'Changes', file: 'File', preview: 'Preview' }

/** By whom and when; nothing of a change not made, of a file git sees changed: that is someone else's. */
function madeOf({ change, inGit, who }: ViewerProps) {
  if (change && inGit !== undefined && !LIVE.includes(change.status)) return []
  return [who && (change && isBeside(change) ? who : `by ${who}`), change && clock(change.created_at)]
}

/** Under its name: what became of it, how many lines, by whom and when. */
export function saidOf(viewer: ViewerProps, lines: DiffLine[] | null): string {
  const { change, inGit, gitStamp, branch, view } = viewer
  const count = (kind: DiffLine['kind']) => lines?.filter(line => line.kind === kind).length ?? 0
  const same = branch ? `as ${branch.replace(/^refs\/(heads|remotes)\//, '')} has it` : gitStamp && 'not changed'
  const recorded = change ? didOf(change, inGit) : same
  const what = inGit !== undefined && !ahead(change) ? GIT_SAYS[inGit] : recorded
  return [what, lines && `${count('add')} added`, lines && `${count('del')} removed`, ...madeOf(viewer), view?.note]
    .filter(Boolean)
    .join(', ')
}

/** "34", "34-37", in either order; null for anything else. */
export function linesAsked(text: string, most: number): [number, number] | null {
  const [, a, b] = /^\s*(\d+)\s*(?:[-–]\s*(\d+)\s*)?$/.exec(text) ?? []
  if (!a) return null
  const [from, to] = [Number(a), Number(b ?? a)].sort((x, y) => x - y)
  return from < 1 || from > most ? null : [from, Math.min(to, most)]
}

interface HeadProps {
  viewer: ViewerProps
  said: string
  modes: Mode[]
  mode: Mode
  onMode(mode: Mode): void
  /** Side by side or not; null: not to be chosen here. */
  split: boolean | null
  onSplit(): void
  /** Its last line's number; 0: none is shown. */
  most: number
  onLines(from: number, to: number): void
  places: { at: number; count: number }
  onJump(by: 1 | -1): void
  inGit: boolean
  onHistory(): void
}

/** Over a file: its name and what became of it, how it is looked at, and what can be done with it. */
export function ViewerHead(p: HeadProps) {
  const [refused, setRefused] = useState<string | null>(null)
  return (
    <header className="viewer-head">
      <div className="viewer-title">
        <h2 title={p.viewer.path}>{p.viewer.path}</h2>
        <p className="muted">{p.said}</p>
      </div>
      {p.modes.length > 1 && (
        <div className="usage-seg viewer-modes" role="group" aria-label="Show">
          {p.modes.map(one => (
            <button key={one} type="button" aria-pressed={p.mode === one} onClick={() => p.onMode(one)}>
              {MODE[one]}
            </button>
          ))}
        </div>
      )}
      {p.split !== null && (
        <button type="button" className="btn btn-small" onClick={p.onSplit}>
          {p.split ? 'One column' : 'Side by side'}
        </button>
      )}
      {p.most > SHORT && <LineBox most={p.most} onLines={p.onLines} />}
      {p.places.count > 1 && <Places {...p.places} onJump={p.onJump} />}
      <MenuButton
        label="More"
        title="Its history, its folder, its path"
        className="btn btn-small"
        groups={[{ entries: moreOf(p, setRefused) }]}
      >
        More <CaretDown size={12} aria-hidden />
      </MenuButton>
      {refused && (
        <p role="alert" className="alert viewer-refused">
          {refused}
        </p>
      )}
    </header>
  )
}

/** Show in folder and Open, for a file the server hands on; Open for a document or a picture only. */
function handing(path: string, ask: (what: 'reveal' | 'open-file') => () => void): Entry[] {
  if (!handedOn(path)) return []
  const show = { name: 'Show in folder', act: ask('reveal'), rule: 'In your file manager' }
  const open = { name: 'Open', act: ask('open-file'), rule: 'With your system’s own program' }
  return opensAsDocument(path) ? [show, open] : [show]
}

/** Under More: what else can be done with the file. */
function moreOf({ viewer, inGit, onHistory }: HeadProps, onRefused: (why: string | null) => void): Entry[] {
  const { projectId, path, branch, change, who, hasGit, onRevert } = viewer
  const mine = !branch && !outside(path)
  const ask = (what: 'reveal' | 'open-file') => () => {
    onRefused(null)
    api.post(`/projects/${projectId}/${what}`, { path }).catch(error => onRefused(errorText(error)))
  }
  const entries: (Entry | false)[] = [
    mine && { name: 'Its history', act: onHistory, rule: 'The agents that changed it last, and in which chat' },
    mine &&
      inGit &&
      hasGit && {
        name: 'Tick its lines for a commit',
        act: () => showPage('changes', path),
        rule: 'In Source control',
      },
    inGit &&
      change?.status === 'applied' && {
        name: 'Put it back as it was',
        act: () => {
          onRefused(null)
          onRevert().catch(error => onRefused(errorText(error)))
        },
        rule: `Before ${who ?? 'an agent'} changed it`,
      },
    ...(branch ? [] : handing(path, ask)),
    { name: 'Copy its path', act: () => void navigator.clipboard?.writeText(path).catch(() => {}) },
  ]
  return entries.filter(one => one !== false)
}

/** Goes to a line, or picks lines, by their numbers. */
function LineBox({ most, onLines }: { most: number; onLines(from: number, to: number): void }) {
  const [wrong, setWrong] = useState(false)
  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key !== 'Enter') return
    const asked = linesAsked(event.currentTarget.value, most)
    setWrong(asked === null)
    if (asked) onLines(...asked)
  }
  return (
    <input
      className="input viewer-line"
      aria-label="Go to a line, or pick lines such as 34-37"
      title={`Its lines are 1 to ${most}`}
      placeholder="Line, 34-37"
      aria-invalid={wrong || undefined}
      onChange={() => setWrong(false)}
      onKeyDown={onKeyDown}
    />
  )
}

/** The way from one place that changed to the next, and how many there are. */
function Places({ at, count, onJump }: { at: number; count: number; onJump(by: 1 | -1): void }) {
  return (
    <span className="viewer-places">
      <button
        type="button"
        className="icon-btn"
        aria-label="The change before"
        title="The change before"
        onClick={() => onJump(-1)}
      >
        <ArrowUp size={16} />
      </button>
      <button
        type="button"
        className="icon-btn"
        aria-label="The next change"
        title="The next change"
        onClick={() => onJump(1)}
      >
        <ArrowDown size={16} />
      </button>
      <span className="muted" role="status">
        {at >= 0 ? `${at + 1} of ` : ''}
        {count} changes
      </span>
    </span>
  )
}
