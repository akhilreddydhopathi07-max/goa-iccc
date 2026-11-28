import { CheckCircle2, HelpCircle, Printer, Send, Sparkles, Upload, XCircle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { AINote, Badge, Card, ErrorBox, fmtDT, Modal, PageHeader, Spinner, useApi } from '../components/ui'
import { api } from '../lib/api'

const STAGE_LABEL: Record<string, string> = { quality_check: 'Plan quality gate', sheet_index: 'Sheet index', measurement_extraction: 'AI measurement extraction',
  occupancy_mapping: 'Occupancy mapping', rule_evaluation: 'Goa rule-pack evaluation', ai_observations: 'AI observations', report: 'Report' }

export default function NocDetail() {
  const { id } = useParams()
  const { data: a, reload } = useApi<any>(`/noc/applications/${id}`, [id])
  const [err, setErr] = useState<string | null>(null)
  const [run, setRun] = useState<any>(null)
  const [page, setPage] = useState(1)
  const [img, setImg] = useState<string | null>(null)
  const [ret, setRet] = useState(false)
  const plan = a?.plans?.[a.plans.length - 1]
  useEffect(() => { if (plan) api.blobUrl(`/noc/plans/${plan.id}/page/${page}`).then(setImg) }, [plan?.id, page])
  useEffect(() => {
    if (!run || run.status === 'done' || run.status === 'failed') return
    const t = setInterval(async () => { const r = await api.get(`/noc/analyses/${run.id}`); setRun(r); if (r.status === 'done' || r.status === 'failed') reload() }, 1500)
    return () => clearInterval(t)
  }, [run])
  if (!a) return <Spinner />
  const an = a.analysis
  const s = an?.summary
  const act = async (fn: () => Promise<any>) => { setErr(null); try { await fn(); reload() } catch (e: any) { setErr(e.message) } }
  const decide = (fid: number, decision: string) => {
    const remark = decision === 'rejected' ? prompt('Reason for rejecting this AI finding (required)') : decision === 'clarify' ? prompt('What should the applicant clarify?') : null
    if (decision === 'rejected' && !remark) return
    act(() => api.post(`/noc/findings/${fid}/decide`, { decision, remark }))
  }
  const running = run && run.status !== 'done' && run.status !== 'failed'
  const groups = a.findings.reduce((m: any, f: any) => ((m[f.group] = m[f.group] || []).push(f), m), {})

  return (
    <div>
      <PageHeader module={`M8 · ${a.portal_ref}`} title={a.building_name} subtitle={`${a.establishment_category} → ${a.occupancy_class} (${a.occupancy_name}) · ${a.address} · ${a.height_m} m, ${a.floors} floors, ${a.basements} basement(s)`}
        actions={<>
          <label className="btn-ghost cursor-pointer"><Upload size={16} />Revised plan
            <input type="file" accept="application/pdf,image/png,image/jpeg" className="hidden" onChange={(e) => { const f = e.target.files?.[0]; if (f) { const fd = new FormData(); fd.append('file', f); act(() => api.upload(`/noc/applications/${id}/plans`, fd)) } }} />
          </label>
          <button className="btn-primary" disabled={running} onClick={() => act(async () => setRun(await api.post(`/noc/applications/${id}/analyse`)))}><Sparkles size={16} />{an ? 'Re-run AI analysis' : 'Run AI analysis'}</button>
          {an?.status === 'done' && <button className="btn-coast" onClick={() => setRet(true)}><Send size={16} />Return to Goa Online</button>}
          <button className="btn-ghost" onClick={() => window.print()}><Printer size={16} />Report</button>
        </>} />
      <ErrorBox msg={err} />
      {running && (
        <Card className="mb-6" title="AI pipeline running">
          <div className="grid grid-cols-7 gap-2">
            {(run.stages || Object.keys(STAGE_LABEL)).map((st: string) => {
              const idx = (run.stages || []).indexOf(st), cur = (run.stages || []).indexOf(run.stage)
              return <div key={st} className={`rounded-xl p-2 text-center text-[11px] font-semibold ${idx < cur ? 'bg-coast-100 text-coast-700' : idx === cur ? 'bg-saffron-100 text-saffron-700 animate-pulse' : 'bg-navy-50 text-navy-400'}`}>{STAGE_LABEL[st]}</div>
            })}
          </div>
          <div className="h-2 bg-navy-50 rounded-full mt-3 overflow-hidden"><div className="h-full bg-fire-600 transition-all" style={{ width: `${(run.progress || 0) * 100}%` }} /></div>
        </Card>
      )}
      <div className="grid xl:grid-cols-5 gap-6">
        <div className="xl:col-span-2 space-y-6">
          <Card title={`Plan v${plan?.version} · ${plan?.filename}`} actions={<div className="flex gap-1">{Array.from({ length: plan?.pages || 1 }, (_, i) => <button key={i} onClick={() => setPage(i + 1)} className={page === i + 1 ? 'btn-navy btn-sm' : 'btn-ghost btn-sm'}>{i + 1}</button>)}</div>}>
            {img ? <img src={img} className="w-full rounded-xl border border-navy-100" /> : <Spinner />}
          </Card>
          {an?.ai_observations?.length > 0 && (
            <Card title="AI observations on the drawings">
              {an.ai_observations.map((o: any, i: number) => <div key={i} className="text-sm py-1.5 border-b border-navy-50 last:border-0"><Badge v={o.severity} /> {o.text} {o.page && <span className="text-xs text-navy-400">(sheet {o.page})</span>}</div>)}
            </Card>
          )}
          {a.portal_note && <Card title="Note returned to Goa Online"><pre className="text-xs whitespace-pre-wrap font-sans">{a.portal_note}</pre></Card>}
        </div>
        <div className="xl:col-span-3 space-y-6">
          {!an ? <Card><div className="text-center py-12 text-navy-400">Run the AI analysis to pre-screen this application.</div></Card> : an.status === 'failed' ? <ErrorBox msg={an.error} /> : s && (
            <>
              <div className={`rounded-2xl p-5 text-white ${s.fail_by_severity.high ? 'bg-gradient-to-r from-fire-700 to-fire-500' : s.fail || s.not_assessable ? 'bg-gradient-to-r from-saffron-600 to-saffron-400' : 'bg-gradient-to-r from-coast-700 to-coast-500'}`}>
                <div className="text-xs uppercase font-bold opacity-80">AI recommendation · subject to officer verification</div>
                <div className="text-2xl font-extrabold">{s.recommendation}</div>
                <div className="text-xs opacity-90 mt-1">{s.decision_rule}</div>
              </div>
              <div className="grid grid-cols-4 gap-3">
                {[['Non-compliant', s.fail, `${s.fail_by_severity.high} high · ${s.fail_by_severity.medium} medium · ${s.fail_by_severity.low} low`, 'border-fire-200 bg-fire-50 text-fire-700'],
                  ['Compliant', s.pass, 'checks met', 'border-coast-100 bg-coast-50 text-coast-700'],
                  ['Not assessable', s.not_assessable, 'verify on inspection', 'border-saffron-200 bg-saffron-50 text-saffron-700'],
                  ['Checks determined', `${s.determined_pct}%`, `of ${s.applicable_checks} applicable`, 'border-navy-100 bg-navy-50 text-navy-700']].map(([l, v, sub, c]) => (
                  <div key={l as string} className={`rounded-2xl border p-3 ${c}`}><div className="text-[10px] uppercase font-bold">{l}</div><div className="text-2xl font-extrabold">{v}</div><div className="text-[11px]">{sub}</div></div>
                ))}
              </div>
              {a.diff && (
                <AINote>Revision comparison: <b className="text-coast-700">{a.diff.resolved.length} resolved</b> · <b className="text-fire-700">{a.diff.new.length} new</b> · {a.diff.unchanged_fail.length} still failing ({[...a.diff.resolved].join(', ') || 'none resolved'})</AINote>
              )}
              <div className="text-xs text-navy-400">Engine: {an.model} · Rule-pack {an.rulepack_version} · {an.quality?.pages_analysed} sheets analysed · scale on drawing: {String(an.quality?.scale_present ?? 'unknown')} · finished {fmtDT(an.finished_at)}</div>
              {Object.entries(groups).map(([g, fs]: any) => (
                <Card key={g} title={g} pad={false}>
                  {fs.map((f: any) => (
                    <div key={f.id} className="px-5 py-3 border-t border-navy-50">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge v={f.result} label={f.result === 'not_assessable' ? 'not assessable' : f.result} />
                        {f.result !== 'pass' && <Badge v={f.severity} />}
                        <span className="font-semibold text-sm">{f.title}</span>
                        <span className="text-xs text-navy-400 ml-auto">{f.rule_id}</span>
                      </div>
                      <div className="text-xs text-navy-500 mt-1">Drawing: <b>{f.extracted_value ?? 'not shown'}</b> · Required: <b>{f.required_value}</b>{f.page ? ` · sheet ${f.page}` : ''}{f.confidence ? ` · confidence ${Math.round(f.confidence * 100)}%` : ''}</div>
                      {f.evidence && <div className="text-xs text-navy-400 italic">Evidence: {f.evidence}</div>}
                      <div className="text-[11px] text-navy-400">{f.clause}</div>
                      {f.correction && <div className="text-sm mt-1 text-navy-700">→ {f.correction}</div>}
                      {f.result !== 'pass' && (
                        <div className="flex items-center gap-2 mt-2">
                          {f.officer_decision ? <><Badge v={f.officer_decision} /> <span className="text-xs text-navy-400">{f.decided_by}{f.officer_remark ? ` — ${f.officer_remark}` : ''}</span></> : null}
                          <div className="ml-auto flex gap-1 no-print">
                            <button className="btn-ghost btn-sm" onClick={() => decide(f.id, 'accepted')}><CheckCircle2 size={12} />Accept</button>
                            <button className="btn-ghost btn-sm" onClick={() => decide(f.id, 'clarify')}><HelpCircle size={12} />Clarify</button>
                            <button className="btn-ghost btn-sm" onClick={() => decide(f.id, 'rejected')}><XCircle size={12} />Reject</button>
                          </div>
                        </div>
                      )}
                    </div>
                  ))}
                </Card>
              ))}
            </>
          )}
        </div>
      </div>
      <Modal open={ret} onClose={() => setRet(false)} title="Return review to Goa Online">
        <p className="text-sm text-navy-600 mb-4">Accepted deficiencies and clarifications are compiled into the portal note. The applicant is notified by the portal's SMS/email. Site inspection, undertaking and NOC issue remain in Goa Online.</p>
        <div className="flex gap-2">
          <button className="btn-primary flex-1" onClick={() => act(async () => { await api.post(`/noc/applications/${id}/return`, { outcome: 'shortfall' }); setRet(false) })}>Return with shortfall</button>
          <button className="btn-coast flex-1" onClick={() => act(async () => { await api.post(`/noc/applications/${id}/return`, { outcome: 'proceed_to_inspection' }); setRet(false) })}>Clear for site inspection</button>
        </div>
        <ErrorBox msg={err} />
      </Modal>
    </div>
  )
}
