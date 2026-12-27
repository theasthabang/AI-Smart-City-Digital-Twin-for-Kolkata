// A category label with its own background: the TEXT always says the category, the color only adds to it.
// `status` comes from getSensorStatus() / getAqiCategory(): { label, color, tint, textColor }. Colors are never defined here.
export default function Chip({ status, dot = true, children }) {
  return (
    <span className="chip" style={{ background: status.tint, color: status.textColor }}>
      {dot && <span className="dot" style={{ background: status.color }} aria-hidden="true" />}
      {children ?? status.label}
    </span>
  )
}