import { Check, Circle } from '@phosphor-icons/react'
import { type FormEvent, type ReactNode, useEffect, useState } from 'react'
import { errorText } from '../api/client'
import type { FirstRun, FolderBrowse, Health, Provider } from '../api/types'
import type { Have } from '../models/AddProvider'
import { paidOf } from '../models/cards'
import { runsOn } from '../models/ModelPicker'
import { Commands } from '../models/Setup'
import { onlySeeded, unreachable } from './firstRun'
import { FolderBrowser } from './FolderBrowser'
import { modelName } from './modelName'

const KEY = 'koloni-first-steps'

/** What a newcomer has: each opens its own next step on the Models page. */
const HAVE: [Have, string, string][] = [
  ['plan', 'A subscription', 'Claude, ChatGPT, GitHub Copilot or Google'],
  ['key', 'An API key', 'You pay for what you use'],
  ['local', 'Neither', 'Run a model on this computer. Needs a strong graphics card.'],
]
const SAMPLES = [
  'Explain this project to me in plain words',
  'Write a README that says how to run it',
  'Find one small thing to improve, and do it',
]
const EMPTY_SAMPLES = [
  'Make a small web page about my favourite hobby',
  'Build a simple to-do list that runs in the browser',
  'Help me plan a small app: ask me what it should do',
]
/** What the first steps put in the message box: one is put in another's place, never over words of yours. */
export const ALL_SAMPLES = [...SAMPLES, ...EMPTY_SAMPLES]

interface Props {
  /** What /health says of the open chat's provider; null while it is not read yet. */
  health: Health | null
  /** How every provider stands; null while it is read. */
  told: FirstRun | null
  /** A folder (a project) is known. */
  project: boolean
  /** The open chat's main folder, said once the step is done; null for a plain chat. */
  folder: string | null
  /** Nothing is in that folder yet: other samples. */
  empty: boolean
  /** A message of the user's was answered, in any chat. */
  answered: boolean
  /** Whether the open conversation has a turn; undefined while that is not read yet. */
  turn: boolean | undefined
  /** Asked for again: shown even when done or hidden before, until it is hidden again. */
  again: boolean
  providers: Provider[]
  /** The open chat runs on a provider chosen for it: another default would change nothing for it, so none is offered. */
  pinned: boolean
  /** The model picked for the open chat; null: none. */
  model: string | null
  /** Opens where the chat's model is picked. */
  onPickModel: () => void
  /** A CLI's own list read, for the name of the model it runs by itself; no model is asked. */
  onNameModel: (providerId: string) => void
  /** Opens a provider's setup (`setup:<id>`), its settings (its id), or what `have` leads to. */
  onModels: (place: string) => void
  onHave: (have: Have) => void
  /** A provider made the default, and the reading on show read again. Throws ApiError with why not. */
  onUse: (providerId: string) => Promise<void>
  /** Everything read again. */
  onLook: () => Promise<void>
  /** A terminal opened with a provider's own sign-in. Throws ApiError where none can be. */
  onSignIn: (providerId: string) => Promise<void>
  onBrowse: (path: string | null) => Promise<FolderBrowse>
  onOpenFolder: (path: string) => Promise<void>
  onNewFolder: (name: string) => Promise<void>
  /** Puts a sample in the message box; it is the user who sends it. */
  onSample: (text: string) => void
  onHidden: () => void
  /** The provider they now say isn't answering (null: none): the top bar does not say it too. */
  onSaysProvider: (providerId: string | null) => void
}

/** A button of an action that may fail: not pressed twice, and why it failed beside it. */
function Do({ go, children, main = false }: { go: () => Promise<void>; children: ReactNode; main?: boolean }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const press = (button: HTMLElement) => {
    const page = button.closest<HTMLElement>('.main')
    setBusy(true)
    setError(null)
    go()
      // Where the button went with what it did, the focus goes to the page, not to nowhere.
      .then(() => {
        if (!button.isConnected) page?.focus()
      })
      .catch(err => setError(errorText(err)))
      .finally(() => setBusy(false))
  }
  return (
    <>
      <button
        type="button"
        className={main ? 'btn btn-small btn-primary' : 'btn btn-small'}
        disabled={busy}
        onClick={event => press(event.currentTarget)}
      >
        {children}
      </button>
      {error && (
        <span role="alert" className="alert">
          {error}
        </span>
      )}
    </>
  )
}

const Go = ({ go, children, main = false }: { go: () => void; children: ReactNode; main?: boolean }) => (
  <button type="button" className={main ? 'btn btn-small btn-primary' : 'btn btn-small'} onClick={go}>
    {children}
  </button>
)

