import { Activity, DatabaseBackup, KeyRound, Lock, Plug, RefreshCw, Server, ShieldCheck, Users } from 'lucide-react'
import { useState } from 'react'
import PageGuide from '../components/PageGuide'
import PipelineTracker from '../components/PipelineTracker'
import { AINote, Badge, Card, ErrorBox, fmtDT, Modal, PageHeader, Spinner, Stat, Tabs, useApi } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { useT } from '../lib/i18n'

export default function Admin() {
  const { t } = useT()
  const [tab, setTab] = useState('ai')
  const h = useApi<any>('/core/health')
  const d = h.data
  return (
    <div>
      <PageHeader module="M1 · Platform Core & Governance" title={t('nav_admin')}
        subtitle="One sign-in, role-based access, four languages, integration hub, audit trail, service levels and backup for every module." />
      <PageGuide id="M1" />
      {d && (
        <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
          <Stat tone="coast" icon={<Activity />} label="Availability (last hour)" value={`${d.availability_pct}%`} sub={`Target ≥ ${d.sla.uptime_target}% · ${d.requests_last_hour} requests`} />
          <Stat tone="navy" icon={<Server />} label="App p95 response" value={`${d.app_p95_ms} ms`} sub={`Target < ${d.sla.app_response_s} s · DB ${d.db_query_ms} ms (< ${d.sla.db_query_s} s)`} />
          <Stat tone="saffron" icon={<DatabaseBackup />} label="Backup success" value={`${d.backup_success_pct}%`} sub={`Target ${d.sla.backup_success_pct}%`} />
          <Stat tone="fire" icon={<ShieldCheck />} label="AI services" value={d.ai.llm ? 'AI on' : 'AI off'} sub={`${d.ai.vision_model || '—'} · STT ${d.ai.stt_model || 'off'} · ${d.environment}`} />
        </div>
      )}
      <Tabs value={tab} onChange={setTab} tabs={[{ id: 'ai', label: 'AI register' }, { id: 'health', label: 'Service levels' }, { id: 'int', label: 'Integration hub' }, { id: 'users', label: 'Users & roles' }, { id: 'audit', label: 'Audit trail' }, { id: 'backup', label: 'Backup & DR' }, { id: 'mfa', label: 'My security' }]} />
      {tab === 'health' && d && (
        <Card title="RFP Section 10 service levels">
          <table className="w-full"><thead><tr><th className="th">Parameter</th><th className="th">Target</th><th className="th">Measured</th></tr></thead>
            <tbody>
              {[['System uptime', '≥ 99.5%', `${d.availability_pct}% (since ${fmtDT(d.uptime_since)})`], ['Application response', '< 3 s', `${d.app_p95_ms} ms p95`], ['Database query', '< 2 s', `${d.db_query_ms} ms`],
                ['Mobile app load', '< 5 s', 'Measured on approved devices in UAT'], ['Critical support response', '< 4 h', 'Helpdesk SLA (service desk)'], ['Data backup success', '100%', `${d.backup_success_pct}%`], ['Security incident response', '< 1 h', 'Security runbook']].map(([a, b, c]) => (
                <tr key={a}><td className="td font-semibold">{a}</td><td className="td">{b}</td><td className="td">{c}</td></tr>
              ))}
            </tbody></table>
        </Card>
      )}
      {tab === 'ai' && <AiRegister />}
      {tab === 'int' && <Integrations />}
      {tab === 'users' && <UsersTab />}
      {tab === 'audit' && <Audit />}
      {tab === 'backup' && <Backups />}
      {tab === 'mfa' && <Mfa />}
    </div>
  )
}

function Integrations() {
  const { data, reload } = useApi<any>('/core/integrations')
  if (!data) return <Spinner />
  return (
    <div className="space-y-6">
      <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
        {data.integrations.map((i: any) => (
          <div key={i.id} className="card p-4">
            <div className="flex items-center gap-2"><Plug size={16} className="text-navy-500" /><b className="text-sm">{i.name}</b><span className="ml-auto"><Badge v={i.status} /></span></div>
            <div className="text-xs text-navy-500 mt-2">{i.direction} · RFP {i.rfp_ref} · {i.module}</div>
            <div className="text-xs text-navy-600 mt-2">{i.message}</div>
            <div className="flex items-center justify-between mt-3 text-[11px] text-navy-400"><span>Last exchange {fmtDT(i.last_sync)}</span>
              <button className="btn-ghost btn-sm" onClick={async () => { await api.post(`/core/integrations/${i.code}/sync`); reload() }}><RefreshCw size={12} />Test</button></div>
          </div>
        ))}
      </div>
      <Card title="Exchange log" pad={false}>
        <table className="w-full"><thead><tr><th className="th">Time</th><th className="th">Integration</th><th className="th">Outcome</th><th className="th">Records</th><th className="th">Message</th></tr></thead>
          <tbody>{data.logs.map((l: any) => <tr key={l.id}><td className="td text-xs whitespace-nowrap">{fmtDT(l.ts)}</td><td className="td">{l.integration_code}</td><td className="td"><Badge v={l.outcome === 'ok' ? 'approved' : 'fail'} label={l.outcome} /></td><td className="td">{l.records}</td><td className="td text-xs">{l.message}</td></tr>)}</tbody></table>
      </Card>
    </div>
  )
}

