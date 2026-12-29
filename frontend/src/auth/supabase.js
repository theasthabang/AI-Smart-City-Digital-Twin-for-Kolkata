import { createClient } from '@supabase/supabase-js'

// The URL and the "publishable" key are meant to be public. The secret key must never appear in the frontend.
const URL = import.meta.env.VITE_SUPABASE_URL || 'https://rhejwaczfknpketburnq.supabase.co'
const KEY = import.meta.env.VITE_SUPABASE_KEY || 'sb_publishable_vOixaViIAfa0eNbHszqoMQ_Uj-62Bl1'

export const supabase = createClient(URL, KEY)

// The header that tells our API who is signed in. Empty when nobody is.
export async function authHeader() {
  const { data } = await supabase.auth.getSession()
  return data.session ? { Authorization: `Bearer ${data.session.access_token}` } : {}
}
