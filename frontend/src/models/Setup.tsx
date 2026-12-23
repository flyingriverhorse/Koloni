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
  /** What to do about it, and the command for it; on a step that is done, how to do it again (`again` opens it). */
  todo?: string
  told?: RunCommand | null
  docs?: string
  again?: string
}

interface Props {
  kind: ProviderKind
  command: string
  /** The provider as it is saved. */
  provider: Provider
  /** What was last read of the provider as saved: undefined while it is read, null where that failed. */
  avail?: Availability | null
  /** `avail` is of the provider as it was before it was saved last: not said, the new one is being read. */
  stale?: boolean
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
  if (provider.executable)
    return {
      done: false,
      label: 'Not installed',
      detail: 'nothing found at the path above',
      todo: `Correct the path above and save, or clear it to use the ${command} command on PATH.`,
    }
  return {
    done: false,
    label: 'Not installed',
    detail: `no ${command} command found`,
    ...(avail?.install && {
      told: avail.install,
      todo: 'Run this in your own terminal. Just installed it? Restart KOLONİ, or give its full path above.',
    }),
    docs: 'Install docs',
  }
}

/** Whose sign-in a signed-in CLI runs on, and the plan it names. */
const signedInAs = (kind: ProviderKind, signIn: SignIn, plan?: string | null) =>
  (kind === 'copilot_cli' ? 'on GitHub' : signIn === 'koloni' ? 'in this provider’s own folder' : 'your own sign-in') +
  (plan ? ` · ${plan}` : '')

/** Whether the form has another sign-in than the saved one: whose it is, or a model server, which needs none (its
 *  address is saved without the last slash). */
const signInUnsaved = ({ provider, address, signIn, savedSignIn }: Props) =>
  signIn !== savedSignIn || address.trim().replace(/\/+$/, '') !== (provider.base_url ?? '')

/** Why it is not known whether the CLI is signed in. */
function unknownWhy(props: Props, installed: boolean | null) {
  const { kind, command, avail } = props
  if (kind === 'agy_cli') return 'KOLONİ cannot tell: agy has its own sign-in'
  if (signInUnsaved(props)) return AFTER_SAVE
  if (installed === false) return 'looked at once it is installed'
  return avail?.installed ? `${command} did not say` : undefined
}

/** What was read of the sign-in the form has: not of one from before it was changed (only its own folder has a `login`). */
const readingOf = (props: Props) =>
  !signInUnsaved(props) && (props.signIn === 'koloni') === !!props.avail?.login ? props.avail : null

/** How to sign in: in the provider's own folder (`login`), or as the CLI always does. */
function signInWith({ command, cmd }: RunCommand, own: boolean) {
  const shell = cmd ? 'PowerShell or Command Prompt' : 'terminal'
  if (!own) return `Run this in your own ${shell}: it opens your browser to sign in.`
  const run = 'it opens your browser to sign in, once for this provider.'
  // (On Windows the folder is set for the whole window; elsewhere for this one command.)
  if (!command.startsWith('$env:')) return `Run this in your own ${shell}: ${run}`
  return `Run this in a new terminal window (${cmd ? shell : 'PowerShell'}): ${run} Close that window afterwards: it stays on this provider’s folder.`
}

function signInStep(props: Props, installed: boolean | null): Step {
  const avail = installed ? readingOf(props) : null
  const told = avail?.login ?? avail?.sign_in
  const how = told && { told, todo: signInWith(told, !!avail?.login), docs: 'Sign-in docs' }
  if (avail?.signed_in)
    return {
      done: true,
      label: 'Signed in',
      detail: signedInAs(props.kind, props.signIn, avail.plan),
      ...(how && {
        ...how,
        todo: `Your browser may still be on another account: switch it there first. ${how.todo}`,
        again: 'To sign in again, or with another account',
      }),
    }
  if (avail?.signed_in === false) return { done: false, label: 'Not signed in', ...how }
  return {
    done: null,
    label: 'Not known if signed in',
    detail: unknownWhy(props, installed),
    ...(how && { ...how, todo: `If it is not: ${how.todo}` }),
  }
}

/** What the CLI needs, step by step. On a model server of the user's own, once saved, nothing is signed in to. */
function stepsOf(props: Props): Step[] {
  const install = installStep(props)
  const served = props.address.trim() && props.kind !== 'agy_cli' && !signInUnsaved(props)
  return served ? [install] : [install, signInStep(props, install.done)]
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

/** What to do for a step, with the command for it, where there is one. */
const StepDo = ({ step }: { step: Step }) => (
  <div className="cli-setup-do">
    <p>{step.todo}</p>
    {step.told && (
      <>
        <Commands told={step.told} />
        <a href={step.told.docs} target="_blank" rel="noreferrer">
          {step.docs}
        </a>
      </>
    )}
  </div>
)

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
      {step.again ? (
        <details className="cli-setup-again">
          <summary>{step.again}</summary>
          <StepDo step={step} />
        </details>
      ) : (
        step.todo && <StepDo step={step} />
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
  const { avail, stale, onCheck } = props
  const [open, setOpen] = useState(false)
  const [checking, setChecking] = useState(false)
  const reading = stale || avail === undefined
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
  // (Said while it checks too: the count said again after it is heard, also where nothing changed.)
  const said = reading ? 'looking…' : checking ? 'checking…' : countOf(steps)
  return (
    <section className="cli-setup provider-note" aria-label="Setup" tabIndex={-1}>
      <SetupHead said={said} ready={ready} open={open} onOpen={setOpen} />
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