const PLAN = ', with your own plan'
/** What pays for the work of a provider, as the ready line says it. */
const paidWith = (provider: Provider | undefined) =>
  !provider || (paidOf(provider) === 'subscription' && provider.base_url)
    ? ''
    : { subscription: PLAN, 'API key': ', with your own key', 'this machine': ', on this computer' }[paidOf(provider)]

/** The model the Orchestrator runs on there, as far as it is known; null: a CLI's own default nobody has named yet. */
const modelOf = ({ health, model, providers }: Props) => {
  const at = providers.find(one => one.id === health?.provider_id)
  // (/health names what a server lists or the CLI's settings say; "claude default" is no name.)
  const told = health?.model_id && !/^\w+ default$/.test(health.model_id) ? health.model_id : null
  return model ?? runsOn(at) ?? told ?? at?.own_default ?? null
}

/** The first step done: which model runs, on what, and where another is picked. */
function ModelReady(p: Props & { asking: boolean; onAsk: () => void }) {
  const { health, pinned, asking, onAsk, onPickModel, onNameModel } = p
  const id = health!.provider_id!
  const name = modelOf(p)
  const provider = p.providers.find(one => one.id === id)
  const paid = paidWith(provider)
  const unnamed = !name && provider?.kind.endsWith('_cli')
  useEffect(() => {
    if (unnamed) onNameModel(id)
  }, [unnamed, id, onNameModel])
  return (
    <>
      <p>
        <b>{health!.provider_name} is ready.</b> {pinned ? 'This chat runs' : 'New chats run'} on{' '}
        {name ? <b>{modelName(name)}</b> : 'its own default model'}
        {paid}.{' '}
        <button type="button" className="link-btn" onClick={onPickModel}>
          Change
        </button>
      </p>
      <p className="muted">
        {paid === PLAN && 'A strong model uses a small plan up faster. '}
        <button type="button" className="link-btn" aria-expanded={asking} onClick={onAsk}>
          Use something else
        </button>
      </p>
      {asking && <Question {...p} />}
    </>
  )
}

/** The one question: another provider that is ready, where there is one, then what the user has. */
function Question({
  health,
  told,
  pinned,
  onUse,
  onHave,
}: Pick<Props, 'health' | 'told' | 'pinned' | 'onUse' | 'onHave'>) {
  // (Only one known to be ready: offered another, the way out would lead back here.)
  const ready = pinned
    ? []
    : (told?.providers ?? []).filter(one => one.state === 'ready' && one.id !== health?.provider_id)
  return (
    <>
      {ready.map(one => (
        <p key={one.id}>
          <b>{one.name} is ready.</b>{' '}
          <Do main go={() => onUse(one.id)}>
            Use {one.name} for new chats
          </Do>
        </p>
      ))}
      <p className="first-step-ask">What do you already have?</p>
      <p className="muted">KOLONİ is free. The AI model behind it comes from you.</p>
      <div className="first-step-have">
        {HAVE.map(([have, name, says]) => (
          <button key={have} type="button" className="mp-way" onClick={() => onHave(have)}>
            <b>{name}</b>
            <span>{says}</span>
          </button>
        ))}
      </div>
    </>
  )
}

type Way = Pick<Props, 'onModels' | 'onLook' | 'onSignIn'> & {
  health: Health
  told: FirstRun
  byDefault: boolean
  other: ReactNode
}

/** A CLI that is there and signed out: its own sign-in in a terminal, or the command where none can be opened. */
function SignedOut({ health, told, other, onSignIn, onModels }: Way) {
  const [opened, setOpened] = useState(false)
  const id = health.provider_id!
  const how = told.providers.find(one => one.id === id)?.sign_in
  return (
    <>
      <p>{health.provider_name} is installed, but not signed in.</p>
      <div className="first-step-ways">
        {how?.terminal ? (
          <Do main go={() => onSignIn(id).then(() => setOpened(true))}>
            Open a terminal to sign in
          </Do>
        ) : (
          !how && (
            <Go main go={() => onModels(`setup:${id}`)}>
              Show how to sign in
            </Go>
          )
        )}
        {other}
      </div>
      {/* (Said once, under the last of several.) */}
      {how && (other || !how.terminal) && (
        <p className="muted">
          {how.terminal
            ? 'The command is already typed in. You sign in yourself; this page sees when you are done.'
            : 'Run this in your own terminal. You sign in yourself; this page sees when you are done.'}
        </p>
      )}
      {how && (opened || !how.terminal) && (
        <div>
          {opened && <p className="muted">No window came up? Run this in your own terminal:</p>}
          <Commands told={how} />
        </div>
      )}
    </>
  )
}

