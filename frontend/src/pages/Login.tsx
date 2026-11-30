import { Lock, ShieldCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Emblem } from '../components/Layout'
import { ErrorBox } from '../components/ui'
import { api } from '../lib/api'
import { useAuth } from '../lib/auth'
import { LANGS, useT, type Lang } from '../lib/i18n'

export default function Login() {
  const { setSession } = useAuth()
  const { t, lang, setLang } = useT()
  const nav = useNavigate()
  const [username, setU] = useState('director')
  const [password, setP] = useState('')
  const [mfa, setMfa] = useState<string | null>(null)
  const [code, setCode] = useState('')
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [demo, setDemo] = useState<any[]>([])
  const [status, setStatus] = useState<any>(null)
  useEffect(() => {
    api.get('/auth/demo-users').then(setDemo).catch(() => {})
    const poll = () => api.get('/status').then(setStatus).catch(() => {})
    poll()
    const id = setInterval(poll, 4000)
    return () => clearInterval(id)
  }, [])

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setErr(null)
    try {
      const r = mfa ? await api.post('/auth/mfa', { mfa_token: mfa, code }) : await api.post('/auth/login', { username, password })
      if (r.mfa_required) { setMfa(r.mfa_token); return }
      setSession(r.access_token, r.user)
      nav('/')
    } catch (e: any) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="min-h-screen grid lg:grid-cols-2">
      <div className="hidden lg:flex flex-col justify-between bg-gradient-to-br from-fire-700 via-fire-600 to-saffron-500 text-white p-12 relative overflow-hidden">
        <div className="absolute -right-24 -bottom-24 h-96 w-96 rounded-full bg-white/10" />
        <div className="absolute right-16 top-1/3 h-40 w-40 rounded-full bg-coast-500/25" />
        <div className="flex items-center gap-3 relative">
          <div className="bg-white rounded-2xl p-2"><Emblem size={48} /></div>
          <div>
            <div className="text-2xl font-extrabold">{t('app_title')}</div>
            <div className="text-sm text-white/80">{t('app_sub')}</div>
          </div>
        </div>
        <div className="relative">
          <h1 className="text-4xl font-extrabold leading-tight text-white">One platform for every call, crew, appliance and fire-safety decision in Goa.</h1>
          <div className="grid grid-cols-3 gap-3 mt-8 text-sm">
            {[['16', 'fire stations'], ['3', 'zones'], ['9', 'integrated modules']].map(([n, l]) => (
              <div key={l} className="bg-white/15 rounded-2xl p-4"><div className="text-3xl font-extrabold">{n}</div><div className="text-white/80">{l}</div></div>
            ))}
          </div>
        </div>
        <div className="text-xs text-white/70 relative">Directorate of Fire & Emergency Services, St. Inez, Panaji · Courage · Honour · Sacrifice</div>
      </div>
      <div className="flex items-center justify-center p-6 bg-cream">
        <div className="w-full max-w-md">
          <div className="flex justify-end mb-6">
            <select value={lang} onChange={(e) => setLang(e.target.value as Lang)} className="input !w-auto text-xs">
              {LANGS.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
            </select>
          </div>
          <div className="lg:hidden flex items-center gap-3 mb-6"><Emblem /><div><div className="font-extrabold text-fire-700 text-xl">{t('app_title')}</div><div className="text-xs text-navy-500">{t('app_sub')}</div></div></div>
          <h2 className="text-2xl font-extrabold">{t('sign_in')}</h2>
          <p className="text-sm text-navy-500 mb-6">{t('dept')}</p>
          <form onSubmit={submit} className="card p-6 space-y-4">
            {!mfa ? (
              <>
                <div><label className="label">{t('username')}</label><input className="input" value={username} onChange={(e) => setU(e.target.value)} autoFocus /></div>
                <div><label className="label">{t('password')}</label><input className="input" type="password" value={password} onChange={(e) => setP(e.target.value)} /></div>
              </>
            ) : (
              <div>
                <label className="label flex items-center gap-1"><ShieldCheck size={14} /> Authenticator code</label>
                <input className="input text-center tracking-[0.5em] text-lg" maxLength={6} value={code} onChange={(e) => setCode(e.target.value)} autoFocus />
              </div>
            )}
            <ErrorBox msg={err} />
            <button className="btn-primary w-full" disabled={busy}><Lock size={16} />{mfa ? 'Verify' : t('sign_in')}</button>
          </form>
          {status && !status.ready && <div className="mt-4 text-xs text-saffron-700 bg-saffron-50 rounded-xl px-3 py-2">System starting: {status.message}…</div>}
          {demo.length > 0 && (
            <div className="mt-6">
              <div className="label">Demo accounts (password Goa@2026)</div>
              <div className="flex flex-wrap gap-1.5">
                {demo.map((d) => (
                  <button key={d.username} type="button" onClick={() => { setU(d.username); setP('Goa@2026') }}
                    className="chip bg-white border border-navy-200 text-navy-600 hover:border-fire-300 hover:text-fire-700" title={d.full_name}>
                    {d.role_name}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
