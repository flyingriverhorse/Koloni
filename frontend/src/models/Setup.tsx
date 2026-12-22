import { useState } from 'react'
import type { Availability, Provider } from '../api/types'
import type { ProviderKind, SignIn } from './ModelsPage'
import { Copy } from './RunIt'

type RunCommand = NonNullable<Availability['install']>

/** One step of a CLI's setup: done, missing, or (null) not known - never guessed. */
interface Step {
  done: boolean | null
  label: string
  detail?: string
  /** What to do about it, and the command for it: only where it is not done. */
  todo?: string
  told?: RunCommand | null
  docs?: string
}

interface Props {
  kind: ProviderKind
  command: string
  /** The provider as it is saved. */
  provider: Provider
  /** What was last read of the provider as saved: undefined while it is read, null where that failed. */
  avail?: Availability | null
  onCheck?: () => Promise<void>
  /** What the form says now, saved or not. */
  executable: string
  address: string
  signIn: SignIn
  savedSignIn: SignIn
}

const AFTER_SAVE = 'looked at once you save'

function installStep({ command, provider, avail, executable }: Props): Step {
  const unsaved = executable.trim() !== (provider.executable ?? '')
  const installed = unsaved ? null : (avail?.installed ?? null)
  if (installed === null)
    return { done: null, label: 'Not known if installed', detail: unsaved ? AFTER_SAVE : undefined }
  if (installed) return { done: true, label: 'Installed', detail: `the ${command} command` }
  return {
    done: false,
    label: 'Not installed',
    detail: `no ${command} command found`,
    todo: 'Run this in your own terminal. Just installed it? Restart KOLONİ, or give its full path above.',
    told: avail?.install,
    docs: 'Install docs',
  }
}

/** Whose sign-in a signed-in CLI runs on, and the plan it names. */
const signedInAs = (kind: ProviderKind, signIn: SignIn, plan?: string | null) =>
  (kind === 'copilot_cli' ? 'on GitHub' : signIn === 'koloni' ? 'in this provider’s own folder' : 'your own sign-in') +
  (plan ? ` · ${plan}` : '')

/** Why it is not known whether the CLI is signed in. */
function unknownWhy({ kind, command, avail, signIn, savedSignIn }: Props, installed: boolean | null) {
  if (kind === 'agy_cli') return 'KOLONİ cannot tell: agy has its own sign-in'
  if (signIn !== savedSignIn) return AFTER_SAVE
  if (installed === false) return 'looked at once it is installed'
  return avail?.installed ? `${command} did not say` : undefined
}

/** What was read of the sign-in the form has: not of one from before it was changed (only its own folder has a `login`). */
const readingOf = ({ avail, signIn, savedSignIn }: Props) =>
  signIn === savedSignIn && (signIn === 'koloni') === !!avail?.login ? avail : null

/** How to sign in: in the provider's own folder (`login`), or as the CLI always does. */
const signInWith = (told: RunCommand, own: boolean) =>
  `Run this in your own ${told.cmd ? 'PowerShell or Command Prompt' : 'terminal'}: it opens your browser to sign in${own ? ', once for this provider' : ''}.`

function signInStep(props: Props, installed: boolean | null): Step {
  const avail = installed ? readingOf(props) : null
  if (avail?.signed_in)
    return { done: true, label: 'Signed in', detail: signedInAs(props.kind, props.signIn, avail.plan) }
  const told = avail?.login ?? avail?.sign_in
  const how = told && { told, todo: signInWith(told, !!avail?.login), docs: 'Sign-in docs' }
  if (avail?.signed_in === false) return { done: false, label: 'Not signed in', ...how }
  return {
    done: null,
    label: 'Not known if signed in',
    detail: unknownWhy(props, installed),
    ...(how && { ...how, todo: `If it is not: ${how.todo}` }),
  }
}

/** What the CLI needs, step by step. On a model server of the user's own nothing is signed in to. */
function stepsOf(props: Props): Step[] {
  const install = installStep(props)
  return props.address.trim() && props.kind !== 'agy_cli' ? [install] : [install, signInStep(props, install.done)]
}

