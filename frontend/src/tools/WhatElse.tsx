import type { ReactNode } from 'react'

export interface Offer {
  key: string
  /** Its picture, drawn. */
  mark: ReactNode
  /** What it does for you, then what it is called and needs. */
  want: string
  line: string
  /** Its button; none while its form is open. */
  action: ReactNode
  /** What it asks before it is added, or why it was not. */
  under?: ReactNode
}

/** "What else …": what is ready to add, a line each, by what it does for you. */
export function WhatElse({
  id,
  title,
  lead,
  have,
  offers,
  none,
}: {
  id: string
  title: string
  lead?: ReactNode
  /** What is there already of what is searched for, over the offers. */
  have?: ReactNode
  offers: Offer[]
  /** Said where there is none to show, there or to add. */
  none: ReactNode
}) {
  return (
    <section className="what-else" aria-labelledby={id}>
      <h3 id={id}>{title}</h3>
      {lead}
      {have && <div className="what-else-none">{have}</div>}
      {offers.length === 0 ? (
        !have && <div className="what-else-none">{none}</div>
      ) : (
        <ul>
          {offers.map(({ key, mark, want, line, action, under }) => (
            <li key={key}>
              <span className="what-else-mark">{mark}</span>
              <span className="what-else-text">
                <b>{want}</b>
                <span className="muted">{line}</span>
              </span>
              {action}
              {under && <div className="what-else-under">{under}</div>}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
