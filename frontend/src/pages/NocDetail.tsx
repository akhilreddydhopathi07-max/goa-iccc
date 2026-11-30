import clsx from 'clsx'
import { AlertTriangle, CheckCircle2, ClipboardCheck, Eye, GitCompare, Globe, HelpCircle, History, Pencil, Printer, Send, Sparkles, Upload, XCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import PipelineTracker from '../components/PipelineTracker'
import { AINote, Badge, Card, ErrorBox, fmtDT, Modal, PageHeader, Spinner, useApi } from '../components/ui'
import { api } from '../lib/api'
import { useMode } from '../lib/mode'
import { STATUS_PLAIN } from './Noc'

const JOURNEY = [
  { key: 'received', label: 'Received', states: ['received'] },
  { key: 'check', label: 'AI check', states: ['analysing'] },
  { key: 'review', label: 'Officer review', states: ['pre_screened', 'under_review'] },
  { key: 'returned', label: 'Returned', states: ['returned_shortfall', 'cleared_for_inspection', 'returned_needs_info'] },
]

export default function NocDetail() {
  const { id } = useParams()
  const { detailed } = useMode()
  const { data: a, reload } = useApi<any>(`/noc/applications/${id}`, [id])
  const [err, setErr] = useState<string | null>(null)
  const [live, setLive] = useState<any>(null)
  const [page, setPage] = useState(1)
  const [img, setImg] = useState<string | null>(null)
  const [focus, setFocus] = useState<any>(null)
  const [ret, setRet] = useState(false)
  const [rev, setRev] = useState(false)
  const [ver, setVer] = useState(false)
  const [pv, setPv] = useState<number | null>(null)
  const plan = a?.plans?.find((p: any) => p.version === pv) || a?.plans?.[a.plans.length - 1]
  const analysing = a?.status === 'analysing' || (live && live.status !== 'done' && live.status !== 'failed')
  useEffect(() => { if (plan) api.blobUrl(`/noc/plans/${plan.id}/page/${page}`).then(setImg) }, [plan?.id, page])
  // poll while the AI check runs so the current step is always visible
  useEffect(() => {
    const anId = live?.id || (a?.status === 'analysing' ? a?.analysis?.id : null)
    if (!anId) return
    const tick = async () => {
      const r = await api.get(`/noc/analyses/${anId}`)
      setLive(r)
      if (r.status === 'done' || r.status === 'failed') { reload(); return true }
      return false
    }
    let stop = false
    const loop = async () => { while (!stop) { if (await tick()) break; await new Promise((r) => setTimeout(r, 1200)) } }
    loop()
    return () => { stop = true }
  }, [live?.id, a?.status])
  if (!a) return <Spinner />
  const an = a.analysis
  const s = an?.summary
  const run = live?.run && (live.status !== 'done' || !a.run) ? live.run : a.run
  const act = async (fn: () => Promise<any>) => { setErr(null); try { await fn(); reload() } catch (e: any) { setErr(e.message) } }
  const showOnPlan = (f: any) => { if (f.page) { setPage(f.page); setFocus(f); window.scrollTo({ top: 0, behavior: 'smooth' }) } }
  const step = JOURNEY.findIndex((j) => j.states.includes(a.status))
  const problems = a.findings.filter((f: any) => f.effective === 'fail')
  const needInfo = a.findings.filter((f: any) => f.effective === 'needs_info')
  const verify = a.findings.filter((f: any) => f.effective === 'not_assessable')
  const ok = a.findings.filter((f: any) => f.effective === 'pass')
  const undecided = [...problems, ...verify, ...needInfo].filter((f) => !f.officer_decision).length
  const code = s?.result_code || (s?.fail_by_severity?.high ? 'not_recommended' : s?.fail || s?.not_assessable ? 'officer_review' : 'no_deficiency')

  return (
    <div>
      <PageHeader module={`M8 · ${a.portal_ref}`} title={a.building_name}
        subtitle={`${a.establishment_category} · ${a.address} · ${a.height_m ?? '?'} m, ${a.floors ?? '?'} floors, ${a.basements ?? 0} basement(s)`}
        actions={<>
          <button className="btn-ghost" onClick={() => setRev(true)}><Upload size={16} />Upload revised plans</button>
          <button className="btn-primary" disabled={analysing} onClick={() => act(async () => setLive(await api.post(`/noc/applications/${id}/analyse`)))}><Sparkles size={16} />{analysing ? 'AI check running…' : an ? 'Run AI check again' : 'Run AI check'}</button>
          {an?.status === 'done' && <button className="btn-coast" onClick={() => setRet(true)}><Send size={16} />Return decision</button>}
          <button className="btn-ghost" onClick={() => window.print()}><Printer size={16} />Print</button>
        </>} />
      <ErrorBox msg={err} />

      {/* Journey: where is this application right now? */}
      <div className="card p-4 mb-6">
        <div className="flex items-center gap-2 text-xs text-navy-500 mb-3">
          {a.source === 'manual' ? <><Upload size={14} />Received by hand{a.received_by ? ` by ${a.received_by}` : ''}</> : <><Globe size={14} />Received from Goa Online</>} · {fmtDT(a.received_at)}
          <span className="ml-auto"><Badge v={(STATUS_PLAIN[a.status] || ['', 'draft'])[1]} label={(STATUS_PLAIN[a.status] || [a.status])[0]} /></span>
        </div>
        <div className="grid grid-cols-4 gap-2">
          {JOURNEY.map((j, i) => (
            <div key={j.key} className={clsx('rounded-xl px-3 py-2 text-center text-sm font-semibold border', i < step ? 'bg-coast-50 border-coast-100 text-coast-700' : i === step ? 'bg-saffron-50 border-saffron-200 text-saffron-700' : 'bg-white border-navy-100 text-navy-300')}>
              {i < step ? '✓ ' : ''}{j.label}
            </div>
          ))}
        </div>
      </div>

      <BuildingCard a={a} onVerify={() => setVer(true)} />
      {a.open_differences?.length > 0 && <Differences a={a} act={act} />}
      {run && <div className="mb-6"><PipelineTracker run={run} title={analysing ? 'AI check in progress — every step is shown live' : 'How the AI check worked (open any step to see what it found)'} compact={!analysing} key={run.id + String(analysing)} /></div>}

      <div className="grid xl:grid-cols-5 gap-6">
        <div className="xl:col-span-2 space-y-6">
          <div className="xl:sticky xl:top-20 space-y-4">
            <Card title={<span>Plan v{plan?.version} · {plan?.pages} sheet(s)</span>} actions={<div className="flex gap-1">{Array.from({ length: plan?.pages || 1 }, (_, i) => <button key={i} onClick={() => { setPage(i + 1); setFocus(null) }} className={page === i + 1 ? 'btn-navy btn-sm' : 'btn-ghost btn-sm'}>{i + 1}</button>)}</div>}>
              <div className="relative">
                {img ? <img src={img} className="w-full rounded-xl border border-navy-100" /> : <Spinner />}
                {focus?.bbox && focus.page === page && (
                  <div className="absolute border-[3px] border-fire-600 rounded-md bg-fire-500/15 animate-pulse pointer-events-none"
                    style={{ left: `${focus.bbox[0] * 100 - 1}%`, top: `${focus.bbox[1] * 100 - 1}%`, width: `${(focus.bbox[2] - focus.bbox[0]) * 100 + 2}%`, height: `${(focus.bbox[3] - focus.bbox[1]) * 100 + 2}%` }} />
                )}
              </div>
              {focus && (
                <div className="mt-3 rounded-xl bg-fire-50 border border-fire-100 p-3 text-sm">
                  <div className="font-semibold text-fire-700">{focus.title}</div>
                  <div className="text-xs text-navy-600">Read from sheet {focus.page}{focus.evidence ? `: ${focus.evidence}` : ''}</div>
                  {!focus.bbox && <div className="text-xs text-navy-400 mt-1">The exact spot cannot be marked on this file (scanned image); look on sheet {focus.page}.</div>}
                </div>
              )}
            </Card>
            <Versions a={a} cur={plan?.version} onPick={(v: number) => { setPv(v); setPage(1); setFocus(null) }} />
            {an?.ai_observations?.length > 0 && (
              <Card title="Other things the AI noticed on the drawings">
                {an.ai_observations.map((o: any, i: number) => <div key={i} className="text-sm py-1.5 border-b border-navy-50 last:border-0"><Badge v={o.severity} /> {o.text} {o.page && <button className="text-xs text-fire-700 font-semibold" onClick={() => setPage(o.page)}>sheet {o.page}</button>}</div>)}
              </Card>
            )}
            {a.portal_note && <Card title="Decision note sent"><pre className="text-xs whitespace-pre-wrap font-sans">{a.portal_note}</pre></Card>}
          </div>
        </div>

        <div className="xl:col-span-3 space-y-6">
          {!an ? <Card><div className="text-center py-12 text-navy-500">Press <b>Run AI check</b>. You will see each step as it happens.</div></Card>
            : an.status === 'failed' ? <ErrorBox msg={an.error} /> : !s ? <Spinner label="AI check in progress…" /> : (
              <>
                <div className={clsx('rounded-2xl p-5 text-white', code === 'not_recommended' ? 'bg-gradient-to-r from-fire-700 to-fire-500' : code === 'needs_information' ? 'bg-gradient-to-r from-saffron-700 to-saffron-500' : code === 'officer_review' ? 'bg-gradient-to-r from-saffron-600 to-saffron-400' : 'bg-gradient-to-r from-coast-700 to-coast-500')}>
                  <div className="text-xs uppercase font-bold opacity-80">AI recommendation — the officer decides</div>
                  <div className="text-xl font-extrabold">
                    {code === 'not_recommended' ? `${problems.length} problem(s) must be fixed before this plan can be accepted` : code === 'needs_information' ? 'Needs information — key plans, evidence or building details are missing' : code === 'officer_review' ? 'Some items need the officer’s attention' : 'No problem found in the drawings — proceed to site inspection'}
                  </div>
                  <div className="text-sm opacity-90 mt-1">{problems.length} to fix · {needInfo.length + verify.length} to verify / ask · {ok.length} OK{undecided ? ` · ${undecided} still need your decision` : ' · all decided'}</div>
                  {s.needs_information?.length > 0 && (
                    <ul className="mt-2 text-sm bg-white/15 rounded-xl p-3 list-disc pl-6 space-y-0.5">{s.needs_information.map((n: string, k: number) => <li key={k}>{n}</li>)}</ul>
                  )}
                  {detailed && <div className="text-xs opacity-80 mt-2">{s.decision_rule}</div>}
                </div>
                {a.clearance_blockers?.length > 0 && <div className="rounded-xl bg-white border border-saffron-200 px-4 py-2 text-sm"><b className="text-saffron-700">Before “Clear for site inspection”:</b> {a.clearance_blockers.join(' · ')}</div>}
                {a.diff && <AINote>Compared with the previous plan: <b className="text-coast-700">{a.diff.resolved.length} problem(s) fixed</b> · <b className="text-fire-700">{a.diff.new.length} new</b> · {a.diff.unchanged_fail.length} still not fixed.</AINote>}
                {detailed && <div className="text-xs text-navy-400">Reader: {an.model} · Rule-pack {an.rulepack_version} · {an.quality?.pages_analysed} sheets · scale on drawing: {String(an.quality?.scale_present ?? 'unknown')} · finished {fmtDT(an.finished_at)}</div>}
                <Group title={`Problems to fix (${problems.length})`} tone="fire" items={problems} onShow={showOnPlan} act={act} focus={focus} />
                <Group title={`Needs information — set by the officer (${needInfo.length})`} tone="saffron" items={needInfo} onShow={showOnPlan} act={act} focus={focus} />
                <Group title={`Check at inspection or ask the applicant (${verify.length})`} tone="saffron" items={verify} onShow={showOnPlan} act={act} focus={focus} />
                <Group title={`Requirements met (${ok.length})`} tone="coast" items={ok} onShow={showOnPlan} act={act} focus={focus} collapsed />
              </>
            )}
        </div>
      </div>
      {rev && <RevisionModal id={id!} onClose={() => setRev(false)} onDone={(r: any) => { setRev(false); setPv(null); if (r.analysis_id) setLive({ id: r.analysis_id, status: 'queued' }); reload() }} />}
      {ver && <VerifyModal a={a} onClose={() => setVer(false)} onDone={() => { setVer(false); reload() }} />}
      <ReturnModal open={ret} onClose={() => setRet(false)} id={id!} source={a.source} onDone={() => { setRet(false); reload() }} />
    </div>
  )
}

function Group({ title, tone, items, onShow, act, focus, collapsed }: any) {
  const [open, setOpen] = useState(!collapsed)
  if (!items.length) return null
  const border = { fire: 'border-l-fire-500', saffron: 'border-l-saffron-500', coast: 'border-l-coast-500' }[tone as string]
  return (
    <section className={clsx('card border-l-4', border)}>
      <button className="w-full flex items-center px-5 py-3 text-left" onClick={() => setOpen(!open)}><h3 className="text-sm font-bold flex-1">{title}</h3><span className="text-xs text-navy-400">{open ? 'Hide' : 'Show'}</span></button>
      {open && items.map((f: any) => <Finding key={f.id} f={f} onShow={onShow} act={act} active={focus?.id === f.id} />)}
    </section>
  )
}

function Finding({ f, onShow, act, active }: any) {
  const { detailed } = useMode()
  const [mode, setMode] = useState<string | null>(null)
  const [remark, setRemark] = useState('')
  const decide = (decision: string) => act(async () => { await api.post(`/noc/findings/${f.id}/decide`, { decision, remark: remark || null }); setMode(null); setRemark('') })
  return (
    <div className={clsx('px-5 py-3 border-t border-navy-50', active && 'bg-fire-50/50')}>
      <div className="flex flex-wrap items-center gap-2">
        {f.effective !== 'pass' && <Badge v={f.severity} label={f.severity === 'high' ? 'serious' : f.severity} />}
        <span className="font-semibold text-sm">{f.title}</span>
        {f.officer_result && <span className="chip bg-navy-600 text-white !text-[10px]">AI said {RES[f.result]} → officer: {RES[f.officer_result]}</span>}
        {f.page && <button className="ml-auto btn-ghost btn-sm" onClick={() => onShow(f)}><Eye size={12} />Show on plan (sheet {f.page})</button>}
      </div>
      <div className="text-sm text-navy-700 mt-1">{f.plain}</div>
      {f.result !== 'pass' && f.correction && <div className="text-sm mt-1 text-navy-600"><b>What to change:</b> {f.correction}</div>}
      {detailed && (
        <div className="text-[11px] text-navy-400 mt-1 space-y-0.5">
          <div>Read: <b>{f.extracted_value ?? 'not shown'}</b> · Required: <b>{f.required_value}</b>{f.confidence ? ` · AI confidence ${Math.round(f.confidence * 100)}%` : ''} · {f.rule_id}</div>
          {f.evidence && <div className="italic">Evidence: {f.evidence}</div>}
          <div>{f.clause}</div>
        </div>
      )}
      <ChangeResult f={f} act={act} />
      {f.effective !== 'pass' && !f.officer_result && (
        <div className="mt-2">
          {f.officer_decision && !mode ? (
            <div className="flex items-center gap-2 text-xs"><Badge v={f.officer_decision} label={{ accepted: 'Accepted', rejected: 'Rejected', clarify: 'Clarification asked' }[f.officer_decision as string]} /><span className="text-navy-500">by {f.decided_by}{f.officer_remark ? ` — “${f.officer_remark}”` : ''}</span><button className="text-fire-700 font-semibold" onClick={() => setMode('change')}>Change</button></div>
          ) : !mode || mode === 'change' ? (
            <div className="flex flex-wrap gap-1 no-print">
              <button className="btn-ghost btn-sm" onClick={() => decide('accepted')}><CheckCircle2 size={12} />Accept — applicant must fix</button>
              <button className="btn-ghost btn-sm" onClick={() => setMode('clarify')}><HelpCircle size={12} />Ask to clarify</button>
              <button className="btn-ghost btn-sm" onClick={() => setMode('rejected')}><XCircle size={12} />Reject — AI is wrong</button>
            </div>
          ) : (
            <div className="flex gap-2">
              <input className="input !py-1.5" autoFocus placeholder={mode === 'rejected' ? 'Why is the AI wrong? (required)' : 'What should the applicant clarify?'} value={remark} onChange={(e) => setRemark(e.target.value)} />
              <button className="btn-navy btn-sm" disabled={mode === 'rejected' && !remark} onClick={() => decide(mode)}>Save</button>
              <button className="btn-ghost btn-sm" onClick={() => setMode(null)}>Cancel</button>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function ReturnModal({ open, onClose, id, source, onDone }: { open: boolean; onClose: () => void; id: string; source: string; onDone: () => void }) {
  const [outcome, setOutcome] = useState('shortfall')
  const { data } = useApi<any>(open ? `/noc/applications/${id}/return-preview?outcome=${outcome}` : null, [open, outcome])
  const [err, setErr] = useState<string | null>(null)
  const send = async () => { try { await api.post(`/noc/applications/${id}/return`, { outcome }); onDone() } catch (e: any) { setErr(e.message) } }
  return (
    <Modal open={open} onClose={onClose} title="Return the decision" wide>
      <div className="grid grid-cols-3 gap-2 mb-4">
        {[['shortfall', 'Changes needed', 'Send the accepted problems back to the applicant.'], ['needs_information', 'Needs information', 'Ask for missing plans, evidence or building details.'], ['proceed_to_inspection', 'Clear for site inspection', 'Plans are acceptable; schedule the inspection.']].map(([k, l, d]) => (
          <button key={k} onClick={() => setOutcome(k)} className={clsx('rounded-xl border p-3 text-left', outcome === k ? 'border-fire-400 bg-fire-50' : 'border-navy-100')}>
            <div className="font-semibold text-sm">{l}</div><div className="text-xs text-navy-500">{d}</div>
          </button>
        ))}
      </div>
      {!data ? <Spinner /> : (
        <>
          <div className="label">Preview — exactly what will be sent to: {data.destination}</div>
          <pre className="text-xs whitespace-pre-wrap font-sans bg-cream border border-navy-100 rounded-xl p-3 max-h-72 overflow-y-auto">{data.note}</pre>
          {data.undecided.length > 0 && <div className="mt-3 rounded-xl bg-saffron-50 border border-saffron-200 px-3 py-2 text-sm"><b>Decide these first:</b> {data.undecided.join(' · ')}</div>}
          {data.blockers?.length > 0 && <div className="mt-3 rounded-xl bg-fire-50 border border-fire-200 px-3 py-2 text-sm"><b>Cannot clear yet:</b> {data.blockers.join(' · ')}</div>}
        </>
      )}
      <ErrorBox msg={err} />
      <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-coast" disabled={!data || data.undecided.length > 0 || data.blockers?.length > 0} onClick={send}><Send size={14} />Send ({data?.destination?.startsWith('Goa Online') ? 'Goa Online' : 'applicant'})</button></div>
    </Modal>
  )
}

const RES: Record<string, string> = { pass: 'met', fail: 'problem', not_assessable: 'cannot check', needs_info: 'needs information' }

function ChangeResult({ f, act }: { f: any; act: any }) {
  const [open, setOpen] = useState(false)
  const [r, setR] = useState(f.effective)
  const [why, setWhy] = useState('')
  if (!open) return <button className="text-[11px] text-navy-500 hover:text-fire-700 mt-1 no-print flex items-center gap-1" onClick={() => setOpen(true)}><Pencil size={11} />Change this result</button>
  return (
    <div className="mt-2 flex flex-wrap gap-2 items-center no-print">
      <select className="input !py-1 !w-auto" value={r} onChange={(e) => setR(e.target.value)}>{Object.entries(RES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
      <input className="input !py-1 flex-1 min-w-48" placeholder="Reason (required, kept in the audit trail)" value={why} onChange={(e) => setWhy(e.target.value)} />
      <button className="btn-navy btn-sm" disabled={why.length < 3} onClick={() => act(async () => { await api.post(`/noc/findings/${f.id}/override`, { result: r, reason: why }); setOpen(false) })}>Save</button>
      <button className="btn-ghost btn-sm" onClick={() => setOpen(false)}>Cancel</button>
    </div>
  )
}

const FIELD_LABEL: Record<string, string> = { establishment_category: 'Building use', mixed_uses: 'Mixed use', height_m: 'Height (m)', floors: 'Floors', basements: 'Basements' }

function BuildingCard({ a, onVerify }: { a: any; onVerify: () => void }) {
  const o = a.original_values || {}
  const rows: [string, any, any][] = [['establishment_category', a.establishment_category, o.establishment_category], ['mixed_uses', (a.mixed_uses || []).join(', ') || 'none', (o.mixed_uses || []).join(', ') || 'none'],
    ['height_m', a.height_m, o.height_m], ['floors', a.floors, o.floors], ['basements', a.basements ?? 0, o.basements ?? 0]]
  return (
    <div className={clsx('card p-4 mb-4 border-l-4', a.type_status === 'unverified' ? 'border-l-saffron-500' : 'border-l-coast-500')}>
      <div className="flex items-center gap-2 mb-2">
        <ClipboardCheck size={16} className={a.type_status === 'unverified' ? 'text-saffron-600' : 'text-coast-600'} />
        <b className="text-sm">Building type and details</b>
        {a.type_status === 'unverified' ? <span className="chip bg-saffron-100 text-saffron-800">Not yet confirmed by an officer</span>
          : <span className="chip bg-coast-50 text-coast-700">{a.type_status === 'corrected' ? 'Corrected' : 'Confirmed'} by {a.verified_by} · {fmtDT(a.verified_at)}</span>}
        <button className="btn-navy btn-sm ml-auto" onClick={onVerify}><Pencil size={13} />{a.type_status === 'unverified' ? 'Confirm or correct' : 'Change'}</button>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-5 gap-2 text-sm">
        {rows.map(([k, cur, orig]) => (
          <div key={k} className="rounded-lg bg-cream px-2 py-1.5">
            <div className="label !mb-0">{FIELD_LABEL[k]}</div><div className="font-semibold">{cur ?? '—'}</div>
            {String(orig ?? '—') !== String(cur ?? '—') && <div className="text-[11px] text-navy-400">Original: {orig ?? '—'}</div>}
          </div>
        ))}
      </div>
      <div className="text-[11px] text-navy-400 mt-2">Source of original values: {o.source || (a.source === 'manual' ? 'staff upload' : 'Goa Online')}{a.portal_link_ref && ` · Goa Online no. ${a.portal_link_ref}`}{a.intake_reason && ` · staff upload reason: ${a.intake_reason}`}. Originals are never overwritten; corrections go through the approved process.</div>
      {a.corrections?.length > 0 && <div className="mt-2 text-xs space-y-0.5">{a.corrections.map((c: any, i: number) => <div key={i}><History size={11} className="inline mr-1" />{FIELD_LABEL[c.field] || c.field}: {Array.isArray(c.from) ? c.from.join(', ') || 'none' : String(c.from ?? '—')} → <b>{Array.isArray(c.to) ? c.to.join(', ') : String(c.to)}</b> · {c.by} · “{c.reason}”</div>)}</div>}
    </div>
  )
}

function Differences({ a, act }: { a: any; act: any }) {
  const [note, setNote] = useState<Record<string, string>>({})
  return (
    <div className="card p-4 mb-4 border-l-4 border-l-fire-500">
      <div className="flex items-center gap-2 mb-2"><GitCompare size={16} className="text-fire-600" /><b className="text-sm">Application and drawings do not match — resolve before any clearance</b></div>
      {a.open_differences.map((d: any) => (
        <div key={d.key} className="py-2 border-t border-navy-50 text-sm">
          <div><b>{d.label}:</b> application says <b>{d.declared}</b>, drawings show <b className="text-fire-700">{d.drawing}</b>{d.page && <span className="text-navy-400"> (sheet {d.page})</span>}</div>
          <div className="flex flex-wrap gap-2 mt-1.5 no-print">
            <input className="input !py-1 flex-1 min-w-48" placeholder="Short note (required)" value={note[d.key] || ''} onChange={(e) => setNote({ ...note, [d.key]: e.target.value })} />
            {[['application_correct', 'Application is correct'], ['drawing_correct', d.key === 'use' ? 'Drawing is correct (then correct the type above)' : 'Drawing is correct — update details'], ['ask_applicant', 'Ask the applicant']].map(([k, l]) =>
              <button key={k} className="btn-ghost btn-sm" disabled={(note[d.key] || '').length < 3} onClick={() => act(() => api.post(`/noc/applications/${a.id}/resolve`, { key: d.key, resolution: k, note: note[d.key] }))}>{l}</button>)}
          </div>
        </div>
      ))}
    </div>
  )
}

function VerifyModal({ a, onClose, onDone }: { a: any; onClose: () => void; onDone: () => void }) {
  const [f, setF] = useState<any>({ establishment_category: a.establishment_category, mixed_uses: a.mixed_uses || [], height_m: a.height_m, floors: a.floors, basements: a.basements ?? 0, reason: '' })
  const [err, setErr] = useState<string | null>(null)
  const changed = f.establishment_category !== a.establishment_category || [...f.mixed_uses].sort().join() !== [...(a.mixed_uses || [])].sort().join() || Number(f.height_m) !== Number(a.height_m) || Number(f.floors) !== Number(a.floors) || Number(f.basements) !== Number(a.basements ?? 0)
  const save = async () => {
    try { await api.post(`/noc/applications/${a.id}/verify`, { ...f, height_m: f.height_m === '' ? null : Number(f.height_m), floors: f.floors === '' ? null : Number(f.floors), basements: Number(f.basements || 0) }); onDone() } catch (e: any) { setErr(e.message) }
  }
  const shown = a.analysis?.summary?.differences?.find((d: any) => d.key === 'use')
  return (
    <Modal open onClose={onClose} title="Confirm the building type before review" wide>
      <p className="text-sm text-navy-600 mb-3">The wrong type, a missed mixed use or a wrong height selects the wrong fire-safety rules. Check against the drawings and the application. If you change anything, say why and where you saw it — the original values are kept.</p>
      {shown && <AINote><AlertTriangle size={14} className="shrink-0 mt-0.5" />Drawings show: <b>{shown.drawing}</b> (sheet {shown.page || '?'}).</AINote>}
      <div className="grid md:grid-cols-2 gap-4 mt-3 text-sm">
        <div><label className="label">Main use</label><select className="input" value={f.establishment_category} onChange={(e) => setF({ ...f, establishment_category: e.target.value })}>{a.categories.map((c: string) => <option key={c}>{c}</option>)}</select></div>
        <div className="grid grid-cols-3 gap-2">
          <div><label className="label">Height (m)</label><input className="input" type="number" value={f.height_m ?? ''} onChange={(e) => setF({ ...f, height_m: e.target.value })} /></div>
          <div><label className="label">Floors</label><input className="input" type="number" value={f.floors ?? ''} onChange={(e) => setF({ ...f, floors: e.target.value })} /></div>
          <div><label className="label">Basements</label><input className="input" type="number" value={f.basements ?? 0} onChange={(e) => setF({ ...f, basements: e.target.value })} /></div>
        </div>
        <div className="md:col-span-2"><label className="label">Mixed use — tick every other use (rules of each use are applied)</label>
          <div className="flex flex-wrap gap-1">{a.categories.filter((c: string) => c !== f.establishment_category).map((c: string) => (
            <button key={c} onClick={() => setF({ ...f, mixed_uses: f.mixed_uses.includes(c) ? f.mixed_uses.filter((x: string) => x !== c) : [...f.mixed_uses, c] })}
              className={`chip border ${f.mixed_uses.includes(c) ? 'bg-fire-600 text-white border-fire-600' : 'bg-white border-navy-200 text-navy-600'}`}>{c}</button>))}</div></div>
        {changed && <div className="md:col-span-2"><label className="label">Reason and source of the correction (required)</label><input className="input" value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} placeholder="e.g. Sheet 1 shows a ground-floor restaurant and shops" /></div>}
      </div>
      <ErrorBox msg={err} />
      <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={onClose}>Cancel</button>
        <button className="btn-coast" disabled={changed && f.reason.length < 5} onClick={save}><CheckCircle2 size={14} />{changed ? 'Save correction' : 'Confirm as shown'}</button></div>
      <div className="text-[11px] text-navy-400 mt-2">After a correction, press “Run AI check again” so the rules for the confirmed type are applied.</div>
    </Modal>
  )
}

function Versions({ a, cur, onPick }: { a: any; cur?: number; onPick: (v: number) => void }) {
  return (
    <Card title={<span className="flex items-center gap-2"><History size={14} />Plan versions and reviews — same application</span>}>
      {a.plans_meta.map((p: any) => {
        const h = a.history.filter((x: any) => x.plan_version === p.version)
        return (
          <button key={p.id} onClick={() => onPick(p.version)} className={clsx('w-full text-left rounded-lg px-2 py-1.5 text-xs border mb-1', cur === p.version ? 'border-fire-300 bg-fire-50' : 'border-navy-100')}>
            <div className="flex gap-2"><b>v{p.version}</b><span>{p.channel === 'goa_online' ? 'Goa Online' : 'Staff upload'} · {p.uploaded_by || '—'}</span><span className="ml-auto text-navy-400">{fmtDT(p.uploaded_at)}</span></div>
            <div className="text-navy-500">{p.note || p.filename} · {p.pages} sheet(s)</div>
            {h.map((x: any) => <div key={x.id} className="text-navy-600">Review #{x.id}: {x.summary?.recommendation || x.status}</div>)}
          </button>
        )
      })}
    </Card>
  )
}

function RevisionModal({ id, onClose, onDone }: { id: string; onClose: () => void; onDone: (r: any) => void }) {
  const [files, setFiles] = useState<File[]>([])
  const [note, setNote] = useState('')
  const [now, setNow] = useState(true)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const go = async () => {
    setBusy(true); setErr(null)
    const fd = new FormData(); files.forEach((f) => fd.append('files', f)); fd.append('note', note); fd.append('analyse_now', String(now))
    try { onDone(await api.upload(`/noc/applications/${id}/plans`, fd)) } catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }
  return (
    <Modal open onClose={onClose} title="Upload revised plans — added to this same application">
      <div className="space-y-3 text-sm">
        <label className="block rounded-2xl border-2 border-dashed border-navy-200 bg-cream p-5 text-center cursor-pointer">
          <Upload className="mx-auto text-navy-400" /><div className="font-semibold mt-1">Choose revised drawings (PDF/PNG/JPG, one or many)</div>
          <input type="file" multiple accept="application/pdf,image/png,image/jpeg" className="hidden" onChange={(e) => setFiles([...files, ...Array.from(e.target.files || [])])} />
        </label>
        {files.map((f, i) => <div key={i} className="text-xs flex justify-between border border-navy-100 rounded px-2 py-1">{i + 1}. {f.name}<button onClick={() => setFiles(files.filter((_, j) => j !== i))}><XCircle size={12} /></button></div>)}
        <div><label className="label">What changed? (kept in the version history)</label><input className="input" value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. Section A-A and ground-floor plan added; road widened to 6 m" /></div>
        <label className="flex items-center gap-2"><input type="checkbox" checked={now} onChange={(e) => setNow(e.target.checked)} />Run the AI check on the new version straight away</label>
        <div className="text-xs text-navy-500">Earlier versions and their reviews stay on the application. The new review shows what was fixed compared with the previous version.</div>
        <ErrorBox msg={err} />
        <div className="flex justify-end gap-2"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-primary" disabled={!files.length || busy} onClick={go}>{busy ? 'Uploading…' : 'Add as new version'}</button></div>
      </div>
    </Modal>
  )
}
