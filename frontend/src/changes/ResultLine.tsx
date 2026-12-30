import { type ReactNode, useState } from 'react'
import { api } from '../api/client'
import type { Merge } from '../api/types'
import { showPage, useGit, useScm } from '../git/scm'
import { useAsk } from '../memory/useAsk'
import { CardMore } from '../shell/CardMore'
import { useApp } from '../state/store'
import { whereNow, whose } from './cameIn'

const open = (path: string) => useApp.getState().openFiles(path)

/** What a branch's work is now that the user, or the Orchestrator, took its commit back; null while it stands. */
function useBack({ commit }: Merge, files: Merge['files']): string | null {
  // (`git` tool's revert, app/agent/git_tool_mixin.py: "Reverted <id>: its revert is commit ...")
  const said = `Reverted ${commit?.sha?.slice(0, 12)}:`
  const reverted = useApp(s => s.conv?.toolCalls.some(call => call.result?.startsWith(said)))
  if (reverted) return 'Taken back out since: your folder is without it again.'
  if (!commit?.undone) return null
  const [it, is, them] =
    files.length === 1 && files[0].kind !== 'deleted'
      ? [`${files[0].path} itself`, 'is', 'it']
      : ['The changes themselves', 'are', 'them']
  return `Undone: taken out of the project's history. ${it} ${is} still in your folder: throw ${them} away under Changes if you do not want ${them}.`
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

/**
 * Undo: of a commit, Source control's own (its changes stay in the folder); of work put in with no commit, every file
 * as it was before.
 */
function useUndo(merge: Merge, projectId: string) {
  const { ask, ...asked } = useAsk()
  const putIn = merge.commit?.state === 'put_in'
  const undo = async () => {
    if (putIn) return void (await api.post(`/merges/${merge.id}/undo`)) // (what comes of it arrives as events)
    await api.post(`/projects/${projectId}/git/commit/undo`, { sha: merge.commit!.sha })
    useScm.getState().readAgain()
  }
  const title = putIn
    ? 'Every file as it was before this work went in; it waits on its card again.'
    : "Taken out of the project's history; the files stay in your folder, under Changes."
  return { ...asked, title, undo: () => void ask(undo) }
}

/**
 * Another commit came after it: only the last one can be taken back - the server holds to it too. (An older one is what
 * the page read before this one was made.)
 */
function useCovered({ commit, decided_at: at }: Merge, projectId: string) {
  const last = useGit(projectId)?.current
  return (
    commit?.state === 'committed' &&
    !!last?.last_at &&
    !commit.sha!.startsWith(last.sha) &&
    Date.parse(last.last_at) > Date.parse(at ?? '')
  )
}

/**
 * Work that came into the project, in one plain line: what is in the folder now and whose it is, with Open and Undo -
 * and once undone, that. `children`: how it went in - its commit, its branch, in whose words -, under Details.
 */
export function ResultLine({ merge, name, children }: { merge: Merge; name: string; children: ReactNode }) {
  const [listed, setListed] = useState(false)
  const projectId = useApp(s => s.conv?.conversation.project_id ?? '')
  const { busy, error, title, undo } = useUndo(merge, projectId)
  const covered = useCovered(merge, projectId)
  const files = merge.files.filter(file => file.state === 'applied')
  const there = files.filter(file => file.kind !== 'deleted')
  const back = useBack(merge, files)
  return (
    <div className="result-line" role="group" aria-label={`What ${name} made`}>
      <div>{back ?? `${whereNow(files)} ${whose(files, name)}`}</div>
      <div className="change-actions">
        {back ? (
          merge.commit?.undone && (
            <button type="button" className="btn btn-small" onClick={() => showPage('changes')}>
              Show Changes
            </button>
          )
        ) : (
          <>
            <Open there={there} listed={listed} onList={() => setListed(!listed)} />
            {!covered && (
              <button type="button" className="btn btn-small" title={title} disabled={busy} onClick={undo}>
                Undo
              </button>
            )}
          </>
        )}
      </div>
      {listed && !back && <FileList there={there} />}
      <CardMore>
        {children}
        {covered && !back && (
          <div className="muted cmd-approval-note">
            More was committed after it, so it cannot be undone from here: ask the Orchestrator to take it back.
          </div>
        )}
      </CardMore>
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}
