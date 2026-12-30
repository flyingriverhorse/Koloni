import { type ReactNode, useId, useLayoutEffect, useRef, useState } from 'react'
import type { ChannelMessage } from '../api/types'
import { recordOf } from './didLine'
import { Markdown } from './Markdown'
import { leavesOpen, openingOf } from './short'

/**
 * What KOLONİ wrote around an agent's words for the one who reads them (where its work waits, what may be done about
 * it), told apart from the words by the message's own field, set by KOLONİ alone (`koloni_added`: spawn_mixin `_see_through_*`,
 * memory_mixin `_reply_turn_result`), never by how a text reads. `words`: the agent's; `before` and `after`: KOLONİ's, its
 * record left out - that is drawn by itself (`DidBlock`). null where the message has no such field, or it does not fit it.
 */
export function apart({
  content,
  record,
  koloni_added: added,
}: Pick<ChannelMessage, 'content' | 'record' | 'koloni_added'>) {
  if (!added || !content.startsWith(added.before) || !content.endsWith(added.after)) return null
  const after = recordOf(added.after, record)?.rest ?? added.after
  return {
    words: content.slice(added.before.length, content.length - added.after.length).trim(),
    before: added.before.trim(),
    after: after.trim(),
  }
}

/** Words KOLONİ added for `to`, as it wrote them, under a small heading of their own. */
function KoloniAdded({ to, children }: { to: string; children: string }) {
  const label = useId()
  return (
    <div className="koloni-added" role="group" aria-labelledby={label}>
      <div id={label} className="koloni-added-head">
        KOLONİ added for {to === 'Orchestrator' ? 'the Orchestrator' : to}
      </div>
      <div className="said-plain">{children}</div>
    </div>
  )
}

/**
 * A report: its opening, the whole with Show all. KOLONİ's words before it (it changed no file, it failed) are never folded:
 * they say how to read it; those after it are under the whole. `found`: its findings are drawn over it, and may be all of it.
 */
export function Told(p: { words: string; before?: string; after?: string; found?: boolean; to: string; of: string }) {
  return (
    <>
      {p.before && <KoloniAdded to={p.to}>{p.before}</KoloniAdded>}
      {!p.words && !p.before && !p.found && <p className="muted">It ended without a report.</p>}
      <Said short={openingOf(p.words)} whole={p.words} of={p.of} left={leavesOpen(p.words)}>
        {p.after && <KoloniAdded to={p.to}>{p.after}</KoloniAdded>}
      </Said>
    </>
  )
}

/**
 * The short of a message, and the whole of it in its place with **Show all**; **Show less** folds it. `of`: whose it
 * is, for the button's name. `plain`: the words as they are, not markdown. `children`: drawn under the whole alone -
 * what KOLONİ added. `left`: folded, it says that the whole tells what is open or failed. No button where there is nothing more to show.
 */
export function Said({
  short,
  whole,
  of,
  plain,
  left,
  children,
}: {
  short: string
  whole: string
  of: string
  plain?: boolean
  left?: boolean
  children?: ReactNode
}) {
  const [open, setOpen] = useState(false)
  const button = useRef<HTMLButtonElement>(null)
  const was = useRef(open)
  // Folded from its end, far down a long one: its place stays in sight.
  useLayoutEffect(() => {
    if (was.current && !open) button.current?.scrollIntoView?.({ block: 'nearest' })
    was.current = open
  }, [open])
  const words = open ? whole : short
  return (
    <>
      {words && (plain ? <span>{words}</span> : <Words>{words}</Words>)}
      {open && children}
      {left && !open && short !== whole && <p className="muted said-left">Says what is open or failed</p>}
      {(short !== whole || children) && (
        <button
          ref={button}
          type="button"
          className="link-btn channel-more"
          aria-expanded={open}
          aria-label={`${open ? 'Show less' : 'Show all'} of ${of}`}
          onClick={() => setOpen(!open)}
        >
          {open ? 'Show less' : 'Show all'}
        </button>
      )}
    </>
  )
}

/** What an agent wrote, in markdown as the chat draws it. */
export function Words({ children }: { children: string }) {
  return (
    <div className="channel-said markdown">
      <Markdown written>{children}</Markdown>
    </div>
  )
}
