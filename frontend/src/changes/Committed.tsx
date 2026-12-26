import type { Merge } from '../api/types'

const files = (count: number) => `${count} file${count === 1 ? '' : 's'}`
// The server's note on a commit an older card offered (`COMMIT_GONE_ON_CARD`).
const COMMIT_GONE = 'gone in 0.2.0 - commit it with git'

type Offer = NonNullable<Merge['commit']>
/** Of a merge, what it went in as: its commit, and how each of its files stands. */
type Went = Pick<Merge, 'commit'> & { files: Pick<Merge['files'][number], 'state'>[] }
// The title it went in with: its message's first line (the Orchestrator's own words, or KOLONİ's) - shown cut, as a
// merge's has no cap of its own: the commit keeps what was written.
const TITLE_SHOWN = 200
const titleOf = (offer: Offer) => {
  const title = offer.message.split('\n')[0]
  return title.length > TITLE_SHOWN ? `${title.slice(0, TITLE_SHOWN - 1)}…` : title
}

// K-dal-takim D2: the branch went to GitHub as a pull request - what was pushed, and where it is.
const pullRequest = (offer: Offer, name: string) => (
  <div className="muted cmd-approval-note" role="group" aria-label={`Pull request of ${name}'s changes`}>
    Pushed to <span className="mono">{offer.pushed}</span> as one commit (
    <span className="mono">{offer.sha?.slice(0, 10)}</span>) and opened a pull request, titled “{titleOf(offer)}”:{' '}
    <a href={offer.url ?? undefined} target="_blank" rel="noreferrer">
      {offer.url}
    </a>
    . Nothing was merged here, and KOLONİ never merges it.
    {offer.pushed_title && <div>Its pushed commit keeps the title “{offer.pushed_title}” of the first try.</div>}
    {offer.notes?.map(note => (
      <div key={note}>{note}.</div>
    ))}
    {offer.body && (
      <pre className="cmd-approval-command mono" aria-label="The pull request's text, as sent">
        {offer.body}
      </pre>
    )}
  </div>
)

/** A commit that was made: which one it is, of how many files, and what it holds - none where a
 * branch's merge brought nothing new (no sha: no commit was made, HEAD is not the merge's). */
const committed = (offer: Offer, name: string, taken: number) => (
  <div className="muted cmd-approval-note" role="group" aria-label={`Commit of ${name}'s changes`}>
    {offer.sha ? (
      <>
        Committed {files(taken)} of {name}'s as <span className="mono">{offer.sha.slice(0, 10)}</span>: {titleOf(offer)}
      </>
    ) : (
      `Nothing new of ${name}'s: the project held all of it already, so no commit was made.`
    )}
    {offer.notes?.map(note => (
      <div key={note}>{note}.</div>
    ))}
    {offer.holds && <pre className="cmd-approval-command mono">{offer.holds}</pre>}
  </div>
)

/** K48: put into the folder with no commit, beside what is not committed there. */
const putIn = (offer: Offer, name: string, taken: number) => (
  <div className="muted cmd-approval-note" role="group" aria-label={`${name}'s changes, put in uncommitted`}>
    {files(taken)} of {name}'s put into your folder with no commit, beside your own changes.
    {offer.notes?.map(note => (
      <div key={note}>{note}.</div>
    ))}
  </div>
)

/**
 * What the work went in as: a branch's merge commit, or a pull request - said; nothing to do. A card whose commit was
 * offered before 0.2.0, or could not be, says why in one line (0.2.0 offers none: commit it with git).
 */
export function Committed({ merge, name }: { merge: Went; name: string }) {
  const offer = merge.commit
  if (!offer) return null
  if (offer.state === 'pull_request') return pullRequest(offer, name)
  const taken = merge.files.filter(f => f.state === 'applied').length
  if (offer.state === 'committed') return committed(offer, name, taken)
  if (offer.state === 'put_in') return putIn(offer, name, taken)
  return (
    <div className="muted cmd-approval-note" role="group" aria-label={`Commit of ${name}'s changes`}>
      {offer.message === COMMIT_GONE
        ? `The commit this card offered is ${COMMIT_GONE}.`
        : `Not offered as a commit: ${offer.message}.`}
    </div>
  )
}
