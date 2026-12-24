/** The microphone, as the speech models take it: 16 kHz, one channel, 16-bit. Nothing of it is kept in the page. */

export const RATE = 16_000

/**
 * Sound at the rate `from`, at 16 kHz: each sample the mean of those it stands for, over as many pieces as it comes in.
 * shortcut: a mean lets a little of what is over 8 kHz through; a real low-pass filter if words are heard worse for it.
 */
export function resampler(from: number): (sound: Float32Array) => Int16Array<ArrayBuffer> {
  const step = from / RATE
  let [seen, made, sum, count, last] = [0, 0, 0, 0, 0]
  return sound => {
    const out: number[] = []
    for (const one of sound) {
      sum += one
      count += 1
      seen += 1
      while (seen >= (made + 1) * step) {
        if (count) last = sum / count
        out.push(Math.round(Math.max(-1, Math.min(1, last)) * 32767))
        made += 1
        sum = 0
        count = 0
      }
    }
    return Int16Array.from(out)
  }
}

/** Why the microphone did not open, in words. */
function why(err: unknown): string {
  const name = err instanceof DOMException ? err.name : ''
  if (name === 'NotAllowedError') return 'The microphone was not allowed. Allow it for this page in the browser.'
  if (name === 'NotFoundError') return 'No microphone was found.'
  if (name === 'OverconstrainedError')
    return 'The microphone you chose is not there now. Choose another in Settings › Voice.'
  if (name === 'NotReadableError') return 'The microphone could not be opened: another program may be using it.'
  return `The microphone could not be opened: ${err instanceof Error ? err.message : String(err)}`
}

/**
 * Opens the microphone (`deviceId` '': the browser's own choice), KOLONİ's voice from the speakers taken out by the
 * browser as far as it can. `onSound` gets each piece; `onGone` is told where it is unplugged. Answers what closes it;
 * throws, in words, where it does not open.
 * shortcut: the browser's own echo canceller alone, with the models' own check after it; one of KOLONİ's own if the
 * voice from the speakers is still taken for the user's.
 */
export async function openMic(
  deviceId: string,
  onSound: (sound: Int16Array<ArrayBuffer>) => void,
  onGone: () => void,
): Promise<() => void> {
  // (Not there on a page that is neither this computer's nor https.)
  if (!navigator.mediaDevices?.getUserMedia)
    throw new Error('The browser gives a page the microphone only on this computer or over https.')
  let stream: MediaStream | null = null
  let context: AudioContext | null = null
  const close = () => {
    stream?.getTracks().forEach(track => track.stop())
    void context?.close().catch(() => {})
  }
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
        ...(deviceId && { deviceId: { exact: deviceId } }),
      },
    })
    context = new AudioContext()
    await context.audioWorklet.addModule('/mic.js')
    const node = new AudioWorkletNode(context, 'mic', {
      numberOfOutputs: 0,
      channelCount: 1,
      channelCountMode: 'explicit',
    })
    const at16k = resampler(context.sampleRate)
    node.port.onmessage = (event: MessageEvent<Float32Array>) => onSound(at16k(event.data))
    context.createMediaStreamSource(stream).connect(node)
    stream.getAudioTracks()[0]?.addEventListener('ended', onGone)
    await context.resume()
  } catch (err) {
    close()
    throw new Error(why(err), { cause: err })
  }
  return close
}

/** The microphones there are. Their names are known once the page was allowed one. */
export async function microphones(): Promise<{ id: string; name: string }[]> {
  const all = (await navigator.mediaDevices?.enumerateDevices().catch(() => [])) ?? []
  // ('default' and 'communications' are Chrome's second names of others.)
  return all
    .filter(one => one.kind === 'audioinput' && one.deviceId && !['default', 'communications'].includes(one.deviceId))
    .map((one, index) => ({ id: one.deviceId, name: one.label || `Microphone ${index + 1}` }))
}
