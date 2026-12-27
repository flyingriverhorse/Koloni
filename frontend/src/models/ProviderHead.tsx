import type { Provider } from '../api/types'
import { readAgo } from '../usage/limitsText'
import { paidOf, type Reading } from './cards'
import { isExperimental } from './experimental'
import { isCli } from './ModelsPage'
import type { JarText } from './modelText'

/** What is left of its plan, its credits (once) and its other windows, or how old the reading is. */
const leftIn = (jar: JarText, { more }: Reading, readAt?: string | null) =>
  [`${jar.big} ${jar.under}`, !more?.includes('credits') && jar.credits, more ?? (readAt && readAgo(readAt))]
    .filter(Boolean)
    .join(' · ')

/** A provider being set: its name, how it is paid, how it is now, and what its plan has left with its other windows. */
export function ProviderHead({
  provider,
  isDefault,
  state: [, said],
  jar,
  reading,
  readAt,
  onUsagePage,
}: {
  provider: Provider
  isDefault: boolean
  state: [look: string, said: string]
  jar: JarText
  reading: Reading
  readAt?: string | null
  onUsagePage?: () => void
}) {
  const plan = isCli(provider.kind) && !provider.base_url
  const now = provider.enabled === false ? 'switched off' : said
  const paid = [paidOf(provider), isExperimental(provider.kind) && 'experimental', isDefault && 'default']
  return (
    <>
      <h2 id="mp-reading-title" tabIndex={-1}>
        {provider.name}
      </h2>
      <p className="muted">
        {paid.filter(Boolean).join(', ')} · {provider.off_why ? 'no longer supported' : now}
      </p>
      {plan && jar.left !== null && <p className="muted">{leftIn(jar, reading, readAt)}</p>}
      {plan && onUsagePage && (
        <button type="button" className="link-btn" onClick={onUsagePage}>
          See it in Usage
        </button>
      )}
    </>
  )
}
