import { SpeakerHigh } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { useShallow } from 'zustand/react/shallow'
import { voiceSaid } from '../shell/sections/said'
import { microphones } from './mic'
import { MicTry } from './MicTry'
import { VoiceModels, WHERE } from './Models'
import { PAUSES, read, ready, useVoice, VOICES } from './voice'
import { ReadFailed } from './VoiceControls'
import { WrittenBy } from './WrittenBy'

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
    useShallow(s => ({
      autoRead: s.autoRead,
      mode: s.mode,
      voice: s.voice,
      rate: s.rate,
      interrupt: s.interrupt,
      pause: s.pause,
      style: s.style,
      set: s.set,
    })),
  )
  const { set } = settings
  const canRead = useVoice(s => ready(s, 'reading'))
  const soon = useRef<ReturnType<typeof setTimeout>>(undefined)
  // (Settings closed: nothing is read any more.)
  useEffect(() => () => clearTimeout(soon.current), [])
  function listen() {
    clearTimeout(soon.current)
    read('preview', SAMPLE)
  }
  /** The choice as it sounds: once it rests, so that arrow keys through ten voices do not have each of them made. */
  function choose(change: { voice: number } | { rate: number }) {
    set(change)
    clearTimeout(soon.current)
    soon.current = setTimeout(listen, 200)
  }
  /** The slider let go: the browser's own `change`, which React gives only as every step on the way (`onChange`). */
  function letGo(slider: HTMLInputElement | null) {
    const chosen = () => choose({ rate: Number(slider!.value) })
    slider?.addEventListener('change', chosen)
    return () => slider?.removeEventListener('change', chosen)
  }
  return (
    <section aria-label="Voice" className="voice-settings">
      <h2 tabIndex={-1}>Voice</h2>
      <p className="set-said">{voiceSaid(settings)}</p>
      <p className="choice-note">
        What you say is written down, and answers are read, by two models on this computer, in Turkish and English. The
        choices below the models are this browser’s, for every chat.
      </p>
      <div className="voice-panel">
        <div className="kicker">The models</div>
        <VoiceModels />
        <div className="muted cmd-approval-note">{WHERE} KOLONİ keeps no sound.</div>
        <WrittenBy />
        <fieldset className="voice-modes">
          <legend className="kicker">What is read</legend>
          {(
            [
              [
                'summary',
                'Summary',
                'What the Orchestrator adds to be said, longer for a long answer; read when the work ends',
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
          <MicTry />
          <label htmlFor="voice-voice">Voice</label>
          <select
            id="voice-voice"
            className="input"
            value={settings.voice}
            onChange={e => choose({ voice: Number(e.target.value) })}
          >
            {Array.from({ length: VOICES }, (_, at) => (
              <option key={at} value={at}>
                Voice {at + 1}
              </option>
            ))}
          </select>
          <label htmlFor="voice-rate">Rate</label>
          <input
            ref={letGo}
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
        <div className="voice-model-act">
          <button type="button" className="btn btn-small" disabled={!canRead} onClick={listen}>
            <SpeakerHigh size={13} />
            Listen
          </button>
          {!canRead && <span className="muted">To hear the voice, download “Reads aloud” above.</span>}
        </div>
        <ReadFailed />
        <label className="choice">
          <input type="checkbox" checked={settings.interrupt} onChange={e => set({ interrupt: e.target.checked })} />
          <span>
            Let me interrupt while it reads
            <span className="choice-note">
              Off, only the words to stop (“Dur”, “Stop”) cut in: for loud speakers whose sound the microphone hears.
            </span>
          </span>
        </label>
        <label className="voice-style" htmlFor="voice-pause">
          How long it waits when you pause
          <select
            id="voice-pause"
            className="input"
            value={settings.pause}
            onChange={e => set({ pause: Number(e.target.value) })}
          >
            {PAUSES.map(([seconds, label]) => (
              <option key={seconds} value={seconds}>
                {label}
              </option>
            ))}
          </select>
          <span className="choice-note">
            In a talk: after it, what you said is sent. In the middle of a sentence it waits 4 seconds.
          </span>
        </label>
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
          <span className="choice-note">Sent with your message when a summary is to be read.</span>
        </label>
      </div>
    </section>
  )
}
