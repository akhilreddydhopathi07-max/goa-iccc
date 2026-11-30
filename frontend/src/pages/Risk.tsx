import { AlertTriangle, Brain, CloudSun, RefreshCw, Send, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import GoaMap, { RISK_COLOR } from '../components/GoaMap'
import PageGuide from '../components/PageGuide'
import PipelineTracker from '../components/PipelineTracker'
import { AINote, Badge, Card, fmtD, fmtDT, PageHeader, Spinner, Stat, Tabs, useApi } from '../components/ui'
import { useMode } from '../lib/mode'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useT } from '../lib/i18n'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

export default function Risk() {
  const { t } = useT()
  const { user } = useAuth()
  const { data, reload } = useApi<any>('/risk/latest')
  const [tab, setTab] = useState('map')
  const [day, setDay] = useState(0)
  const [station, setStation] = useState('Margao')
  const [busy, setBusy] = useState(false)
  const { detailed } = useMode()
  const runs = useApi<any[]>('/core/ai-runs?module=M9&limit=1', [data?.run?.id])
  if (!data) return <Spinner label="Loading risk model…" />
  const m = data.run.metrics
  const dayKey = data.days[day]
  const dayScores = Object.entries(data.forecast).map(([name, rows]: any) => ({ name, ...rows.find((r: any) => r.day === dayKey) }))
  const st = data.today
  const coords = Object.fromEntries(st.map((s: any) => [s.station, s]))
  const series = (data.forecast[station] || []).map((r: any) => ({ day: fmtD(r.day).slice(0, 6), expected: r.expected_incidents, temp: r.weather?.temp_max_c, hum: r.weather?.humidity_pct }))
  return (
    <div>
      <PageHeader module="M9 · AI Fire Incident Prediction & Early Warning" title={t('nav_risk')}
        subtitle="Where and when fire risk is rising across Goa: incident history, weather, seasonality and festival patterns, with every warning approved by an authorised officer."
        actions={<button className="btn-navy" disabled={busy} onClick={async () => { setBusy(true); await api.post('/risk/run'); setBusy(false); reload() }}><RefreshCw size={16} />{busy ? 'Training & forecasting…' : 'Update forecast'}</button>} />
      <PageGuide id="M9" />
      {runs.data?.[0] && <div className="mb-6"><PipelineTracker run={runs.data[0]} title="How this forecast was produced" compact /></div>}
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
        <Stat tone="fire" icon={<AlertTriangle />} label="High-risk jurisdictions today" value={st.filter((s: any) => ['high', 'very_high'].includes(s.level)).length} sub={`of ${st.length} stations`} />
        <Stat tone="saffron" icon={<Brain />} label="Expected fires today" value={st.reduce((a: number, s: any) => a + s.expected_incidents, 0).toFixed(1)} sub="Statewide, all fire types" />
        <Stat tone="navy" icon={<ShieldCheck />} label={detailed ? 'Top-20% capture (hold-out)' : 'How well it predicted'} value={`${Math.round(m.top20_capture * 100)}%`} sub={detailed ? `Seasonal baseline ${Math.round(m.top20_capture_baseline * 100)}%` : `of past fires fell on its busiest-predicted days (simple average: ${Math.round(m.top20_capture_baseline * 100)}%)`} />
        <Stat tone="coast" icon={<CloudSun />} label="Weather source" value={data.run.weather_source.includes('Open-Meteo') ? 'Live' : 'Climatology'} sub={data.run.weather_source} />
      </div>
      <Tabs value={tab} onChange={setTab} tabs={[{ id: 'map', label: 'Risk map' }, { id: 'station', label: 'Station forecast' }, { id: 'season', label: 'Seasonal patterns' }, { id: 'buildings', label: 'Building risk' }, { id: 'warn', label: 'Early warnings' }, { id: 'signals', label: 'Public signals' }, { id: 'sources', label: 'Data sources & methods' }, ...(detailed ? [{ id: 'model', label: 'Model' }] : [])]} />
      {tab === 'map' && (
        <div className="grid xl:grid-cols-3 gap-6">
          <Card className="xl:col-span-2" title="GIS risk map by station jurisdiction"
            actions={<div className="flex gap-1">{data.days.map((d: string, i: number) => <button key={d} onClick={() => setDay(i)} className={day === i ? 'btn-navy btn-sm' : 'btn-ghost btn-sm'}>{i === 0 ? 'Today' : fmtD(d).slice(0, 6)}</button>)}</div>}>
            <GoaMap height={480} points={dayScores.filter((s: any) => coords[s.name]).map((s: any) => ({
              id: s.name, lat: coords[s.name].lat, lon: coords[s.name].lon, r: 10 + s.expected_incidents * 12, color: RISK_COLOR[s.level], fill: 0.7,
              label: <div><b>{s.name}</b> — {s.level?.replace('_', ' ')}<br />Expected fires {s.expected_incidents} · P(≥1) {Math.round(s.probability * 100)}%<br />{s.factors?.join(' · ')}</div> }))} />
          </Card>
          <Card title={`Ranking · ${fmtD(dayKey)}`}>
            {[...dayScores].sort((a: any, b: any) => b.expected_incidents - a.expected_incidents).map((s: any) => (
              <div key={s.name} className="py-2 border-b border-navy-50 last:border-0">
                <div className="flex items-center gap-2"><b className="text-sm">{s.name}</b><Badge v={s.level} /><span className="ml-auto text-xs text-navy-400">{Math.round(s.probability * 100)}%</span></div>
                <div className="text-[11px] text-navy-500">{detailed ? <>{s.factors?.join(' · ')} {s.likely_type && `· likely ${s.likely_type}`}</> : s.plain}</div>
              </div>
            ))}
          </Card>
        </div>
      )}
      {tab === 'station' && (
        <Card title="7-day forecast" actions={<select className="input !w-auto" value={station} onChange={(e) => setStation(e.target.value)}>{Object.keys(data.forecast).map((s) => <option key={s}>{s}</option>)}</select>}>
          <ResponsiveContainer width="100%" height={320}>
            <AreaChart data={series}>
              <CartesianGrid stroke="#EEF2FA" /><XAxis dataKey="day" tick={{ fontSize: 11 }} /><YAxis yAxisId="a" tick={{ fontSize: 11 }} /><YAxis yAxisId="b" orientation="right" tick={{ fontSize: 11 }} /><Tooltip /><Legend />
              <Area yAxisId="a" dataKey="expected" name="Expected fires" stroke="#C62828" fill="#FFC2BC" />
              <Area yAxisId="b" dataKey="temp" name="Max temp °C" stroke="#F59E0B" fill="none" />
              <Area yAxisId="b" dataKey="hum" name="Humidity %" stroke="#0F766E" fill="none" />
            </AreaChart>
          </ResponsiveContainer>
        </Card>
      )}
      {tab === 'season' && <Seasonal />}
      {tab === 'buildings' && <Buildings />}
      {tab === 'warn' && <Warnings role={user!.role} />}
      {tab === 'signals' && <Signals />}
      {tab === 'sources' && <Sources />}
      {tab === 'model' && (
        <Card title={`${data.run.model_version} · run ${fmtDT(data.run.ts)}`}>
          <div className="grid md:grid-cols-2 gap-6 text-sm">
            <div className="space-y-2">
              <p>{m.method}</p>
              <p>Training rows: <b>{m.training_rows.toLocaleString('en-IN')}</b> station-days · hold-out {m.holdout_days} days</p>
              <p>Mean absolute error: <b>{m.mae}</b> (seasonal baseline {m.mae_seasonal_baseline})</p>
              <p>Share of incidents captured by top-20% ranked station-days: <b>{Math.round(m.top20_capture * 100)}%</b> (baseline {Math.round(m.top20_capture_baseline * 100)}%)</p>
            </div>
            <div><div className="label">Features</div><div className="flex flex-wrap gap-1">{m.features.map((f: string) => <span key={f} className="chip bg-navy-50 text-navy-600">{f}</span>)}</div>
              <AINote>Trained on synthetic Goa history for this demo. With real GFS incident history and IMD data, the model is retrained, validated against the agreed baseline and released only after GFS approval.</AINote></div>
          </div>
        </Card>
      )}
    </div>
  )
}

