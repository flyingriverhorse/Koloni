/**
 * A model's name as its row shows it: at most `most` characters - a longer one keeps its start and its end with `…`
 * between, so two names that share their first 40 characters still read apart. The whole name is the row's tooltip.
 */
export function shortName(name: string, most = 40): string {
  if (name.length <= most) return name
  const end = Math.floor((most - 1) / 2)
  return `${name.slice(0, most - 1 - end)}…${name.slice(-end)}`
}
