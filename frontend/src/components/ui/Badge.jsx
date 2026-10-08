// A small label. `tone` = neutral | success | warning | error.
// `dotColor` adds a colored dot (we pass AQI colors from utils/aqi.js). The text is always there too,
// so the meaning never depends on color alone.
export default function Badge({ tone = 'neutral', dotColor, children }) {
  return (
    <span className={`badge badge--${tone}`}>
      <span className="dot" style={dotColor ? { background: dotColor } : undefined} aria-hidden="true" />
      {children}
    </span>
  )
}