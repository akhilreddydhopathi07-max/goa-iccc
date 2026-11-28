import clsx from 'clsx'
import { Loader2, X } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { api } from '../lib/api'

export function useApi<T = any>(path: string | null, deps: unknown[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const load = () => {
    if (!path) return
    setLoading(true)
    api.get<T>(path).then((d) => { setData(d); setError(null) }).catch((e) => setError(e.message)).finally(() => setLoading(false))
  }
  useEffect(load, [path, ...deps])
  return { data, error, loading, reload: load, setData }
}

export function PageHeader({ title, subtitle, module, actions }: { title: string; subtitle?: string; module?: string; actions?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4 mb-6">
      <div>
        {module && <div className="chip bg-saffron-100 text-saffron-700 mb-2">{module}</div>}
        <h1 className="text-2xl font-extrabold tracking-tight">{title}</h1>
        {subtitle && <p className="text-sm text-navy-500 mt-1 max-w-3xl">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2 no-print">{actions}</div>}
    </div>
  )
}

export function Card({ title, children, className, actions, pad = true }: { title?: ReactNode; children: ReactNode; className?: string; actions?: ReactNode; pad?: boolean }) {
  return (
    <section className={clsx('card', className)}>
      {title && (
        <div className="flex items-center justify-between gap-2 px-5 pt-4 pb-2">
          <h3 className="text-sm font-bold text-navy-700">{title}</h3>
          {actions}
        </div>
      )}
      <div className={clsx(pad && 'px-5 pb-5', !title && pad && 'pt-5')}>{children}</div>
    </section>
  )
}

const TONES: Record<string, string> = {
  fire: 'from-fire-500 to-fire-700', saffron: 'from-saffron-400 to-saffron-600', navy: 'from-navy-500 to-navy-700', coast: 'from-coast-500 to-coast-700',
}

export function Stat({ label, value, sub, tone = 'navy', icon }: { label: string; value: ReactNode; sub?: ReactNode; tone?: string; icon?: ReactNode }) {
  return (
    <div className="card p-4 flex items-center gap-4">
      <div className={clsx('h-12 w-12 rounded-xl bg-gradient-to-br text-white flex items-center justify-center shrink-0', TONES[tone])}>{icon}</div>
      <div className="min-w-0">
        <div className="text-[11px] font-bold uppercase tracking-wider text-navy-400">{label}</div>
        <div className="text-2xl font-extrabold text-navy-800 leading-tight">{value}</div>
        {sub && <div className="text-xs text-navy-500 truncate">{sub}</div>}
      </div>
    </div>
  )
}

const BADGE: Record<string, string> = {
  received: 'bg-fire-100 text-fire-700', dispatched: 'bg-saffron-100 text-saffron-700', en_route: 'bg-saffron-100 text-saffron-700',
  on_scene: 'bg-fire-500 text-white', under_control: 'bg-coast-100 text-coast-700', closed: 'bg-navy-100 text-navy-600',
  critical: 'bg-fire-700 text-white', high: 'bg-fire-100 text-fire-700', medium: 'bg-saffron-100 text-saffron-700', low: 'bg-coast-100 text-coast-700',
  very_high: 'bg-fire-700 text-white', moderate: 'bg-saffron-100 text-saffron-700', very_low: 'bg-coast-50 text-coast-600',
  available: 'bg-coast-100 text-coast-700', in_use: 'bg-saffron-100 text-saffron-700', maintenance: 'bg-fire-100 text-fire-700',
  on_duty: 'bg-coast-100 text-coast-700', off_duty: 'bg-navy-100 text-navy-600', under_training: 'bg-navy-200 text-navy-700', on_leave: 'bg-saffron-100 text-saffron-700',
  pass: 'bg-coast-100 text-coast-700', fail: 'bg-fire-100 text-fire-700', not_assessable: 'bg-navy-100 text-navy-600',
  accepted: 'bg-fire-100 text-fire-700', rejected: 'bg-navy-100 text-navy-600', clarify: 'bg-saffron-100 text-saffron-700',
  pending: 'bg-saffron-100 text-saffron-700', approved: 'bg-coast-100 text-coast-700', sent: 'bg-navy-600 text-white', draft: 'bg-navy-100 text-navy-600',
  simulated: 'bg-saffron-100 text-saffron-700', live: 'bg-coast-100 text-coast-700', pending_access: 'bg-fire-100 text-fire-700',
  verified: 'bg-coast-100 text-coast-700', extracted: 'bg-saffron-100 text-saffron-700', exception: 'bg-fire-100 text-fire-700', uploaded: 'bg-navy-100 text-navy-600',
  open: 'bg-fire-100 text-fire-700', in_progress: 'bg-saffron-100 text-saffron-700', green: 'bg-coast-100 text-coast-700', amber: 'bg-saffron-100 text-saffron-700', red: 'bg-fire-100 text-fire-700',
}

export function Badge({ v, label }: { v?: string | null; label?: string }) {
  if (!v) return <span className="text-navy-300">—</span>
  return <span className={clsx('chip', BADGE[v] || 'bg-navy-100 text-navy-600')}>{label || v.replace(/_/g, ' ')}</span>
}

export function Spinner({ label }: { label?: string }) {
  return <div className="flex items-center gap-2 text-navy-400 text-sm p-6"><Loader2 className="animate-spin" size={18} />{label || 'Loading…'}</div>
}

export function ErrorBox({ msg }: { msg: string | null }) {
  if (!msg) return null
  return <div className="rounded-xl bg-fire-50 border border-fire-200 text-fire-700 text-sm px-4 py-3">{msg}</div>
}

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  if (!open) return null
  return (
    <div className="fixed inset-0 z-[2000] bg-navy-900/40 flex items-start justify-center p-4 overflow-y-auto" onClick={onClose}>
      <div className={clsx('card w-full mt-12', wide ? 'max-w-4xl' : 'max-w-lg')} onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-5 py-3 border-b border-navy-100">
          <h3 className="font-bold">{title}</h3>
          <button onClick={onClose} className="text-navy-400 hover:text-navy-700"><X size={18} /></button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  )
}

export function Tabs({ tabs, value, onChange }: { tabs: { id: string; label: ReactNode }[]; value: string; onChange: (v: string) => void }) {
  return (
    <div className="flex flex-wrap gap-1 bg-white border border-navy-100 rounded-xl p-1 mb-4 w-fit no-print">
      {tabs.map((t) => (
        <button key={t.id} onClick={() => onChange(t.id)}
          className={clsx('px-3 py-1.5 rounded-lg text-sm font-semibold', value === t.id ? 'bg-navy-600 text-white' : 'text-navy-600 hover:bg-navy-50')}>
          {t.label}
        </button>
      ))}
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="text-center text-sm text-navy-400 py-10">{children}</div>
}

export function AINote({ children }: { children: ReactNode }) {
  return <div className="flex gap-2 items-start text-xs rounded-xl bg-navy-50 border border-navy-100 text-navy-600 px-3 py-2">{children}</div>
}

export const fmtDT = (s?: string | null) => (s ? new Date(s.endsWith('Z') || s.includes('+') ? s : s + 'Z').toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : '—')
export const fmtD = (s?: string | null) => (s ? new Date(s).toLocaleDateString('en-IN', { dateStyle: 'medium' }) : '—')
export const ago = (s?: string | null) => {
  if (!s) return ''
  const m = Math.round((Date.now() - new Date(s.endsWith('Z') ? s : s + 'Z').getTime()) / 60000)
  return m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`
}
export const inr = (n?: number | null) => (n == null ? '—' : '₹' + Math.round(n).toLocaleString('en-IN'))
