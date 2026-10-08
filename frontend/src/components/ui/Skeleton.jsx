// A static placeholder shown while data loads. Decorative, so hidden from screen readers
// (put an sr-only "Loading..." text next to it where that matters).
export default function Skeleton({ width = '100%', height = 16, block = false }) {
  return (
    <span
      className={`skeleton${block ? ' skeleton--block' : ''}`}
      style={{ width, height }}
      aria-hidden="true"
    />
  )
}