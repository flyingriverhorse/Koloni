import { act, renderHook, waitFor } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import type { Availability, Limits, Provider } from '../api/types'
import { useAvailability, useLimits } from './pageState'

const codex = { id: 'cx', name: 'Codex', kind: 'codex_cli', models: [] } as unknown as Provider

test('a late answer of what asks nobody does not take the place of the full reading begun after it', async () => {
  const [bare, whole] = [{ installed: true }, { installed: true, signed_in: true }] as unknown as Availability[]
  let late = (_told: Availability) => {}
  const onAvailability = vi.fn((_id: string, free?: boolean) =>
    free ? new Promise<Availability>(done => (late = done)) : Promise.resolve(whole),
  )
  const providers = [codex]
  const { result, rerender } = renderHook(({ opened }) => useAvailability(providers, opened, { onAvailability }), {
    initialProps: { opened: null as string | null },
  })
  rerender({ opened: 'cx' })
  await waitFor(() => expect(result.current.fullOf('cx')).toBe(whole))
  await act(async () => late(bare))
  expect(result.current.fullOf('cx')).toBe(whole)
})

test('a plan read in the background lands on a page left open', async () => {
  const told = (used: number) => ({ windows: [{ used_percent: used }] }) as unknown as Limits
  let used = 60
  const onLimits = vi.fn((_id: string, _afresh: boolean) => Promise.resolve(told(used)))
  const providers = [codex]
  const { result, unmount } = renderHook(() => useLimits(providers, onLimits, 20))
  await waitFor(() => expect(result.current.limits.cx).toEqual(told(60)))
  used = 0
  await waitFor(() => expect(result.current.limits.cx).toEqual(told(0)))
  expect(onLimits).not.toHaveBeenCalledWith('cx', true)
  unmount()
})
