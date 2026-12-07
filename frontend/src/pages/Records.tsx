import { Database, FileCheck2, FileWarning, Layers, Search, Sparkles, Upload } from 'lucide-react'
import { useEffect, useState } from 'react'
import PageGuide from '../components/PageGuide'
import PipelineTracker from '../components/PipelineTracker'
import { AINote, Badge, Card, ErrorBox, fmtDT, Modal, PageHeader, Spinner, Stat, Tabs, useApi } from '../components/ui'
import { api } from '../lib/api'
import { useT } from '../lib/i18n'

const RT = ['personnel', 'maintenance', 'incident', 'inspection', 'procurement', 'other']
const FLOW = ['planned', 'scanning', 'verifying', 'reconciled', 'signed_off']

export default function Records() {
  const { t } = useT()
  const [tab, setTab] = useState('docs')
  const stats = useApi<any>('/records/stats')
  const s = stats.data
  return (
    <div>
      <PageHeader module="M2 · Digitisation & Document Management" title={t('nav_records')}
        subtitle="Legacy registers, service books, logbooks and inspection files turned into a searchable, source-linked archive. AI reads scanned pages; staff verify before import." />
      <PageGuide id="M2" />
      {s && (
        <div className="grid grid-cols-2 xl:grid-cols-4 gap-4 mb-6">
          <Stat tone="navy" icon={<Layers />} label="Pages in migration plan" value={s.pages_total.toLocaleString('en-IN')} sub="Across all repositories" />
          <Stat tone="coast" icon={<FileCheck2 />} label="Pages imported" value={s.pages_imported.toLocaleString('en-IN')} sub={`${Math.round((100 * s.pages_imported) / Math.max(1, s.pages_total))}% complete`} />
          <Stat tone="fire" icon={<FileWarning />} label="Exceptions" value={s.exceptions} sub="Unreadable / duplicate / unmatched" />
          <Stat tone="saffron" icon={<Database />} label="Documents verified" value={s.documents.verified || 0} sub={`${s.documents.extracted || 0} awaiting verification`} />
        </div>
      )}
      <Tabs value={tab} onChange={setTab} tabs={[{ id: 'docs', label: 'Archive & verification' }, { id: 'batches', label: 'Migration batches' }]} />
      {tab === 'docs' ? <Docs onChange={stats.reload} /> : <Batches />}
    </div>
  )
}

function Docs({ onChange }: { onChange: () => void }) {
  const [q, setQ] = useState('')
  const [rt, setRt] = useState('')
  const [status, setStatus] = useState('')
  const [up, setUp] = useState(false)
  const [sel, setSel] = useState<any>(null)
  const path = `/records/documents?${q ? `q=${q}&` : ''}${rt ? `record_type=${rt}&` : ''}${status ? `status=${status}` : ''}`
  const { data, reload } = useApi<any>(path, [path])
  return (
    <Card pad={false}>
      <div className="flex flex-wrap gap-2 p-4">
        <div className="relative flex-1 min-w-48"><Search size={14} className="absolute left-3 top-2.5 text-navy-400" /><input className="input !pl-8" placeholder="Full-text search across titles and OCR text" value={q} onChange={(e) => setQ(e.target.value)} /></div>
        <select className="input !w-auto" value={rt} onChange={(e) => setRt(e.target.value)}><option value="">All record types</option>{RT.map((r) => <option key={r}>{r}</option>)}</select>
        <select className="input !w-auto" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All statuses</option>{['uploaded', 'extracted', 'verified', 'exception'].map((r) => <option key={r}>{r}</option>)}</select>
        <button className="btn-primary" onClick={() => setUp(true)}><Upload size={16} />Scan / upload</button>
      </div>
      {!data ? <Spinner /> : (
        <table className="w-full">
          <thead><tr><th className="th">Title</th><th className="th">Type</th><th className="th">Station</th><th className="th">Year</th><th className="th">Status</th><th className="th">Uploaded</th></tr></thead>
          <tbody>{data.items.map((d: any) => (
            <tr key={d.id} className="hover:bg-cream cursor-pointer" onClick={() => setSel(d)}>
              <td className="td font-semibold">{d.title}<div className="text-[11px] text-navy-400">{d.filename} · sha256 {d.checksum.slice(0, 10)}…</div></td><td className="td">{d.record_type}</td><td className="td">{d.station_name || '—'}</td><td className="td">{d.year || '—'}</td><td className="td"><Badge v={d.status} /></td><td className="td text-xs">{fmtDT(d.created_at)}</td></tr>
          ))}</tbody>
        </table>
      )}
      <UploadModal open={up} onClose={() => { setUp(false); reload(); onChange() }} onDone={(d) => { setUp(false); reload(); onChange(); setSel(d) }} />
      <VerifyModal doc={sel} onClose={() => setSel(null)} onDone={() => { setSel(null); reload(); onChange() }} />
    </Card>
  )
}

