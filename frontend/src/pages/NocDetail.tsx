import clsx from 'clsx'
import { CheckCircle2, Eye, Globe, HelpCircle, Printer, Send, Sparkles, Upload, XCircle } from 'lucide-react'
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
  { key: 'returned', label: 'Returned', states: ['returned_shortfall', 'cleared_for_inspection'] },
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
  const plan = a?.plans?.[a.plans.length - 1]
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
  const problems = a.findings.filter((f: any) => f.result === 'fail')
  const verify = a.findings.filter((f: any) => f.result === 'not_assessable')
  const ok = a.findings.filter((f: any) => f.result === 'pass')
  const undecided = [...problems, ...verify].filter((f) => !f.officer_decision).length

  return (
    <div>
      <PageHeader module={`M8 · ${a.portal_ref}`} title={a.building_name}
        subtitle={`${a.establishment_category} · ${a.address} · ${a.height_m ?? '?'} m, ${a.floors ?? '?'} floors, ${a.basements ?? 0} basement(s)`}
        actions={<>
          <label className="btn-ghost cursor-pointer"><Upload size={16} />Upload revised plan
            <input type="file" multiple={false} accept="application/pdf,image/png,image/jpeg" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) { const fd = new FormData(); fd.append('file', f); act(() => api.upload(`/noc/applications/${id}/plans`, fd)) } }} />
          </label>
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

      {run && <div className="mb-6"><PipelineTracker run={run} title={analysing ? 'AI check in progress — every step is shown live' : 'How the AI check worked (open any step to see what it found)'} compact={!analysing} key={run.id + String(analysing)} /></div>}

      <div className="grid xl:grid-cols-5 gap-6">
        <div className="xl:col-span-2 space-y-6">
          <div className="xl:sticky xl:top-20 space-y-4">
            <Card title={`Plan v${plan?.version} · ${plan?.pages} sheet(s)`} actions={<div className="flex gap-1">{Array.from({ length: plan?.pages || 1 }, (_, i) => <button key={i} onClick={() => { setPage(i + 1); setFocus(null) }} className={page === i + 1 ? 'btn-navy btn-sm' : 'btn-ghost btn-sm'}>{i + 1}</button>)}</div>}>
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
                <div className={clsx('rounded-2xl p-5 text-white', s.fail_by_severity.high ? 'bg-gradient-to-r from-fire-700 to-fire-500' : s.fail || s.not_assessable ? 'bg-gradient-to-r from-saffron-600 to-saffron-400' : 'bg-gradient-to-r from-coast-700 to-coast-500')}>
                  <div className="text-xs uppercase font-bold opacity-80">AI recommendation — the officer decides</div>
                  <div className="text-xl font-extrabold">
                    {s.fail_by_severity.high ? `${problems.length} problem(s) must be fixed before this plan can be accepted` : s.fail || s.not_assessable ? 'Some items need the officer’s attention' : 'No problem found in the drawings — proceed to site inspection'}
                  </div>
                  <div className="text-sm opacity-90 mt-1">{problems.length} to fix · {verify.length} to verify · {ok.length} OK{undecided ? ` · ${undecided} still need your decision` : ' · all decided'}</div>
                  {detailed && <div className="text-xs opacity-80 mt-2">{s.decision_rule}</div>}
                </div>
                {a.diff && <AINote>Compared with the previous plan: <b className="text-coast-700">{a.diff.resolved.length} problem(s) fixed</b> · <b className="text-fire-700">{a.diff.new.length} new</b> · {a.diff.unchanged_fail.length} still not fixed.</AINote>}
                {detailed && <div className="text-xs text-navy-400">Reader: {an.model} · Rule-pack {an.rulepack_version} · {an.quality?.pages_analysed} sheets · scale on drawing: {String(an.quality?.scale_present ?? 'unknown')} · finished {fmtDT(an.finished_at)}</div>}
                <Group title={`Problems to fix (${problems.length})`} tone="fire" items={problems} onShow={showOnPlan} act={act} focus={focus} />
                <Group title={`Check at inspection or ask the applicant (${verify.length})`} tone="saffron" items={verify} onShow={showOnPlan} act={act} focus={focus} />
                <Group title={`Requirements met (${ok.length})`} tone="coast" items={ok} onShow={showOnPlan} act={act} focus={focus} collapsed />
              </>
            )}
        </div>
      </div>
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
        {f.result !== 'pass' && <Badge v={f.severity} label={f.severity === 'high' ? 'serious' : f.severity} />}
        <span className="font-semibold text-sm">{f.title}</span>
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
      {f.result !== 'pass' && (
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
      <div className="grid grid-cols-2 gap-2 mb-4">
        {[['shortfall', 'Changes needed', 'Send the accepted problems back to the applicant.'], ['proceed_to_inspection', 'Clear for site inspection', 'Plans are acceptable; schedule the inspection.']].map(([k, l, d]) => (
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
        </>
      )}
      <ErrorBox msg={err} />
      <div className="flex justify-end gap-2 mt-4"><button className="btn-ghost" onClick={onClose}>Cancel</button><button className="btn-coast" disabled={!data || data.undecided.length > 0} onClick={send}><Send size={14} />Send {source === 'manual' ? 'to applicant' : 'to Goa Online'}</button></div>
    </Modal>
  )
}
