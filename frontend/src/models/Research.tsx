import { useCallback, useEffect, useId, useState } from 'react'
import { errorText } from '../api/client'
import type { ModelsWeb, Provider } from '../api/types'
import { useConfirm } from '../shell/Confirm'
import { dayOf } from './levels'
import type { ModelsWebCalls } from './modelsApi'

export type WebSays = ModelsWeb['says'][number]
const EVERY = 2000

/** What the web says of the models and how a research goes: read again while one is at work, and as the models that may be
 *  looked up change, or a plan was read (who would pay may be another). */
export function useWeb(
  calls: ModelsWebCalls | undefined,
  providers: Provider[],
  limits: Record<string, { read_at?: string | null } | null>,
) {
  const of = JSON.stringify([providers.map(p => [p.id, p.updated_at]), Object.values(limits).map(l => l?.read_at)])
  const [told, setTold] = useState<ModelsWeb | null>(null)
  const [failed, setFailed] = useState<string | null>(null)
  const take = useCallback((work: Promise<ModelsWeb>) => {
    work.then(
      now => {
        setTold(now)
        setFailed(null)
      },
      err => setFailed(errorText(err)),
    )
  }, [])
  const read = useCallback(() => calls && take(calls.read()), [calls, take])
  useEffect(() => void read(), [read, of])
  const working = !!told?.running
  useEffect(() => {
    if (!working) return
    const timer = setInterval(() => void read(), EVERY)
    return () => clearInterval(timer)
  }, [working, read])
  return {
    told,
    failed,
    read,
    take,
    saysOf: (name: string) => told?.says.find(one => one.name === name),
    readsOf: (name: string) => told?.running?.name === name,
  }
}

/** When the models were last looked up on the web, and how the last research ended. */
function LastLooked({ told, failed }: { told: ModelsWeb; failed: string | null }) {
  const day = told.says
    .map(one => one.day)
    .sort()
    .at(-1)
  const error = failed ?? told.error
  return (
    <>
      <span role="status" className="muted">
        {day ? `Looked up on the web on ${dayOf(day, false)}.` : 'Not looked up on the web yet.'}
        {!error && told.missed > 0 && ` The search gave no answer for ${told.missed}: theirs stayed.`}
      </span>
      {error && (
        <span role="alert" className="mp-warn">
          {error}
        </span>
      )}
    </>
  )
}

/** Research my models, or the rest of them after one that stopped: whose plan pays, or why it cannot start now. */
function ResearchButton({ told, onClick }: { told: ModelsWeb; onClick: (rest: boolean) => void }) {
  const { models, rest, why_not } = told
  const all = models === 1 ? 'the model open to agents is' : `the ${models} models open to agents are`
  const titled = (what: string) =>
    why_not ??
    `Looks up on the web what ${what} good at. It uses a little of ${told.payer}’s plan, the one with the most left.`
  const left = rest === 1 ? 'the model the last research left is' : `the ${rest} models the last research left are`
  return (
    <>
      <button
        type="button"
        className="btn"
        disabled={!!why_not}
        title={titled(rest ? left : all)}
        onClick={() => onClick(rest > 0)}
      >
        {rest ? `Research the other ${rest}` : 'Research my models'}
      </button>
      {rest > 0 && rest < models && (
        <button
          type="button"
          className="link-btn"
          disabled={!!why_not}
          title={titled(all)}
          onClick={() => onClick(false)}
        >
          or all {models}
        </button>
      )}
      {told.why_not && <span className="muted">{told.why_not}</span>}
    </>
  )
}

/** When the models were last looked up on the web, and Research my models - or how one at work goes, with Stop. */
export function ResearchLine({
  calls,
  web: { told, failed, take },
  onFile,
}: {
  calls: ModelsWebCalls | undefined
  web: ReturnType<typeof useWeb>
  /** Opens the whole file. */
  onFile: () => void
}) {
  const confirm = useConfirm()
  if (!calls) return null
  if (!told) return failed && <span className="muted">What the web says could not be read: {failed}</span>
  const { running } = told
  if (running)
    return (
      <div className="mp-research">
        <span role="status">
          Reading about {running.name}, {running.at} of {running.of}. {running.payer} pays.
        </span>
        <button type="button" className="btn btn-small" onClick={() => take(calls.stop())}>
          Stop
        </button>
      </div>
    )
  return (
    <div className="mp-research">
      <LastLooked told={told} failed={failed} />
      {told.undo && (
        <button
          type="button"
          className="btn btn-small"
          onClick={() =>
            confirm.ask(
              'Undo the last research? What you wrote in models.md since then goes too.',
              'Undo it',
              () => take(calls.undo()),
              'Leave it',
            )
          }
        >
          Undo
        </button>
      )}
      <button type="button" className="btn" onClick={onFile}>
        Read or edit it all
      </button>
      <ResearchButton told={told} onClick={rest => take(calls.research(rest))} />
      {confirm.shown()}
    </div>
  )
}

