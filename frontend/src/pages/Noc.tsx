import { Download, FilePlus2, FileSearch, Globe, ShieldAlert, Upload, UserRound, X } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import PageGuide from '../components/PageGuide'
import { AINote, Badge, Card, ErrorBox, fmtD, fmtDT, Modal, PageHeader, Spinner, Stat, useApi } from '../components/ui'
import { api } from '../lib/api'
import { useT } from '../lib/i18n'
import { useMode } from '../lib/mode'

export const STATUS_PLAIN: Record<string, [string, string]> = {
  received: ['Waiting for AI check', 'draft'], analysing: ['AI check running', 'pending'], pre_screened: ['Ready for officer review', 'pending'],
  under_review: ['Officer reviewing', 'pending'], returned_shortfall: ['Returned: changes needed', 'fail'], cleared_for_inspection: ['Cleared for site inspection', 'approved'],
  returned_needs_info: ['Returned: information needed', 'pending'],
}

export default function Noc() {
  const { t } = useT()
  const { detailed } = useMode()
  const nav = useNavigate()
  const { data, reload } = useApi<any[]>('/noc/applications')
  const stats = useApi<any>('/noc/stats')
  const rp = useApi<any>('/noc/rulepack')
  const [src, setSrc] = useState('')
  const [open, setOpen] = useState(false)
  if (!data) return <Spinner />
  const rows = data.filter((a) => !src || a.source === src)
  const pending = data.filter((a) => ['received', 'pre_screened', 'under_review', 'analysing'].includes(a.status))
  return (
    <div>
      <PageHeader module="M8 · AI Fire NOC Plan Analysis" title={t('nav_noc')}
        subtitle="Goa Online stays the main application channel. Authorised staff can upload plans as a controlled fallback or for a revision; every application keeps its reference and version history."
        actions={<>
          <button className="btn-primary" onClick={async () => { const a = await api.post('/noc/sync'); reload(); stats.reload(); nav(`/noc/${a.id}`) }}><Download size={16} />Import application (Goa Online)</button>
          <button className="btn-ghost" onClick={() => setOpen(true)}><FilePlus2 size={16} />Upload plans (staff)</button>
        </>} />
      <PageGuide id="M8" />
      <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
        <Stat tone="saffron" icon={<FileSearch />} label="Waiting for review" value={pending.length} sub={`${data.length} applications in total`} />
        <Stat tone="fire" icon={<ShieldAlert />} label="Serious problems found" value={data.filter((a) => a.summary?.fail_by_severity?.high).length} sub="Applications with a blocker" />
        <Stat tone="navy" icon={<UserRound />} label="Staff uploads" value={data.filter((a) => a.source === 'manual').length} sub="Controlled fallback / revision route" />
        <Stat tone="coast" icon={<Globe />} label="From Goa Online" value={data.filter((a) => a.source !== 'manual').length} sub={detailed ? rp.data?.version : 'Received through the portal'} />
      </div>
      <div className="grid xl:grid-cols-3 gap-6">
        <Card className="xl:col-span-2" title="Applications" pad={false}
          actions={<select className="input !w-auto !py-1 text-xs" value={src} onChange={(e) => setSrc(e.target.value)}><option value="">All sources</option><option value="goa_online">Goa Online</option><option value="manual">Staff upload</option></select>}>
          <table className="w-full">
            <thead><tr><th className="th">Application</th><th className="th">Building</th><th className="th">Source</th><th className="th">Building type</th><th className="th">AI check result</th><th className="th">Where it is now</th><th className="th">Due</th></tr></thead>
            <tbody>
              {rows.map((a) => {
                const [label, tone] = STATUS_PLAIN[a.status] || [a.status, 'draft']
                return (
                  <tr key={a.id} className="hover:bg-cream cursor-pointer" onClick={() => nav(`/noc/${a.id}`)}>
                    <td className="td"><Link to={`/noc/${a.id}`} className="font-semibold text-fire-700 text-xs">{a.portal_ref}</Link><div className="text-[11px] text-navy-400">{fmtDT(a.received_at)}</div></td>
                    <td className="td"><b>{a.building_name}</b><div className="text-xs text-navy-400">{a.establishment_category} · {a.height_m} m</div></td>
                    <td className="td">{a.source === 'manual' ? <span className="chip bg-navy-100 text-navy-700"><Upload size={10} />Staff upload</span> : <span className="chip bg-coast-100 text-coast-700"><Globe size={10} />Goa Online</span>}</td>
                    <td className="td">{a.type_status === 'unverified' ? <span className="chip bg-saffron-50 text-saffron-700">To confirm</span> : <span className="chip bg-coast-50 text-coast-700">{a.type_status === 'corrected' ? 'Corrected ✓' : 'Confirmed ✓'}</span>}</td>
                    <td className="td">{a.summary ? <div className="text-xs">{a.summary.result_code === 'needs_information' && <div><span className="chip bg-saffron-100 text-saffron-800">Needs information</span></div>}<b className="text-fire-700">{a.summary.fail} problems</b> · {a.summary.pass} OK · {a.summary.not_assessable} to verify{a.versions > 1 && <div className="text-navy-400">plan v{a.versions}</div>}</div> : <span className="text-xs text-navy-400">not checked yet</span>}</td>
                    <td className="td"><Badge v={tone} label={label} /></td>
                    <td className="td text-xs">{fmtD(a.due_by)}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </Card>
        <div className="space-y-6">
          <Card title="Most common problems">
            {stats.data?.common_violations?.length ? (
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={stats.data.common_violations} layout="vertical" margin={{ left: 20 }}>
                  <CartesianGrid stroke="#EEF2FA" /><XAxis type="number" allowDecimals={false} tick={{ fontSize: 11 }} /><YAxis type="category" dataKey="title" width={140} tick={{ fontSize: 10 }} /><Tooltip />
                  <Bar dataKey="count" fill="#C62828" radius={[0, 6, 6, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : <div className="text-sm text-navy-400">Run checks to see patterns.</div>}
          </Card>
          <AINote>The rule values are indicative and must be replaced by the GFS-approved rule-pack before production. "No problem found" never certifies a building; the designated officer decides after inspection.</AINote>
        </div>
      </div>
      <ManualUpload open={open} onClose={() => setOpen(false)} onDone={(a) => { setOpen(false); nav(`/noc/${a.id}`) }} />
    </div>
  )
}

function ManualUpload({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: (a: any) => void }) {
  const st = useApi<any[]>('/core/stations')
  const rp = useApi<any>('/noc/rulepack')
  const [files, setFiles] = useState<File[]>([])
  const [drag, setDrag] = useState(false)
  const [f, setF] = useState<any>({ applicant: '', building_name: '', address: '', establishment_category: '', station_id: '', height_m: '', floors: '', basements: '0', plot_area_sqm: '', reference: '', noc_type: 'initial', analyse_now: true, intake_reason: 'Goa Online unavailable', portal_link_ref: '' })
  const [mixed, setMixed] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const input = useRef<HTMLInputElement>(null)
  const add = (list: FileList | null) => {
    const ok = Array.from(list || []).filter((x) => ['application/pdf', 'image/png', 'image/jpeg'].includes(x.type))
    if (ok.length < (list?.length || 0)) setErr('Only PDF, PNG and JPG files can be used as plans.')
    setFiles((p) => [...p, ...ok])
  }
  const valid = files.length && f.applicant && f.building_name && f.address && f.establishment_category
  const submit = async () => {
    setBusy(true); setErr(null)
    const fd = new FormData()
    files.forEach((x) => fd.append('files', x))
    Object.entries(f).forEach(([k, v]) => { if (v !== '' && v != null) fd.append(k, String(v)) })
    if (mixed.length) fd.append('mixed_uses', mixed.join('|'))
    try { onDone(await api.upload('/noc/applications/manual', fd)) } catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  return (
    <Modal open={open} onClose={onClose} title="Upload plans (authorised staff) — controlled fallback" wide>
      <p className="text-sm text-navy-600 mb-4">Goa Online is the main channel. Use this only for an agreed fallback (portal down, counter or emailed submission) and give the reason. Steps: <b>1</b> add the drawings and supporting files, <b>2</b> fill in the building details, <b>3</b> press Register. You will confirm the building type on the next screen before any clearance.</p>
      <div className="grid md:grid-cols-2 gap-6">
        <div>
          <div className="label">1 · Plan files (PDF, PNG or JPG — one or many)</div>
          <div onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)} onDrop={(e) => { e.preventDefault(); setDrag(false); add(e.dataTransfer.files) }}
            onClick={() => input.current?.click()}
            className={`rounded-2xl border-2 border-dashed p-6 text-center cursor-pointer ${drag ? 'border-fire-400 bg-fire-50' : 'border-navy-200 bg-cream hover:border-fire-300'}`}>
            <Upload className="mx-auto text-navy-400" />
            <div className="text-sm font-semibold mt-2">Drag files here or click to choose</div>
            <div className="text-xs text-navy-400">Several files are joined into one plan set in the order shown</div>
            <input ref={input} type="file" multiple accept="application/pdf,image/png,image/jpeg" className="hidden" onChange={(e) => add(e.target.files)} />
          </div>
          <div className="mt-3 space-y-1">
            {files.map((x, i) => (
              <div key={i} className="flex items-center gap-2 text-sm bg-white border border-navy-100 rounded-lg px-3 py-1.5">
                <span className="text-navy-400 text-xs w-4">{i + 1}</span><span className="flex-1 truncate">{x.name}</span><span className="text-xs text-navy-400">{(x.size / 1024).toFixed(0)} KB</span>
                <button onClick={() => setFiles(files.filter((_, j) => j !== i))} className="text-navy-400 hover:text-fire-600"><X size={14} /></button>
              </div>
            ))}
          </div>
        </div>
        <div className="space-y-3">
          <div className="label">2 · Building details</div>
          <div><label className="label">Applicant name *</label><input className="input" value={f.applicant} onChange={set('applicant')} /></div>
          <div><label className="label">Building / project name *</label><input className="input" value={f.building_name} onChange={set('building_name')} /></div>
          <div><label className="label">Address *</label><input className="input" value={f.address} onChange={set('address')} /></div>
          <div><label className="label">Type of building (as in Goa Online) *</label>
            <select className="input" value={f.establishment_category} onChange={set('establishment_category')}><option value="">Choose…</option>{Object.keys(rp.data?.categories || {}).map((c) => <option key={c}>{c}</option>)}</select></div>
          <div className="grid grid-cols-3 gap-2">
            <div><label className="label">Height (m)</label><input className="input" type="number" value={f.height_m} onChange={set('height_m')} /></div>
            <div><label className="label">Floors</label><input className="input" type="number" value={f.floors} onChange={set('floors')} /></div>
            <div><label className="label">Basements</label><input className="input" type="number" value={f.basements} onChange={set('basements')} /></div>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div><label className="label">Fire station area</label><select className="input" value={f.station_id} onChange={set('station_id')}><option value="">—</option>{st.data?.filter((s) => !s.is_hq).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></div>
            <div><label className="label">NOC type</label><select className="input" value={f.noc_type} onChange={set('noc_type')}><option value="initial">Initial</option><option value="final">Final</option><option value="renewal">Renewal</option></select></div>
          </div>
          <div><label className="label">Mixed use (tick every other use in the building)</label>
            <div className="flex flex-wrap gap-1">{Object.keys(rp.data?.categories || {}).filter((c) => c !== f.establishment_category).map((c) => (
              <button type="button" key={c} onClick={() => setMixed(mixed.includes(c) ? mixed.filter((x) => x !== c) : [...mixed, c])} className={`chip border ${mixed.includes(c) ? 'bg-fire-600 text-white border-fire-600' : 'bg-white border-navy-200 text-navy-600'}`}>{c}</button>))}</div></div>
          <div className="grid grid-cols-2 gap-2">
            <div><label className="label">Why staff upload? *</label><select className="input" value={f.intake_reason} onChange={set('intake_reason')}>{['Goa Online unavailable', 'Counter submission (agreed fallback)', 'Revision received by email', 'Physical file from another office'].map((x) => <option key={x}>{x}</option>)}</select></div>
            <div><label className="label">Goa Online application no. (if any)</label><input className="input" value={f.portal_link_ref} onChange={set('portal_link_ref')} placeholder="GOAONLINE/DFES/NOC/…" /></div>
          </div>
          <div><label className="label">Office reference (optional — created automatically)</label><input className="input" value={f.reference} onChange={set('reference')} placeholder="e.g. inward register no." /></div>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={f.analyse_now} onChange={set('analyse_now')} />Start the AI check as soon as it is registered</label>
        </div>
      </div>
      <ErrorBox msg={err} />
      <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-primary" disabled={!valid || busy} onClick={submit}>{busy ? 'Registering…' : '3 · Register application'}</button></div>
    </Modal>
  )
}
