import { ArrowRightLeft, Brain, ClipboardCheck, History, Package, RefreshCw, Search, ShieldAlert, Truck, Wrench } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import GoaMap from '../components/GoaMap'
import PageGuide from '../components/PageGuide'
import PipelineTracker from '../components/PipelineTracker'
import { AINote, Badge, Card, ErrorBox, fmtD, fmtDT, inr, Modal, PageHeader, Spinner, Stat, Tabs, useApi } from '../components/ui'
import { useMode } from '../lib/mode'
import { api } from '../lib/api'
import { useT } from '../lib/i18n'

export default function Assets() {
  const { t } = useT()
  const [qs] = useSearchParams()
  const [tab, setTab] = useState(qs.get('tab') || 'fleet')
  const rd = useApi<any>('/assets/readiness')
  const stats = useApi<any>('/assets/stats')
  const s = stats.data
  const v = s?.by_kind_status?.vehicle || {}
  return (
    <div>
      <PageHeader module="M4 · Equipment, Asset Management & AI Predictive Maintenance" title={t('nav_assets')}
        subtitle="Live register of every appliance and item of equipment. Unavailable assets are blocked from dispatch, and AI warns the workshop before a vehicle fails." />
      <PageGuide id="M4" />
      {s && (
        <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
          <Stat tone="coast" icon={<Truck />} label="Appliances available" value={v.available || 0} sub={`${v.in_use || 0} in use · ${v.maintenance || 0} under maintenance`} />
          <Stat tone="fire" icon={<Brain />} label="AI high-risk alerts" value={s.high_risk_predictions} sub="Awaiting workshop review" />
          <Stat tone="saffron" icon={<ShieldAlert />} label="Available but kit short" value={rd.data?.vehicles_short ?? '…'} sub={`${rd.data?.essential_short ?? 0} missing essential items · ${s.open_work_orders} open work orders`} />
          <Stat tone="navy" icon={<ClipboardCheck />} label="Inspections due (30 d)" value={s.inspections_due_30d} sub="Testing and certification" />
        </div>
      )}
      <Tabs value={tab} onChange={setTab} tabs={[{ id: 'fleet', label: 'Fleet & equipment' }, { id: 'readiness', label: 'Kit readiness' }, { id: 'pdm', label: 'AI predictive maintenance' }, { id: 'map', label: 'Resource heat map' }, { id: 'wo', label: 'Work orders' }, { id: 'proc', label: 'Procurement' }]} />
      {tab === 'fleet' && <Fleet />}
      {tab === 'readiness' && <Readiness data={rd.data} />}
      {tab === 'pdm' && <PdM onChange={stats.reload} />}
      {tab === 'map' && <Heat />}
      {tab === 'wo' && <WorkOrders onChange={stats.reload} />}
      {tab === 'proc' && <Procurement />}
    </div>
  )
}

