import { FileAudio, Mic, Sparkles, Square, Upload } from 'lucide-react'
import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import PageGuide from '../components/PageGuide'
import PipelineTracker from '../components/PipelineTracker'
import { AINote, Card, ErrorBox, PageHeader, useApi } from '../components/ui'
import { useMode } from '../lib/mode'
import { api } from '../lib/api'

const SAMPLES = [
  'Hello fire brigade? There is smoke coming from the second floor flat in Shanti Nagar building near Aquem church, Margao. Old lady is inside, she cannot come down. Please hurry!',
  'Saheb, Mapusa market madhe ek dukanala aag lagli aahe, cylinder pan aahe aat, lok ghabarle aahet. Shetye general store javal.',
  'Calling from Verna industrial estate, plot L-24, there is a chemical drum fire in the godown, black smoke, two workers coughing.',
  'हॅलो, फायर ब्रिगेड? कळंगूट बीच रोडार एका हॉटेलाच्या किचनांत उजो लागला. भितर दोन कामगार आसात. बेगीन या!',
  'हैलो, फायर ब्रिगेड? पणजी के अठारह जून रोड पर म्युनिसिपल मार्केट में दुकानों में आग लगी है, गैस सिलेंडर भी हैं। जल्दी आइए!',
]
const SAMPLE_LANG = ['English', 'Marathi', 'English', 'Konkani', 'Hindi']
const LANG_OPTS: [string, string][] = [['', 'Auto-detect'], ['en', 'English'], ['kok', 'Konkani'], ['mr', 'Marathi'], ['hi', 'Hindi']]

