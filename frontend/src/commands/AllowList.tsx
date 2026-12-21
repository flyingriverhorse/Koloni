import { X } from '@phosphor-icons/react'
import type { AllowedCommand, AllowedWeb } from '../api/types'
import { SiteForm } from './Sites'

interface Props {
  rules: AllowedCommand[]
  /** The sites the agents' browsers open - and, from before 0.2.1, searching or GET from a host (they cover nothing now). */
  web?: AllowedWeb[]
  onRemove: (ruleId: string) => void
  onRemoveWeb?: (ruleId: string) => void
  /** K-tarayici-disari: mark a site the agents' browsers open Ask first, or take the mark off. */
  onAskFirst?: (ruleId: string, askFirst: boolean) => void
  /** K-tarayici-disari A3: add a site the user writes, for every chat of the project. */
  onAllowSite?: (host: string, askFirst: boolean) => Promise<unknown>
}

/** A web rule in words, as the list shows it. (A search or a GET has needed no rule since 0.2.1: such a one covers nothing.) */
export const webRule = (rule: AllowedWeb) =>
  rule.kind === 'search'
    ? 'search the web (covers nothing now)'
    : rule.kind === 'page'
      ? `open ${rule.host}`
      : `GET ${rule.host} (covers nothing now)`

/**
 * What a chat with no folder does without asking - the commands it runs, and what it sends out on the web - in the
 * window ⚙ beside the folder button opens for it (0.1.11): each removed, or a host or a site added, at once. (With none
 * and no way to add one, nothing is drawn.)
 */
export function AllowList({ rules, web = [], onRemove, onRemoveWeb, onAskFirst, onAllowSite }: Props) {
  const count = rules.length + web.length
  if (count === 0 && !onAllowSite) return null
  const all = [
    ...rules.map(rule => ({
      id: rule.id,
      text: rule.prefix,
      danger: rule.danger,
      site: null,
      remove: () => onRemove(rule.id),
    })),
    ...web.map(rule => ({
      id: rule.id,
      text: webRule(rule),
      danger: '',
      site: rule.kind === 'page' ? rule : null,
      remove: () => onRemoveWeb?.(rule.id),
    })),
  ]

  return (
    <section className="allow-list-inline" aria-label="Runs without asking">
      {count === 0 && <p className="muted">Nothing runs without asking in this chat yet.</p>}
      {/* However many there are, the list stays as tall: the rules scroll. */}
      <div className="allow-list-rules">
        {all.map(rule => (
          <div key={rule.id} className="allow-list-rule">
            <span className="mono">{rule.text}</span>
            {/* (A rule kept from before slice 90 for a command that is asked every time now.) */}
            {rule.danger && (
              <span className="muted" title={rule.danger}>
                covers nothing now - it deletes or names a secret
              </span>
            )}
            {/* (A site holds in every chat of the project; marked, it is asked every time, at every level.) */}
            {rule.site && (
              <label
                className="muted"
                title="Every chat of this project opens it; marked, Full auto's judge looks at it each time an agent opens it"
              >
                <input
                  type="checkbox"
                  checked={rule.site.ask_first}
                  disabled={!onAskFirst}
                  onChange={e => onAskFirst?.(rule.id, e.target.checked)}
                />{' '}
                Ask first
              </label>
            )}
            <button type="button" className="icon-btn" aria-label={`Remove rule ${rule.text}`} onClick={rule.remove}>
              <X size={12} />
            </button>
          </div>
        ))}
      </div>
      {onAllowSite && <SiteForm onAdd={onAllowSite} />}
    </section>
  )
}
