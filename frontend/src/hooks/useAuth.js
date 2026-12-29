import { useEffect, useState } from 'react'
import { supabase } from '../auth/supabase.js'

// Who is signed in. This only decides what the screen OFFERS: the API checks the role again on every request.
export function useAuth() {
  const [session, setSession] = useState(null)

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => setSession(data.session))
    const { data } = supabase.auth.onAuthStateChange((_event, next) => setSession(next))
    return () => data.subscription.unsubscribe()
  }, [])

  const role = session?.user?.app_metadata?.role ?? 'public'
  return {
    email: session?.user?.email ?? null,
    role,
    isStaff: role === 'operator' || role === 'admin',
    isAdmin: role === 'admin',
    signIn: async (email, password) => {
      const { error } = await supabase.auth.signInWithPassword({ email, password })
      return error ? error.message : null
    },
    signOut: () => supabase.auth.signOut(),
  }
}
