/** The bee over the empty canvas (K-logo), once the conversation is read: played once, muted, then still on its last
 * frame (no `loop`); only the picture where motion is reduced. Decorative. Mounted with the empty state alone, so
 * nothing loads before it. */
export function EmptyBee() {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? (
    <img
      className="canvas-empty-bee"
      src="/brand/koloni_ari_vektor.png"
      width={120}
      height={120}
      alt=""
      aria-hidden="true"
    />
  ) : (
    <video
      className="canvas-empty-bee"
      src="/brand/koloni-ari.webm"
      width={120}
      height={120}
      autoPlay
      muted
      playsInline
      aria-hidden="true"
    />
  )
}
