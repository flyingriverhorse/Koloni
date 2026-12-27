/** A pointy hexagon of this size, as a path. */
export function hexPath(width: number, height: number, inset = 2) {
  const [right, bottom] = [width - inset, height - inset]
  const quarter = (height - 2 * inset) / 4
  return `M${width / 2} ${inset}L${right} ${inset + quarter}V${bottom - quarter}L${width / 2} ${bottom}L${inset} ${bottom - quarter}V${inset + quarter}Z`
}
