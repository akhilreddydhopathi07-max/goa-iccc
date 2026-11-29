import { CalendarDays, GraduationCap, RefreshCw, Search, UserCheck, Users } from 'lucide-react'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Badge, Card, fmtD, fmtDT, Modal, PageHeader, Spinner, Stat, Tabs, useApi } from '../components/ui'
import PageGuide from '../components/PageGuide'
import { api } from '../lib/api'
import { useT } from '../lib/i18n'

export default function Personnel() {
  const { t } = useT()
  const [tab, setTab] = useState('roster')
  const stats = useApi<any>('/personnel/stats')
  const s = stats.data
  return (
    <div>
      <PageHeader module="M3 · Personnel Management System" title={t('nav_personnel')}
        subtitle="HRMS-linked staff records with real-time duty status, leave, attendance, training and certification across all stations."
        actions={<button className="btn-ghost" onClick={async () => { const r = await api.post('/personnel/hrms/sync'); alert(r.message); stats.reload() }}><RefreshCw size={16} />
      <PageGuide id="M3" />Sync with HRMS</button>} />
      {s && (
        <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
          <Stat tone="navy" icon={<Users />} label="Staff in system" value={s.employees} sub={`Sanctioned strength ${s.sanctioned_strength} · HRMS ${s.hrms?.status}`} />
          <Stat tone="coast" icon={<GraduationCap />} label="Drill completion (12 m)" value={`${s.drill_completion_pct}%`} sub={`Average assessment score ${s.avg_assessment_score}`} />
          <Stat tone="saffron" icon={<CalendarDays />} label="Leave pending" value={s.leave_pending} sub="Awaiting approval" />
          <Stat tone="fire" icon={<UserCheck />} label="Certifications" value={s.certs_expiring_60d} sub={`expiring in 60 days · ${s.certs_expired} expired`} />
        </div>
      )}
      <Tabs value={tab} onChange={setTab} tabs={[{ id: 'roster', label: 'Duty board' }, { id: 'staff', label: 'Staff directory' }, { id: 'leave', label: 'Leave' }, { id: 'training', label: 'Training' }]} />
      {tab === 'roster' && <Roster />}
      {tab === 'staff' && <Staff />}
      {tab === 'leave' && <Leave onChange={stats.reload} />}
      {tab === 'training' && s && (
        <Card title="Training and drills in the last 12 months (P06, P07)">
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={s.by_course}>
              <CartesianGrid stroke="#EEF2FA" /><XAxis dataKey="course" tick={{ fontSize: 11 }} /><YAxis yAxisId="a" tick={{ fontSize: 11 }} /><YAxis yAxisId="b" orientation="right" domain={[0, 100]} tick={{ fontSize: 11 }} /><Tooltip />
              <Bar yAxisId="a" dataKey="sessions" name="Sessions" fill="#1E3A8A" radius={[6, 6, 0, 0]} />
              <Bar yAxisId="b" dataKey="avg_score" name="Avg score" fill="#F59E0B" radius={[6, 6, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </Card>
      )}
    </div>
  )
}

function Roster() {
  const { data } = useApi<any[]>('/personnel/roster')
  if (!data) return <Spinner />
  return (
    <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-4">
      {data.map((r) => (
        <div key={r.station_id} className="card p-4">
          <div className="flex items-center justify-between"><b>{r.station}</b><span className="text-xs text-navy-400">{r.strength} staff</span></div>
          <div className="flex h-2.5 rounded-full overflow-hidden mt-3 bg-navy-50">
            <div className="bg-coast-500" style={{ width: `${(100 * r.on_duty) / Math.max(1, r.strength)}%` }} />
            <div className="bg-navy-300" style={{ width: `${(100 * r.under_training) / Math.max(1, r.strength)}%` }} />
            <div className="bg-saffron-400" style={{ width: `${(100 * r.on_leave) / Math.max(1, r.strength)}%` }} />
          </div>
          <div className="grid grid-cols-4 text-center mt-3 text-xs">
            {[['On duty', r.on_duty, 'text-coast-700'], ['Off', r.off_duty, 'text-navy-500'], ['Training', r.under_training, 'text-navy-700'], ['Leave', r.on_leave, 'text-saffron-700']].map(([l, v, c]) => (
              <div key={l as string}><div className={`text-lg font-extrabold ${c}`}>{v}</div><div className="text-navy-400">{l}</div></div>
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}

function Staff() {
  const [q, setQ] = useState('')
  const [station, setStation] = useState('')
  const [status, setStatus] = useState('')
  const [p, setP] = useState(1)
  const [sel, setSel] = useState<number | null>(null)
  const st = useApi<any[]>('/core/stations')
  const path = `/personnel/employees?p=${p}${q ? `&q=${q}` : ''}${station ? `&station_id=${station}` : ''}${status ? `&status=${status}` : ''}`
  const { data, reload } = useApi<any>(path, [path])
  return (
    <Card pad={false}>
      <div className="flex flex-wrap gap-2 p-4">
        <div className="relative flex-1 min-w-48"><Search size={14} className="absolute left-3 top-2.5 text-navy-400" /><input className="input !pl-8" placeholder="Name or employee code" value={q} onChange={(e) => { setQ(e.target.value); setP(1) }} /></div>
        <select className="input !w-auto" value={station} onChange={(e) => { setStation(e.target.value); setP(1) }}><option value="">All stations</option>{st.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select>
        <select className="input !w-auto" value={status} onChange={(e) => { setStatus(e.target.value); setP(1) }}><option value="">All statuses</option>{['on_duty', 'off_duty', 'under_training', 'on_leave'].map((x) => <option key={x} value={x}>{x.replace('_', ' ')}</option>)}</select>
      </div>
      {!data ? <Spinner /> : (
        <>
          <table className="w-full">
            <thead><tr><th className="th">Code</th><th className="th">Name</th><th className="th">Rank</th><th className="th">Station</th><th className="th">Shift</th><th className="th">Duty status</th><th className="th">HRMS sync</th></tr></thead>
            <tbody>
              {data.items.map((e: any) => (
                <tr key={e.id} className="hover:bg-cream cursor-pointer" onClick={() => setSel(e.id)}>
                  <td className="td font-mono text-xs">{e.emp_code}</td><td className="td font-semibold">{e.name}</td><td className="td">{e.rank}</td><td className="td">{e.station_name}</td>
                  <td className="td">{e.shift}</td>
                  <td className="td" onClick={(ev) => ev.stopPropagation()}>
                    <select className="input !py-1 !w-36 text-xs" value={e.duty_status} onChange={async (ev) => { await api.post(`/personnel/employees/${e.id}/duty`, { status: ev.target.value }); reload() }}>
                      {['on_duty', 'off_duty', 'under_training', 'on_leave'].map((x) => <option key={x} value={x}>{x.replace('_', ' ')}</option>)}
                    </select>
                  </td>
                  <td className="td text-xs text-navy-400">{fmtDT(e.hrms_synced_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <div className="flex justify-between p-4 text-sm text-navy-500"><span>{data.total} staff</span>
            <div className="flex gap-2"><button className="btn-ghost btn-sm" disabled={p <= 1} onClick={() => setP(p - 1)}>Previous</button><button className="btn-ghost btn-sm" disabled={p * 40 >= data.total} onClick={() => setP(p + 1)}>Next</button></div></div>
        </>
      )}
      <EmployeeModal id={sel} onClose={() => setSel(null)} />
    </Card>
  )
}

function EmployeeModal({ id, onClose }: { id: number | null; onClose: () => void }) {
  const { data } = useApi<any>(id ? `/personnel/employees/${id}` : null, [id])
  return (
    <Modal open={!!id} onClose={onClose} title={data ? `${data.name} · ${data.rank}` : 'Employee'} wide>
      {!data ? <Spinner /> : (
        <div className="grid md:grid-cols-2 gap-6 text-sm">
          <div className="space-y-2">
            <div><span className="label">Employee / HRMS</span>{data.emp_code} · {data.hrms_id}</div>
            <div><span className="label">Station</span>{data.station_name} · Shift {data.shift} · <Badge v={data.duty_status} /></div>
            <div><span className="label">Joined / retires</span>{fmtD(data.join_date)} → {fmtD(data.retirement_date)} · {data.lifecycle}</div>
            <div><span className="label">Qualifications</span>{data.qualifications?.join(', ')}</div>
            <div><span className="label">Last APAR</span>{data.performance?.last_apar || '—'} ({data.performance?.year || ''})</div>
            <div><span className="label">Service history</span>{data.service_history?.map((h: any, i: number) => <div key={i}>{fmtD(h.from)} · {h.rank} · {h.station}</div>)}</div>
          </div>
          <div>
            <div className="label">Training & drills</div>
            <div className="max-h-64 overflow-y-auto">
              {data.training.map((t: any) => <div key={t.id} className="flex justify-between border-b border-navy-50 py-1"><span>{t.course} <span className="text-navy-400">({t.kind})</span></span><span>{fmtD(t.held_on)} · {t.score ?? '—'}</span></div>)}
            </div>
            <div className="label mt-4">Leave</div>
            {data.leave.map((l: any) => <div key={l.id} className="flex justify-between py-1"><span>{l.leave_type} {fmtD(l.start)}–{fmtD(l.end)}</span><Badge v={l.status} /></div>)}
          </div>
        </div>
      )}
    </Modal>
  )
}

function Leave({ onChange }: { onChange: () => void }) {
  const { data, reload } = useApi<any[]>('/personnel/leave')
  if (!data) return <Spinner />
  const decide = async (id: number, decision: string) => { await api.post(`/personnel/leave/${id}/decide`, { decision }); reload(); onChange() }
  return (
    <Card pad={false}>
      <table className="w-full">
        <thead><tr><th className="th">Employee</th><th className="th">Station</th><th className="th">Type</th><th className="th">Dates</th><th className="th">Reason</th><th className="th">Status</th><th className="th"></th></tr></thead>
        <tbody>
          {data.map((l) => (
            <tr key={l.id}>
              <td className="td font-semibold">{l.employee_name}<div className="text-xs text-navy-400">{l.rank}</div></td><td className="td">{l.station}</td><td className="td">{l.leave_type}</td>
              <td className="td">{fmtD(l.start)} – {fmtD(l.end)}</td><td className="td">{l.reason}</td><td className="td"><Badge v={l.status} /></td>
              <td className="td">{l.status === 'pending' && <div className="flex gap-1"><button className="btn-coast btn-sm" onClick={() => decide(l.id, 'approved')}>Approve</button><button className="btn-ghost btn-sm" onClick={() => decide(l.id, 'rejected')}>Reject</button></div>}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}