export default function CallLogger() {
  const nav = useNavigate()
  const stations = useApi<any[]>('/core/stations')
  const types = useApi<string[]>('/incidents/types')
  const recent = useApi<any[]>('/incidents/calls/recent')
  const health = useApi<any>('/core/health')
  const [text, setText] = useState('')
  const [phone, setPhone] = useState('')
  const [lang, setLang] = useState('')
  const [ref112, setRef112] = useState('')
  const [call, setCall] = useState<any>(null)
  const [form, setForm] = useState<any>(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const [rec, setRec] = useState<MediaRecorder | null>(null)
  const [run, setRun] = useState<any>(null)
  const { detailed } = useMode()
  const chunks = useRef<Blob[]>([])

  const applyCall = (c: any) => {
    setCall(c)
    setRun(c.run || null)
    const x = c.extracted || {}
    setForm({
      incident_type: x.incident_type || 'Other emergency', severity: x.severity || 'medium', location: x.location || '', landmark: x.landmark || '',
      station_id: x.station_id || stations.data?.find((s) => !s.is_hq)?.id, persons_trapped: x.persons_trapped ?? '', caller_name: x.caller_name || '',
      caller_phone: c.caller_phone || phone, description: x.summary || c.transcript, call_id: c.id, ref_112: c.ref_112 || ref112 || null, call_language: c.language || lang || null,
    })
    recent.reload()
  }

  const pending = (label: string) => setRun({ id: 0, title: '', status: 'running', stages: [
    { key: 'receive', label: 'Call received', plain: label, status: 'running' },
    { key: 'transcribe', label: 'Speech turned into text', plain: 'The recording is converted to text.', status: 'pending' },
    { key: 'extract', label: 'Details picked out', plain: 'AI picks out type, location, people trapped and hazards.', status: 'pending' },
    { key: 'check', label: 'Gaps flagged for the operator', plain: 'Anything the caller did not say is listed.', status: 'pending' },
    { key: 'ready', label: 'Ready for operator confirmation', plain: 'The operator checks and confirms.', status: 'pending' }] })
  const analyseText = async () => {
    setBusy(true); setErr(null); pending('Saving the typed transcript…')
    try { applyCall(await api.post('/incidents/calls/text', { transcript: text, caller_phone: phone || null, language: lang || null, ref_112: ref112 || null })) } catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }
  const sendAudio = async (blob: Blob, name: string) => {
    setBusy(true); setErr(null); pending('Uploading the recording…')
    const f = new FormData()
    f.append('file', blob, name)
    if (phone) f.append('caller_phone', phone)
    if (lang) f.append('language', lang)
    if (ref112) f.append('ref_112', ref112)
    try {
      const c = await api.upload('/incidents/calls/audio', f)
      if (c.ai_status === 'stt_unavailable') setErr('Call recorded. Speech-to-text key not configured yet — type the details or paste the transcript.')
      if (c.transcript) setText(c.transcript)
      applyCall(c)
    } catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }
  const toggleRec = async () => {
    if (rec) { rec.stop(); setRec(null); return }
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    const r = new MediaRecorder(stream)
    chunks.current = []
    r.ondataavailable = (e) => chunks.current.push(e.data)
    r.onstop = () => { stream.getTracks().forEach((t) => t.stop()); sendAudio(new Blob(chunks.current, { type: 'audio/webm' }), 'call.webm') }
    r.start()
    setRec(r)
  }
  const create = async () => {
    setBusy(true); setErr(null)
    try {
      const body = { ...form, station_id: Number(form.station_id), persons_trapped: form.persons_trapped === '' ? null : Number(form.persons_trapped) }
      const i = await api.post('/incidents', body)
      nav(`/incidents/${i.id}`)
    } catch (e: any) { setErr(e.message) } finally { setBusy(false) }
  }
  const x = call?.extracted || {}

  return (
    <div>
      <PageHeader module="M5 · AI Call Logger (RFP I01)" title="AI Call Logger"
        subtitle="Record or upload the emergency call. AI transcribes it, drafts the incident and flags what the operator still needs to ask. The operator confirms; AI never delays taking the call." />
      <PageGuide id="CALL" />
      {run && <div className="mb-6"><PipelineTracker run={run} title={busy ? 'Working on the call — each step shown live' : 'How the call was processed'} compact={!busy && !!call} key={String(run.id) + String(busy)} /></div>}
      <div className="grid xl:grid-cols-2 gap-6">
        <Card title="1 · Capture the call">
          <div className="flex flex-wrap gap-2 mb-4">
            <button onClick={toggleRec} className={rec ? 'btn-primary animate-pulse' : 'btn-primary'} disabled={busy}>
              {rec ? <><Square size={16} />Stop & transcribe</> : <><Mic size={16} />Record call</>}
            </button>
            <label className="btn-ghost cursor-pointer"><Upload size={16} />Upload recording
              <input type="file" accept="audio/*" className="hidden" onChange={(e) => e.target.files?.[0] && sendAudio(e.target.files[0], e.target.files[0].name)} />
            </label>
            <input className="input !w-44" placeholder="Caller phone" value={phone} onChange={(e) => setPhone(e.target.value)} />
          </div>
          <div className="grid grid-cols-2 gap-2 mb-4">
            <div><label className="label">Caller’s language</label><select className="input" value={lang} onChange={(e) => setLang(e.target.value)}>{LANG_OPTS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>
            <div><label className="label">112 reference (if transferred from 112)</label><input className="input" placeholder="ERSS-GA-…" value={ref112} onChange={(e) => setRef112(e.target.value)} /></div>
          </div>
          <label className="label">Transcript (from speech-to-text, or typed by the operator)</label>
          <textarea className="input h-36" value={text} onChange={(e) => setText(e.target.value)} placeholder="Caller says…" />
          <div className="flex flex-wrap gap-2 mt-2">
            {SAMPLES.map((s, i) => <button key={i} className="chip bg-navy-50 text-navy-600 hover:bg-navy-100" onClick={() => setText(s)}>Sample {i + 1} · {SAMPLE_LANG[i]}</button>)}
          </div>
          <button className="btn-navy mt-4" disabled={!text || busy} onClick={analyseText}><Sparkles size={16} />{busy ? 'Analysing…' : 'Analyse with AI'}</button>
          {call && (call.language || x.language) && <div className="mt-3 text-xs"><span className="chip bg-navy-600 text-white">Caller’s language: {({ en: 'English', kok: 'Konkani', mr: 'Marathi', hi: 'Hindi', mixed: 'Mixed' } as any)[x.language || call.language] || x.language || call.language}</span>{call.ref_112 && <span className="chip bg-navy-50 text-navy-700 ml-1">112 ref {call.ref_112}</span>}</div>}
          {x.translation_en && <div className="mt-2 rounded-xl bg-coast-50 border border-coast-100 p-3 text-sm"><div className="label !mb-0">English translation (AI)</div>{x.translation_en}</div>}
          {call?.transcript && x.evidence && (
            <div className="mt-4">
              <div className="label">Where each detail came from (highlighted words)</div>
              <div className="text-sm leading-7 bg-cream rounded-xl border border-navy-100 p-3"><Highlight text={call.transcript} ev={x.evidence} /></div>
            </div>
          )}
          <div className="mt-4 space-y-2">
            <ErrorBox msg={err} />
            <AINote>
              <Sparkles size={14} className="mt-0.5 shrink-0" />
              <span>{detailed ? <>Speech-to-text: <b>{health.data?.ai.speech_to_text ? `OpenAI ${health.data.ai.stt_model}` : 'not configured'}</b> · Extraction: <b>{health.data?.ai.llm ? `OpenAI ${health.data.ai.fast_model}` : 'rule-based fallback (no AI key)'}</b>. Konkani, Marathi, Hindi and English calls supported; original audio and transcript are kept separately.</> : <>AI listens to the call and fills the form for you. You check it. Original recording is always kept.</>}</span>
            </AINote>
          </div>
        </Card>

        <Card title="2 · Confirm and log the incident">
          {!form ? <div className="text-sm text-navy-400 py-12 text-center">AI draft appears here after analysis.</div> : (
            <div className="space-y-3">
              {x.missing_details?.length > 0 && (
                <div className="rounded-xl bg-saffron-50 border border-saffron-200 px-3 py-2 text-sm">
                  <b className="text-saffron-700">Ask the caller:</b> {x.missing_details.join(' · ')}
                </div>
              )}
              <div className="text-xs text-navy-500">AI confidence {Math.round((x.confidence || 0) * 100)}% · {x.engine}{x.hazards?.length ? ` · Hazards: ${x.hazards.join(', ')}` : ''}</div>
              <div className="grid grid-cols-2 gap-3">
                <div><label className="label">Type</label><select className="input" value={form.incident_type} onChange={(e) => setForm({ ...form, incident_type: e.target.value })}>{types.data?.map((t) => <option key={t}>{t}</option>)}</select><Heard ev={x.evidence?.incident_type} /></div>
                <div><label className="label">Severity</label><select className="input" value={form.severity} onChange={(e) => setForm({ ...form, severity: e.target.value })}>{['low', 'medium', 'high', 'critical'].map((s) => <option key={s}>{s}</option>)}</select></div>
                <div className="col-span-2"><label className="label">Location (confirm with caller)</label><input className="input" value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} /><Heard ev={x.evidence?.location} /></div>
                <div><label className="label">Landmark</label><input className="input" value={form.landmark} onChange={(e) => setForm({ ...form, landmark: e.target.value })} /><Heard ev={x.evidence?.landmark} /></div>
                <div><label className="label">Responding station</label><select className="input" value={form.station_id} onChange={(e) => setForm({ ...form, station_id: e.target.value })}>{stations.data?.filter((s) => !s.is_hq).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select></div>
                <div><label className="label">Persons trapped</label><input className="input" type="number" value={form.persons_trapped} onChange={(e) => setForm({ ...form, persons_trapped: e.target.value })} /><Heard ev={x.evidence?.persons_trapped} /></div>
                <div><label className="label">Caller name</label><input className="input" value={form.caller_name} onChange={(e) => setForm({ ...form, caller_name: e.target.value })} /></div>
                <div className="col-span-2"><label className="label">Summary</label><textarea className="input h-20" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} /></div>
              </div>
              <button className="btn-primary w-full" disabled={busy || !form.location} onClick={create}>Confirm & create incident → dispatch</button>
            </div>
          )}
        </Card>
      </div>
      <Card title="Recent recorded calls" className="mt-6" pad={false}>
        <table className="w-full">
          <thead><tr><th className="th">#</th><th className="th">Time</th><th className="th">Transcript</th><th className="th">AI type</th><th className="th">Status</th><th className="th">Incident</th></tr></thead>
          <tbody>
            {recent.data?.map((c) => (
              <tr key={c.id}>
                <td className="td">{c.id}{c.mime && <FileAudio size={12} className="inline ml-1 text-navy-400" />}</td><td className="td whitespace-nowrap">{new Date(c.ts + 'Z').toLocaleTimeString('en-IN')}</td>
                <td className="td max-w-lg truncate">{c.transcript || '—'}</td><td className="td">{c.extracted?.incident_type || '—'}</td>
                <td className="td">{c.ai_status}</td><td className="td">{c.incident_id ? <a className="text-fire-700 font-semibold" href={`/incidents/${c.incident_id}`}>Open</a> : '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  )
}

function Heard({ ev }: { ev?: string }) {
  if (!ev) return null
  return <div className="text-[11px] text-coast-700 mt-0.5 truncate" title={ev}>Heard: “{ev}”</div>
}

function Highlight({ text, ev }: { text: string; ev: Record<string, string> }) {
  const marks = Object.entries(ev || {}).filter(([, v]) => v && text.toLowerCase().includes(String(v).toLowerCase()))
    .map(([k, v]) => ({ k, v: String(v), i: text.toLowerCase().indexOf(String(v).toLowerCase()) })).sort((a, b) => a.i - b.i)
  const out: any[] = []
  let pos = 0
  for (const m of marks) {
    if (m.i < pos) continue
    out.push(text.slice(pos, m.i))
    out.push(<mark key={m.k} className="bg-saffron-100 text-navy-900 rounded px-0.5" title={m.k.replace('_', ' ')}>{text.slice(m.i, m.i + m.v.length)}<sup className="text-[9px] text-saffron-700 ml-0.5">{m.k.replace('_', ' ')}</sup></mark>)
    pos = m.i + m.v.length
  }
  out.push(text.slice(pos))
  return <>{out}</>
}