function Seasonal() {
  const { data } = useApi<any>('/risk/seasonal')
  if (!data) return <Spinner />
  return (
    <div className="grid xl:grid-cols-2 gap-6">
      <Card title="Average incidents per month (3-year history)">
        <ResponsiveContainer width="100%" height={300}>
          <BarChart data={data.monthly_avg.map((r: any) => ({ ...r, m: MONTHS[r.month - 1] }))}>
            <CartesianGrid stroke="#EEF2FA" /><XAxis dataKey="m" tick={{ fontSize: 11 }} /><YAxis tick={{ fontSize: 11 }} /><Tooltip /><Legend />
            <Bar dataKey="Grass / forest" stackId="a" fill="#F59E0B" /><Bar dataKey="Structure fires" stackId="a" fill="#C62828" /><Bar dataKey="Gas / LPG" stackId="a" fill="#7F1717" /><Bar dataKey="Rescue & other" stackId="a" fill="#0F766E" />
          </BarChart>
        </ResponsiveContainer>
      </Card>
      <Card title="Calls by hour of day">
        <ResponsiveContainer width="100%" height={300}>
          <AreaChart data={data.hourly}><CartesianGrid stroke="#EEF2FA" /><XAxis dataKey="hour" tick={{ fontSize: 11 }} /><YAxis tick={{ fontSize: 11 }} /><Tooltip /><Area dataKey="count" stroke="#1E3A8A" fill="#D9E2F3" /></AreaChart>
        </ResponsiveContainer>
      </Card>
    </div>
  )
}

