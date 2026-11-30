import { Camera, CheckCircle2, ClipboardCheck, Flame, LogOut, MapPin, Send, Truck, UserCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Emblem } from '../components/Layout'
import PageGuide from '../components/PageGuide'
import { Badge, ErrorBox, PageHeader, Spinner, useApi } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { LANGS, useT, type Lang } from '../lib/i18n'

const NEXT: Record<string, [string, string]> = { dispatched: ['en_route', 'En route'], en_route: ['on_scene', 'On scene'], on_scene: ['under_control', 'Under control'], under_control: ['closed', 'Returning / closed'] }

function App() {
  const { user, logout } = useAuth()
  const { lang, setLang, t } = useT()
  const { data, reload } = useApi<any>('/field/home')
  const [tab, setTab] = useState('incidents')
  const [err, setErr] = useState<string | null>(null)
  const [note, setNote] = useState('')
  useEffect(() => { const i = setInterval(reload, 10000); return () => clearInterval(i) }, [])
  const act = async (fn: () => Promise<any>) => { setErr(null); try { await fn(); reload() } catch (e: any) { setErr(e.message) } }
  if (!data) return <Spinner />
  const emp = data.employee
  return (
    <div className="min-h-[100dvh] bg-cream flex flex-col">
      <div className="bg-gradient-to-r from-fire-700 to-fire-500 text-white px-4 pt-4 pb-5 rounded-b-3xl">
        <div className="flex items-center gap-2">
          <div className="bg-white rounded-xl p-1"><Emblem size={28} /></div>
          <div className="flex-1 leading-tight"><div className="font-extrabold">{data.station.name} Fire Station</div><div className="text-xs text-white/80">{user?.full_name}</div></div>
          <select value={lang} onChange={(e) => setLang(e.target.value as Lang)} className="bg-white/20 rounded-lg text-xs px-1 py-1">{LANGS.map((l) => <option className="text-navy-800" key={l.code} value={l.code}>{l.label}</option>)}</select>
          <button onClick={logout}><LogOut size={18} /></button>
        </div>
        <div className="grid grid-cols-3 gap-2 mt-4 text-center">
          <div className="bg-white/15 rounded-xl py-2"><div className="text-xl font-extrabold">{data.incidents.length}</div><div className="text-[10px]">{t('active_calls')}</div></div>
          <div className="bg-white/15 rounded-xl py-2"><div className="text-xl font-extrabold">{data.appliances.filter((a: any) => a.status === 'available').length}/{data.appliances.length}</div><div className="text-[10px]">{t('appliances_ready')}</div></div>
          <div className="bg-white/15 rounded-xl py-2"><div className="text-xl font-extrabold">{data.crew.on_duty}</div><div className="text-[10px]">{t('crew_on_duty')}</div></div>
        </div>
      </div>
      {emp && (
        <div className="mx-4 -mt-3 card p-3 flex items-center gap-3">
          <UserCheck size={20} className="text-coast-600" />
          <div className="flex-1 text-sm"><b>{t('my_duty')}</b> · <Badge v={emp.duty_status} /></div>
          <button className={emp.duty_status === 'on_duty' ? 'btn-ghost btn-sm' : 'btn-coast btn-sm'}
            onClick={() => act(() => api.post(`/personnel/employees/${emp.id}/duty`, { status: emp.duty_status === 'on_duty' ? 'off_duty' : 'on_duty' }))}>
            {emp.duty_status === 'on_duty' ? t('go_off_duty') : t('report_on_duty')}
          </button>
        </div>
      )}
      <div className="px-4 mt-3"><ErrorBox msg={err} /></div>
      <div className="flex-1 px-4 py-3 space-y-3 overflow-y-auto">
        {tab === 'incidents' && (data.incidents.length ? data.incidents.map((i: any) => (
          <div key={i.id} className="card p-4">
            <div className="flex items-center gap-2"><Flame size={16} className="text-fire-600" /><b className="text-sm">{i.incident_type}</b><span className="ml-auto"><Badge v={i.status} /></span></div>
            <div className="text-sm text-navy-600 mt-1 flex gap-1"><MapPin size={14} className="mt-0.5 shrink-0" />{i.location}</div>
            {(i.our_deployments || []).map((d: any) => {
              const next = d.state === 'sent' ? 'acknowledged' : d.state === 'acknowledged' ? 'en_route' : d.state === 'en_route' ? 'on_scene' : null
              return (
                <div key={d.id} className={`mt-3 rounded-2xl p-3 ${d.no_reply ? 'bg-fire-100 ring-2 ring-fire-400' : 'bg-cream'}`}>
                  <div className="flex items-center text-sm"><Truck size={16} className="mr-1" /><b>{d.asset_code}</b><span className="ml-auto chip bg-white text-navy-700">{t(`st_${d.state}`)}</span></div>
                  {d.no_reply && <div className="text-xs font-bold text-fire-700 mt-1">{t('no_reply')} · {d.waiting_sec}s</div>}
                  {next && <button className={`w-full mt-2 rounded-2xl py-4 text-lg font-extrabold text-white ${next === 'acknowledged' ? 'bg-fire-600' : next === 'en_route' ? 'bg-saffron-500' : 'bg-coast-600'}`}
                    onClick={() => act(() => api.post(`/incidents/${i.id}/deployments/${d.id}/status`, { status: next, channel: 'app' }))}>{next === 'acknowledged' ? t('acknowledge') : t(`st_${next}`)}</button>}
                </div>
              )
            })}
            <div className="flex flex-wrap gap-2 mt-3">
              {['on_scene', 'under_control'].includes(i.status) && <button className="btn-primary" onClick={() => act(() => api.post(`/incidents/${i.id}/status`, { status: NEXT[i.status][0] }))}><CheckCircle2 size={16} />{NEXT[i.status][1]}</button>}
              <label className="btn-ghost cursor-pointer"><Camera size={16} />{t('photo_video')}
                <input type="file" accept="image/*,video/*" capture="environment" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) { const fd = new FormData(); fd.append('file', f); fd.append('kind', f.type.startsWith('video') ? 'video' : 'photo'); fd.append('captured_at', new Date().toISOString().slice(0, 19)); act(() => api.upload(`/incidents/${i.id}/media`, fd)) } }} />
              </label>
            </div>
            <div className="flex gap-2 mt-2">
              <input className="input !py-1.5" placeholder="Field update for control room…" value={note} onChange={(e) => setNote(e.target.value)} />
              <button className="btn-navy btn-sm" disabled={!note} onClick={() => act(async () => { await api.post(`/incidents/${i.id}/events`, { kind: 'comm', text: note, channel: 'mobile' }); setNote('') })}><Send size={14} /></button>
            </div>
          </div>
        )) : <div className="text-center text-sm text-navy-400 py-10">{t('no_active')}</div>)}
        {tab === 'appliances' && data.appliances.map((a: any) => <Appliance key={a.id} a={a} onDone={reload} />)}
        {tab === 'leave' && <LeaveForm leave={data.leave} onDone={reload} />}
      </div>
      <nav className="grid grid-cols-3 border-t border-navy-100 bg-white sticky bottom-0">
        {[['incidents', Flame, t('calls')], ['appliances', Truck, t('units')], ['leave', ClipboardCheck, 'Leave']].map(([id, Icon, l]: any) => (
          <button key={id} onClick={() => setTab(id)} className={`py-3 flex flex-col items-center text-[11px] font-semibold ${tab === id ? 'text-fire-700' : 'text-navy-400'}`}><Icon size={20} />{l}</button>
        ))}
      </nav>
    </div>
  )
}