function UploadModal({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: (d: any) => void }) {
  const st = useApi<any[]>('/core/stations')
  const [files, setFiles] = useState<File[]>([])
  const [meta, setMeta] = useState({ record_type: 'personnel', station_id: '', year: '' })
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [results, setResults] = useState<any[]>([])
  const go = async () => {
    setBusy(true); setErr(null); setResults([])
    const out: any[] = []
    for (const f of files) {
      const fd = new FormData()
      fd.append('file', f)
      fd.append('title', f.name.replace(/\.[^.]+$/, ''))
      Object.entries(meta).forEach(([k, v]) => v && fd.append(k, v))
      try { out.push(await api.upload('/records/documents', fd)) } catch (e: any) { out.push({ title: f.name, error: e.message }) }
      setResults([...out])
    }
    setBusy(false)
  }
  const close = () => { setFiles([]); setResults([]); onClose() }
  return (
    <Modal open={open} onClose={close} title="Scan / upload legacy records (one or many)" wide>
      <div className="space-y-3">
        <input type="file" multiple accept="application/pdf,image/*" onChange={(e) => setFiles(Array.from(e.target.files || []))} />
        {files.length > 0 && <div className="text-xs text-navy-500">{files.length} file(s) selected: {files.map((f) => f.name).join(', ')}</div>}
        <div className="grid grid-cols-3 gap-2">
          <div><label className="label">Type</label><select className="input" value={meta.record_type} onChange={(e) => setMeta({ ...meta, record_type: e.target.value })}>{RT.map((r) => <option key={r}>{r}</option>)}</select></div>
          <div><label className="label">Station</label><select className="input" value={meta.station_id} onChange={(e) => setMeta({ ...meta, station_id: e.target.value })}><option value="">—</option>{st.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></div>
          <div><label className="label">Year</label><input className="input" value={meta.year} onChange={(e) => setMeta({ ...meta, year: e.target.value })} /></div>
        </div>
        <AINote><Sparkles size={14} className="mt-0.5 shrink-0" />AI reads each scan (English, Marathi, Konkani, Hindi; typed or handwritten) and proposes fields with the words they came from. Unreadable values stay blank — nothing is invented. A staff member verifies each record.</AINote>
        <ErrorBox msg={err} />
        <button className="btn-primary w-full" disabled={!files.length || busy} onClick={go}>{busy ? `Reading ${results.length + 1} of ${files.length}…` : `Upload & read ${files.length || ''} file(s)`}</button>
        {results.map((r, i) => r.error ? <ErrorBox key={i} msg={`${r.title}: ${r.error}`} /> : (
          <div key={i}>
            <PipelineTracker run={r.run} title={`${r.title} — ${r.run?.output_summary || ''}`} compact />
            <button className="btn-ghost btn-sm mt-1" onClick={() => onDone(r)}>Open to verify →</button>
          </div>
        ))}
      </div>
    </Modal>
  )
}

function VerifyModal({ doc, onClose, onDone }: { doc: any; onClose: () => void; onDone: () => void }) {
  const { data } = useApi<any>(doc ? `/records/documents/${doc.id}` : null, [doc?.id])
  const [url, setUrl] = useState<string | null>(null)
  const [fields, setFields] = useState<Record<string, string>>({})
  useEffect(() => {
    setUrl(null)
    if (doc) api.blobUrl(`/records/documents/${doc.id}/file`).then(setUrl)
  }, [doc?.id])
  useEffect(() => { if (data) setFields(Object.fromEntries(Object.entries(data.extracted?.verified_fields || data.extracted?.fields || {}).map(([k, v]) => [k, v != null && typeof v === 'object' ? JSON.stringify(v) : String(v ?? '')]))) }, [data])
  const save = async (status: string) => { await api.post(`/records/documents/${doc.id}/verify`, { fields, status }); onDone() }
  return (
    <Modal open={!!doc} onClose={onClose} title={`Verification workbench — ${doc?.title || ''}`} wide>
      {!data ? <Spinner /> : (
        <div className="grid md:grid-cols-2 gap-4">
          <div className="rounded-xl border border-navy-100 h-[480px] overflow-hidden bg-navy-50">
            {url && (data.mime.startsWith('image/') ? <img src={url} className="w-full h-full object-contain" /> : <iframe src={url} className="w-full h-full" />)}
          </div>
          <div className="space-y-3">
            {data.run && <PipelineTracker run={data.run} title="How this record was read" compact />}
            {data.extracted?.exception && <div className="rounded-xl bg-saffron-50 border border-saffron-200 px-3 py-2 text-sm"><b>Labelled exception (demo):</b> {data.extracted.exception}</div>}
            <div className="text-xs text-navy-400">Engine: {data.extracted?.engine || '—'} {data.extracted?.confidence && `· confidence ${Math.round(data.extracted.confidence * 100)}%`}</div>
            <div className="label">Extracted fields (correct before accepting)</div>
            {Object.entries(fields).map(([k, v]) => <div key={k} className="grid grid-cols-3 gap-2 items-start"><span className="text-xs font-semibold text-navy-500 pt-1.5">{k}</span><div className="col-span-2"><input className="input !py-1" value={v} onChange={(e) => setFields({ ...fields, [k]: e.target.value })} />{data.extracted?.evidence?.[k] && <div className="text-[11px] text-coast-700 truncate">Read from: “{data.extracted.evidence[k]}”</div>}</div></div>)}
            <button className="btn-ghost btn-sm" onClick={() => { const k = prompt('Field name'); if (k) setFields({ ...fields, [k]: '' }) }}>+ Add field</button>
            <div className="label">OCR text</div>
            <pre className="text-xs whitespace-pre-wrap bg-cream rounded-xl p-3 max-h-40 overflow-y-auto font-sans">{data.ocr_text || '—'}</pre>
            <div className="flex gap-2"><button className="btn-coast flex-1" onClick={() => save('verified')}>Accept & import</button><button className="btn-ghost flex-1" onClick={() => save('exception')}>Mark exception</button></div>
          </div>
        </div>
      )}
    </Modal>
  )
}

function Batches() {
  const { data, reload } = useApi<any[]>('/records/batches')
  if (!data) return <Spinner />
  return (
    <Card title="Migration batches — inventory → scan → verify → reconcile → owner sign-off" pad={false}>
      <table className="w-full"><thead><tr><th className="th">Batch</th><th className="th">Source / years</th><th className="th">Progress</th><th className="th">Exceptions</th><th className="th">Stage</th><th className="th"></th></tr></thead>
        <tbody>{data.map((b) => (
          <tr key={b.id}><td className="td font-semibold">{b.name}<div className="text-xs text-navy-400">{b.record_type}</div></td><td className="td text-sm">{b.source}<div className="text-xs text-navy-400">{b.years}</div></td>
            <td className="td"><div className="w-40 h-2 bg-navy-50 rounded-full overflow-hidden"><div className="h-full bg-coast-500" style={{ width: `${(100 * b.imported) / Math.max(1, b.total)}%` }} /></div><div className="text-xs text-navy-400">{b.imported.toLocaleString('en-IN')} / {b.total.toLocaleString('en-IN')} pages</div></td>
            <td className="td">{b.exceptions}</td><td className="td"><Badge v={b.status === 'signed_off' ? 'approved' : b.status === 'planned' ? 'draft' : 'pending'} label={b.status.replace('_', ' ')} /></td>
            <td className="td">{b.status !== 'signed_off' && <button className="btn-ghost btn-sm" onClick={async () => { await api.patch(`/records/batches/${b.id}`, { status: FLOW[FLOW.indexOf(b.status) + 1] }); reload() }}>Advance</button>}</td></tr>
        ))}</tbody></table>
    </Card>
  )
}
