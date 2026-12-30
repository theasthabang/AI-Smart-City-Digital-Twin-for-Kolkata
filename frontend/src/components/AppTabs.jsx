import { useRef } from 'react'
import { Icon } from './ui'

const TABS = [
  { id: 'dashboard', label: 'Dashboard', icon: 'grid' },
  { id: 'simulation', label: 'Simulation', icon: 'signal' },
]

// The navigation in the sidebar (admins get a third entry). Tab or Shift+Tab reaches the selected tab; the arrow keys, Home and End move between tabs and
// select them. The panels are in App.jsx (ids panel-dashboard and panel-simulation).
export default function AppTabs({ active, onChange, showAdmin = false }) {
  const refs = useRef({})
  const tabs = showAdmin ? [...TABS, { id: 'admin', label: 'Admin', icon: 'shield' }] : TABS

  function onKeyDown(event) {
    const i = tabs.findIndex((t) => t.id === active)
    const after = (i + 1) % tabs.length
    const before = (i - 1 + tabs.length) % tabs.length
    const next = { ArrowRight: after, ArrowDown: after, ArrowLeft: before, ArrowUp: before, Home: 0, End: tabs.length - 1 }[event.key]
    if (next === undefined) return
    event.preventDefault()
    onChange(tabs[next].id)
    refs.current[tabs[next].id]?.focus()
  }

  // on a page without a tab of its own (Settings), the first tab stays reachable with the keyboard
  const stop = tabs.some((t) => t.id === active) ? active : tabs[0].id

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
          tabIndex={stop === tab.id ? 0 : -1}
          title={tab.label}
          onClick={() => onChange(tab.id)}
        >
          <Icon name={tab.icon} size={18} />
          <span className="nav-label">{tab.label}</span>
        </button>
      ))}
    </div>
  )
}