/** A command for the user's own terminal: PowerShell's and Command Prompt's (which takes no $env:), where they differ. */
function Commands({ told }: { told: RunCommand }) {
  const forms = told.cmd
    ? [
        ['PowerShell', told.command],
        ['Command Prompt', told.cmd],
      ]
    : [['', told.command]]
  return forms.map(([shell, command]) => (
    <div key={shell}>
      {shell && <span className="muted">{shell}</span>}
      <div className="cli-setup-cmd">
        <code className="mono">{command}</code>
        <Copy text={command} label={shell ? `Copy the ${shell} command` : undefined} />
      </div>
    </div>
  ))
}

function StepRow({ step }: { step: Step }) {
  const [mark, look] = step.done ? ['✓', 'ok'] : step.done === null ? ['?', 'unknown'] : ['!', 'missing']
  return (
    <li>
      <div className="cli-setup-row">
        <span className={`cli-setup-mark cli-setup-${look}`} aria-hidden="true">
          {mark}
        </span>
        <span>{step.label}</span>
        {step.detail && <span className="muted cli-setup-detail">{step.detail}</span>}
      </div>
      {step.told && (
        <div className="cli-setup-do">
          <p>{step.todo}</p>
          <Commands told={step.told} />
          <a href={step.told.docs} target="_blank" rel="noreferrer">
            {step.docs}
          </a>
        </div>
      )}
    </li>
  )
}

/** How far the setup is, in words: a step not known is counted neither as done nor as missing. */
function countOf(steps: Step[]) {
  const done = steps.filter(step => step.done).length
  const unknown = steps.filter(step => step.done === null).length
  if (unknown === steps.length) return 'not known yet'
  return `${done} of ${steps.length} done${unknown ? ` · ${unknown} not known` : ''}`
}

interface HeadProps {
  said: string
  ready: boolean
  open: boolean
  onOpen: (open: boolean) => void
}

/** The box's first line: how far it is; all done, the line opens the steps. */
function SetupHead({ said, ready, open, onOpen }: HeadProps) {
  return (
    <div className="cli-setup-head">
      {ready ? (
        <button type="button" aria-expanded={open} onClick={() => onOpen(!open)}>
          <span className="cli-setup-ok" aria-hidden="true">
            ✓
          </span>{' '}
          Ready
        </button>
      ) : (
        <strong>Setup</strong>
      )}
      <span className="muted">
        <span role="status">{said}</span>
        {ready && <span aria-hidden="true"> · {open ? 'hide' : 'show'}</span>}
      </span>
    </div>
  )
}

/**
 * What a CLI still needs before it runs, and how to do it: only what is missing stands open, and one line says
 * all is done. KOLONİ runs none of it.
 */
function SavedSetup(props: Props) {
  const { avail, onCheck } = props
  const [open, setOpen] = useState(false)
  const [checking, setChecking] = useState(false)
  const reading = avail === undefined
  const steps = stepsOf(props)
  const ready = !reading && steps.every(step => step.done)
  async function check() {
    if (checking || !onCheck) return
    setChecking(true)
    // (Stays open where it finds all done: the button pressed keeps the focus.)
    setOpen(true)
    await onCheck() // (never rejects: the form says what failed)
    setChecking(false)
  }
  return (
    <section className="cli-setup provider-note" aria-label="Setup" tabIndex={-1}>
      <SetupHead said={reading ? 'looking…' : countOf(steps)} ready={ready} open={open} onOpen={setOpen} />
      {!reading && (!ready || open) && (
        <>
          <ul>
            {steps.map((step, at) => (
              <StepRow key={at} step={step} />
            ))}
          </ul>
          <div className="cli-setup-foot">
            <span className="muted">KOLONİ never runs these itself.</span>
            {onCheck && (
              <button
                type="button"
                className="btn btn-small"
                // (Not `disabled`: that would take the focus off it.)
                aria-disabled={checking}
                title="Looks for the command and reads its sign-in again; no model is run"
                onClick={() => void check()}
              >
                {checking ? 'Checking…' : 'Check again'}
              </button>
            )}
          </div>
        </>
      )}
    </section>
  )
}

/** A provider's Setup; for one being added, what comes next: nothing can be looked at before it is saved. */
export function Setup({ provider, ...props }: Omit<Props, 'provider'> & { provider: Provider | null }) {
  if (provider) return <SavedSetup provider={provider} {...props} />
  return (
    <section className="cli-setup provider-note" aria-label="Setup">
      <p className="cli-setup-next">Next: once you add it, KOLONİ shows here what is still to install or sign in to.</p>
    </section>
  )
}
