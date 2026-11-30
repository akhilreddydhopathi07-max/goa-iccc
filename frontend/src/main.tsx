import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import { Spinner } from './components/ui'
import './index.css'
import { AuthProvider, useAuth } from './lib/auth'
import { I18nProvider } from './lib/i18n'
import { ModeProvider } from './lib/mode'
import Help from './pages/Help'
import Admin from './pages/Admin'
import Assets from './pages/Assets'
import CallLogger from './pages/CallLogger'
import Console from './pages/Console'
import Dashboard from './pages/Dashboard'
import Field from './pages/Field'
import IncidentDetail from './pages/IncidentDetail'
import Incidents from './pages/Incidents'
import Login from './pages/Login'
import Noc from './pages/Noc'
import NocDetail from './pages/NocDetail'
import Personnel from './pages/Personnel'
import Records from './pages/Records'
import Risk from './pages/Risk'

function Home() {
  const { user } = useAuth()
  if (!user) return null
  // role home screens: each role opens its own queue (SME section 3)
  const home: Record<string, string> = { operator: '/console', noc_officer: '/noc', stores: '/assets?tab=readiness', hr: '/personnel', analyst: '/risk' }
  if (home[user.role]) return <Navigate to={home[user.role]} replace />
  if (user.modules.includes('M7')) return <Dashboard />
  const first: Record<string, string> = { M8: '/noc', M3: '/personnel', M4: '/assets', M6: '/field', M2: '/records', M1: '/admin', M9: '/risk', M5: '/incidents' }
  const m = user.modules.find((x) => first[x])
  return <Navigate to={m ? first[m] : '/login'} replace />
}

function Protected() {
  const { user, loading } = useAuth()
  if (loading) return <Spinner label="Starting Goa Agni Rakhonn…" />
  if (!user) return <Navigate to="/login" replace />
  if (user.role === 'firefighter') return <Field mobileOnly />
  return (
    <Layout>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/incidents" element={<Incidents />} />
        <Route path="/incidents/:id" element={<IncidentDetail />} />
        <Route path="/calls" element={<CallLogger />} />
        <Route path="/console" element={<Console />} />
        <Route path="/field" element={<Field />} />
        <Route path="/personnel" element={<Personnel />} />
        <Route path="/assets" element={<Assets />} />
        <Route path="/records" element={<Records />} />
        <Route path="/noc" element={<Noc />} />
        <Route path="/noc/:id" element={<NocDetail />} />
        <Route path="/risk" element={<Risk />} />
        <Route path="/admin" element={<Admin />} />
        <Route path="/help" element={<Help />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Layout>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <I18nProvider>
      <ModeProvider>
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/*" element={<Protected />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
      </ModeProvider>
    </I18nProvider>
  </StrictMode>,
)
