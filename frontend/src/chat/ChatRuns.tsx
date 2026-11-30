import { X } from '@phosphor-icons/react'
import { AllowList } from '../commands/AllowList'
import { DraftsProvider, Modal, useClosing, useDrafts } from '../shell/Modal'
import { type ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'

/**
 * A chat with no folder has no Project page: ⚙ beside the folder button opens this window instead (0.1.11) - what runs
 * without asking in it, each rule removed or added at once; a host or a site typed and not added yet is asked about
 * before the window closes.
 */
export function ChatRuns({ hidden, onClose }: { hidden?: boolean; onClose: () => void }) {
  const conv = useApp(s => s.conv)
  if (!conv || conv.conversation.project_id !== null) return null
  // (Another chat's, its own: what was typed for one is never added to the next.)
  return <RunsWindow key={conv.conversation.id} conv={conv} hidden={hidden} onClose={onClose} />
}

function RunsWindow({ conv, hidden, onClose }: { conv: ConvState; hidden?: boolean; onClose: () => void }) {
  const drafts = useDrafts()
  const { dismiss, question } = useClosing(drafts.typed, onClose)
  const id = conv.conversation.id
  const store = useApp.getState()
  return (
    <Modal
      labelledBy="chat-runs-title"
      className="settings-page project-page chat-runs"
      hidden={hidden}
      onDismiss={dismiss}
    >
      <div className="settings-head">
        <h2 id="chat-runs-title">Runs without asking in this chat</h2>
        <span className="muted settings-order">{conv.conversation.title} · no folder</span>
        <button type="button" className="icon-btn" aria-label="Close" onClick={dismiss}>
          <X size={14} />
        </button>
      </div>
      {question}
      <DraftsProvider value={drafts.report}>
        <div className="project-page-body">
          <AllowList
            rules={conv.allowedCommands}
            web={conv.allowedWeb}
            onRemove={ruleId => void store.removeRule(ruleId)}
            onRemoveWeb={ruleId => void store.removeWebRule(ruleId)}
            onAllowHost={host => store.allowHost(id, host)}
            onAskFirst={(ruleId, askFirst) => void store.setAskFirst(ruleId, askFirst)}
            onAllowSite={(host, askFirst) => store.allowSite(id, host, askFirst)}
          />
        </div>
      </DraftsProvider>
    </Modal>
  )
}
