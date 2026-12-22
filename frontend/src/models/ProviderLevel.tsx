import { useState } from 'react'
import { errorText } from '../api/client'
import type { PermissionMode, Provider } from '../api/types'
import {
  confirmFullAccess,
  ELEVATED_SAID,
  FULL_ACCESS_CONFIRM,
  fullAccessConfirmed,
  LEVELS,
  startLevel,
} from '../chat/levels'
import { useConfirm } from '../shell/Confirm'
import { useSettings } from '../state/settings'
import type { Mode, ProviderChange } from './ModelsPage'

/**
 * A Native provider's own level (0.2.1, CLI plan §5a), kept in its options (`options.level`; none: Settings' says), read
 * once as a chat is opened from the page on its model (`startLevel`). Saved at once, as the Models page's switches are;
 * Full access the first time in this browser with its confirm, and not offered where KOLONİ runs elevated.
 */
export function ProviderLevel({
  provider,
  onSave,
}: {
  provider: Provider
  onSave: (id: string, values: ProviderChange) => Promise<void>
}) {
  const settings = useSettings(s => s.settings)
  const elevated = settings?.elevated ?? false
  const kept = (provider.options as { level?: PermissionMode } | null)?.level
  // (kept from before KOLONİ ran elevated: a chat starts at Full auto, and so it is shown)
  const own = kept === 'full_access' && elevated ? 'full_auto' : (kept ?? '')
  const says = startLevel(settings, [], null)
  const confirm = useConfirm()
  const [error, setError] = useState<string | null>(null)
  const save = (level: PermissionMode | null) => {
    setError(null)
    // (sent whole, as the server keeps a provider's options: its other settings with it; null removes the kept level)
    const options = { ...(provider.options ?? {}), level } as ProviderChange['options']
    onSave(provider.id, { options }).catch(err => setError(errorText(err)))
  }
  const pick = (level: PermissionMode | null) =>
    level === 'full_access' && !fullAccessConfirmed()
      ? confirm.ask(
          FULL_ACCESS_CONFIRM,
          'Use Full access',
          () => {
            confirmFullAccess()
            save(level)
          },
          'Keep Full auto',
        )
      : save(level)
  return (
    <div className="field">
      <label htmlFor="provider-level">New chats start at</label>
      <select
        id="provider-level"
        className="input"
        value={own}
        aria-describedby="provider-level-note"
        onChange={e => pick((e.target.value || null) as PermissionMode | null)}
      >
        <option value="">{says ? `Same as Settings (${LEVELS[says].name})` : 'Same as Settings'}</option>
        <option value="full_auto">{LEVELS.full_auto.name}</option>
        <option value="full_access" disabled={elevated}>
          {LEVELS.full_access.name}
        </option>
      </select>
      <p id="provider-level-note" className="choice-note">
        Chats already open keep their own level, changed in their own menu.{elevated && ` ${ELEVATED_SAID}.`}
      </p>
      {confirm.shown()}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}

/** Only Native has a level of its own (`startLevel`): shown where it is both saved and chosen, so never one that would
 *  not count. */
export function NativeLevel({
  provider,
  runs,
  onSave,
}: {
  provider: Provider | null
  runs: Mode | null
  onSave: (id: string, values: ProviderChange) => Promise<void>
}) {
  return provider?.mode === 'native' && runs === 'native' ? <ProviderLevel provider={provider} onSave={onSave} /> : null
}
