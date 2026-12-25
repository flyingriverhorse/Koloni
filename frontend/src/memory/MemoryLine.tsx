import { useState } from 'react'
import { api } from '../api/client'
import type { Message } from '../api/types'
import { useApp } from '../state/store'
import { findRecord } from './memoryText'
import { Evidence, RecordBody } from './RecordCard'
import { useAsk } from './useAsk'

/**
 * KOLONİ's line in the chat on the project's memory: "Learned: …", a sentence an agent wrote by itself - with Undo,
 * which also brings back the one it replaced - and "From memory: …", what the Orchestrator looked up. See unfolds
 * those records here. How a sentence stands now is read off the memory, so an Undo on the page shows here too.
 */
export function MemoryLine({ message, ids }: { message: Message; ids: string[] }) {
  const memory = useApp(s => s.memory)
  const { busy, error, ask } = useAsk()
  const [open, setOpen] = useState(false)
  const learned = message.content.startsWith('Learned: ')
  const records = memory ? ids.flatMap(id => findRecord(memory, id) ?? []) : []
  const stands = learned ? records[0]?.status : undefined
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
        <button type="button" className="usage-open" aria-expanded={open} onClick={() => setOpen(!open)}>
          See
        </button>
        {learned && (stands === undefined || stands === 'active') && (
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
        (records.length > 0 ? (
          records.map(record => (
            <div key={record.id} className="msg-quote">
              <RecordBody record={record} />
              {record.source && <Evidence record={record} />}
            </div>
          ))
        ) : (
          <p>{memory ? 'It is no longer on the Memory page.' : 'Reading the project’s memory…'}</p>
        ))}
    </div>
  )
}
