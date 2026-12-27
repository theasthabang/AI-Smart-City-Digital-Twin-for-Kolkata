import { useRef } from 'react'

const TABS = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'simulation', label: 'Simulation' },
]

// Two tabs in the header. Tab or Shift+Tab reaches the selected tab; the arrow keys, Home and End move between tabs and
// select them. The panels are in App.jsx (ids panel-dashboard and panel-simulation).
export default function AppTabs({ active, onChange }) {
  const refs = useRef({})

  function onKeyDown(event) {
    const i = TABS.findIndex((t) => t.id === active)
    const next = { ArrowRight: (i + 1) % TABS.length, ArrowLeft: (i - 1 + TABS.length) % TABS.length, Home: 0, End: TABS.length - 1 }[event.key]
    if (next === undefined) return
    event.preventDefault()
    onChange(TABS[next].id)
    refs.current[TABS[next].id]?.focus()
  }

  return (
    <div className="tabs" role="tablist" aria-label="Views" onKeyDown={onKeyDown}>
      {TABS.map((tab) => (
        <button
          key={tab.id}
          ref={(el) => { refs.current[tab.id] = el }}
          type="button"
          role="tab"
          id={`tab-${tab.id}`}
          className="tab"
          aria-selected={active === tab.id}
          aria-controls={`panel-${tab.id}`}
          tabIndex={active === tab.id ? 0 : -1}
          onClick={() => onChange(tab.id)}
        >
          {tab.label}
        </button>
      ))}
    </div>
  )
}