function Buildings() {
  const { data } = useApi<any[]>('/risk/buildings')
  if (!data) return <Spinner />
  return (
    <Card title="Building-specific risk (from NOC findings, occupancy, height, area risk)" pad={false}>
      <table className="w-full"><thead><tr><th className="th">Building</th><th className="th">Occupancy</th><th className="th">Score</th><th className="th">Level</th><th className="th">Factors</th></tr></thead>
        <tbody>{data.map((b) => <tr key={b.application_id}><td className="td"><a className="font-semibold text-fire-700" href={`/noc/${b.application_id}`}>{b.building}</a><div className="text-xs text-navy-400">{b.address}</div></td><td className="td">{b.occupancy}</td><td className="td font-bold">{b.score}</td><td className="td"><Badge v={b.level} /></td><td className="td text-xs">{b.factors.join(' · ')}</td></tr>)}</tbody></table>
    </Card>
  )
}

function Warnings({ role }: { role: string }) {
  const { data, reload } = useApi<any[]>('/risk/warnings')
  if (!data) return <Spinner />
  const act = async (id: number, action: string) => { try { await api.post(`/risk/warnings/${id}`, { action }); reload() } catch (e: any) { alert(e.message) } }
  return (
    <Card title="Early warnings (R08) — draft → approve → send" actions={<button className="btn-primary btn-sm" onClick={async () => { const r = await api.post('/risk/warnings/draft-from-model'); alert(`${r.drafted} warnings drafted from the latest forecast`); reload() }}><AlertTriangle size={14} />Draft from forecast</button>} pad={false}>
      {!data.length ? <div className="p-6 text-sm text-navy-400">No warnings yet. Draft them from high-risk forecast days.</div> : (
        <table className="w-full"><thead><tr><th className="th">Area</th><th className="th">Valid</th><th className="th">Level</th><th className="th">Message</th><th className="th">Status</th><th className="th"></th></tr></thead>
          <tbody>{data.map((w) => (
            <tr key={w.id}><td className="td font-semibold">{w.area}</td><td className="td whitespace-nowrap">{fmtD(w.valid_from)}</td><td className="td"><Badge v={w.level} /></td><td className="td text-xs max-w-md">{w.message}</td><td className="td"><Badge v={w.status} />{w.approved_by && <div className="text-[10px] text-navy-400">by {w.approved_by}</div>}</td>
              <td className="td"><div className="flex gap-1">{w.status === 'draft' && ['director', 'zonal_officer', 'admin'].includes(role) && <button className="btn-coast btn-sm" onClick={() => act(w.id, 'approve')}>Approve</button>}
                {w.status === 'approved' && <button className="btn-primary btn-sm" onClick={() => act(w.id, 'send')}><Send size={12} />Send</button>}
                {['draft', 'approved'].includes(w.status) && <button className="btn-ghost btn-sm" onClick={() => act(w.id, 'cancel')}>Cancel</button>}</div></td></tr>
          ))}</tbody></table>
      )}
    </Card>
  )
}

