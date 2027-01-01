import { type ReactNode, useState } from 'react'
import { api } from '../api/client'
import type { Merge } from '../api/types'
import { showPage, useScm } from '../git/scm'
import { useAsk } from '../memory/useAsk'
import { CardMore } from '../shell/CardMore'
import { useApp } from '../state/store'
import { outAgain, wentIn, whose } from './cameIn'

const open = (path: string) => useApp.getState().openFiles(path)

/** Its commit was taken back since, by Undo or by the Orchestrator: it is out of the folder again. */
function useBack({ commit }: Merge): boolean {
  // (`git` tool's revert, app/agent/git_tool_mixin.py: "Reverted <id>: its revert is commit ...")
  const said = `Reverted ${commit?.sha?.slice(0, 12)}:`
  return useApp(s => s.conv?.toolCalls.some(call => call.result?.startsWith(said))) || !!commit?.undone
}

/** Open: the one file, or - of several - the list of them. */
function Open({ there, listed, onList }: { there: Merge['files']; listed: boolean; onList: () => void }) {
  if (there.length === 0) return null
  const one = there.length === 1
  return (
    <button
      type="button"
      className="btn btn-small"
      aria-expanded={one ? undefined : listed}
      onClick={() => (one ? open(there[0].path) : onList())}
    >
      Open
    </button>
  )
}

/** The files that are there now, each a press away. */
const FileList = ({ there }: { there: Merge['files'] }) => (
  <ul className="result-files">
    {there.map(({ path }) => (
      <li key={path}>
        <button type="button" className="link-btn mono" onClick={() => open(path)}>
          {path}
        </button>
      </li>
    ))}
  </ul>
)

/** Undo: of a commit, a commit that reverts it; of work put in with no commit, every file as it was before. */
function useUndo(merge: Merge) {
  const { ask, ...asked } = useAsk()
  const undo = async () => {
    await api.post(`/merges/${merge.id}/undo`) // (what comes of it arrives as events)
    useScm.getState().readAgain()
  }
  const title =
    merge.commit?.state === 'put_in'
      ? 'Every file as it was before this work went in; it waits on its card again.'
      : 'Every file as it was before this work went in, by a commit of its own: the history keeps both.'
  return { ...asked, title, undo: () => void ask(undo) }
}

/**
 * Work that came into the project, in one plain line: what went into the folder and whose it is, with Open and Undo -
 * and once undone, that. `children`: how it went in - its commit, its branch, in whose words -, under Details.
 */
export function ResultLine({ merge, name, children }: { merge: Merge; name: string; children: ReactNode }) {
  const [listed, setListed] = useState(false)
  const { busy, error, title, undo } = useUndo(merge)
  const files = merge.files.filter(file => file.state === 'applied')
  const there = files.filter(file => file.kind !== 'deleted')
  const back = useBack(merge)
  return (
    <div className="result-line" role="group" aria-label={`What ${name} made`}>
      <div role="status">{back ? outAgain(files) : `${wentIn(files)} ${whose(files, name)}`}</div>
      {!back && (
        <div className="change-actions">
          <Open there={there} listed={listed} onList={() => setListed(!listed)} />
          <button type="button" className="btn btn-small" title={title} disabled={busy} onClick={undo}>
            Undo
          </button>
        </div>
      )}
      {error && !back && (
        <div role="alert" className="alert">
          {error}{' '}
          <button type="button" className="btn btn-small" onClick={() => showPage('changes')}>
            Show Changes
          </button>
        </div>
      )}
      {listed && !back && <FileList there={there} />}
      <CardMore>{children}</CardMore>
    </div>
  )
}
