import { SpeakerHigh } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { useShallow } from 'zustand/react/shallow'
import { voiceSaid } from '../shell/sections/said'
import { microphones } from './mic'
import { VoiceModels, WHERE } from './Models'
import { read, ready, useVoice, VOICES } from './voice'

const SAMPLE = 'This is how the answers will sound. Yanıtlar böyle okunacak.'

/** The microphones to choose from, the browser's own choice first. */
export function MicChoice({ id }: { id: string }) {
  const mic = useVoice(s => s.mic)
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
      onChange={event => useVoice.getState().set({ mic: event.target.value })}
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

/** Settings › Voice: the models on this computer; the rest is this browser's, for every chat. */
export function VoiceSettings() {
  // (Its settings only: what is being read changes at every key, and is none of its business.)
  const settings = useVoice(
    useShallow(s => ({ autoRead: s.autoRead, mode: s.mode, voice: s.voice, rate: s.rate, style: s.style, set: s.set })),
  )
  const { set } = settings
  const canRead = useVoice(s => ready(s, 'reading'))
  return (
    <section aria-label="Voice" className="voice-settings">
      <h2 tabIndex={-1}>Voice</h2>
      <p className="set-said">{voiceSaid(settings)}</p>
      <p className="choice-note">
        What you say is written down, and answers are read, by two models on this computer, in Turkish and English. The
        choices below are this browser’s, for every chat.
      </p>
      <div className="voice-panel">
        <div className="kicker">The models</div>
        <VoiceModels />
        <div className="muted cmd-approval-note">{WHERE} KOLONİ keeps no sound.</div>
        <fieldset className="voice-modes">
          <legend className="kicker">What is read</legend>
          {(
            [
              [
                'summary',
                'Short summary',
                'A sentence or two the Orchestrator adds to be said, read when the work ends',
              ],
              ['whole', 'Whole answer', 'Sentence by sentence, as it is written'],
            ] as const
          ).map(([value, label, note]) => (
            <label key={value} className="choice" htmlFor={`voice-${value}`}>
              <input
                id={`voice-${value}`}
                type="radio"
                name="voice-mode"
                checked={settings.mode === value}
                onChange={() => set({ mode: value })}
              />
              <span>
                {label}
                <span className="choice-note">{note}</span>
              </span>
            </label>
          ))}
        </fieldset>
        <div className="voice-fields">
          <label htmlFor="voice-mic">Microphone</label>
          <MicChoice id="voice-mic" />
          <label htmlFor="voice-voice">Voice</label>
          <select
            id="voice-voice"
            className="input"
            value={settings.voice}
            onChange={e => set({ voice: Number(e.target.value) })}
          >
            {Array.from({ length: VOICES }, (_, at) => (
              <option key={at} value={at}>
                Voice {at + 1}
              </option>
            ))}
          </select>
          <label htmlFor="voice-rate">Rate</label>
          <input
            id="voice-rate"
            type="range"
            min={0.5}
            max={2}
            step={0.1}
            value={settings.rate}
            aria-valuetext={`${settings.rate}×`}
            onChange={e => set({ rate: Number(e.target.value) })}
          />
        </div>
        <button type="button" className="btn btn-small" disabled={!canRead} onClick={() => read('preview', SAMPLE)}>
          <SpeakerHigh size={13} />
          Preview
        </button>
        <label className="voice-style" htmlFor="voice-style">
          How the Orchestrator speaks
          <textarea
            id="voice-style"
            className="input"
            rows={2}
            maxLength={300}
            value={settings.style}
            placeholder="short and friendly"
            onChange={e => set({ style: e.target.value })}
          />
          <span className="choice-note">Sent with your message when a short summary is to be read.</span>
        </label>
      </div>
    </section>
  )
}
