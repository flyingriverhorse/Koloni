import { useId, useState } from 'react'
import { errorText } from '../api/client'
import type { PermissionMode, Provider } from '../api/types'
import { confirmFullAccess, ELEVATED_SAID, FULL_ACCESS_CONFIRM, fullAccessConfirmed, LEVELS } from '../chat/levels'
import { useConfirm } from '../shell/Confirm'
import { useSettings } from '../state/settings'
import type { ProviderChange } from './ModelsPage'

const WHY =
  'Read once, as you open a chat from this page on one of its models: the chat starts at it, over Settings’ "A new chat starts with". After that the chat’s own menu is the only switch. A chat KOLONİ opens itself starts at Full auto.'

/**
 * A provider's own level (0.2.1, CLI plan §5a): Full auto - the default - or Full access, kept in its options
 * (`options.level`) and saved at once, as the Models page's switches are; Full access the first time in this browser with
 * its confirm, and not offered where KOLONİ runs elevated.
 */
export function ProviderLevel({
  provider,
  onSave,
}: {
  provider: Provider
  onSave: (id: string, values: ProviderChange) => Promise<void>
}) {
  const id = useId()
  const saved = ((provider.options as { level?: PermissionMode } | null)?.level ?? 'full_auto') as PermissionMode
  const elevated = useSettings(s => s.settings?.elevated ?? false)
  const confirm = useConfirm()
  const [error, setError] = useState<string | null>(null)
  const save = (level: PermissionMode) => {
    setError(null)
    // (sent whole, as the server keeps a provider's options: its other settings with it)
    const options = { ...(provider.options ?? {}), level } as ProviderChange['options']
    onSave(provider.id, { options }).catch(err => setError(errorText(err)))
  }
  const pick = (level: PermissionMode) =>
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
    <fieldset className="field provider-level">
      <legend id={id}>A chat on its models starts at</legend>
      {(Object.keys(LEVELS) as PermissionMode[]).map(level => (
        <label key={level} className="choice">
          <input
            type="radio"
            name={`${id}-level`}
            checked={saved === level}
            disabled={elevated && level === 'full_access' && saved !== level}
            onChange={() => pick(level)}
          />
          <span>
            {LEVELS[level].name}
            <span className="choice-note">
              {elevated && level === 'full_access' ? ELEVATED_SAID : LEVELS[level].says}
            </span>
          </span>
        </label>
      ))}
      <p className="choice-note">{WHY}</p>
      {confirm.shown()}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </fieldset>
  )
}
