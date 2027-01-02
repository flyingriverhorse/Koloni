import { afterEach, expect, test, vi } from 'vitest'

afterEach(() => vi.useRealTimers())

const frame = () =>
  new Promise<boolean>(done => {
    requestAnimationFrame(() => done(true))
    setTimeout(() => done(false), 1000)
  })

test.each([
  [
    'something with the focus taken off',
    () => {
      const button = document.body.appendChild(document.createElement('button'))
      button.focus()
      button.remove()
    },
  ],
  ['a frame asked for', () => void requestAnimationFrame(() => {})],
])('%s under fake timers leaves the page its frames', async (_, act) => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  act()
  vi.useRealTimers()
  expect(await frame()).toBe(true)
})