/** Why the default cannot be used yet, and the one thing to do about it. */
function NotReady(way: Way) {
  const { health, other, onModels, onLook } = way
  const name = health.provider_name
  const place = (at: string, words: string) => (
    <Go main go={() => onModels(at)}>
      {words}
    </Go>
  )
  if (health.state === 'signed_out') return <SignedOut {...way} />
  if (health.state === 'not_installed')
    return (
      <>
        <p>{name} is not installed on this computer.</p>
        <div className="first-step-ways">
          {place(`setup:${health.provider_id}`, 'Show how to install it')}
          {other}
        </div>
      </>
    )
  if (health.state === 'unknown')
    return (
      <>
        <p>
          {name} is installed. Whether it is signed in could not be checked
          {way.byDefault
            ? ': your first message will show it.'
            : '. To use it all the same, make it the default in its settings.'}
        </p>
        <div className="first-step-ways">
          {!way.byDefault && place(`setup:${health.provider_id}`, 'Open its settings')}
          <Do go={onLook}>Check again</Do>
          {other}
        </div>
      </>
    )
  return (
    <>
      <p>{unreachable(health) ? `${name} isn't answering.` : `${name} can't be used yet: ${health.error}`}</p>
      <div className="first-step-ways">
        {place(health.provider_id!, 'Open its settings')}
        <Do go={onLook}>Check again</Do>
        {other}
      </div>
    </>
  )
}

/** The first step: the model the agents run on. */
function ModelStep(p: Props & { asking: boolean; setAsking: (asking: boolean) => void }) {
  const { health, told, asking, setAsking } = p
  const question = <Question {...p} />
  if (health?.state === 'ready') return <ModelReady {...p} onAsk={() => setAsking(!asking)} />
  if (!health || !told) return <p className="muted">Looking for what is on this computer…</p>
  // KOLONİ's own Local says nothing to who set none up: the CLIs that are there do, else the question alone.
  const waiting: Health[] = onlySeeded(health, told)
    ? told.providers
        .filter(one => one.state === 'signed_out' || one.state === 'unknown')
        .map(one => ({ ...health, provider_id: one.id, provider_name: one.name, state: one.state }))
    : [health]
  if (!health.provider_id || waiting.length === 0) return question
  const other = (
    <button type="button" className="btn btn-small" aria-expanded={asking} onClick={() => setAsking(!asking)}>
      Use something else
    </button>
  )
  return (
    <>
      {waiting.map((one, at) => (
        <NotReady
          key={one.provider_id}
          {...p}
          health={one}
          told={told}
          byDefault={one === health}
          other={at === waiting.length - 1 && other}
        />
      ))}
      {asking && question}
    </>
  )
}

/** A name for a new, empty folder, and where it is made: seen before it is. */
function NewFolder({ at, onNewFolder }: { at: string; onNewFolder: Props['onNewFolder'] }) {
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const make = (event: FormEvent) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    onNewFolder(name)
      .catch(err => setError(errorText(err)))
      .finally(() => setBusy(false))
  }
  return (
    <form className="first-step-new" onSubmit={make}>
      <label htmlFor="first-folder">Name of the new folder</label>
      <div className="first-step-ways">
        <input id="first-folder" className="input" autoFocus value={name} onChange={e => setName(e.target.value)} />
        <button type="submit" className="btn btn-small btn-primary" disabled={busy || !name.trim()}>
          Make it
        </button>
      </div>
      <p className="muted">
        It is made here:{' '}
        <span className="mono">
          {at}
          {at.includes('\\') ? '\\' : '/'}
          {name.trim() || '…'}
        </span>
      </p>
      {error && (
        <p role="alert" className="alert">
          {error}
        </p>
      )}
    </form>
  )
}

/** The second step: a folder to work in, one there is or a new one. */
function FolderStep({ told, onBrowse, onOpenFolder, onNewFolder }: Props) {
  const [browsing, setBrowsing] = useState(false)
  const [naming, setNaming] = useState(false)
  return (
    <>
      <p className="muted">
        KOLONİ keeps a history of the folder (git), so changes can be taken back. It saves your files into that history
        first and leaves them where they are.
      </p>
      <div className="first-step-ways">
        <Go main go={() => setBrowsing(true)}>
          Choose a folder
        </Go>
        {told?.make_in && (
          <button type="button" className="btn btn-small" aria-expanded={naming} onClick={() => setNaming(now => !now)}>
            Make me an empty one
          </button>
        )}
      </div>
      {naming && told && <NewFolder at={told.make_in} onNewFolder={onNewFolder} />}
      {browsing && (
        <FolderBrowser
          start={null}
          onBrowse={onBrowse}
          onCancel={() => setBrowsing(false)}
          onOpen={path => onOpenFolder(path).then(() => setBrowsing(false))}
        />
      )}
    </>
  )
}

