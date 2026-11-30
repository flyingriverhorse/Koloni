import { X } from '@phosphor-icons/react'
import { AllowList } from '../commands/AllowList'
import { Modal } from '../shell/Modal'
import { useApp } from '../state/store'

/**
 * A chat with no folder has no Project page: ⚙ beside the folder button opens this window instead (0.1.11) - what runs
 * without asking in it, each rule removed at once (nothing to save, so nothing to lose by closing it).
 */
export function ChatRuns({ hidden, onClose }: { hidden?: boolean; onClose: () => void }) {
  const conv = useApp(s => s.conv)
  if (!conv || conv.conversation.project_id !== null) return null
  const id = conv.conversation.id
  const store = useApp.getState()
  return (
    <Modal
      labelledBy="chat-runs-title"
      className="settings-page project-page chat-runs"
      hidden={hidden}
      onDismiss={onClose}
    >
      <div className="settings-head">
        <h2 id="chat-runs-title">Runs without asking in this chat</h2>
        <span className="muted settings-order">{conv.conversation.title} · no folder</span>
        <button type="button" className="icon-btn" aria-label="Close" onClick={onClose}>
          <X size={14} />
        </button>
      </div>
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
    </Modal>
  )
}
