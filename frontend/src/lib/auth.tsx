import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { api, token } from './api'

export type User = {
  id: number; username: string; full_name: string; role: string; role_name: string; station_id: number | null
  station_name: string | null; employee_id: number | null; language: string; modules: string[]; mfa_enabled: boolean
}

type Ctx = { user: User | null; loading: boolean; setSession: (t: string, u: User) => void; logout: () => void; refresh: () => void }
const AuthCtx = createContext<Ctx>(null as any)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)
  const refresh = () => {
    if (!token()) { setLoading(false); return }
    api.get<User>('/auth/me').then(setUser).catch(() => setUser(null)).finally(() => setLoading(false))
  }
  useEffect(refresh, [])
  return (
    <AuthCtx.Provider value={{
      user, loading, refresh,
      setSession: (t, u) => { localStorage.setItem('gfs_token', t); setUser(u) },
      logout: () => { localStorage.removeItem('gfs_token'); setUser(null); location.href = '/login' },
    }}>{children}</AuthCtx.Provider>
  )
}

export const useAuth = () => useContext(AuthCtx)
export const can = (u: User | null, m: string) => !!u && u.modules.includes(m)
