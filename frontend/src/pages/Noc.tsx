import { Download, FileSearch, ShieldAlert } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AINote, Badge, Card, fmtD, fmtDT, PageHeader, Spinner, Stat, useApi } from '../components/ui'
import { api } from '../lib/api'
import { useT } from '../lib/i18n'

export default function Noc() {
  const { t } = useT()
  const { data, reload } = useApi<any[]>('/noc/applications')
  const stats = useApi<any>('/noc/stats')
  const rp = useApi<any>('/noc/rulepack')
  if (!data) return <Spinner />
  const pending = data.filter((a) => ['received', 'pre_screened', 'under_review', 'analysing'].includes(a.status))
  return (
    <div>
      <PageHeader module="M8 · AI Fire NOC Plan Analysis (behind Goa Online)" title={t('nav_noc')}
        subtitle="Applications arrive from the existing Goa Online NOC/Audit portal. AI pre-screens the building plans against the Goa rule-pack; the designated officer accepts or rejects each finding and returns the result to the portal."
        actions={<button className="btn-primary" onClick={async () => { await api.post('/noc/sync'); reload(); stats.reload() }}><Download size={16} />Pull new applications from Goa Online</button>} />
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
        <Stat tone="saffron" icon={<FileSearch />} label="Awaiting review" value={pending.length} sub={`${data.length} applications in queue`} />
        <Stat tone="fire" icon={<ShieldAlert />} label="With blocker findings" value={data.filter((a) => a.summary?.fail_by_severity?.high).length} sub="High-severity deficiencies" />
        <Stat tone="coast" icon={<FileSearch />} label="Returned to portal" value={data.filter((a) => a.status.startsWith('returned') || a.status === 'cleared_for_inspection').length} sub="Shortfall or cleared for inspection" />
        <Stat tone="navy" icon={<FileSearch />} label="Rule-pack" value={rp.data?.rules?.length ?? '—'} sub={rp.data?.version} />
      </div>
      <div className="grid xl:grid-cols-3 gap-6">
        <Card className="xl:col-span-2" title="Application queue" pad={false}>
          <table className="w-full">
            <thead><tr><th className="th">Goa Online ref</th><th className="th">Building</th><th className="th">Occupancy</th><th className="th">Height</th><th className="th">AI pre-screen</th><th className="th">Status</th><th className="th">Due</th></tr></thead>
            <tbody>
              {data.map((a) => (
                <tr key={a.id} className="hover:bg-cream">
                  <td className="td"><Link to={`/noc/${a.id}`} className="font-semibold text-fire-700 text-xs">{a.portal_ref}</Link><div className="text-[11px] text-navy-400">{fmtDT(a.received_at)}</div></td>
                  <td className="td"><b>{a.building_name}</b><div className="text-xs text-navy-400">{a.establishment_category}</div></td>
                  <td className="td">{a.occupancy_class}</td><td className="td">{a.height_m} m</td>
                  <td className="td">{a.summary ? <div className="text-xs"><span className="text-fire-700 font-bold">{a.summary.fail} fail</span> · {a.summary.pass} pass · {a.summary.not_assessable} n/a</div> : <span className="text-xs text-navy-400">not analysed</span>}</td>
                  <td className="td"><Badge v={a.status === 'cleared_for_inspection' ? 'approved' : a.status === 'returned_shortfall' ? 'fail' : a.status === 'pre_screened' ? 'pending' : 'draft'} label={a.status.replace(/_/g, ' ')} /></td>
                  <td className="td text-xs">{fmtD(a.due_by)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <div className="space-y-6">
          <Card title="Most common deficiencies">
            {stats.data?.common_violations?.length ? (
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={stats.data.common_violations} layout="vertical" margin={{ left: 20 }}>
                  <CartesianGrid stroke="#EEF2FA" /><XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} /><YAxis type="category" dataKey="title" width={140} tick={{ fontSize: 10 }} /><Tooltip />
                  <Bar dataKey="count" fill="#C62828" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : <div className="text-sm text-navy-400">Run analyses to see patterns.</div>}
          </Card>
          <AINote>The rule-pack values are indicative (NBC 2016 Part 4 structure) and must be replaced by the GFS-approved rule-pack before production. "No deficiency detected" never certifies a building; the designated officer decides after inspection.</AINote>
        </div>
      </div>
    </div>
  )
}
