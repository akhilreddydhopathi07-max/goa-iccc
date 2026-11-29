import { Mic, Search } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ago, Badge, Card, fmtDT, PageHeader, Spinner, useApi } from '../components/ui'
import PageGuide from '../components/PageGuide'
import { useT } from '../lib/i18n'

const LV = ['I', 'II', 'III', 'IV']

export default function Incidents() {
  const { t } = useT()
  const [status, setStatus] = useState('active')
  const [q, setQ] = useState('')
  const [station, setStation] = useState('')
  const [type, setType] = useState('')
  const [p, setP] = useState(1)
  const st = useApi<any[]>('/core/stations')
  const types = useApi<string[]>('/incidents/types')
  const path = `/incidents?p=${p}&status=${status}${q ? `&q=${encodeURIComponent(q)}` : ''}${station ? `&station_id=${station}` : ''}${type ? `&incident_type=${encodeURIComponent(type)}` : ''}`
  const { data, loading } = useApi<any>(path, [path])

  return (
    <div>
      <PageHeader module="M5 · Incident Management & AI Call Logger" title={t('nav_incidents')}
        subtitle="Every incident from first call to validated final report, shared live between station Watch Room, Zonal Control Room and HQ."
        actions={<Link to="/calls" className="btn-primary"><Mic size={16} />
      <PageGuide id="M5" />{t('new_incident')} from call</Link>} />
      <Card pad={false}>
        <div className="flex flex-wrap gap-2 p-4">
          {['active', 'closed', ''].map((s) => (
            <button key={s} onClick={() => { setStatus(s); setP(1) }} className={status === s ? 'btn-navy btn-sm' : 'btn-ghost btn-sm'}>{s ? s : 'All'}</button>
          ))}
          <div className="relative flex-1 min-w-48">
            <Search size={14} className="absolute left-3 top-2.5 text-navy-400" />
            <input className="input !pl-8" placeholder={`${t('search')} number, location, type`} value={q} onChange={(e) => { setQ(e.target.value); setP(1) }} />
          </div>
          <select className="input !w-auto" value={station} onChange={(e) => { setStation(e.target.value); setP(1) }}>
            <option value="">All stations</option>{st.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <select className="input !w-auto" value={type} onChange={(e) => { setType(e.target.value); setP(1) }}>
            <option value="">All types</option>{types.data?.map((x) => <option key={x}>{x}</option>)}
          </select>
        </div>
        {loading && !data ? <Spinner /> : (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead><tr><th className="th">Number</th><th className="th">Type</th><th className="th">Level</th><th className="th">Severity</th><th className="th">Location</th><th className="th">Station</th><th className="th">Received</th><th className="th">Response</th><th className="th">Status</th></tr></thead>
              <tbody>
                {data?.items.map((i: any) => (
                  <tr key={i.id} className="hover:bg-cream">
                    <td className="td"><Link className="font-semibold text-fire-700" to={`/incidents/${i.id}`}>{i.number}</Link></td>
                    <td className="td">{i.incident_type}</td><td className="td">L-{LV[i.level - 1]}</td><td className="td"><Badge v={i.severity} /></td>
                    <td className="td max-w-xs truncate">{i.location}</td><td className="td">{i.station_name}</td>
                    <td className="td whitespace-nowrap" title={fmtDT(i.received_at)}>{status === 'active' ? ago(i.received_at) : fmtDT(i.received_at)}</td>
                    <td className="td">{i.response_min ? `${i.response_min} min` : '—'}</td><td className="td"><Badge v={i.status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="flex items-center justify-between p-4 text-sm text-navy-500">
              <span>{data?.total.toLocaleString('en-IN')} incidents</span>
              <div className="flex gap-2">
                <button className="btn-ghost btn-sm" disabled={p <= 1} onClick={() => setP(p - 1)}>Previous</button>
                <span className="px-2 py-1">Page {p}</span>
                <button className="btn-ghost btn-sm" disabled={!data || p * 30 >= data.total} onClick={() => setP(p + 1)}>Next</button>
              </div>
            </div>
          </div>
        )}
      </Card>
    </div>
  )
}
