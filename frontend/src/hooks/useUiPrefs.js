import { useCallback, useEffect, useState } from 'react'

// Two per-browser preferences: the theme and the collapsed menu. Storage can be blocked, so it is optional.
const read = (key) => { try { return window.localStorage.getItem(key) } catch { return null } }
const write = (key, value) => { try { window.localStorage.setItem(key, value) } catch { /* keep it for this visit only */ } }

export function useUiPrefs() {
  const [theme, setTheme] = useState(() => (read('twin-theme') === 'dark' ? 'dark' : 'light'))
  const [collapsed, setCollapsed] = useState(() => read('twin-menu') === 'collapsed')

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    write('twin-theme', theme)
  }, [theme])
  useEffect(() => { write('twin-menu', collapsed ? 'collapsed' : 'open') }, [collapsed])

  const toggleMenu = useCallback(() => setCollapsed((c) => !c), [])
  return { theme, setTheme, collapsed, toggleMenu }
}
