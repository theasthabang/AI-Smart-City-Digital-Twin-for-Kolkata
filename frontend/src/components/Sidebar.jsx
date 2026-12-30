import AppTabs from './AppTabs.jsx'
import { Icon } from './ui'

// Left navigation on a wide screen, bottom bar on a phone (styles/shell.css).
export default function Sidebar({ active, onChange, showAdmin, collapsed, onToggle }) {
  return (
    <nav className="sidebar" aria-label="Main">
      <div className="sidebar__brand">
        <span className="brand-mark"><Icon name="city" size={18} /></span>
        <span className="nav-label">City Twin</span>
      </div>
      <AppTabs active={active} onChange={onChange} showAdmin={showAdmin} />
      <div className="sidebar__foot">
        <p className="sidebar__tag nav-label"><strong>Kolkata</strong>Smart city digital twin</p>
        <button type="button" className="nav-button" aria-current={active === 'settings' ? 'page' : undefined} title="Settings" onClick={() => onChange('settings')}>
          <Icon name="settings" size={18} /><span className="nav-label">Settings</span>
        </button>
        <button type="button" className="nav-button sidebar__collapse" aria-expanded={!collapsed} title={collapsed ? 'Expand menu' : 'Collapse menu'} onClick={onToggle}>
          <Icon name="chevron" size={18} /><span className="nav-label">Collapse menu</span>
        </button>
      </div>
    </nav>
  )
}
