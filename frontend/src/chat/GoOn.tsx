import { Fragment, useEffect, useState } from 'react'
import { api } from '../api/client'
import type { GoOnModel, GoOnOffer } from '../api/types'
import { useAsk } from '../memory/useAsk'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { when } from './planLimits'

const urlOf = (cid: string) => `/conversations/${cid}/go-on`

interface Ask {
  cid: string
  busy: boolean
  ask: ReturnType<typeof useAsk>['ask']
}

/** "It goes on at 14:00.", with Cancel: what starts by itself once the plan is back, and the way to call it off. */
function GoesOnAt({ said, cid, busy, ask }: Ask & { said: string }) {
  return (
    <p className="card-said">
      {said}.{' '}
      <button
        type="button"
        className="btn btn-small"
        disabled={busy}
        onClick={() => void ask(() => api.delete(urlOf(cid)))}
      >
        Cancel
      </button>
    </p>
  )
}

/** Reports that wait for the Orchestrator's plan, under the chat's newest turn. */
export function ReportsWait({ state }: { state: ConvState }) {
  const { busy, error, ask } = useAsk()
  const wait = state.planWait!
  return (
    <div role="status" className="cmd-approval card-tell">
      <GoesOnAt
        said={`${wait.plan}'s limit is reached. The reports that wait are read ${when(wait.at)}`}
        {...{ cid: state.conversation.id, busy, ask }}
      />
      {error && <Refused error={error} />}
    </div>
  )
}

const Refused = ({ error }: { error: string }) => (
  <p role="alert" className="alert">
    {error}
  </p>
)

const NONE: GoOnOffer = { same: false, first: null, more: [] }
const noneOf = ({ same, first, more }: GoOnOffer) => !same && !first && !more.length

/** The models that can take the work up now, read again as the wait changes (`at`); null: not read yet. */
function useOffer(cid: string, at: string | undefined) {
  const [offer, setOffer] = useState<GoOnOffer | null>(null)
  useEffect(() => {
    let here = true
    api.get<GoOnOffer>(urlOf(cid)).then(
      got => here && setOffer(got),
      () => here && setOffer(NONE),
    )
    return () => void (here = false)
  }, [cid, at])
  return offer
}

/** How many of a provider's models "More models" shows before the rest are folded. */
const FEW = 3

/** A press a model: the chat's own (`same`), the first of your "Strongest" with room, the others folded: by provider, the
 *  first `FEW` of each in the order they came (the user's ranking, else the catalogue's, strongest first). */
function Ways({ offer, cid, busy, ask }: Ask & { offer: GoOnOffer }) {
  const goOn = useApp(s => s.goOn)
  const { same, first, more } = offer
  const ids = [...new Set(more.map(one => one.provider_id))]
  const byProvider = ids.map(id => more.filter(one => one.provider_id === id))
  const press = (label: string, to?: GoOnModel) => (
    <button
      key={label}
      type="button"
      className="btn btn-small"
      disabled={busy}
      onClick={() => void ask(() => goOn(cid, to && { provider_id: to.provider_id, model: to.model }))}
    >
      {label}
    </button>
  )
  const pressOf = (one: GoOnModel) =>
    press(one.model ? `${one.provider} · ${one.model}` : `${one.provider}’s own default`, one)
  return (
    <div className="go-on">
      {same && press('Go on')}
      {first && press(`Go on with ${first.model ?? first.provider}`, first)}
      {more.length > 0 && (
        <details>
          <summary>{first ? 'More models' : 'Go on with another model'}</summary>
          <div className="go-on">
            {byProvider.map(all => (
              <Fragment key={all[0].provider_id}>
                {all.slice(0, FEW).map(pressOf)}
                {all.length > FEW && (
                  <details>
                    <summary>{`${all.length - FEW} more of ${all[0].provider}’s`}</summary>
                    <div className="go-on">{all.slice(FEW).map(pressOf)}</div>
                  </details>
                )}
              </Fragment>
            ))}
          </div>
        </details>
      )}
    </div>
  )
}

/**
 * How work its Orchestrator's plan cut short goes on, under the chat's newest turn: by itself at the plan's reset, or at
 * your press now, with the chat's model or another that has room. `step`: what to do where none of these is there.
 */
export function GoOn({ state, said, step }: { state: ConvState; said: string; step: string }) {
  const { busy, error, ask } = useAsk()
  const cid = state.conversation.id
  const wait = state.planWait?.cut ? state.planWait : null
  const read = useOffer(cid, wait?.at)
  const offer = read && { ...read, same: read.same && !wait } // (waited for, it does by itself)
  return (
    <>
      {wait ? (
        <GoesOnAt said={`${said} It goes on ${when(wait.at)}`} {...{ cid, busy, ask }} />
      ) : (
        <p className="card-said">{said}</p>
      )}
      {offer && noneOf(offer) && !wait && <p className="card-said">{step}</p>}
      {offer && !noneOf(offer) && <Ways {...{ offer, cid, busy, ask }} />}
      {error && <Refused error={error} />}
    </>
  )
}
