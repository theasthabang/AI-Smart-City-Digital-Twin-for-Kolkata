import { useRef } from 'react'

const TABS = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'simulation', label: 'Simulation' },
]

// The tabs in the header (admins get a third one). Tab or Shift+Tab reaches the selected tab; the arrow keys, Home and End move between tabs and
// select them. The panels are in App.jsx (ids panel-dashboard and panel-simulation).
export default function AppTabs({ active, onChange, showAdmin = false }) {
  const refs = useRef({})
  const tabs = showAdmin ? [...TABS, { id: 'admin', label: 'Admin' }] : TABS

  function onKeyDown(event) {
    const i = tabs.findIndex((t) => t.id === active)
    const next = { ArrowRight: (i + 1) % tabs.length, ArrowLeft: (i - 1 + tabs.length) % tabs.length, Home: 0, End: tabs.length - 1 }[event.key]
    if (next === undefined) return
    event.preventDefault()
    onChange(tabs[next].id)
    refs.current[tabs[next].id]?.focus()
  }

  return (
    <div className="tabs" role="tablist" aria-label="Views" onKeyDown={onKeyDown}>
      {tabs.map((tab) => (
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