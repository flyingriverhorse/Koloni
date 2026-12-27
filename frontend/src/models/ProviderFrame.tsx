import type { ReactNode } from 'react'
import type { Provider } from '../api/types'
import { count } from '../board/columns'
import { Hint } from '../shell/Hint'
import { Jar } from '../usage/Jar'
import { readAgo } from '../usage/limitsText'
import { OFF_MEANS, paidOf, type Reading } from './cards'
import { isExperimental } from './experimental'
import type { JarText } from './modelText'

const PAID = { subscription: 'Subscription', 'API key': 'API key', 'this machine': 'This computer' }

interface Props {
  provider: Provider
  isDefault: boolean
  jar: JarText
  reading: Reading
  /** When its plan was last read: said in sight, so an old reading does not pass for now's. */
  readAt?: string | null
  /** Its settings are open beside. */
  open: boolean
  signedOut: boolean
  busy: boolean
  /** Reads its plan afresh; without one, `onCheck` looks again whether it can be used. No model is run, but for Claude
   *  Code's plan: one short request. */
  onRead?: () => void
  onCheck: () => void
  onOpen: (at?: 'limits' | 'setup') => void
  onSwitch: (on: boolean) => void
  /** Why its switch, or a change of one of its models, did not take. */
  error?: string | false
  /** Its models' cells. */
  children: ReactNode
}

/** What stands in the way of a provider, in sight: a plan not read, a limit it cannot keep, its key, agy's terms, a CLI
 *  version that runs the old way. The rest is behind its ⓘ. */
function notesOf(provider: Provider, reading: Reading) {
  // shortcut: told apart by the backend's words (`cli_surface.checked`); send a flag if they change.
  const oldWay = provider.version_note?.endsWith('the old way')
  const plan = paidOf(provider) === 'subscription'
  const inSight = [
    provider.off_why,
    reading.failed,
    !plan && reading.more,
    provider.key_warning,
    // Antigravity's terms, section 6: said on or off, so switching it on is an informed choice.
    provider.kind === 'agy_cli' &&
      'Google’s terms forbid using Antigravity through another app; your Google account may be suspended.',
    oldWay && provider.version_note,
  ].filter((note): note is string => !!note)
  const aside = [plan && reading.more, !oldWay && provider.version_note].filter((note): note is string => !!note)
  return { inSight, aside }
}

function BarAction({ provider, signedOut, busy, onRead, onCheck, onOpen }: Omit<Props, 'children'>) {
  if (signedOut)
    return (
      <button
        type="button"
        className="btn btn-small"
        aria-label={`Sign in to ${provider.name}`}
        onClick={() => onOpen('setup')}
      >
        Sign in
      </button>
    )
  // What reading Claude Code's costs is said beside it: one turn of its plan.
  const cost = onRead && provider.kind === 'claude_cli' ? `mp-cost-${provider.id}` : undefined
  return (
    <>
      <button
        type="button"
        className="btn btn-small"
        aria-label={onRead ? `Read ${provider.name}’s plan now` : `Check ${provider.name}`}
        aria-describedby={cost}
        title={onRead ? undefined : 'Looks again whether it can be used now; no model is run'}
        disabled={busy}
        onClick={onRead ?? onCheck}
      >
        {onRead ? (busy ? 'Reading…' : 'Read now') : busy ? 'Checking…' : 'Check'}
      </button>
      {cost && (
        <span id={cost} className="mp-cost">
          one short request
        </span>
      )}
    </>
  )
}

/** The wooden bar: its name, how it is paid, reading its plan (or Check), its settings and its switch. */
function Bar({ aside, ...props }: Omit<Props, 'children'> & { aside: string[] }) {
  const { provider, isDefault, jar, readAt, open, onOpen, onSwitch } = props
  const off = provider.enabled === false
  const many = provider.models.length
  const says = [
    off ? 'Off: nothing new starts here' : PAID[paidOf(provider)],
    many > 0 && count(many, 'model'),
    isDefault && 'default',
    readAt && jar.left !== null && readAgo(readAt),
  ]
  return (
    <div className="mp-bar">
      <button type="button" className="mp-bar-name" aria-current={open || undefined} onClick={() => onOpen()}>
        {provider.name}
      </button>
      <span className="mp-bar-says">
        {says.filter(Boolean).join(', ')}
        {isExperimental(provider.kind) && <span className="tag">Experimental</span>}
      </span>
      {!off && <BarAction {...props} />}
      {aside.length > 0 && (
        <Hint>
          {aside.map(note => (
            <span key={note} className="hint-para">
              {note}
            </span>
          ))}
        </Hint>
      )}
      <button
        type="button"
        className="btn btn-small"
        aria-label={`Settings of ${provider.name}`}
        onClick={() => onOpen()}
      >
        Settings
      </button>
      <input
        type="checkbox"
        role="switch"
        className="switch"
        aria-label={`${provider.name} on`}
        title={provider.off_why ?? OFF_MEANS}
        checked={!off}
        disabled={!!provider.off_why}
        onChange={e => onSwitch(e.target.checked)}
      />
    </div>
  )
}

/** One provider as a frame of the hive: how it is paid and its switch on the bar, its jar, and its models' cells. */
export function ProviderFrame({ children, ...props }: Props) {
  const { provider, jar, reading, open, onOpen, error } = props
  const { inSight, aside } = notesOf(provider, reading)
  const looks = [
    provider.models.length < 2 && 'mp-lone',
    provider.enabled === false && 'mp-off',
    open && 'mp-frame-open',
  ]
  return (
    <section
      id={`provider-${provider.id}`}
      className={['mp-frame', ...looks].filter(Boolean).join(' ')}
      aria-label={provider.name}
    >
      <Bar aside={aside} {...props} />
      {inSight.map(note => (
        <p key={note} className="mp-note">
          {note}
        </p>
      ))}
      {error && (
        <p role="alert" className="mp-note">
          {error}
        </p>
      )}
      <div className="mp-in">
        <button
          type="button"
          className="mp-jar"
          aria-label={`Limits of ${provider.name}: ${jar.big} ${jar.under}${jar.credits ? `, ${jar.credits}` : ''}`}
          onClick={() => onOpen('limits')}
        >
          <Jar large={false} left={jar.left} big={jar.big} word={jar.word} mark={jar.mark} />
          <span>
            {jar.under}
            {jar.credits && <b>{jar.credits}</b>}
          </span>
        </button>
        {children}
      </div>
    </section>
  )
}
