import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import { FromCanvas } from './FromCanvas'

afterEach(cleanup)

test('a message sent from the Canvas says so, with the drawing as it went once opened', () => {
  const { rerender, container } = render(<FromCanvas drawing={null} />)
  expect(container).toBeEmptyDOMElement()
  rerender(<FromCanvas drawing={'1. box, at 0, 0, 200 wide, 120 high: "Head"'} />)
  expect(screen.getByText('From the Canvas')).toBeVisible()
  expect(screen.getByText(/"Head"/)).not.toBeVisible()
})