/** The third step: jobs to start from, put in the message box and never sent. */
const JobStep = ({ empty, folder, onSample }: Props) => (
  <>
    <div className="first-step-have">
      {(empty || !folder ? EMPTY_SAMPLES : SAMPLES).map(text => (
        <button key={text} type="button" className="mp-way" onClick={() => onSample(text)}>
          <span>{text}</span>
        </button>
      ))}
    </div>
    <p className="muted">
      Pick one, or write your own in the message box. Nothing starts before you press Send. Each job uses your own plan,
      key or model.
    </p>
  </>
)

const folderDone = (folder: string | null) =>
  folder ? (
    <>
      Working in{' '}
      <span className="mono" title={folder}>
        {folder}
      </span>
    </>
  ) : (
    'A project folder is added.'
  )

function stored() {
  try {
    return localStorage.getItem(KEY) === 'hidden'
  } catch {
    return false // storage is closed to the page: shown until hidden in this session
  }
}

/**
 * The first run's one path, in the middle of the canvas - on a phone, over the chat: a model, a folder, a first job. Each is
 * read from what is so, never ticked by itself, so all three done they are gone without a flag. Only the current one is
 * open. Hidden by hand, they come back only where they are asked for.
 */
export function FirstSteps(props: Props) {
  const { health, project, folder, answered, turn, again, onHidden, onSaysProvider } = props
  const [hidden, setHidden] = useState(stored)
  const ready = health?.state === 'ready'
  // Another model is being asked for: the step after it waits, folded. Of the model as it stood then: once it is another,
  // or ready, the question is over.
  const stands = `${health?.provider_id} ${health?.state}`
  const [askedAt, setAskedAt] = useState<string | null>(null)
  const asking = askedAt === stands
  const steps = [
    {
      key: 'model',
      done: ready,
      title: 'An AI model',
      body: (
        <ModelStep
          {...props}
          asking={asking}
          setAsking={now => setAskedAt(now ? stands : null)}
          onHave={have => {
            setAskedAt(null)
            props.onHave(have)
          }}
        />
      ),
    },
    {
      key: 'folder',
      done: project,
      title: project ? folderDone(folder) : 'A folder to work in',
      ask: 'Where should the work happen?',
      body: <FolderStep {...props} />,
    },
    {
      key: 'job',
      done: answered,
      title: answered ? 'Your first message was answered.' : 'Your first job',
      ask: 'What would you like done?',
      body: <JobStep {...props} />,
    },
  ]
  // (One that could not be checked is not done, and holds nothing up: the first message will show it.)
  const current = steps.findIndex(step => !step.done && !(step.key === 'model' && health?.state === 'unknown'))
  // shortcut: before the conversations are read, `turn` is false for a moment and the steps can show for that moment;
  // upgrade when the store says its list was read.
  // Over a turn they would be in its way: they stand only on a conversation with none yet, unless asked for.
  const shown = again || !(hidden || health === null || (answered && project) || turn !== false)
  const says = shown && !ready
  useEffect(() => {
    onSaysProvider(says ? (health?.provider_id ?? null) : null)
    return () => onSaysProvider(null)
  }, [says, health?.provider_id, onSaysProvider])
  if (!shown) return null
  const hide = () => {
    try {
      localStorage.setItem(KEY, 'hidden')
    } catch {
      // storage is closed to the page: hidden for this session only
    }
    setHidden(true)
  }
  return (
    <section className="first-steps" aria-label="First steps" tabIndex={-1}>
      <h2>First steps</h2>
      <ol>
        {steps.map((step, at) => (
          <li
            key={step.key}
            className={step.done ? 'first-step first-step-done' : 'first-step'}
            aria-current={at === current ? 'step' : undefined}
          >
            {step.done ? <Check size={14} aria-hidden /> : <Circle size={14} aria-hidden />}
            <div className="first-step-body">
              <span className="visually-hidden">{step.done ? 'Done: ' : 'To do: '}</span>
              {/* (The model's own words say how it stands, done too: Change is there.) */}
              {step.key === 'model' ? (
                step.body
              ) : at === current && !asking ? (
                <>
                  <p className="first-step-ask">{step.ask}</p>
                  {step.body}
                </>
              ) : (
                <span className={step.done ? undefined : 'muted'}>{step.title}</span>
              )}
            </div>
          </li>
        ))}
      </ol>
      <button
        type="button"
        className="btn btn-small"
        onClick={event => {
          // The button goes with the steps: the focus goes to the page, not to nowhere.
          event.currentTarget.closest<HTMLElement>('.main')?.focus()
          hide()
          onHidden()
        }}
      >
        Hide the first steps
      </button>
    </section>
  )
}
