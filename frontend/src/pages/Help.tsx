import { BookOpen, Download } from 'lucide-react'
import { GUIDES } from '../components/PageGuide'
import { Card, PageHeader } from '../components/ui'

const GLOSSARY: [string, string][] = [
  ['NOC', 'No Objection Certificate. Permission from the Fire Service that a building or business meets fire-safety requirements.'],
  ['Goa Online', 'The state single-window portal where citizens apply for Fire NOCs. Goa Agni Rakhonn receives applications from it and sends the review back.'],
  ['Staff upload (NOC)', 'Plans uploaded by authorised staff when Goa Online cannot be used, or for a revision. A controlled fallback agreed with DFES — not a replacement for the portal. The reason is recorded.'],
  ['Building type verification', 'The officer confirms the building use, any mixed use, height, floors and basements before review. A correction needs a reason; the original values are kept.'],
  ['Needs information', 'The AI result when key drawings, readable evidence or matching building details are missing. It is never shown as a clean pass.'],
  ['Plan version', 'Each set of plans uploaded for the same application. Revisions are added as v2, v3…; earlier versions and their reviews stay on the application.'],
  ['Carried kit', 'The equipment an appliance must carry (indicative list per appliance type). A vehicle can be available while an essential item is missing or under repair — this shows as a kit shortage.'],
  ['Transfer (equipment)', 'Moving an item between vehicles, a station store or the workshop. Source, destination, date, reason and person are recorded; the item keeps its own ID and maintenance history.'],
  ['Station alert states', 'Sent → Acknowledged → En route → On scene. A unit with no acknowledgement after 60 seconds is flagged “No reply”.'],
  ['Radio update', 'A unit status recorded by the operator from a radio or phone message, used when the app or network is down.'],
  ['112 reference', 'The ERSS-112 reference number of a call transferred from 112, carried into the incident (sample numbers in the demo).'],
  ['Response time / Fire-control time / Casualty-free rate', 'The three KPIs named in the RFP. Their exact formulas are printed under each value on the Command Dashboard.'],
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
const NAMES: Record<string, string> = { CONSOLE: 'Watch Room Console', M7: 'Command Dashboard', M5: 'Incidents', CALL: 'AI Call Logger', M8: 'AI Fire NOC', M9: 'Fire Risk Prediction', M4: 'Fleet & Assets', M3: 'Personnel', M2: 'Records & DMS', M1: 'Platform & Governance', M6: 'Field App' }

export default function Help() {
  return (
    <div>
      <PageHeader module="V2 · Help" title="Help & glossary" subtitle="Plain-language guide to every page and every term used in Goa Agni Rakhonn." />
      <div className="card p-4 mb-6 flex flex-wrap items-center gap-3 border-l-4 border-l-fire-500">
        <div className="flex-1 min-w-64"><b>Demo pack (Version 2.1, after SME review)</b><div className="text-sm text-navy-500">Updated SME review with the V2 response for every item, a step-by-step demo script, and the test files: building drawings for the NOC upload, call recordings in four languages, incident video and photo, and record scans.</div></div>
        <a className="btn-primary" href="/downloads/Goa_Agni_Rakhonn_V2_Demo_Pack.zip" download><Download size={16} />Download demo pack (ZIP)</a>
      </div>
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
