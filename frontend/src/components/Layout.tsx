import clsx from 'clsx'
import { Bell, BookOpen, MonitorDot, Brain, Building2, Database, FileSearch, Flame, LayoutDashboard, LogOut, Mic, Server, Smartphone, Truck, Users } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { NavLink } from 'react-router-dom'
import { api } from '../lib/api'
import { can, useAuth } from '../lib/auth'
import { LANGS, useT, type Lang } from '../lib/i18n'
import { useMode } from '../lib/mode'
import { ago } from './ui'

const NAV = [
  { sec: 'sec_operations', items: [
    { to: '/', key: 'nav_dashboard', icon: LayoutDashboard, m: 'M7' },
    { to: '/console', key: 'nav_console', icon: MonitorDot, m: 'M5' },
    { to: '/incidents', key: 'nav_incidents', icon: Flame, m: 'M5' },
    { to: '/calls', key: 'nav_call', icon: Mic, m: 'M5' },
    { to: '/field', key: 'nav_field', icon: Smartphone, m: 'M6' },
  ] },
  { sec: 'sec_resources', items: [
    { to: '/personnel', key: 'nav_personnel', icon: Users, m: 'M3' },
    { to: '/assets', key: 'nav_assets', icon: Truck, m: 'M4' },
    { to: '/records', key: 'nav_records', icon: Database, m: 'M2' },
  ] },
  { sec: 'sec_intelligence', items: [
    { to: '/noc', key: 'nav_noc', icon: FileSearch, m: 'M8' },
    { to: '/risk', key: 'nav_risk', icon: Brain, m: 'M9' },
  ] },
  { sec: 'sec_platform', items: [{ to: '/admin', key: 'nav_admin', icon: Server, m: 'M1' }, { to: '/help', key: 'nav_help', icon: BookOpen, m: '*' }] },
]

export function Emblem({ size = 40 }: { size?: number }) {
  return <img src="/emblem.svg" width={size} height={size} alt="Goa Fire & Emergency Services" />
}

export default function Layout({ children }: { children: ReactNode }) {
  const { user, logout } = useAuth()
  const { t, lang, setLang } = useT()
  const { mode, setMode } = useMode()
  const [notes, setNotes] = useState<any[]>([])
  const [open, setOpen] = useState(false)
  useEffect(() => {
    const load = () => api.get('/core/notifications').then(setNotes).catch(() => {})
    load()
    const id = setInterval(load, 20000)
    return () => clearInterval(id)
  }, [])
  const unread = notes.filter((n) => !n.read).length

  return (
    <div className="min-h-screen flex">
      <aside className="w-64 shrink-0 bg-white border-r border-navy-100 flex flex-col sticky top-0 h-screen">
        <div className="stripe h-1.5" />
        <div className="flex items-center gap-3 px-5 py-4">
          <Emblem />
          <div className="leading-tight">
            <div className="font-extrabold text-fire-700 text-lg flex items-center gap-1.5">{t('app_title')}<span className="chip bg-navy-600 text-white !text-[10px]">V2</span></div>
            <div className="text-[10.5px] text-navy-500 font-medium">{t('app_sub')}</div>
          </div>
        </div>
        <nav className="flex-1 overflow-y-auto px-3 pb-4">
          {NAV.map((s) => {
            const items = s.items.filter((i) => i.m === '*' || can(user, i.m))
            if (!items.length) return null
            return (
              <div key={s.sec} className="mt-4">
                <div className="px-3 mb-1 text-[10px] font-bold uppercase tracking-widest text-navy-300">{t(s.sec)}</div>
                {items.map((i) => (
                  <NavLink key={i.to} to={i.to} end={i.to === '/'}
                    className={({ isActive }) => clsx('flex items-center gap-3 px-3 py-2 rounded-xl text-sm font-semibold mb-0.5',
                      isActive ? 'bg-fire-50 text-fire-700 ring-1 ring-fire-100' : 'text-navy-600 hover:bg-navy-50')}>
                    <i.icon size={18} />
                    <span className="flex-1">{t(i.key)}</span>
                    <span className="text-[10px] text-navy-300 font-bold">{i.m === '*' ? '' : i.m}</span>
                  </NavLink>
                ))}
              </div>
            )
          })}
        </nav>
        <div className="border-t border-navy-100 p-4">
          <div className="text-sm font-bold text-navy-800 truncate">{user?.full_name}</div>
          <div className="text-xs text-navy-500 truncate">{user?.role_name}{user?.station_name ? ` · ${user.station_name}` : ''}</div>
          <button onClick={logout} className="mt-3 btn-ghost btn-sm w-full"><LogOut size={14} />{t('logout')}</button>
        </div>
      </aside>
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-14 bg-white/80 backdrop-blur border-b border-navy-100 flex items-center justify-between px-6 sticky top-0 z-[1000]">
          <div className="flex items-center gap-2 text-xs text-navy-500">
            <Building2 size={14} /> Directorate of Fire & Emergency Services, St. Inez, Panaji
            <span className="chip bg-saffron-100 text-saffron-700 ml-2">{t('synthetic')}</span>
          </div>
          <div className="flex items-center gap-3">
            <div className="flex bg-navy-50 rounded-xl p-0.5 text-xs font-semibold" title="Simple: plain language. Detailed: all technical information.">
              {(['simple', 'detailed'] as const).map((m) => (
                <button key={m} onClick={() => setMode(m)} className={clsx('px-3 py-1 rounded-lg', mode === m ? 'bg-white text-fire-700 shadow-sm' : 'text-navy-500')}>
                  {m === 'simple' ? t('simple_view') : t('detailed_view')}
                </button>
              ))}
            </div>
            <select value={lang} onChange={(e) => { setLang(e.target.value as Lang); api.patch('/auth/me', { language: e.target.value }).catch(() => {}) }}
              className="input !w-auto !py-1 text-xs">
              {LANGS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
            </select>
            <div className="relative">
              <button onClick={() => { setOpen(!open); if (!open) api.post('/core/notifications/read').catch(() => {}) }}
                className="relative p-2 rounded-xl hover:bg-navy-50 text-navy-600">
                <Bell size={18} />
                {unread > 0 && <span className="absolute -top-0.5 -right-0.5 bg-fire-600 text-white text-[10px] font-bold rounded-full h-4 min-w-4 px-1 flex items-center justify-center">{unread}</span>}
              </button>
              {open && (
                <div className="absolute right-0 mt-2 w-96 card max-h-[70vh] overflow-y-auto">
                  <div className="px-4 py-3 border-b border-navy-100 font-bold text-sm">{t('notifications')}</div>
                  {notes.map((n) => (
                    <a key={n.id} href={n.link || '#'} className="block px-4 py-3 border-b border-navy-50 hover:bg-cream">
                      <div className="flex items-center gap-2">
                        <span className={clsx('h-2 w-2 rounded-full', n.level === 'critical' ? 'bg-fire-600' : n.level === 'warning' ? 'bg-saffron-500' : 'bg-coast-500')} />
                        <span className="text-sm font-semibold">{n.title}</span>
                        <span className="ml-auto text-[10px] text-navy-400">{n.module} · {ago(n.ts)}</span>
                      </div>
                      {n.body && <div className="text-xs text-navy-500 mt-0.5 line-clamp-2">{n.body}</div>}
                    </a>
                  ))}
                </div>
              )}
            </div>
          </div>
        </header>
        <main className="flex-1 p-6 max-w-[1600px] w-full mx-auto">{children}</main>
      </div>
    </div>
  )
}