/** A page's site; null for an address that is none: it is only shown, never opened. */
function siteOf(url: string): string | null {
  try {
    return new URL(url).host
  } catch {
    return null
  }
}

/** What the web says of one model, and from which pages. */
export function FromTheWeb({ says }: { says: WebSays | undefined }) {
  return (
    <section aria-label="From the web">
      <h3>From the web</h3>
      {!says ? (
        <p className="muted">Not looked up yet.</p>
      ) : (
        <>
          <p>{says.text ?? 'Nothing found.'}</p>
          {says.sources.length > 0 && (
            <ul className="mp-sources">
              {says.sources.map(url => (
                <li key={url}>
                  {siteOf(url) ? (
                    <a href={url} target="_blank" rel="noreferrer" title={url}>
                      {siteOf(url)}
                    </a>
                  ) : (
                    url
                  )}
                </li>
              ))}
            </ul>
          )}
          <p className="muted">
            Looked up on {dayOf(says.day, false)}
            {says.text && (says.version ? `, about ${says.version}` : ', version not known')}.
            {says.yours && ' You changed it: a new research leaves it as it is.'}
          </p>
        </>
      )}
    </section>
  )
}

/** All of `models.md`, to read and edit: KOLONİ's entries, and what the user wrote beside them. */
export function ModelsFile({
  calls,
  onSaved,
  onDirty,
}: {
  calls: ModelsWebCalls
  onSaved: () => void
  onDirty: (dirty: boolean) => void
}) {
  const id = useId()
  const [was, setWas] = useState<string | null>(null)
  const [text, setText] = useState('')
  const [said, setSaid] = useState<{ ok: boolean; text: string } | null>(null)
  const open = useCallback(() => {
    calls.file().then(
      now => {
        setWas(now)
        setText(now)
        setSaid(null)
      },
      err => setSaid({ ok: false, text: errorText(err) }),
    )
  }, [calls])
  useEffect(open, [open])
  const dirty = was !== null && text !== was
  useEffect(() => {
    onDirty(dirty)
    return () => onDirty(false)
  }, [dirty, onDirty])
  async function save() {
    try {
      const now = await calls.saveFile(text, was ?? '')
      setWas(now)
      setText(now)
      setSaid({ ok: true, text: 'Saved.' })
      onSaved()
    } catch (err) {
      setSaid({ ok: false, text: errorText(err) })
    }
  }
  return (
    <>
      <h2 id="mp-reading-title" tabIndex={-1}>
        What the web says of your models
      </h2>
      <p id={`${id}-what`} className="muted">
        The file models.md. A research changes only its own entries, between their two marks; the rest is yours, and so
        is an entry you change. The Orchestrator reads the entries, as from the web.
      </p>
      <textarea
        className="input mp-file"
        aria-label="models.md"
        aria-describedby={`${id}-what`}
        spellCheck={false}
        disabled={was === null}
        value={text}
        placeholder={was === '' ? 'Nothing yet: press Research my models, or write here.' : undefined}
        onChange={e => {
          setText(e.target.value)
          setSaid(null)
        }}
      />
      <div className="mp-buttons">
        <button type="button" className="btn btn-primary" disabled={!dirty} onClick={() => void save()}>
          Save
        </button>
        <button type="button" className="btn" onClick={open}>
          {dirty ? 'Put it back' : 'Read it again'}
        </button>
        {said && (
          <span role={said.ok ? 'status' : 'alert'} className={said.ok ? 'muted' : 'mp-warn'}>
            {said.text}
          </span>
        )}
      </div>
    </>
  )
}
