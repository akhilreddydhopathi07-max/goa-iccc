import { Clock, Flame, Gauge, Printer, ShieldCheck, Truck, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import GoaMap, { READY_COLOR, RISK_COLOR } from '../components/GoaMap'
import PageGuide from '../components/PageGuide'
import { ago, Badge, Card, PageHeader, Spinner, Stat, Tabs, useApi } from '../components/ui'
import { useT } from '../lib/i18n'

const LV = ['I', 'II', 'III', 'IV']

export default function Dashboard() {
  const { t } = useT()
  const nav = useNavigate()
  const ov = useApi<any>('/dashboard/overview')
  const [days, setDays] = useState('365')
  const [zone, setZone] = useState('')
  const kp = useApi<any>(`/dashboard/kpis?days=${days}${zone ? `&zone=${zone}` : ''}`, [days, zone])
  const [layer, setLayer] = useState('readiness')
  useEffect(() => {
    const id = setInterval(ov.reload, 15000)
    return () => clearInterval(id)
  }, [])
  if (!ov.data) return <Spinner />
  const o = ov.data
  const k = kp.data

  const points = [
    ...o.stations.map((s: any) => ({
      id: 's' + s.id, lat: s.lat, lon: s.lon, r: s.is_hq ? 8 : 11,
      color: layer === 'risk' ? RISK_COLOR[s.risk_today] || '#9CA3AF' : READY_COLOR[s.readiness],
      label: <div><b>{s.name}</b><br />Appliances: {s.vehicles.available} available · {s.vehicles.in_use} in use · {s.vehicles.maintenance} maintenance<br />Crew on duty: {s.crew_on_duty}{s.risk_today && <><br />Risk today: {s.risk_today.replace('_', ' ')}</>}</div>,
    })),
    ...o.active_incidents.map((i: any) => ({
      id: 'i' + i.id, lat: i.lat, lon: i.lon, r: 7, color: '#7F1717', onClick: () => nav(`/incidents/${i.id}`),
      label: <div><b>{i.type}</b> · Level {LV[i.level - 1]}<br />{i.location}<br />{i.status.replace('_', ' ')}</div>,
    })),
  ]

  return (
    <div>
      <PageHeader module="M7 · Command Dashboard & Performance Analytics" title={t('nav_dashboard')}
        subtitle="Live statewide picture of incidents, crew and appliance readiness, and response performance across 16 stations and 3 zones."
        actions={<><Link to="/calls" className="btn-primary"><Flame size={16} />{t('new_incident')}</Link><button className="btn-ghost" onClick={() => window.print()}><Printer size={16} />Report</button></>} />
      <PageGuide id="M7" />
      <Briefing o={o} />

      <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
        <Stat tone="fire" icon={<Flame />} label={t('active_incidents')} value={o.active_incidents.length}
          sub={`Level I ${o.by_level[1]} · II ${o.by_level[2]} · III ${o.by_level[3]} · IV ${o.by_level[4]}`} />
        <Stat tone="coast" icon={<Truck />} label={t('appliances_available')} value={`${o.vehicles.available}/${o.vehicles.available + o.vehicles.in_use + o.vehicles.maintenance}`}
          sub={`${o.vehicles.in_use} in use · ${o.vehicles.maintenance} under maintenance`} />
        <Stat tone="navy" icon={<Users />} label={t('crew_on_duty')} value={o.crew_on_duty} sub={`${o.today.calls} calls today · ${o.today.closed} closed`} />
        <Stat tone="saffron" icon={<ShieldCheck />} label="NOC pending review" value={o.noc_pending} sub={`${o.warnings_active} active fire-risk warnings`} />
      </div>

      <div className="grid xl:grid-cols-3 gap-6 mb-6">
        <Card className="xl:col-span-2" title="Goa operations map"
          actions={<Tabs value={layer} onChange={setLayer} tabs={[{ id: 'readiness', label: t('readiness') }, { id: 'risk', label: t('today_risk') }]} />}>
          <GoaMap points={points} height={440} />
          <div className="flex flex-wrap gap-4 text-xs text-navy-500 mt-3">
            {layer === 'readiness'
              ? <><Legend2 c={READY_COLOR.green} l="Ready" /><Legend2 c={READY_COLOR.amber} l="Stretched (≤1 appliance, <5 crew or essential kit missing)" /><Legend2 c={READY_COLOR.red} l="No appliance available" /></>
              : Object.entries(RISK_COLOR).map(([k, c]) => <Legend2 key={k} c={c} l={k.replace('_', ' ')} />)}
            <Legend2 c="#7F1717" l="Active incident" />
          </div>
        </Card>
        <Card title={`${t('active_incidents')} (${o.active_incidents.length})`} actions={<Link to="/incidents" className="text-xs font-semibold text-fire-700">All →</Link>}>
          <div className="space-y-2 max-h-[470px] overflow-y-auto">
            {o.active_incidents.map((i: any) => (
              <Link key={i.id} to={`/incidents/${i.id}`} className="block rounded-xl border border-navy-100 p-3 hover:border-fire-200 hover:bg-fire-50/40">
                <div className="flex items-center gap-2">
                  <span className="chip bg-fire-600 text-white">L-{LV[i.level - 1]}</span>
                  <span className="font-semibold text-sm">{i.type}</span>
                  <span className="ml-auto"><Badge v={i.status} /></span>
                </div>
                <div className="text-xs text-navy-500 mt-1">{i.location}</div>
                <div className="text-[11px] text-navy-400 mt-1">{i.number} · {i.station} · {ago(i.received_at)}</div>
              </Link>
            ))}
            {!o.active_incidents.length && <div className="text-sm text-navy-400 py-8 text-center">No active incidents</div>}
          </div>
        </Card>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <h2 className="text-lg font-extrabold">Performance metrics</h2>
        <div className="flex gap-2">
          <select className="input !w-auto" value={zone} onChange={(e) => setZone(e.target.value)}>
            <option value="">All zones</option><option value="NZ">North Zone</option><option value="CZ">Central Zone</option><option value="SZ">South Zone</option>
          </select>
          <select className="input !w-auto" value={days} onChange={(e) => setDays(e.target.value)}>
            <option value="30">Last 30 days</option><option value="90">Last 90 days</option><option value="365">Last 12 months</option><option value="1095">Last 3 years</option>
          </select>
        </div>
      </div>
      {!k ? <Spinner /> : (
        <>
          <RequiredKpis k={k} />
          <div className="grid xl:grid-cols-2 gap-6 mb-6">
            <Card title="Monthly incidents: fire vs rescue">
              <ResponsiveContainer width="100%" height={380}>
                <LineChart data={k.monthly}>
                  <CartesianGrid stroke="#EEF2FA" />
                  <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip /><Legend />
                  <Line dataKey="fire" name="Fire" stroke="#C62828" strokeWidth={2} dot={false} />
                  <Line dataKey="rescue" name="Rescue & other" stroke="#0F766E" strokeWidth={2} dot={false} />
                </LineChart>
              </ResponsiveContainer>
            </Card>
            <Card title="Average response time by station (min)">
              <ResponsiveContainer width="100%" height={380}>
                <BarChart data={[...k.by_station].sort((a: any, b: any) => a.avg_response_min - b.avg_response_min)} layout="vertical" margin={{ left: 30 }}>
                  <CartesianGrid stroke="#EEF2FA" />
                  <XAxis type="number" tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="station" tick={{ fontSize: 11 }} width={80} interval={0} />
                  <Tooltip />
                  <Bar dataKey="avg_response_min" name="Avg response (min)" fill="#1E3A8A" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </Card>
          </div>
          <Card title="Station comparison" pad={false}>
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead><tr><th className="th">Station</th><th className="th">Zone</th><th className="th">Incidents</th><th className="th">Avg response</th><th className="th">Avg control</th><th className="th">% casualty-free</th></tr></thead>
                <tbody>
                  {k.by_station.map((s: any) => (
                    <tr key={s.station_id} className="hover:bg-cream">
                      <td className="td font-semibold">{s.station}</td><td className="td">{s.zone}</td><td className="td">{s.incidents}</td>
                      <td className="td">{s.avg_response_min} min</td><td className="td">{s.avg_control_min} min</td><td className="td">{s.pct_casualty_free}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </div>
  )
}

function Legend2({ c, l }: { c: string; l: string }) {
  return <span className="flex items-center gap-1.5 capitalize"><span className="h-2.5 w-2.5 rounded-full" style={{ background: c }} />{l}</span>
}

function Briefing({ o }: { o: any }) {
  const risky = o.stations.filter((s: any) => ['high', 'very_high'].includes(s.risk_today)).map((s: any) => s.name)
  const kit = o.stations.flatMap((s: any) => s.kit_short || [])
  const stretched = o.stations.filter((s: any) => !s.is_hq && s.readiness !== 'green' && !(s.kit_short?.length && s.vehicles.available > 1)).map((s: any) => s.name)
  const big = o.active_incidents.filter((i: any) => i.level >= 2)
  const lines = [
    o.active_incidents.length ? `${o.active_incidents.length} incident(s) are active${big.length ? `, ${big.length} of them Level II or above (${big.map((i: any) => i.station).join(', ')})` : ''}.` : 'No incident is active right now.',
    stretched.length ? `${stretched.join(', ')} ${stretched.length > 1 ? 'are' : 'is'} stretched — few appliances or crew free.` : 'Every station has appliances and crew available.',
    kit.length ? `${kit.length} available appliance(s) are missing essential carried kit (${kit.slice(0, 5).join(', ')}${kit.length > 5 ? '…' : ''}) — see Fleet & Assets → Kit readiness.` : '',
    risky.length ? `Fire risk is high today around ${risky.join(', ')}.` : 'Fire risk is normal across Goa today.',
    o.noc_pending ? `${o.noc_pending} NOC application(s) are waiting for review.` : '',
  ].filter(Boolean)
  return (
    <div className="card p-5 mb-6 border-l-4 border-l-fire-500">
      <div className="label">Right now, in plain words</div>
      <ul className="text-[15px] text-navy-800 space-y-1">{lines.map((l) => <li key={l}>• {l}</li>)}</ul>
    </div>
  )
}

const BCOL: Record<string, string> = { call_processing: '#1E3A8A', acknowledgement: '#F59E0B', turnout: '#C62828', travel: '#14A090' }

/** The three KPIs the RFP names, with their formulas, plus where the response time goes (SME KPI item). */
function RequiredKpis({ k }: { k: any }) {
  const [r, c, cf] = k.required
  const total = k.breakdown.reduce((n: number, b: any) => n + (b.median || 0), 0)
  return (
    <div className="card p-5 mb-6">
      <div className="flex items-center gap-2 mb-3"><b>Required KPIs (RFP 2.1.2)</b><span className="text-xs text-navy-400">{k.incidents.toLocaleString('en-IN')} incidents in period · formulas shown under each value</span></div>
      <div className="grid md:grid-cols-3 gap-4">
        <div className="rounded-xl bg-navy-50/60 p-4"><div className="label flex items-center gap-1"><Clock size={12} />{r.label}</div>
          <div className="text-3xl font-extrabold text-navy-800">{r.median ?? '—'} <span className="text-base">min</span></div>
          <div className="text-xs text-navy-600">median · average {r.avg} · 90% within {r.p90} min · {r.within_target_pct}% within {r.target_min} min*</div>
          <div className="text-[11px] text-navy-400 mt-2">{r.formula}</div></div>
        <div className="rounded-xl bg-saffron-50/70 p-4"><div className="label flex items-center gap-1"><Gauge size={12} />{c.label}</div>
          <div className="text-3xl font-extrabold text-navy-800">{c.median ?? '—'} <span className="text-base">min</span></div>
          <div className="text-xs text-navy-600">median · average {c.avg} · 90% within {c.p90} min · {c.n.toLocaleString('en-IN')} fires</div>
          <div className="text-[11px] text-navy-400 mt-2">{c.formula}</div></div>
        <div className="rounded-xl bg-coast-50/70 p-4"><div className="label flex items-center gap-1"><ShieldCheck size={12} />{cf.label}</div>
          <div className="text-3xl font-extrabold text-navy-800">{cf.value}%</div>
          <div className="text-xs text-navy-600">{cf.n.toLocaleString('en-IN')} closed incidents · {k.outcomes.injuries} injuries · {k.outcomes.casualties} fatalities</div>
          <div className="text-[11px] text-navy-400 mt-2">{cf.formula}</div></div>
      </div>
      <div className="mt-4">
        <div className="label">Where the response time goes (median minutes per stage)</div>
        <div className="flex h-7 rounded-lg overflow-hidden text-[11px] text-white font-semibold">
          {k.breakdown.map((b: any) => <div key={b.key} style={{ width: `${(100 * (b.median || 0)) / Math.max(0.1, total)}%`, background: BCOL[b.key] }} className="flex items-center justify-center truncate px-1" title={b.formula}>{b.label} {b.median}′</div>)}
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-2 mt-2 text-[11px] text-navy-500">
          {k.breakdown.map((b: any) => <div key={b.key}><span className="inline-block w-2 h-2 rounded-full mr-1" style={{ background: BCOL[b.key] }} /><b>{b.label}</b>: median {b.median}, 90% within {b.p90} min — {b.formula}</div>)}
        </div>
        <div className="text-[10px] text-navy-400 mt-2">* {r.target_note} The stage breakdown, median and 90th-percentile views are additions to the three required KPIs.</div>
      </div>
    </div>
  )
}