function Signals() {
  const { data, reload } = useApi<any[]>('/risk/signals')
  if (!data) return <Spinner />
  return (
    <Card title="Public social signals (DE4) — unverified leads only" pad={false}>
      <table className="w-full"><thead><tr><th className="th">Time</th><th className="th">Text</th><th className="th">Area</th><th className="th">Sentiment</th><th className="th">Verification</th><th className="th"></th></tr></thead>
        <tbody>{data.map((s) => (
          <tr key={s.id}><td className="td whitespace-nowrap text-xs">{fmtDT(s.ts)}</td><td className="td text-sm">{s.text}<div className="text-[10px] text-navy-400">{s.source}</div></td><td className="td">{s.station}</td><td className="td">{s.sentiment}</td><td className="td"><Badge v={s.verification === 'verified' ? 'approved' : s.verification === 'dismissed' ? 'rejected' : 'pending'} label={s.verification} /></td>
            <td className="td"><div className="flex gap-1"><button className="btn-ghost btn-sm" onClick={async () => { await api.post(`/risk/signals/${s.id}`, { verification: 'verified' }); reload() }}>Verified</button><button className="btn-ghost btn-sm" onClick={async () => { await api.post(`/risk/signals/${s.id}`, { verification: 'dismissed' }); reload() }}>Dismiss</button></div></td></tr>
        ))}</tbody></table>
    </Card>
  )
}

function Sources() {
  const { data } = useApi<any>('/risk/data-sources')
  if (!data) return <Spinner />
  const m = data.methods
  return (
    <div className="space-y-6">
      <Card title="RFP 2.1.4 data sources — what the model uses and their status in this demo" pad={false}>
        <table className="w-full">
          <thead><tr><th className="th">Data source</th><th className="th">RFP</th><th className="th">Owner</th><th className="th">Used for</th><th className="th">In this demo</th><th className="th">Model use</th><th className="th">Next step</th></tr></thead>
          <tbody>{data.sources.map((r: any) => (
            <tr key={r.source}><td className="td font-semibold">{r.source}</td><td className="td text-xs">{r.rfp}</td><td className="td text-xs">{r.owner}</td><td className="td text-xs">{r.used_for}</td>
              <td className="td text-xs">{r.demo_status}</td><td className="td"><span className={`chip ${r.in_model.startsWith('Used') ? 'bg-coast-50 text-coast-700' : 'bg-saffron-50 text-saffron-700'}`}>{r.in_model}</span></td><td className="td text-xs">{r.next_step}</td></tr>
          ))}</tbody>
        </table>
      </Card>
      <div className="grid xl:grid-cols-2 gap-6">
        <Card title="Method">
          <div className="text-sm space-y-2"><p><b>Model:</b> {m.model}</p><p><b>Inputs:</b> {m.features}</p><p><b>Benchmark:</b> {m.benchmark}</p>
            {m.metrics_now && <p><b>Latest run:</b> top-20% capture {Math.round(m.metrics_now.top20_capture * 100)}% vs baseline {Math.round(m.metrics_now.top20_capture_baseline * 100)}% · MAE {m.metrics_now.mae} vs {m.metrics_now.mae_seasonal_baseline}</p>}
            <AINote>{m.limits}</AINote></div>
        </Card>
        <Card title="Validation plan">
          <ol className="list-decimal ml-5 text-sm space-y-1">{m.validation_plan.map((x: string) => <li key={x}>{x}</li>)}</ol>
        </Card>
      </div>
    </div>
  )
}
