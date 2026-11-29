import { ArrowUpCircle, Camera, MessageSquare, Printer, Radio, Truck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import PageGuide from '../components/PageGuide'
import { Badge, Card, ErrorBox, fmtDT, inr, Modal, PageHeader, Spinner, useApi } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'

const LV = ['I', 'II', 'III', 'IV']
const NEXT: Record<string, string> = { received: 'dispatched', dispatched: 'en_route', en_route: 'on_scene', on_scene: 'under_control', under_control: 'closed' }
const EV_COLOR: Record<string, string> = { status: 'bg-navy-500', dispatch: 'bg-saffron-500', escalation: 'bg-fire-600', comm: 'bg-coast-500', media: 'bg-navy-300', note: 'bg-navy-300', system: 'bg-navy-200' }

export default function IncidentDetail() {
  const { id } = useParams()
  const { user } = useAuth()
  const { data: i, reload } = useApi<any>(`/incidents/${id}`, [id])
  const [err, setErr] = useState<string | null>(null)
  const [disp, setDisp] = useState(false)
  const [esc, setEsc] = useState(false)
  const [escReason, setEscReason] = useState('')
  const [msg, setMsg] = useState('')
  const [outcome, setOutcome] = useState<any>(null)
  const [media, setMedia] = useState<Record<number, string>>({})
  useEffect(() => {
    i?.media?.filter((m: any) => m.mime.startsWith('image/') && !media[m.id]).forEach((m: any) =>
      api.blobUrl(`/incidents/media/${m.id}`).then((u) => setMedia((x) => ({ ...x, [m.id]: u }))))
    if (i && !outcome) setOutcome({ cause: i.cause || '', casualties: i.casualties, injuries: i.injuries, rescues: i.rescues, property_loss: i.property_loss, property_saved: i.property_saved })
  }, [i])
  useEffect(() => { const t = setInterval(reload, 15000); return () => clearInterval(t) }, [])
  if (!i) return <Spinner />
  const act = async (fn: () => Promise<any>) => { setErr(null); try { await fn(); reload() } catch (e: any) { setErr(e.message) } }
  const isActive = i.status !== 'closed'

  return (
    <div>
      <PageHeader module={`M5 · ${i.number}`} title={`${i.incident_type} — ${i.station_name}`} subtitle={i.location}
        actions={<>
          {isActive && <button className="btn-primary" onClick={() => setDisp(true)}><Truck size={16} />Dispatch / reinforce</button>}
          {isActive && NEXT[i.status] && <button className="btn-navy" onClick={() => act(() => api.post(`/incidents/${id}/status`, { status: NEXT[i.status] }))}>Mark {NEXT[i.status].replace('_', ' ')}</button>}
          {isActive && i.level < 4 && <button className="btn-ghost" onClick={() => setEsc(true)}><ArrowUpCircle size={16} />Escalate</button>}
          <button className="btn-ghost" onClick={() => window.print()}><Printer size={16} />Report</button>
        </>} />
      <ErrorBox msg={err} />
      <PageGuide id="M5" />
      <Stepper i={i} onNext={() => NEXT[i.status] && (i.status === 'received' ? setDisp(true) : act(() => api.post(`/incidents/${id}/status`, { status: NEXT[i.status] })))} />
      <Modal open={esc} onClose={() => setEsc(false)} title={`Escalate to Level ${LV[Math.min(3, i.level)]}`}>
        <p className="text-sm text-navy-600 mb-3">Level {LV[Math.min(3, i.level)]} alerts {i.level + 1 >= 3 ? 'the Director, Deputy Director, Divisional Officer and all Station Fire Officers' : 'the Zonal Control Room, HQ and senior officers'}. Give the reason in one line.</p>
        <input className="input" autoFocus value={escReason} onChange={(e) => setEscReason(e.target.value)} placeholder="e.g. fire spreading to adjoining shops" />
        <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={() => setEsc(false)}>Cancel</button>
          <button className="btn-primary" disabled={!escReason} onClick={() => act(async () => { await api.post(`/incidents/${id}/escalate`, { level: i.level + 1, reason: escReason }); setEsc(false); setEscReason('') })}>Escalate</button></div>
      </Modal>
      <div className="grid xl:grid-cols-3 gap-6 mt-2">
        <div className="xl:col-span-2 space-y-6">
          <Card>
            <div className="grid sm:grid-cols-4 gap-4 text-sm">
              <Info l="Status"><Badge v={i.status} /></Info><Info l="Level"><span className="chip bg-fire-600 text-white">Level {LV[i.level - 1]}</span></Info>
              <Info l="Severity"><Badge v={i.severity} /></Info><Info l="Persons trapped">{i.persons_trapped ?? '—'}</Info>
              <Info l="Caller">{i.caller_name || '—'} {i.caller_phone && <div className="text-xs text-navy-400">{i.caller_phone}</div>}</Info>
              <Info l="Landmark">{i.landmark || '—'}</Info><Info l="Report">{i.report_status}</Info><Info l="Response time">{i.response_min ? `${i.response_min} min` : '—'}</Info>
            </div>
            <div className="grid grid-cols-5 gap-2 mt-5">
              {[['Received', i.received_at], ['Dispatched', i.dispatched_at], ['On scene', i.arrived_at], ['Under control', i.controlled_at], ['Closed', i.closed_at]].map(([l, v]) => (
                <div key={l} className={`rounded-xl p-2 text-center ${v ? 'bg-coast-50 border border-coast-100' : 'bg-navy-50/50 border border-dashed border-navy-200'}`}>
                  <div className="text-[10px] uppercase font-bold text-navy-400">{l}</div><div className="text-xs font-semibold">{v ? new Date(v + 'Z').toLocaleTimeString('en-IN', { timeStyle: 'short' }) : '—'}</div>
                </div>
              ))}
            </div>
            {i.description && <p className="text-sm text-navy-600 mt-4">{i.description}</p>}
          </Card>
          <Card title="Timeline & communication log (I07, I08)">
            <div className="flex gap-2 mb-4 no-print">
              <input className="input" placeholder="Log a field update / communication…" value={msg} onChange={(e) => setMsg(e.target.value)} />
              <button className="btn-navy" disabled={!msg} onClick={() => act(async () => { await api.post(`/incidents/${id}/events`, { kind: 'comm', text: msg, channel: 'VHF' }); setMsg('') })}><MessageSquare size={16} />Log</button>
            </div>
            <ol className="relative border-l-2 border-navy-100 ml-2 space-y-3">
              {i.events.map((e: any) => (
                <li key={e.id} className="ml-4">
                  <span className={`absolute -left-[7px] mt-1.5 h-3 w-3 rounded-full ring-2 ring-white ${EV_COLOR[e.kind] || 'bg-navy-300'}`} />
                  <div className="text-xs text-navy-400">{fmtDT(e.ts)} · {e.kind}{e.channel ? ` · ${e.channel}` : ''} · {e.by_user}</div>
                  <div className="text-sm">{e.text}</div>
                </li>
              ))}
            </ol>
          </Card>
          <Card title="Media & evidence (I05, I06)" actions={
            <label className="btn-ghost btn-sm cursor-pointer no-print"><Camera size={14} />Upload
              <input type="file" accept="image/*,video/*" multiple className="hidden" onChange={(e) => {
                const files = Array.from(e.target.files || [])
                act(async () => { for (const f of files) { const fd = new FormData(); fd.append('file', f); fd.append('kind', f.type.startsWith('video') ? 'video' : 'photo'); await api.upload(`/incidents/${id}/media`, fd) } })
              }} />
            </label>}>
            {!i.media.length ? <div className="text-sm text-navy-400">No photos, video, drone or TV footage uploaded yet.</div> : (
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                {i.media.map((m: any) => (
                  <div key={m.id} className="rounded-xl border border-navy-100 overflow-hidden">
                    {media[m.id] ? <img src={media[m.id]} className="h-28 w-full object-cover" /> : <div className="h-28 bg-navy-50 flex items-center justify-center text-xs text-navy-400">{m.kind}</div>}
                    <div className="p-2 text-[11px] text-navy-500 truncate">{m.filename}<br />{fmtDT(m.uploaded_at)} · {m.uploaded_by}</div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </div>
        <div className="space-y-6">
          <Card title="Deployed resources">
            {!i.deployments.length ? <div className="text-sm text-navy-400">Nothing dispatched yet.</div> : i.deployments.map((d: any) => (
              <div key={d.id} className="flex items-center gap-3 py-2 border-b border-navy-50 last:border-0">
                <Truck size={18} className="text-fire-600" />
                <div className="flex-1"><div className="text-sm font-semibold">{d.asset_code} · {d.asset_category}</div>
                  <div className="text-xs text-navy-400">{d.asset_station} · {d.acknowledged_at ? 'acknowledged' : 'awaiting ack'}{d.released_at ? ' · released' : ''}</div></div>
              </div>
            ))}
          </Card>
          {i.calls?.map((c: any) => (
            <Card key={c.id} title={<span className="flex items-center gap-2"><Radio size={14} />AI call transcript</span>}>
              <p className="text-sm italic text-navy-600">“{c.transcript}”</p>
              {c.extracted?.summary && <p className="text-xs text-navy-500 mt-2">AI summary: {c.extracted.summary}</p>}
            </Card>
          ))}
          {outcome && (
            <Card title="Outcome & report (I04)">
              <div className="grid grid-cols-2 gap-2">
                <div className="col-span-2"><label className="label">Cause</label><input className="input" value={outcome.cause} onChange={(e) => setOutcome({ ...outcome, cause: e.target.value })} /></div>
                {['casualties', 'injuries', 'rescues'].map((k) => <div key={k}><label className="label">{k}</label><input type="number" className="input" value={outcome[k]} onChange={(e) => setOutcome({ ...outcome, [k]: Number(e.target.value) })} /></div>)}
                <div><label className="label">Loss (₹)</label><input type="number" className="input" value={outcome.property_loss} onChange={(e) => setOutcome({ ...outcome, property_loss: Number(e.target.value) })} /></div>
                <div className="col-span-2"><label className="label">Property saved (₹)</label><input type="number" className="input" value={outcome.property_saved} onChange={(e) => setOutcome({ ...outcome, property_saved: Number(e.target.value) })} /></div>
              </div>
              <div className="text-xs text-navy-400 mt-2">Loss {inr(i.property_loss)} · saved {inr(i.property_saved)}</div>
              <div className="flex flex-wrap gap-2 mt-3 no-print">
                <button className="btn-ghost btn-sm" onClick={() => act(() => api.patch(`/incidents/${id}`, outcome))}>Save details</button>
                <button className="btn-ghost btn-sm" onClick={() => act(() => api.post(`/incidents/${id}/report?stage=final`))}>Final report</button>
                {['station_officer', 'zonal_officer', 'director', 'admin'].includes(user!.role) &&
                  <button className="btn-coast btn-sm" onClick={() => act(() => api.post(`/incidents/${id}/report?stage=validated`))}>Validate</button>}
              </div>
            </Card>
          )}
        </div>
      </div>
      <DispatchModal open={disp} onClose={() => setDisp(false)} id={id!} onDone={() => { setDisp(false); reload() }} />
    </div>
  )
}

const STEPS: [string, string, string][] = [
  ['received', 'Call logged', 'Next: send the nearest free appliance.'],
  ['dispatched', 'Appliance dispatched', 'Next: mark "en route" when the crew leaves.'],
  ['en_route', 'On the way', 'Next: mark "on scene" when the crew arrives.'],
  ['on_scene', 'On scene', 'Next: mark "under control" when the fire is controlled.'],
  ['under_control', 'Under control', 'Next: close the incident when the crew leaves the site.'],
  ['closed', 'Closed', 'Next: fill in the outcome and validate the report.'],
]
const NEXT_LABEL: Record<string, string> = { received: 'Dispatch now', dispatched: 'Mark en route', en_route: 'Mark on scene', on_scene: 'Mark under control', under_control: 'Close incident' }

function Stepper({ i, onNext }: { i: any; onNext: () => void }) {
  const cur = STEPS.findIndex((s) => s[0] === i.status)
  return (
    <div className="card p-4 mb-4 no-print">
      <div className="grid grid-cols-6 gap-2">
        {STEPS.map(([k, l], n) => (
          <div key={k} className={`rounded-xl px-2 py-2 text-center text-xs font-semibold border ${n < cur ? 'bg-coast-50 border-coast-100 text-coast-700' : n === cur ? 'bg-saffron-50 border-saffron-200 text-saffron-700' : 'bg-white border-navy-100 text-navy-300'}`}>{n < cur ? '✓ ' : ''}{l}</div>
        ))}
      </div>
      <div className="flex items-center gap-3 mt-3">
        <div className="text-sm text-navy-700 flex-1"><b>Now:</b> {STEPS[cur]?.[1]}. {STEPS[cur]?.[2]}</div>
        {NEXT_LABEL[i.status] && <button className="btn-primary" onClick={onNext}>{NEXT_LABEL[i.status]}</button>}
      </div>
    </div>
  )
}

function Info({ l, children }: { l: string; children: React.ReactNode }) {
  return <div><div className="label">{l}</div><div>{children}</div></div>
}

function DispatchModal({ open, onClose, id, onDone }: { open: boolean; onClose: () => void; id: string; onDone: () => void }) {
  const { data } = useApi<any[]>(open ? `/incidents/${id}/resources` : null, [open])
  const [sel, setSel] = useState<number[]>([])
  const [err, setErr] = useState<string | null>(null)
  const go = async () => {
    try { await api.post(`/incidents/${id}/dispatch`, { asset_ids: sel, crew: ['Leading Fireman', 'Driver Operator', 'Firemen x3'] }); setSel([]); onDone() } catch (e: any) { setErr(e.message) }
  }
  return (
    <Modal open={open} onClose={onClose} title="Dispatch — nearest available appliances" wide>
      {!data ? <Spinner /> : (
        <div className="space-y-2 max-h-[60vh] overflow-y-auto">
          {data.slice(0, 8).map((s) => (
            <div key={s.station_id} className="rounded-xl border border-navy-100 p-3">
              <div className="flex items-center gap-2 text-sm"><b>{s.station}</b><span className="text-navy-400">{s.distance_km} km · ETA ~{s.eta_min} min · {s.crew_on_duty} crew on duty</span></div>
              <div className="flex flex-wrap gap-2 mt-2">
                {s.available.length ? s.available.map((a: any) => (
                  <button key={a.id} onClick={() => setSel(sel.includes(a.id) ? sel.filter((x) => x !== a.id) : [...sel, a.id])}
                    className={`chip border ${sel.includes(a.id) ? 'bg-fire-600 text-white border-fire-600' : 'bg-white border-navy-200 text-navy-700'}`}>
                    {a.code} · {a.category}
                  </button>
                )) : <span className="text-xs text-navy-400">No appliance available</span>}
              </div>
            </div>
          ))}
        </div>
      )}
      <ErrorBox msg={err} />
      <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-primary" disabled={!sel.length} onClick={go}>Dispatch {sel.length || ''}</button></div>
    </Modal>
  )
}