function UsersTab() {
  const { data, reload } = useApi<any[]>('/core/users')
  const roles = useApi<any>('/core/roles')
  const st = useApi<any[]>('/core/stations')
  const [open, setOpen] = useState(false)
  const [f, setF] = useState({ username: '', full_name: '', role: 'operator', station_id: '' })
  const [err, setErr] = useState<string | null>(null)
  if (!data || !roles.data) return <Spinner />
  return (
    <div className="space-y-6">
      <Card title="Users" actions={<button className="btn-primary btn-sm" onClick={() => setOpen(true)}><Users size={14} />Add user</button>} pad={false}>
        <table className="w-full"><thead><tr><th className="th">Username</th><th className="th">Name</th><th className="th">Role</th><th className="th">Station</th><th className="th">MFA</th><th className="th">Last login</th><th className="th">Active</th></tr></thead>
          <tbody>{data.map((u) => (
            <tr key={u.id}><td className="td font-mono text-xs">{u.username}</td><td className="td">{u.full_name}</td><td className="td">{u.role_name}</td><td className="td">{u.station_name || '—'}</td><td className="td">{u.mfa_enabled ? <Lock size={14} className="text-coast-600" /> : '—'}</td><td className="td text-xs">{fmtDT(u.last_login)}</td>
              <td className="td"><input type="checkbox" checked={u.active} onChange={async (e) => { await api.patch(`/core/users/${u.id}`, { active: e.target.checked }); reload() }} /></td></tr>
          ))}</tbody></table>
      </Card>
      <Card title="Role → module access matrix" pad={false}>
        <table className="w-full"><thead><tr><th className="th">Role</th>{Object.keys(roles.data.module_access).map((m) => <th key={m} className="th text-center">{m}</th>)}</tr></thead>
          <tbody>{Object.entries(roles.data.roles).map(([r, name]: any) => (
            <tr key={r}><td className="td font-semibold">{name}</td>{Object.entries(roles.data.module_access).map(([m, rs]: any) => <td key={m} className="td text-center">{rs.includes(r) ? <span className="text-coast-600 font-bold">●</span> : <span className="text-navy-200">·</span>}</td>)}</tr>
          ))}</tbody></table>
      </Card>
      <Card title="Who can view and update which stations (proposed — to be confirmed by DFES)" pad={false}>
        <div className="px-5 pb-2 text-sm text-navy-500">{roles.data.station_access_note}</div>
        <table className="w-full"><thead><tr><th className="th">Role</th><th className="th">Can view</th><th className="th">Can update</th></tr></thead>
          <tbody>{Object.entries(roles.data.station_access).map(([r, v]: any) => (
            <tr key={r}><td className="td font-semibold">{roles.data.roles[r]}</td><td className="td">{v.view}</td><td className="td">{v.update}</td></tr>
          ))}</tbody></table>
      </Card>
      <Modal open={open} onClose={() => setOpen(false)} title="Add user">
        <div className="space-y-3">
          <div><label className="label">Username</label><input className="input" value={f.username} onChange={(e) => setF({ ...f, username: e.target.value })} /></div>
          <div><label className="label">Full name</label><input className="input" value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} /></div>
          <div className="grid grid-cols-2 gap-2">
            <div><label className="label">Role</label><select className="input" value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>{Object.entries(roles.data.roles).map(([k, v]: any) => <option key={k} value={k}>{v}</option>)}</select></div>
            <div><label className="label">Station</label><select className="input" value={f.station_id} onChange={(e) => setF({ ...f, station_id: e.target.value })}><option value="">—</option>{st.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></div>
          </div>
          <AINote>Initial password is Goa@2026; the user should change it and enable MFA at first sign-in.</AINote>
          <ErrorBox msg={err} />
          <button className="btn-primary w-full" onClick={async () => { try { await api.post('/core/users', { ...f, station_id: f.station_id ? Number(f.station_id) : null }); setOpen(false); reload() } catch (e: any) { setErr(e.message) } }}>Create</button>
        </div>
      </Modal>
    </div>
  )
}

function Audit() {
  const [q, setQ] = useState('')
  const { data } = useApi<any[]>(`/core/audit?q=${q}`, [q])
  return (
    <Card title="Append-only audit trail" actions={<input className="input !w-64 !py-1" placeholder="Filter by action, entity, user" value={q} onChange={(e) => setQ(e.target.value)} />} pad={false}>
      {!data ? <Spinner /> : (
        <table className="w-full"><thead><tr><th className="th">Time</th><th className="th">User</th><th className="th">Action</th><th className="th">Entity</th><th className="th">Detail</th></tr></thead>
          <tbody>{data.map((a) => <tr key={a.id}><td className="td text-xs whitespace-nowrap">{fmtDT(a.ts)}</td><td className="td font-mono text-xs">{a.username}</td><td className="td">{a.action}</td><td className="td">{a.entity} {a.entity_id && `#${a.entity_id}`}</td><td className="td text-xs text-navy-500 max-w-md truncate">{a.detail ? JSON.stringify(a.detail) : ''}</td></tr>)}</tbody></table>
      )}
    </Card>
  )
}

