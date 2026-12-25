import { useState } from 'react'
import { api } from '../api/client'
import type { MemoryRecord, Message } from '../api/types'
import { useApp } from '../state/store'
import { findRecord } from './memoryText'
import { Evidence, RecordBody } from './RecordCard'
import { useAsk } from './useAsk'

/**
 * KOLONİ's line in the chat on the project's memory: "Learned: …", a sentence an agent wrote by itself - with Undo,
 * which also brings back the one it replaced - and "From memory: …", what the Orchestrator looked up. See unfolds
 * those records here. How a sentence stands now is read off the memory, so an Undo on the page shows here too. One
 * that is not in it - another project's, or older than what is loaded of History - is asked for by its id.
 */
export function MemoryLine({ message, ids }: { message: Message; ids: string[] }) {
  const memory = useApp(s => s.memory)
  const projectId = useApp(s => s.projectId)
  const { busy, error, ask } = useAsk()
  const [open, setOpen] = useState(false)
  const learned = message.content.startsWith('Learned: ')
  const [others, setOthers] = useState<MemoryRecord[]>([])
  const records = memory ? ids.flatMap(id => findRecord(memory, id) ?? others.find(one => one.id === id) ?? []) : []
  const stands = learned ? records[0]?.status : undefined
  const see = () => {
    setOpen(!open)
    const missing = memory && !open ? ids.filter(id => !records.some(one => one.id === id)) : []
    if (missing.length === 0) return
    void ask(async () => {
      setOthers(await Promise.all(missing.map(id => api.get<MemoryRecord>(`/projects/${projectId}/memory/${id}`))))
    })
  }
  const undo = async () => {
    await api.post(`/memory/${ids[0]}/undo`)
    await useApp.getState().loadMemory()
  }
  return (
    <div className="msg msg-from muted" role="note">
      <span>
        {message.content}
        {stands === 'rejected' && ' · undone'}
        {stands === 'superseded' && ' · replaced since'}
        {' · '}
        <button type="button" className="usage-open" aria-expanded={open} onClick={see}>
          See
        </button>
        {/* (Every one in effect is loaded with the page: one that is not there has nothing to undo.) */}
        {learned && stands === 'active' && (
          <>
            {' · '}
            <button type="button" className="usage-open" disabled={busy} onClick={() => void ask(undo)}>
              Undo
            </button>
          </>
        )}
      </span>
      {error && (
        <span role="alert" className="alert">
          {error}
        </span>
      )}
      {open &&
        (records.length > 0
          ? records.map(record => (
              <div key={record.id} className="msg-quote">
                {record.from_project && <span className="tag">from project {record.from_project}</span>}
                <RecordBody record={record} />
                {record.source && !record.from_project && <Evidence record={record} />}
              </div>
            ))
          : !error && <p>Reading the project’s memory…</p>)}
    </div>
  )
}
