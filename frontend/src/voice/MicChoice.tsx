import { useEffect, useState } from 'react'
import { microphones } from './mic'
import { useVoice } from './voice'

const keep = (mic: string) => useVoice.getState().set({ mic })

/** The microphones to choose from, the browser's own choice first. */
export function MicChoice({
  id,
  value,
  onChoose = keep,
  describedBy,
}: {
  id: string
  /** What is shown chosen, where that is not simply what is kept. */
  value?: string
  onChoose?: (mic: string) => void
  describedBy?: string
}) {
  const kept = useVoice(s => s.mic)
  const mic = value ?? kept
  const [all, setAll] = useState<{ id: string; name: string }[]>([])
  useEffect(() => {
    const look = () => void microphones().then(setAll)
    look()
    navigator.mediaDevices?.addEventListener?.('devicechange', look)
    return () => navigator.mediaDevices?.removeEventListener?.('devicechange', look)
  }, [])
  return (
    <select
      id={id}
      className="input"
      value={mic}
      aria-describedby={describedBy}
      onChange={event => onChoose(event.target.value)}
    >
      <option value="">The browser’s own choice</option>
      {/* (Chosen before, and not there now.) */}
      {mic && !all.some(one => one.id === mic) && <option value={mic}>The one you chose (not found)</option>}
      {all.map(one => (
        <option key={one.id} value={one.id}>
          {one.name}
        </option>
      ))}
    </select>
  )
}
