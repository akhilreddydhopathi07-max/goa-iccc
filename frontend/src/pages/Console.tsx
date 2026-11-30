import clsx from 'clsx'
import { AlertTriangle, Flame, MessageSquare, Mic, PhoneCall, PlusCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import GoaMap from '../components/GoaMap'
import { BriefingCard, RecommendPanel, UnitsPanel } from '../components/IncidentOps'
import PageGuide from '../components/PageGuide'
import { Badge, Card, ErrorBox, fmtDT, Modal, PageHeader, Spinner, useApi } from '../components/ui'
import { api } from '../lib/api'
import { useT } from '../lib/i18n'

const SEV: Record<string, string> = { critical: '#7F1717', high: '#E53935', medium: '#F59E0B', low: '#14A090' }

/** Watch Room Console: calls, location, units and timeline on one screen (SME section 3). */
export default function Console() {
  const { t } = useT()
  const { data, reload } = useApi<any>('/incidents/console/live')
  const [sel, setSel] = useState<number | null>(null)
  const [manual, setManual] = useState(false)
  const [filter, setFilter] = useState('')
  useEffect(() => { const i = setInterval(reload, 8000); return () => clearInterval(i) }, [])
  useEffect(() => { if (data && !sel && data.incidents[0]) setSel(data.incidents[0].id) }, [data])
  if (!data) return <Spinner />
  const inc = data.incidents.find((i: any) => i.id === sel)
  const noReply = data.incidents.reduce((n: number, i: any) => n + i.no_reply, 0)
  const units = data.units.filter((u: any) => !filter || u.station === filter)
  return (
    <div>
      <PageHeader module="M5 · Watch Room" title={t('nav_console')} subtitle="Calls, location, units and timeline on one screen. Manual entry is always available."
        actions={<>
          <Link to="/calls" className="btn-primary"><Mic size={16} />Take a call (AI call logger)</Link>
          <button className="btn-ghost" onClick={() => setManual(true)}><PlusCircle size={16} />Manual entry</button>
        </>} />
      <PageGuide id="CONSOLE" />
      {noReply > 0 && <div className="mb-4 rounded-xl bg-fire-600 text-white px-4 py-2 text-sm font-semibold flex items-center gap-2"><AlertTriangle size={16} />{noReply} unit(s) have not acknowledged the alert — call the station on radio and record the reply.</div>}
      <div className="grid xl:grid-cols-12 gap-4">
        <div className="xl:col-span-3 space-y-3">
          <Card title={`Active incidents (${data.incidents.length})`} pad={false}>
            {data.incidents.map((i: any) => (
              <button key={i.id} onClick={() => setSel(i.id)} className={clsx('w-full text-left px-4 py-3 border-t border-navy-50', sel === i.id && 'bg-fire-50')}>
                <div className="flex items-center gap-2 text-sm"><Flame size={14} style={{ color: SEV[i.severity] }} /><b className="flex-1">{i.incident_type}</b><Badge v={i.status} /></div>
                <div className="text-xs text-navy-500 truncate">{i.location}</div>
                <div className="flex flex-wrap gap-1 mt-1">
                  {i.ref_112 && <span className="chip bg-navy-600 text-white !text-[10px]">112 {i.ref_112.slice(-6)}</span>}
                  {i.deployments.map((d: any) => <span key={d.id} className={clsx('chip !text-[10px]', d.no_reply ? 'bg-fire-600 text-white' : 'bg-navy-50 text-navy-600')}>{d.asset_code} · {d.no_reply ? t('no_reply') : t(`st_${d.state}`)}</span>)}
                  {!i.deployments.length && <span className="chip bg-saffron-100 text-saffron-700 !text-[10px]">Not dispatched</span>}
                </div>
              </button>
            ))}
          </Card>
          <Card title={<span className="flex items-center gap-2"><PhoneCall size={14} />Recent calls</span>} pad={false}>
            {data.calls.map((c: any) => (
              <div key={c.id} className="px-4 py-2 border-t border-navy-50 text-xs">
                <div className="flex gap-2"><b>#{c.id}</b><span className="text-navy-400">{fmtDT(c.ts)}</span>{c.language && <span className="chip bg-navy-50 text-navy-600 !text-[10px]">{c.language}</span>}{c.incident_id ? <Link className="ml-auto text-fire-700 font-semibold" to={`/incidents/${c.incident_id}`}>incident</Link> : <span className="ml-auto text-saffron-700">not logged</span>}</div>
                <div className="text-navy-600 truncate">{c.extracted?.summary || c.transcript}</div>
              </div>
            ))}
          </Card>
        </div>
        <div className="xl:col-span-5 space-y-4">
          <GoaMap height={340} points={data.incidents.map((i: any) => ({ id: i.id, lat: i.lat, lon: i.lon, r: 11, color: SEV[i.severity] || '#E53935', onClick: () => setSel(i.id),
            label: <div><b>{i.incident_type}</b><br />{i.location}</div> }))} />
          {inc && (
            <Card title={<span>{inc.number} · {inc.incident_type}</span>} actions={<Link className="btn-ghost btn-sm" to={`/incidents/${inc.id}`}>Open full record</Link>}>
              <div className="text-sm text-navy-600 mb-2">{inc.location} · {inc.station_name} · Level {inc.level}{inc.ref_112 && <> · <span className="chip bg-navy-600 text-white">112 ref {inc.ref_112}</span></>}</div>
              {inc.status === 'received' && !inc.deployments.length
                ? <RecommendPanel iid={inc.id} onDone={reload} />
                : <UnitsPanel iid={inc.id} deployments={inc.deployments} canUpdate onChange={reload} />}
              <Timeline iid={inc.id} key={inc.id + String(inc.deployments.length)} />
            </Card>
          )}
        </div>
        <div className="xl:col-span-4 space-y-4">
          {inc && <Card title={t('briefing')}><BriefingCard iid={inc.id} key={inc.id} /></Card>}
          <Card title={`${t('units')} board`} actions={<select className="input !py-1 !w-auto text-xs" value={filter} onChange={(e) => setFilter(e.target.value)}><option value="">All stations</option>{[...new Set(data.units.map((u: any) => u.station))].map((s: any) => <option key={s}>{s}</option>)}</select>} pad={false}>
            <div className="max-h-[420px] overflow-y-auto">
              <table className="w-full">
                <tbody>
                  {units.map((u: any) => (
                    <tr key={u.id} className="border-t border-navy-50 text-xs">
                      <td className="px-3 py-1.5 font-semibold">{u.code}</td><td className="py-1.5">{u.category}<div className="text-navy-400">{u.station}</div></td>
                      <td className="py-1.5"><Badge v={u.status} /></td>
                      <td className="px-2 py-1.5">{u.kit_ready ? <span className="text-coast-700">{u.kit_label === 'Kit complete' ? '✓ kit' : 'kit short'}</span> : <span className="text-fire-700 font-semibold" title={u.kit_label}>⚠ kit</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      </div>
      <ManualEntry open={manual} onClose={() => setManual(false)} />
    </div>
  )
}

function Timeline({ iid }: { iid: number }) {
  const { data, reload } = useApi<any>(`/incidents/${iid}`, [iid])
  const [msg, setMsg] = useState('')
  if (!data) return null
  return (
    <div className="mt-4">
      <div className="label">Timeline</div>
      <div className="flex gap-2 mb-2"><input className="input !py-1.5" placeholder="Log a radio message…" value={msg} onChange={(e) => setMsg(e.target.value)} />
        <button className="btn-navy btn-sm" disabled={!msg} onClick={async () => { await api.post(`/incidents/${iid}/events`, { kind: 'comm', text: msg, channel: 'VHF' }); setMsg(''); reload() }}><MessageSquare size={13} />Log</button></div>
      <div className="max-h-48 overflow-y-auto space-y-1">
        {[...data.events].reverse().map((e: any) => <div key={e.id} className="text-xs"><span className="text-navy-400">{new Date(e.ts + 'Z').toLocaleTimeString('en-IN', { timeStyle: 'short' })} · {e.channel || e.kind}</span> {e.text}</div>)}
      </div>
    </div>
  )
}

function ManualEntry({ open, onClose }: { open: boolean; onClose: () => void }) {
  const nav = useNavigate()
  const types = useApi<string[]>(open ? '/incidents/types' : null, [open])
  const stations = useApi<any[]>(open ? '/core/stations' : null, [open])
  const [f, setF] = useState<any>({ incident_type: 'Building fire', severity: 'medium', location: '', station_id: '', caller_phone: '', ref_112: '' })
  const [err, setErr] = useState<string | null>(null)
  const save = async () => {
    try { const r = await api.post('/incidents', { ...f, station_id: Number(f.station_id), ref_112: f.ref_112 || null }); onClose(); nav(`/incidents/${r.id}`) } catch (e: any) { setErr(e.message) }
  }
  return (
    <Modal open={open} onClose={onClose} title="Manual entry — log an incident without the AI">
      <div className="grid grid-cols-2 gap-3">
        <div><label className="label">Type</label><select className="input" value={f.incident_type} onChange={(e) => setF({ ...f, incident_type: e.target.value })}>{types.data?.map((x) => <option key={x}>{x}</option>)}</select></div>
        <div><label className="label">Severity</label><select className="input" value={f.severity} onChange={(e) => setF({ ...f, severity: e.target.value })}>{['low', 'medium', 'high', 'critical'].map((x) => <option key={x}>{x}</option>)}</select></div>
        <div className="col-span-2"><label className="label">Location</label><input className="input" value={f.location} onChange={(e) => setF({ ...f, location: e.target.value })} /></div>
        <div><label className="label">Responding station</label><select className="input" value={f.station_id} onChange={(e) => setF({ ...f, station_id: e.target.value })}><option value="">—</option>{stations.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></div>
        <div><label className="label">Caller phone</label><input className="input" value={f.caller_phone} onChange={(e) => setF({ ...f, caller_phone: e.target.value })} /></div>
        <div className="col-span-2"><label className="label">112 reference (if the call came through 112)</label><input className="input" placeholder="ERSS-GA-…" value={f.ref_112} onChange={(e) => setF({ ...f, ref_112: e.target.value })} /></div>
      </div>
      <ErrorBox msg={err} />
      <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-primary" disabled={!f.location || !f.station_id} onClick={save}>Log incident</button></div>
    </Modal>
  )
}
