import { BookOpen } from 'lucide-react'
import { GUIDES } from '../components/PageGuide'
import { Card, PageHeader } from '../components/ui'

const GLOSSARY: [string, string][] = [
  ['NOC', 'No Objection Certificate. Permission from the Fire Service that a building or business meets fire-safety requirements.'],
  ['Goa Online', 'The state single-window portal where citizens apply for Fire NOCs. Goa ICCC receives applications from it and sends the review back.'],
  ['Manual application', 'An NOC application received at the counter, by post or by email, entered into Goa ICCC by an officer with its plans uploaded by hand.'],
  ['Level I – IV', 'Size of an incident. I: one appliance. II: two or three. III: more than three. IV: state-level disaster.'],
  ['Appliance', 'A fire service vehicle such as a water tender, fire tender or rescue tender.'],
  ['AI step tracker', 'The list of steps shown whenever AI works on something. Each step shows what it does, when it ran, how long it took and what it found.'],
  ['Evidence', 'The exact words or place on a drawing or in a call that a value was taken from. Click "Show on plan" to see it.'],
  ['Not assessable', 'The drawing does not show this clearly enough to check. It is not a failure; ask the applicant or check during inspection.'],
  ['Blocker (high severity)', 'A serious problem. While it remains, the AI will not recommend the plan.'],
  ['Risk level', 'How likely fires are in a station area on a given day compared with other days: very low, low, moderate, high, very high.'],
  ['Predictive maintenance', 'Using a vehicle’s past repairs, age and use to warn when it may break down soon, so it can be serviced first.'],
  ['AI register', 'A permanent list of every AI run: who started it, which model, every step, and the result. Found under Platform & Governance.'],
  ['Simple / Detailed view', 'The switch at the top of every page. Simple shows plain language and essentials. Detailed adds technical information such as model names and test scores.'],
  ['SDC', 'Goa State Data Centre, where the production system will be hosted.'],
  ['HRMS', 'The government Human Resource Management System that holds official staff records.'],
  ['IMD', 'India Meteorological Department. Source of weather data for fire-risk prediction.'],
]
const NAMES: Record<string, string> = { M7: 'Command Dashboard', M5: 'Incidents', CALL: 'AI Call Logger', M8: 'AI Fire NOC', M9: 'Fire Risk Prediction', M4: 'Fleet & Assets', M3: 'Personnel', M2: 'Records & DMS', M1: 'Platform & Governance', M6: 'Field App' }

export default function Help() {
  return (
    <div>
      <PageHeader module="V2 · Help" title="Help & glossary" subtitle="Plain-language guide to every page and every term used in Goa ICCC." />
      <div className="grid xl:grid-cols-2 gap-6">
        <Card title={<span className="flex items-center gap-2"><BookOpen size={16} />Every page in one minute</span>}>
          {Object.entries(GUIDES).map(([k, g]) => (
            <div key={k} className="py-3 border-b border-navy-50 last:border-0">
              <div className="font-semibold text-sm">{NAMES[k]}</div>
              <div className="text-sm text-navy-600">{g.what}</div>
              <div className="text-xs text-navy-400 mt-1">Who decides: {g.decides}</div>
            </div>
          ))}
        </Card>
        <Card title="Glossary">
          {GLOSSARY.map(([t, d]) => (
            <div key={t} className="py-2 border-b border-navy-50 last:border-0"><div className="font-semibold text-sm">{t}</div><div className="text-sm text-navy-600">{d}</div></div>
          ))}
        </Card>
      </div>
    </div>
  )
}
