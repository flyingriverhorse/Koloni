// The microphone's sound (src/voice/mic.ts): handed to the page as it comes, some twenty times a second.
registerProcessor(
  'mic',
  class extends AudioWorkletProcessor {
    held = new Float32Array(2048)
    at = 0

    process([[sound]]) {
      if (sound) {
        if (this.at + sound.length > this.held.length) {
          this.port.postMessage(this.held.slice(0, this.at))
          this.at = 0
        }
        this.held.set(sound, this.at)
        this.at += sound.length
      }
      return true
    }
  },
)
