import { expect, test } from 'vitest'
import { RATE, resampler } from './mic'

const tone = (rate: number, hertz: number, seconds: number) =>
  Float32Array.from({ length: rate * seconds }, (_, at) => Math.sin((2 * Math.PI * hertz * at) / rate) / 2)

test.each([48_000, 44_100, 16_000, 8_000])('a sound at %i Hz keeps its length and its pitch at 16 kHz', from => {
  const whole = tone(from, 200, 1)
  const at16k = resampler(from)
  // (In pieces, as the microphone gives it: they join with no gap.)
  const out: number[] = []
  for (let at = 0; at < whole.length; at += 2048) out.push(...at16k(whole.slice(at, at + 2048)))
  expect(Math.abs(out.length - RATE)).toBeLessThanOrEqual(1)
  const rises = out.filter((one, at) => at > 0 && out[at - 1] < 0 && one >= 0).length
  expect(Math.abs(rises - 200)).toBeLessThanOrEqual(1)
  expect(Math.max(...out)).toBeGreaterThan(14_000)
})

test('a sound too loud is cut at the most 16 bits hold', () => {
  expect([...resampler(RATE)(Float32Array.from([2, -2, 0]))]).toEqual([32767, -32767, 0])
})
