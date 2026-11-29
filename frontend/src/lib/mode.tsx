import { createContext, useContext, useState, type ReactNode } from 'react'

// V2: one switch for every screen. Simple = plain language, essentials only. Detailed = all technical detail.
type Mode = 'simple' | 'detailed'
const Ctx = createContext<{ mode: Mode; setMode: (m: Mode) => void; detailed: boolean }>(null as any)

export function ModeProvider({ children }: { children: ReactNode }) {
  const [mode, set] = useState<Mode>((localStorage.getItem('gfs_mode') as Mode) || 'simple')
  const setMode = (m: Mode) => { localStorage.setItem('gfs_mode', m); set(m) }
  return <Ctx.Provider value={{ mode, setMode, detailed: mode === 'detailed' }}>{children}</Ctx.Provider>
}

export const useMode = () => useContext(Ctx)
