import clsx from 'clsx'
import { CheckCircle2, ChevronDown, ChevronRight, Circle, Loader2, MinusCircle, XCircle } from 'lucide-react'
import { useState } from 'react'
import { useMode } from '../lib/mode'

export type Stage = { key: string; label: string; plain: string; status: string; started_at?: string; finished_at?: string; duration_ms?: number | null; data?: Record<string, any> | null; note?: string | null }
export type Run = { id: number; title: string; status: string; current_stage?: string | null; stages: Stage[]; model?: string | null; started_at?: string; finished_at?: string | null; output_summary?: string | null; error?: string | null; triggered_by?: string | null }

const ICON: Record<string, any> = { done: CheckCircle2, running: Loader2, pending: Circle, skipped: MinusCircle, failed: XCircle }
const TONE: Record<string, string> = { done: 'text-coast-600', running: 'text-saffron-600 animate-spin', pending: 'text-navy-200', skipped: 'text-navy-300', failed: 'text-fire-600' }
const dur = (ms?: number | null) => (ms == null ? '' : ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`)
const t = (s?: string) => (s ? new Date(s.endsWith('Z') ? s : s + 'Z').toLocaleTimeString('en-IN', { timeStyle: 'medium' }) : '')
const show = (v: any) => (v === true ? 'Yes' : v === false ? 'No' : v == null || v === '' ? '—' : String(v))

/** Shows every step of an AI run: what it does (plain words), live status, timing, and the data captured at that step. */
export default function PipelineTracker({ run, title, compact }: { run: Run | null; title?: string; compact?: boolean }) {
  const { detailed } = useMode()
  const [open, setOpen] = useState<string | null>(null)
  const [collapsed, setCollapsed] = useState(!!compact)
  if (!run) return null
  const done = run.stages.filter((s) => s.status === 'done' || s.status === 'skipped').length
  const cur = run.stages.find((s) => s.status === 'running')
  const total = run.stages.reduce((a, s) => a + (s.duration_ms || 0), 0)
  return (
    <div className="card">
      <button className="w-full flex items-center gap-3 px-5 py-4 text-left" onClick={() => setCollapsed(!collapsed)}>
        {collapsed ? <ChevronRight size={18} className="text-navy-400" /> : <ChevronDown size={18} className="text-navy-400" />}
        <div className="flex-1 min-w-0">
          <div className="text-sm font-bold text-navy-800">{title || 'How the system worked this out'}</div>
          <div className="text-xs text-navy-500">
            {run.status === 'running' ? <>Step {done + 1} of {run.stages.length}: <b className="text-saffron-700">{cur?.label || 'starting'}</b></>
              : run.status === 'failed' ? <span className="text-fire-700">Stopped at a step: {run.error}</span>
              : <>All {run.stages.length} steps finished in {dur(total)}{run.model && detailed ? ` · ${run.model}` : ''}{run.triggered_by ? ` · started by ${run.triggered_by}` : ''}</>}
          </div>
        </div>
        <div className="w-40 h-2 bg-navy-50 rounded-full overflow-hidden shrink-0">
          <div className={clsx('h-full transition-all', run.status === 'failed' ? 'bg-fire-600' : run.status === 'done' ? 'bg-coast-500' : 'bg-saffron-500')} style={{ width: `${(100 * done) / run.stages.length}%` }} />
        </div>
      </button>
      {!collapsed && (
        <ol className="px-5 pb-5">
          {run.stages.map((s, i) => {
            const I = ICON[s.status] || Circle
            const hasData = s.data && Object.keys(s.data).length > 0
            const isOpen = open === s.key || (s.status === 'running')
            return (
              <li key={s.key} className="relative pl-9 pb-3">
                {i < run.stages.length - 1 && <span className={clsx('absolute left-[11px] top-6 bottom-0 w-0.5', s.status === 'done' ? 'bg-coast-200' : 'bg-navy-100')} />}
                <I size={22} className={clsx('absolute left-0 top-0.5 bg-white', TONE[s.status])} />
                <button className="w-full text-left" onClick={() => setOpen(open === s.key ? null : s.key)} disabled={!hasData && !s.note}>
                  <div className="flex flex-wrap items-baseline gap-2">
                    <span className={clsx('text-sm font-semibold', s.status === 'pending' ? 'text-navy-300' : 'text-navy-800')}>{i + 1}. {s.label}</span>
                    {s.status === 'running' && <span className="chip bg-saffron-100 text-saffron-700">in progress</span>}
                    {s.status === 'skipped' && <span className="chip bg-navy-50 text-navy-400">skipped</span>}
                    <span className="ml-auto text-[11px] text-navy-400">{t(s.finished_at || s.started_at)} {s.duration_ms != null && `· ${dur(s.duration_ms)}`}</span>
                    {(hasData || s.note) && <span className="text-[11px] font-semibold text-fire-700">{isOpen ? 'Hide' : 'What was found'}</span>}
                  </div>
                  <div className="text-xs text-navy-500">{s.plain}</div>
                </button>
                {isOpen && (hasData || s.note) && (
                  <div className="mt-2 rounded-xl bg-cream border border-navy-100 p-3">
                    {s.note && <div className="text-xs text-saffron-700 mb-1">{s.note}</div>}
                    {hasData && (
                      <table className="w-full text-xs">
                        <tbody>
                          {Object.entries(s.data!).map(([k, v]) => (
                            <tr key={k} className="border-b border-navy-50 last:border-0 align-top">
                              <td className="py-1 pr-3 text-navy-500 font-semibold w-1/3">{k}</td>
                              <td className="py-1 text-navy-800 break-words">{show(v)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                  </div>
                )}
              </li>
            )
          })}
        </ol>
      )}
    </div>
  )
}