function Appliance({ a, onDone }: { a: any; onDone: () => void }) {
  const [open, setOpen] = useState(false)
  const [c, setC] = useState({ pump_test: true, hoses: true, lights_siren: true, tyres: true, breathing_apparatus: true })
  return (
    <div className="card p-4">
      <div className="flex items-center gap-2"><Truck size={16} className="text-navy-500" /><b className="text-sm">{a.code}</b><span className="text-xs text-navy-400">{a.category}</span><span className="ml-auto"><Badge v={a.status} /></span></div>
      {!open ? <button className="btn-ghost btn-sm mt-2" onClick={() => setOpen(true)}><ClipboardCheck size={14} />Daily check</button> : (
        <div className="mt-3 space-y-1">
          {Object.entries(c).map(([k, v]) => <label key={k} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={v} onChange={(e) => setC({ ...c, [k]: e.target.checked })} />{k.replace(/_/g, ' ')}</label>)}
          <button className="btn-coast btn-sm mt-2" onClick={async () => { const ok = Object.values(c).every(Boolean); await api.post('/assets/inspections', { asset_id: a.id, result: ok ? 'pass' : 'fail', checklist: c, notes: ok ? null : 'Fault reported from field app' }); setOpen(false); onDone() }}>Submit check</button>
        </div>
      )}
    </div>
  )
}

function LeaveForm({ leave, onDone }: { leave: any[]; onDone: () => void }) {
  const [f, setF] = useState({ leave_type: 'Casual leave', start: '', end: '', reason: '' })
  const [err, setErr] = useState<string | null>(null)
  return (
    <div className="space-y-3">
      <div className="card p-4 space-y-2">
        <b className="text-sm">Apply for leave</b>
        <select className="input" value={f.leave_type} onChange={(e) => setF({ ...f, leave_type: e.target.value })}>{['Casual leave', 'Earned leave', 'Medical leave', 'Commuted leave'].map((x) => <option key={x}>{x}</option>)}</select>
        <div className="grid grid-cols-2 gap-2"><input type="date" className="input" value={f.start} onChange={(e) => setF({ ...f, start: e.target.value })} /><input type="date" className="input" value={f.end} onChange={(e) => setF({ ...f, end: e.target.value })} /></div>
        <input className="input" placeholder="Reason" value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} />
        <ErrorBox msg={err} />
        <button className="btn-primary w-full" disabled={!f.start || !f.end} onClick={async () => { try { await api.post('/personnel/leave', f); onDone() } catch (e: any) { setErr(e.message) } }}>Submit</button>
      </div>
      {leave.map((l) => <div key={l.id} className="card p-3 flex justify-between text-sm"><span>{l.leave_type} · {l.start} → {l.end}</span><Badge v={l.status} /></div>)}
    </div>
  )
}

export default function Field({ mobileOnly }: { mobileOnly?: boolean }) {
  const { user } = useAuth()
  if (mobileOnly) return <div className="max-w-md mx-auto shadow-card"><App /></div>
  return (
    <div>
      <PageHeader module="M6 · Field Mobile Applications" title="Field App" subtitle={`Preview of the crew and officer mobile app for ${user?.station_name || 'your station'}. Crew members who sign in on a phone see this app directly.`} />
      <PageGuide id="M6" />
      <div className="flex justify-center">
        <div className="w-[390px] h-[780px] rounded-[44px] border-[10px] border-navy-800 overflow-hidden shadow-2xl bg-cream overflow-y-auto"><App /></div>
      </div>
    </div>
  )
}
