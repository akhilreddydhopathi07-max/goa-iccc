import clsx from 'clsx'
import { AlertTriangle, BookOpen, CheckCircle2, Droplets, MapPin, Radio, ShieldAlert, Sparkles, Truck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { useT } from '../lib/i18n'
import { ErrorBox, Spinner, useApi } from './ui'

const STEPS = ['sent', 'acknowledged', 'en_route', 'on_scene'] as const
const t0 = (s?: string | null) => (s ? new Date(s.endsWith('Z') ? s : s + 'Z').toLocaleTimeString('en-IN', { timeStyle: 'short' }) : '')

/** Station alert and unit status: Sent → Acknowledged → En route → On scene, with missed-reply flags and radio updates. */
export function UnitsPanel({ iid, deployments, canUpdate, onChange }: { iid: number | string; deployments: any[]; canUpdate: boolean; onChange: () => void }) {
  const { t } = useT()
  const [err, setErr] = useState<string | null>(null)
  const [radio, setRadio] = useState<number | null>(null)
  const set = async (d: any, status: string, channel = 'app', note?: string) => {
    setErr(null)
    try { await api.post(`/incidents/${iid}/deployments/${d.id}/status`, { status, channel, note }); setRadio(null); onChange() } catch (e: any) { setErr(e.message) }
  }
  if (!deployments.length) return <div className="text-sm text-navy-400">Nothing dispatched yet.</div>
  return (
    <div className="space-y-3">
      <ErrorBox msg={err} />
      {deployments.map((d) => {
        const at: Record<string, string | null> = { sent: d.dispatched_at, acknowledged: d.acknowledged_at, en_route: d.enroute_at, on_scene: d.onscene_at }
        const cur = STEPS.indexOf(d.state)
        const next = d.state === 'released' ? null : STEPS[cur + 1] || (d.state === 'on_scene' ? 'released' : null)
        return (
          <div key={d.id} className={clsx('rounded-xl border p-3', d.no_reply ? 'border-fire-300 bg-fire-50' : 'border-navy-100')}>
            <div className="flex items-center gap-2">
              <Truck size={16} className="text-fire-600" />
              <div className="text-sm font-semibold flex-1">{d.asset_code} · {d.asset_category} <span className="text-navy-400 font-normal">({d.asset_station})</span>{d.recommended && <span className="chip bg-navy-50 text-navy-600 ml-1">suggested</span>}</div>
              {d.no_reply && <span className="chip bg-fire-600 text-white flex items-center gap-1"><AlertTriangle size={11} />{t('no_reply')} · {d.waiting_sec}s</span>}
              {d.state === 'released' && <span className="chip bg-navy-100 text-navy-600">{t('st_released')}</span>}
            </div>
            <div className="grid grid-cols-4 gap-1 mt-2">
              {STEPS.map((s, n) => (
                <div key={s} className={clsx('rounded-lg px-1.5 py-1 text-center text-[11px] font-semibold border',
                  n <= cur || d.state === 'released' ? 'bg-coast-50 border-coast-100 text-coast-700' : n === cur + 1 && d.no_reply ? 'bg-fire-100 border-fire-200 text-fire-700' : 'bg-white border-navy-100 text-navy-300')}>
                  {t(`st_${s}`)}<div className="font-normal text-[10px]">{t0(at[s])}</div>
                </div>
              ))}
            </div>
            {canUpdate && next && (
              <div className="flex flex-wrap gap-1.5 mt-2 no-print">
                <button className="btn-ghost btn-sm" onClick={() => set(d, next)}><CheckCircle2 size={12} />{t(`st_${next}`)}</button>
                <button className="btn-ghost btn-sm" onClick={() => setRadio(radio === d.id ? null : d.id)}><Radio size={12} />Record radio / phone update</button>
              </div>
            )}
            {radio === d.id && <RadioForm onSave={(status, channel, note) => set(d, status, channel, note)} from={cur} />}
            {d.updates?.length > 0 && <div className="text-[10px] text-navy-400 mt-1.5">{d.updates.map((u: any) => `${u.status.replace('_', ' ')} ${t0(u.ts)} (${u.channel})`).join(' → ')}</div>}
          </div>
        )
      })}
      <div className="text-[11px] text-navy-400">A unit with no acknowledgement after 60 seconds is flagged red. During an app or network outage, record what the crew said on radio — the update is marked as a radio entry.</div>
    </div>
  )
}

function RadioForm({ onSave, from }: { onSave: (s: string, c: string, n?: string) => void; from: number }) {
  const opts = ['acknowledged', 'en_route', 'on_scene', 'released'].filter((s, n) => n >= from)
  const [s, setS] = useState(opts[0])
  const [c, setC] = useState('radio')
  const [n, setN] = useState('')
  return (
    <div className="mt-2 grid grid-cols-6 gap-1.5 items-center">
      <select className="input !py-1 col-span-2" value={s} onChange={(e) => setS(e.target.value)}>{opts.map((o) => <option key={o} value={o}>{o.replace('_', ' ')}</option>)}</select>
      <select className="input !py-1" value={c} onChange={(e) => setC(e.target.value)}><option value="radio">Radio</option><option value="phone">Phone</option></select>
      <input className="input !py-1 col-span-2" placeholder="What the crew said" value={n} onChange={(e) => setN(e.target.value)} />
      <button className="btn-navy btn-sm" onClick={() => onSave(s, c, n || undefined)}>Save</button>
    </div>
  )
}

/** Dispatch suggestions with reasons; the operator confirms or changes them. */
export function RecommendPanel({ iid, onDone, compact }: { iid: number | string; onDone: () => void; compact?: boolean }) {
  const { data, reload } = useApi<any>(`/incidents/${iid}/recommend`, [iid])
  const [sel, setSel] = useState<number[]>([])
  const [err, setErr] = useState<string | null>(null)
  useEffect(() => { if (data) setSel(data.items.filter((x: any) => x.suggested).map((x: any) => x.asset_id)) }, [data])
  if (!data) return <Spinner />
  const go = async () => {
    setErr(null)
    try {
      await api.post(`/incidents/${iid}/dispatch`, { asset_ids: sel, recommended_ids: data.items.filter((x: any) => x.suggested).map((x: any) => x.asset_id), crew: ['Leading Fireman', 'Driver Operator', 'Firemen x3'] })
      onDone(); reload()
    } catch (e: any) { setErr(e.message) }
  }
  return (
    <div>
      <div className="text-xs text-navy-500 mb-2 flex items-start gap-1.5"><Sparkles size={13} className="mt-0.5 text-fire-600 shrink-0" />
        <span>Suggested for this {data.needs.tool ? <>incident (needs <b>{data.needs.appliances.join(' / ')}</b> with <b>{data.needs.tool.toLowerCase()}</b>)</> : <>incident (<b>{data.needs.appliances.join(' / ')}</b>)</>}. You decide — tick or untick, then confirm.</span></div>
      <div className="space-y-1.5">
        {data.items.slice(0, compact ? 4 : 8).map((x: any) => (
          <label key={x.asset_id} className={clsx('flex gap-2 rounded-xl border p-2.5 cursor-pointer', sel.includes(x.asset_id) ? 'border-fire-300 bg-fire-50/60' : 'border-navy-100')}>
            <input type="checkbox" className="mt-1" checked={sel.includes(x.asset_id)} onChange={() => setSel(sel.includes(x.asset_id) ? sel.filter((y) => y !== x.asset_id) : [...sel, x.asset_id])} />
            <div className="flex-1 text-sm">
              <div className="flex items-center gap-2"><b>{x.code}</b> {x.category} · {x.station}{x.suggested && <span className="chip bg-fire-600 text-white">Suggested</span>}<span className="ml-auto text-xs text-navy-500">~{x.eta_min} min</span></div>
              <div className="text-[11px] text-coast-700">{x.reasons.join(' · ')}</div>
              {x.warnings.length > 0 && <div className="text-[11px] text-fire-700">⚠ {x.warnings.join(' · ')}</div>}
            </div>
          </label>
        ))}
      </div>
      <ErrorBox msg={err} />
      <div className="flex items-center gap-2 mt-2">
        <div className="text-[10px] text-navy-400 flex-1">{data.method}</div>
        <button className="btn-primary btn-sm shrink-0" disabled={!sel.length} onClick={go}><Truck size={13} />Confirm dispatch ({sel.length})</button>
      </div>
    </div>
  )
}

/** Crew briefing card: verified entrance, hazards, access, nearby water points, approved-plan details. */
export function BriefingCard({ iid }: { iid: number | string }) {
  const { data } = useApi<any>(`/incidents/${iid}/briefing`, [iid])
  if (!data) return <Spinner />
  const p = data.premises, ap = data.approved_plan
  return (
    <div className="text-sm space-y-2">
      {p ? (
        <>
          <div className="font-semibold flex items-center gap-1.5"><MapPin size={14} className="text-fire-600" />{p.name}</div>
          <div><span className="label !mb-0">Entrance</span>{p.entrance}</div>
          <div><span className="label !mb-0">Access</span>{p.access}</div>
          <div><span className="label !mb-0">Hazards</span>
            <ul className="list-disc ml-5">{(p.hazards || []).map((h: string) => <li key={h} className="text-fire-700">{h}</li>)}</ul></div>
          <div className="text-[11px] text-navy-400">Verified {p.verified_on} · kept current by: {p.info_owner}</div>
        </>
      ) : <div className="rounded-xl bg-saffron-50 border border-saffron-200 px-3 py-2 text-xs flex gap-1.5"><ShieldAlert size={14} className="shrink-0" />{data.note}</div>}
      {ap && (
        <div className="rounded-xl bg-navy-50/60 p-2.5">
          <div className="font-semibold text-xs flex items-center gap-1"><BookOpen size={12} />Plan details from NOC file <Link className="text-fire-700" to={ap.link}>{ap.ref}</Link></div>
          <div className="text-xs mt-1">{ap.occupancy} · {ap.height_m} m · {ap.floors} floors · {ap.basements || 0} basement(s)
            {ap.staircases != null && ` · ${ap.staircases} staircase(s)`}{ap.fire_lift && ' · fire lift'}{ap.wet_riser && ' · wet riser'}{ap.sprinklers && ' · sprinklers'}
            {ap.ug_tank_l && ` · U/G tank ${Number(ap.ug_tank_l).toLocaleString('en-IN')} L`}</div>
        </div>
      )}
      <div><span className="label !mb-0 flex items-center gap-1"><Droplets size={12} />Nearest water points</span>
        {data.water_points.map((w: any) => <div key={w.id} className="text-xs flex justify-between"><span>{w.name} · {w.capacity}</span><span className={w.status === 'working' ? 'text-navy-500' : 'text-fire-700 font-semibold'}>{w.distance_m} m {w.status !== 'working' && '· NOT WORKING'}</span></div>)}
      </div>
      <div className="text-[10px] text-navy-400">{data.owners}</div>
    </div>
  )
}

/** Photo or video evidence with an inline player. */
export function MediaTile({ m }: { m: any }) {
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => { if (m.mime.startsWith('image/') || m.mime.startsWith('video/')) api.blobUrl(`/incidents/media/${m.id}`).then(setUrl) }, [m.id])
  return (
    <div className="rounded-xl border border-navy-100 overflow-hidden">
      {url && m.mime.startsWith('video/') ? <video src={url} controls className="h-32 w-full object-cover bg-black" />
        : url ? <img src={url} className="h-32 w-full object-cover" /> : <div className="h-32 bg-navy-50 flex items-center justify-center text-xs text-navy-400">{m.kind}</div>}
      <div className="p-2 text-[11px] text-navy-500"><span className="chip bg-navy-50 text-navy-600 mr-1">{m.kind}</span>{m.caption || m.filename}<br />{m.uploaded_by}</div>
    </div>
  )
}