function Fleet() {
  const [kind, setKind] = useState('vehicle')
  const [status, setStatus] = useState('')
  const [q, setQ] = useState('')
  const [sel, setSel] = useState<number | null>(null)
  const path = `/assets?kind=${kind}${status ? `&status=${status}` : ''}${q ? `&q=${q}` : ''}`
  const { data } = useApi<any>(path, [path])
  return (
    <Card pad={false}>
      <div className="flex flex-wrap gap-2 p-4">
        {['vehicle', 'equipment'].map((k) => <button key={k} className={kind === k ? 'btn-navy btn-sm' : 'btn-ghost btn-sm'} onClick={() => setKind(k)}>{k === 'vehicle' ? 'Appliances' : 'Equipment'}</button>)}
        <div className="relative flex-1 min-w-48"><Search size={14} className="absolute left-3 top-2.5 text-navy-400" /><input className="input !pl-8" placeholder="Code, name or registration" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <select className="input !w-auto" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All statuses</option><option value="available">Available</option><option value="in_use">In use</option><option value="maintenance">Under maintenance</option></select>
      </div>
      {!data ? <Spinner /> : (
        <table className="w-full">
          <thead><tr><th className="th">Code</th><th className="th">{kind === 'vehicle' ? 'Category' : 'Item'}</th><th className="th">{kind === 'vehicle' ? 'Station' : 'Where it is now'}</th><th className="th">{kind === 'vehicle' ? 'Registration' : 'Serial'}</th><th className="th">Status</th><th className="th">{kind === 'vehicle' ? 'Carried kit' : 'Year'}</th>{kind === 'vehicle' && <th className="th">AI risk (30 d)</th>}</tr></thead>
          <tbody>
            {data.items.map((a: any) => (
              <tr key={a.id} className="hover:bg-cream cursor-pointer" onClick={() => setSel(a.id)}>
                <td className="td font-semibold text-fire-700">{a.code}</td><td className="td">{a.kind === 'vehicle' ? a.name.includes('demo') ? a.name : a.category : a.category}</td><td className="td">{a.kind === 'vehicle' ? a.station_name : a.where}</td>
                <td className="td font-mono text-xs">{a.registration || a.serial || '—'}</td><td className="td"><Badge v={a.status} /></td>
                <td className="td text-xs">{a.kind === 'vehicle' ? <KitChip k={a.kit} /> : a.year}</td>
                {kind === 'vehicle' && <td className="td">{a.risk_level ? <><Badge v={a.risk_level} /> <span className="text-xs text-navy-400">{Math.round(a.risk_30d * 100)}%</span></> : '—'}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <AssetModal id={sel} onClose={() => setSel(null)} />
    </Card>
  )
}

function KitChip({ k }: { k: any }) {
  if (!k) return <span>—</span>
  return k.complete ? <span className="chip bg-coast-50 text-coast-700">✓ Kit complete</span>
    : <span className={`chip ${k.ready ? 'bg-saffron-50 text-saffron-700' : 'bg-fire-50 text-fire-700'}`} title={k.label}>{k.ready ? 'Kit short' : '⚠ Essential kit missing'}</span>
}

function Readiness({ data }: { data: any }) {
  if (!data) return <Spinner />
  return (
    <Card title="Appliances available for dispatch but short of carried kit" pad={false}>
      <div className="px-5 pb-3 text-sm text-navy-500">A vehicle can be on the road while a tool it must carry is missing or under repair. These shortages also lower the appliance in dispatch suggestions.</div>
      <table className="w-full">
        <thead><tr><th className="th">Appliance</th><th className="th">Station</th><th className="th">Status</th><th className="th">Shortage</th></tr></thead>
        <tbody>{data.items.map((v: any) => (
          <tr key={v.id}><td className="td"><b>{v.code}</b> {v.category}</td><td className="td">{v.station}</td><td className="td"><Badge v={v.status} /></td>
            <td className="td text-sm">{v.shortages.map((x: any) => <div key={x.item} className={x.essential ? 'text-fire-700' : 'text-saffron-700'}>{x.essential ? '⚠ ' : ''}{x.item} ×{x.missing} — {x.why}</div>)}</td></tr>
        ))}</tbody>
      </table>
    </Card>
  )
}

function AssetModal({ id, onClose }: { id: number | null; onClose: () => void }) {
  const [cur, setCur] = useState<number | null>(null)
  const aid = cur ?? id
  const { data, reload } = useApi<any>(aid ? `/assets/${aid}` : null, [aid])
  const [move, setMove] = useState<any>(null)
  const [insp, setInsp] = useState<any>(null)
  const close = () => { setCur(null); onClose() }
  const inspect = async (pass: boolean) => {
    await api.post('/assets/inspections', { asset_id: aid, result: pass ? 'pass' : 'fail', checklist: { pump_test: pass, hoses: true, lights_siren: true, tyres: pass }, notes: pass ? null : 'Pump pressure low; tyre wear' })
    reload()
  }
  return (
    <Modal open={!!id} onClose={close} title={data ? `${data.code} · ${data.kind === 'vehicle' ? data.name : data.category}` : 'Asset'} wide>
      {!data ? <Spinner /> : (
        <div className="space-y-5 text-sm">
          {cur && <button className="text-xs text-fire-700 font-semibold" onClick={() => setCur(null)}>← Back to the vehicle</button>}
          <div className="grid md:grid-cols-2 gap-6">
            <div className="space-y-2">
              {data.kind === 'vehicle' ? <>
                <div><span className="label">Station / status</span>{data.station_name} · <Badge v={data.status} /></div>
                <div><span className="label">Make / registration</span>{data.make_model || '—'} · {data.registration || '—'} · {data.year}</div>
                <div><span className="label">Odometer / engine hours</span>{data.odometer_km?.toLocaleString('en-IN')} km · {data.engine_hours} h</div>
              </> : <>
                <div><span className="label">Where it is now</span><b>{data.where}</b></div>
                <div><span className="label">Serial / status</span>{data.serial} · <Badge v={data.status} />{data.essential && <span className="chip bg-fire-50 text-fire-700 ml-1">essential item</span>}</div>
                {data.can_update && data.status !== 'maintenance' && <button className="btn-navy btn-sm" onClick={() => setMove(data)}><ArrowRightLeft size={13} />Move / transfer this item</button>}
              </>}
              <div><span className="label">Last service / warranty</span>{fmtD(data.last_service)} · {fmtD(data.warranty_until)}</div>
              {data.prediction && (
                <div className="rounded-xl bg-fire-50 border border-fire-100 p-3">
                  <div className="font-semibold text-fire-700">AI 30-day breakdown risk: {Math.round(data.prediction.risk_30d * 100)}% ({data.prediction.level})</div>
                  <div className="text-xs mt-1">{data.prediction.plain}</div><div className="text-xs mt-1 text-navy-500">Likely system: {data.prediction.likely_system || '—'}</div>
                </div>
              )}
              {data.kind === 'vehicle' && <div className="flex gap-2 pt-2"><button className="btn-coast btn-sm" onClick={() => inspect(true)}>Record inspection: pass</button><button className="btn-ghost btn-sm" onClick={() => inspect(false)}>Record: fail</button></div>}
              <div className="label pt-2">Inspections (click to open)</div>
              {data.inspections.length === 0 && <div className="text-xs text-navy-400">None recorded</div>}
              {data.inspections.slice(0, 5).map((i: any) => <button key={i.id} onClick={() => setInsp(i)} className="w-full flex justify-between hover:bg-cream rounded px-1"><span>{fmtD(i.day)} · {i.inspector}</span><Badge v={i.result === 'pass' ? 'pass' : i.result === 'fail' ? 'fail' : 'pending'} label={i.result} /></button>)}
            </div>
            <div>
              <div className="label">Maintenance history of {data.code} ({data.maintenance.length}) — kept against this ID</div>
              <div className="max-h-64 overflow-y-auto">
                {data.maintenance.map((m: any) => (
                  <div key={m.id} className="flex justify-between gap-2 border-b border-navy-50 py-1.5">
                    <span><Badge v={m.kind === 'breakdown' ? 'fail' : m.kind === 'repair' ? 'pending' : 'pass'} label={m.kind} /> {m.system} — {m.description}</span>
                    <span className="text-xs text-navy-400 whitespace-nowrap">{fmtD(m.day)} · {inr(m.cost)}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
          {data.kind === 'vehicle' && data.kit && (
            <div className="rounded-xl border border-navy-100 p-4">
              <div className="flex items-center gap-2 mb-2"><Truck size={16} className="text-fire-600" /><b>Carried equipment</b><span className="ml-2"><KitChip k={data.kit} /></span>
                <span className="text-xs text-navy-500 ml-auto">{data.kit.label}</span></div>
              <table className="w-full text-sm">
                <thead><tr><th className="th">Required item</th><th className="th">Need</th><th className="th">On board</th><th className="th">Items (open for history)</th></tr></thead>
                <tbody>{data.kit.lines.map((l: any) => (
                  <tr key={l.item} className={l.missing ? (l.essential ? 'bg-fire-50/60' : 'bg-saffron-50/60') : ''}>
                    <td className="td">{l.item}{l.essential && <span className="text-[10px] text-fire-700 ml-1">essential</span>}</td><td className="td">{l.required}</td>
                    <td className="td">{l.on_board}{l.missing ? <span className="text-xs text-fire-700"> · short {l.missing}{l.under_repair.length ? ` (${l.under_repair.join(', ')} under repair)` : ''}</span> : ''}</td>
                    <td className="td"><div className="flex flex-wrap gap-1">{data.carried.filter((e: any) => e.category === l.item).map((e: any) => <button key={e.id} className="chip bg-navy-50 text-navy-700 hover:bg-fire-50" onClick={() => setCur(e.id)}>{e.code}</button>)}</div></td>
                  </tr>
                ))}</tbody>
              </table>
              <div className="flex flex-wrap gap-2 mt-3">
                {data.can_update && <button className="btn-navy btn-sm" onClick={() => setMove({ attachTo: data })}><ArrowRightLeft size={13} />Attach an item to this vehicle</button>}
                {data.can_update && data.carried.length > 0 && <button className="btn-ghost btn-sm" onClick={() => setMove({ pickFrom: data })}>Remove / transfer a carried item</button>}
                {!data.can_update && <span className="text-xs text-navy-400">View only — your role cannot move items at this station.</span>}
              </div>
              {data.away.length > 0 && <div className="text-xs text-navy-500 mt-2">Away from this vehicle: {data.away.map((e: any) => `${e.code} ${e.category} (${e.where})`).join(' · ')}</div>}
            </div>
          )}
          <div>
            <div className="label flex items-center gap-1"><History size={12} />Movement history</div>
            {data.transfers.length === 0 ? <div className="text-xs text-navy-400">No moves recorded{data.kind === 'vehicle' ? ' for this vehicle itself (open an item to see its moves)' : ''}.</div> :
              data.transfers.map((t: any) => <div key={t.id} className="text-xs border-b border-navy-50 py-1">{fmtDT(t.ts)} · <b>{t.action}</b> · {t.from_label} → {t.to_label} · “{t.reason}” · {t.by_user}</div>)}
          </div>
        </div>
      )}
      {move && <MoveModal ctx={move} onClose={() => setMove(null)} onDone={() => { setMove(null); reload() }} />}
      <Modal open={!!insp} onClose={() => setInsp(null)} title={insp ? `Inspection — ${fmtD(insp.day)}` : ''}>
        {insp && <div className="text-sm space-y-2">
          <div><span className="label">Inspector / result</span>{insp.inspector} · <Badge v={insp.result === 'pass' ? 'pass' : 'fail'} label={insp.result} /></div>
          <div><span className="label">Checklist</span>{Object.entries(insp.checklist || {}).map(([k, v]) => <div key={k}>{v ? '✓' : '✗'} {k.replace(/_/g, ' ')}</div>)}</div>
          <div><span className="label">Notes</span>{insp.notes || '—'}</div><div><span className="label">Next due</span>{fmtD(insp.next_due)}</div>
        </div>}
      </Modal>
    </Modal>
  )
}

function MoveModal({ ctx, onClose, onDone }: { ctx: any; onClose: () => void; onDone: () => void }) {
  const [item, setItem] = useState<number | null>(ctx.id && !ctx.attachTo && !ctx.pickFrom ? ctx.id : null)
  const [to, setTo] = useState(ctx.attachTo ? 'vehicle' : 'vehicle')
  const [veh, setVeh] = useState<number | null>(ctx.attachTo?.id ?? null)
  const [stn, setStn] = useState<number | null>(null)
  const [reason, setReason] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const sid = ctx.attachTo?.station_id ?? ctx.pickFrom?.station_id ?? ctx.station_id
  const pool = useApi<any>(ctx.attachTo ? `/assets?kind=equipment&station_id=${sid}` : null, [sid])
  const vehicles = useApi<any>('/assets?kind=vehicle')
  const stations = useApi<any[]>('/core/stations')
  const choices = ctx.attachTo ? (pool.data?.items || []).filter((e: any) => e.parent_id !== ctx.attachTo.id && e.status === 'available') : ctx.pickFrom ? ctx.pickFrom.carried : []
  const go = async () => {
    setErr(null)
    try { await api.post(`/assets/${item}/transfer`, { to_type: to, to_vehicle_id: to === 'vehicle' ? veh : null, to_station_id: stn, reason }); onDone() } catch (e: any) { setErr(e.message) }
  }
  return (
    <Modal open onClose={onClose} title={ctx.attachTo ? `Attach an item to ${ctx.attachTo.code}` : 'Move / transfer an item'}>
      <div className="space-y-3 text-sm">
        {(ctx.attachTo || ctx.pickFrom) && (
          <div><label className="label">Item</label>
            <select className="input" value={item ?? ''} onChange={(e) => setItem(Number(e.target.value))}>
              <option value="">Choose…</option>{choices.map((e: any) => <option key={e.id} value={e.id}>{e.code} · {e.category} — {e.where}</option>)}
            </select></div>
        )}
        {!ctx.attachTo && (
          <div><label className="label">Move to</label>
            <div className="grid grid-cols-4 gap-1">{[['vehicle', 'Another vehicle'], ['store', 'Station store'], ['station', 'Station (loose)'], ['workshop', 'Workshop (repair)']].map(([k, l]) =>
              <button key={k} onClick={() => setTo(k)} className={`rounded-lg border px-2 py-1.5 text-xs ${to === k ? 'border-fire-400 bg-fire-50 font-semibold' : 'border-navy-100'}`}>{l}</button>)}</div></div>
        )}
        {to === 'vehicle' && !ctx.attachTo && (
          <div><label className="label">Destination vehicle</label>
            <select className="input" value={veh ?? ''} onChange={(e) => setVeh(Number(e.target.value))}><option value="">Choose…</option>
              {vehicles.data?.items.filter((v: any) => v.station_id === sid && v.id !== ctx.pickFrom?.id).map((v: any) => <option key={v.id} value={v.id}>{v.code} · {v.name} ({v.kit?.complete ? 'kit complete' : 'kit short'})</option>)}
              <optgroup label="Other stations (needs stores / zonal officer)">{vehicles.data?.items.filter((v: any) => v.station_id !== sid).slice(0, 40).map((v: any) => <option key={v.id} value={v.id}>{v.code} · {v.category} — {v.station_name}</option>)}</optgroup>
            </select></div>
        )}
        {(to === 'store' || to === 'station') && (
          <div><label className="label">Station</label><select className="input" value={stn ?? sid ?? ''} onChange={(e) => setStn(Number(e.target.value))}>{stations.data?.map((s: any) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></div>
        )}
        <div><label className="label">Reason (required — kept in the item history)</label><input className="input" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Vehicle B short of thermal camera for night standby" /></div>
        <div className="text-xs text-navy-500">Source, destination, date, reason and your name are recorded. The item keeps its own ID and maintenance history.</div>
        <ErrorBox msg={err} />
        <div className="flex justify-end gap-2"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-primary" disabled={!item || reason.length < 3 || (to === 'vehicle' && !veh)} onClick={go}><ArrowRightLeft size={14} />Confirm move</button></div>
      </div>
    </Modal>
  )
}

function PdM({ onChange }: { onChange: () => void }) {
  const { data, reload } = useApi<any>('/assets/predictions')
  const [busy, setBusy] = useState(false)
  const { detailed } = useMode()
  const runs = useApi<any[]>('/core/ai-runs?module=M4&limit=1', [busy])
  if (!data) return <Spinner />
  const m = data.model
  const review = async (id: number, action: string) => { await api.post(`/assets/predictions/${id}/review`, { action }); reload(); onChange() }
  return (
    <div className="space-y-4">
      <AINote>
        <Brain size={14} className="mt-0.5 shrink-0" />
        <span>{detailed ? <><b>{m.model_version}</b> · {m.method} Training rows {m.training_rows} · hold-out AUC {m.holdout_auc ?? '—'} · base 30-day breakdown rate {Math.round((m.base_breakdown_rate_30d || 0) * 100)}%.</> : <>The system studies each vehicle’s past repairs, age and use, and warns which ones may break down in the next 30 days.</>} Alerts go to the workshop officer; the model never takes a vehicle off the road by itself.</span>
        <button className="btn-ghost btn-sm ml-auto shrink-0" disabled={busy} onClick={async () => { setBusy(true); await api.post('/assets/predictions/retrain'); setBusy(false); reload() }}><RefreshCw size={12} />{busy ? 'Training…' : 'Retrain'}</button>
      </AINote>
      {runs.data?.[0] && <PipelineTracker run={runs.data[0]} title="How the latest risk scores were produced" compact />}
      <Card pad={false}>
        <table className="w-full">
          <thead><tr><th className="th">Appliance</th><th className="th">Station</th><th className="th">Risk (30 d)</th><th className="th">Likely system</th><th className="th">Why</th><th className="th">Review</th></tr></thead>
          <tbody>
            {data.items.slice(0, 40).map((p: any) => (
              <tr key={p.id}>
                <td className="td"><b>{p.asset.code}</b> <span className="text-navy-400">{p.asset.category} · {p.asset.year}</span></td><td className="td">{p.asset.station}</td>
                <td className="td"><div className="flex items-center gap-2"><div className="w-20 h-2 bg-navy-50 rounded-full overflow-hidden"><div className={p.level === 'high' ? 'bg-fire-600 h-full' : p.level === 'medium' ? 'bg-saffron-500 h-full' : 'bg-coast-500 h-full'} style={{ width: `${Math.min(100, p.risk_30d * 200)}%` }} /></div>{Math.round(p.risk_30d * 100)}%</div></td>
                <td className="td">{p.likely_system || '—'}</td>
                <td className="td text-xs">{!detailed ? p.plain : p.factors?.map((f: any) => `${f.factor}: ${Number(f.value).toLocaleString('en-IN')}${f.unit ? ' ' + f.unit : ''} (fleet median ${Number(f.fleet_median).toLocaleString('en-IN')})`).join(' · ') || '—'}</td>
                <td className="td">{p.review_status === 'new' && p.level === 'low' ? <span className="text-xs text-navy-400">Monitor</span> : p.review_status === 'new' ? <div className="flex gap-1"><button className="btn-saffron btn-sm" onClick={() => review(p.id, 'schedule')}>Schedule</button><button className="btn-ghost btn-sm" onClick={() => review(p.id, 'dismiss')}>Dismiss</button></div> : <Badge v={p.review_status === 'scheduled' ? 'approved' : 'rejected'} label={p.review_status} />}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  )
}

function Heat() {
  const { data } = useApi<any[]>('/assets/heatmap')
  if (!data) return <Spinner />
  const col = (p: number) => (p >= 70 ? '#14A090' : p >= 40 ? '#F59E0B' : '#C62828')
  return (
    <div className="grid xl:grid-cols-3 gap-6">
      <Card className="xl:col-span-2" title="Resource availability by region (E08)">
        <GoaMap height={480} points={data.map((s) => ({ id: s.station_id, lat: s.lat, lon: s.lon, r: 8 + s.total * 1.8, color: col(s.availability_pct), fill: 0.75,
          label: <div><b>{s.station}</b><br />{s.available} available · {s.in_use} in use · {s.maintenance} maintenance</div> }))} />
      </Card>
      <Card title="Availability by station">
        {data.map((s) => (
          <div key={s.station_id} className="py-1.5">
            <div className="flex justify-between text-sm"><span>{s.station}</span><span className="text-navy-400">{s.available}/{s.total}</span></div>
            <div className="flex h-2 rounded-full overflow-hidden bg-navy-50"><div className="bg-coast-500" style={{ width: `${(100 * s.available) / Math.max(1, s.total)}%` }} /><div className="bg-saffron-400" style={{ width: `${(100 * s.in_use) / Math.max(1, s.total)}%` }} /><div className="bg-fire-500" style={{ width: `${(100 * s.maintenance) / Math.max(1, s.total)}%` }} /></div>
          </div>
        ))}
      </Card>
    </div>
  )
}

function WorkOrders({ onChange }: { onChange: () => void }) {
  const { data, reload } = useApi<any[]>('/assets/work-orders')
  if (!data) return <Spinner />
  const close = async (id: number) => { await api.post(`/assets/work-orders/${id}`, { status: 'closed', notes: 'Repaired and road-tested', cost: 18000 }); reload(); onChange() }
  return (
    <Card pad={false}>
      <table className="w-full">
        <thead><tr><th className="th">Opened</th><th className="th">Asset</th><th className="th">Station</th><th className="th">Title</th><th className="th">Source</th><th className="th">Status</th><th className="th"></th></tr></thead>
        <tbody>
          {data.map((w) => (
            <tr key={w.id}><td className="td whitespace-nowrap">{fmtDT(w.opened_at)}</td><td className="td"><b>{w.asset_code}</b> {w.asset_category}</td><td className="td">{w.station}</td>
              <td className="td">{w.title}</td><td className="td"><Badge v={w.source === 'ai' ? 'high' : 'draft'} label={w.source} /></td><td className="td"><Badge v={w.status} /></td>
              <td className="td">{w.status !== 'closed' && <button className="btn-coast btn-sm" onClick={() => close(w.id)}>Close & return to service</button>}</td></tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}

function Procurement() {
  const { data, reload } = useApi<any[]>('/assets/procurement')
  const [open, setOpen] = useState(false)
  const [f, setF] = useState({ item: '', qty: 1, est_cost: 0 })
  if (!data) return <Spinner />
  const FLOW = ['indent', 'approved', 'ordered', 'delivered', 'received']
  return (
    <Card title="Digital procurement tracking (E07)" actions={<button className="btn-primary btn-sm" onClick={() => setOpen(true)}><Package size={14} />New indent</button>} pad={false}>
      <table className="w-full">
        <thead><tr><th className="th">Ref</th><th className="th">Item</th><th className="th">Qty</th><th className="th">Est. cost</th><th className="th">Progress</th><th className="th"></th></tr></thead>
        <tbody>
          {data.map((p) => (
            <tr key={p.id}><td className="td font-mono text-xs">{p.ref}</td><td className="td">{p.item}</td><td className="td">{p.qty}</td><td className="td">{inr(p.est_cost)}</td>
              <td className="td"><div className="flex gap-1">{FLOW.map((s, i) => <span key={s} className={`chip ${i <= FLOW.indexOf(p.status) ? 'bg-coast-600 text-white' : 'bg-navy-50 text-navy-400'}`}>{s}</span>)}</div></td>
              <td className="td">{p.status !== 'received' && <button className="btn-ghost btn-sm" onClick={async () => { await api.post(`/assets/procurement/${p.id}/advance`); reload() }}>Advance</button>}</td></tr>
          ))}
        </tbody>
      </table>
      <Modal open={open} onClose={() => setOpen(false)} title="New procurement indent">
        <div className="space-y-3">
          <div><label className="label">Item</label><input className="input" value={f.item} onChange={(e) => setF({ ...f, item: e.target.value })} /></div>
          <div className="grid grid-cols-2 gap-3"><div><label className="label">Quantity</label><input type="number" className="input" value={f.qty} onChange={(e) => setF({ ...f, qty: +e.target.value })} /></div>
            <div><label className="label">Estimated cost (₹)</label><input type="number" className="input" value={f.est_cost} onChange={(e) => setF({ ...f, est_cost: +e.target.value })} /></div></div>
          <button className="btn-primary w-full" disabled={!f.item} onClick={async () => { await api.post('/assets/procurement', f); setOpen(false); reload() }}>Raise indent</button>
        </div>
      </Modal>
    </Card>
  )
}