function Backups() {
  const { data, reload } = useApi<any[]>('/core/backups')
  if (!data) return <Spinner />
  return (
    <Card title="Backup & restore tests" actions={<div className="flex gap-2"><button className="btn-navy btn-sm" onClick={async () => { await api.post('/core/backups/backup'); reload() }}>Run backup</button><button className="btn-ghost btn-sm" onClick={async () => { await api.post('/core/backups/restore_test'); reload() }}>Restore test</button></div>} pad={false}>
      <table className="w-full"><thead><tr><th className="th">Time</th><th className="th">Kind</th><th className="th">Status</th><th className="th">Size</th><th className="th">Tables</th><th className="th">Note</th></tr></thead>
        <tbody>{data.map((b) => <tr key={b.id}><td className="td text-xs">{fmtDT(b.ts)}</td><td className="td">{b.kind.replace('_', ' ')}</td><td className="td"><Badge v={b.status === 'success' ? 'approved' : 'fail'} label={b.status} /></td><td className="td">{b.size_mb} MB</td><td className="td">{b.tables}</td><td className="td text-xs">{b.note}</td></tr>)}</tbody></table>
    </Card>
  )
}

function Mfa() {
  const { user, refresh } = useAuth()
  const [setup, setSetup] = useState<any>(null)
  const [code, setCode] = useState('')
  const [msg, setMsg] = useState<string | null>(null)
  return (
    <Card title="Multi-factor authentication (RFP T12)">
      {user?.mfa_enabled ? <div className="text-sm text-coast-700 flex items-center gap-2"><Lock size={16} />MFA is enabled for your account.</div> : !setup ? (
        <button className="btn-navy" onClick={async () => setSetup(await api.post('/auth/mfa/setup'))}><KeyRound size={16} />Set up authenticator app</button>
      ) : (
        <div className="space-y-3 max-w-md">
          <p className="text-sm">Add this key to Google/Microsoft Authenticator, then enter the 6-digit code.</p>
          <div className="font-mono bg-navy-50 rounded-xl p-3 text-sm break-all">{setup.secret}</div>
          <div className="text-[11px] text-navy-400 break-all">{setup.otpauth_uri}</div>
          <input className="input" placeholder="123456" value={code} onChange={(e) => setCode(e.target.value)} />
          <button className="btn-primary" onClick={async () => { try { await api.post('/auth/mfa/enable', { code }); setMsg('MFA enabled'); refresh() } catch (e: any) { setMsg(e.message) } }}>Enable MFA</button>
          {msg && <div className="text-sm">{msg}</div>}
        </div>
      )}
    </Card>
  )
}


const MOD: Record<string, string> = { M2: 'Records', M4: 'Fleet', M5: 'Call logger', M8: 'Fire NOC', M9: 'Fire risk' }
function AiRegister() {
  const [mod, setMod] = useState('')
  const { data } = useApi<any[]>(`/core/ai-runs?limit=100${mod ? `&module=${mod}` : ''}`, [mod])
  const [sel, setSel] = useState<any>(null)
  return (
    <div className="grid xl:grid-cols-5 gap-6">
      <Card className="xl:col-span-2" title="Every AI run, newest first" actions={<select className="input !w-auto !py-1 text-xs" value={mod} onChange={(e) => setMod(e.target.value)}><option value="">All modules</option>{Object.entries(MOD).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>} pad={false}>
        {!data ? <Spinner /> : data.map((r) => (
          <button key={r.id} onClick={() => setSel(r)} className={`w-full text-left px-5 py-3 border-t border-navy-50 hover:bg-cream ${sel?.id === r.id ? 'bg-fire-50/50' : ''}`}>
            <div className="flex items-center gap-2"><span className="chip bg-navy-50 text-navy-600">{MOD[r.module] || r.module}</span><Badge v={r.status === 'done' ? 'approved' : r.status === 'failed' ? 'fail' : 'pending'} label={r.status} /><span className="ml-auto text-[11px] text-navy-400">{fmtDT(r.started_at)}</span></div>
            <div className="text-sm font-semibold mt-1">{r.title}</div>
            <div className="text-xs text-navy-500 truncate">{r.output_summary || r.error || ''}{r.triggered_by ? ` · by ${r.triggered_by}` : ''}</div>
          </button>
        ))}
      </Card>
      <div className="xl:col-span-3">
        {sel ? <PipelineTracker run={sel} title={sel.title} key={sel.id} /> : <Card><div className="text-sm text-navy-500 py-10 text-center">Choose a run to see every step: what it did, when, how long it took, and what it found.</div></Card>}
      </div>
    </div>
  )
}
