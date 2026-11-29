import { ChevronDown, ChevronUp, HelpCircle } from 'lucide-react'
import { useState } from 'react'

/** V2: a short, plain-language guide at the top of every module. Remembers if the user closed it. */
export const GUIDES: Record<string, { what: string; steps: string[]; decides: string }> = {
  M7: { what: 'One live picture of Goa: active incidents, which stations are ready, and how quickly we respond.',
    steps: ['Look at the map: green stations are ready, amber are stretched, red have no appliance free.', 'Click an incident on the right to open it.', 'Scroll down to compare response times between stations.'],
    decides: 'This page only shows information. Officers take decisions in the Incidents, NOC and Risk pages.' },
  M5: { what: 'Every emergency, from the first phone call to the final report, in one shared record.',
    steps: ['Log a call (or record it in the AI Call Logger).', 'Dispatch the nearest free appliance.', 'Update the status as the crew moves: en route, on scene, under control, closed.', 'Fill in the outcome and validate the report.'],
    decides: 'The operator and Station Fire Officer decide. AI only drafts details from the call.' },
  CALL: { what: 'Turns an emergency call into a ready-to-check incident form, and shows which words of the caller each detail came from.',
    steps: ['Record the call, upload the recording, or type what the caller said.', 'Press "Analyse". Watch each step complete.', 'Check every field. Highlighted words show where it came from. Correct anything wrong.', 'Ask the caller anything listed under "Ask the caller", then confirm.'],
    decides: 'The operator decides. Nothing is dispatched until the operator confirms.' },
  M8: { what: 'Checks building plans for fire-safety problems before the officer reviews them. Applications come from Goa Online or can be uploaded by hand.',
    steps: ['Open an application, or press "New application (upload plans)" for one received at the counter or by email.', 'Run the AI check and watch each step. You can open any step to see what it found.', 'For every problem, press "Show on plan" to see exactly where it was read, then Accept, Ask to clarify, or Reject.', 'Preview the note and return it to the applicant / Goa Online.'],
    decides: 'The designated officer decides. The AI only recommends and never approves a building.' },
  M9: { what: 'Shows where fire risk is rising in the next 7 days, and why.',
    steps: ['Pick a day to see each station area coloured by risk.', 'Read the reason under each area.', 'Draft a warning for high-risk areas. A Director or zonal officer must approve it before it is sent.'],
    decides: 'Officers decide. Warnings cannot be sent without approval.' },
  M4: { what: 'Every appliance and item of equipment, whether it is free, in use or under repair, and which ones may break down soon.',
    steps: ['Check the fleet list and status.', 'Open "AI predictive maintenance" to see vehicles at risk and why.', 'Schedule or dismiss each alert. Close work orders when repaired.'],
    decides: 'The workshop officer decides. The AI never takes a vehicle off the road by itself.' },
  M3: { what: 'Who is on duty, on leave or under training at every station, linked to the HRMS.',
    steps: ['See crew strength on the duty board.', 'Change a person’s duty status.', 'Approve or reject leave.'], decides: 'HR and Station Fire Officers decide.' },
  M2: { what: 'Turns old paper registers and files into searchable records. AI reads the scan; a staff member checks it.',
    steps: ['Upload one or many scans.', 'Watch the reading steps.', 'Open each record, compare the fields with the original, correct, then Accept.'],
    decides: 'Staff verify every record before it is used.' },
  M1: { what: 'Users and access, links to other government systems, the AI register, the audit trail and service levels.',
    steps: ['Add users and set roles.', 'Open the AI register to see every AI run, step by step.', 'Check service levels and backups.'], decides: 'The system administrator.' },
  M6: { what: 'The crew’s phone app: acknowledge a dispatch, update status, send photos and notes, check appliances.',
    steps: ['Acknowledge the dispatch.', 'Tap the next status as you move.', 'Send photos and short updates.'], decides: 'The Officer-in-Charge on scene.' },
}

export default function PageGuide({ id }: { id: string }) {
  const g = GUIDES[id]
  const [open, setOpen] = useState(localStorage.getItem('gfs_guide_' + id) !== 'closed')
  if (!g) return null
  const toggle = () => { localStorage.setItem('gfs_guide_' + id, open ? 'closed' : 'open'); setOpen(!open) }
  return (
    <div className="rounded-2xl border border-coast-100 bg-coast-50/60 mb-6 no-print">
      <button onClick={toggle} className="w-full flex items-center gap-2 px-4 py-2.5 text-left">
        <HelpCircle size={16} className="text-coast-700" />
        <span className="text-sm font-semibold text-coast-700">How to use this page</span>
        <span className="text-xs text-navy-500 truncate flex-1">{!open && g.what}</span>
        {open ? <ChevronUp size={16} className="text-coast-700" /> : <ChevronDown size={16} className="text-coast-700" />}
      </button>
      {open && (
        <div className="px-4 pb-4 grid md:grid-cols-3 gap-4 text-sm">
          <div><div className="label">What this page does</div><p className="text-navy-700">{g.what}</p></div>
          <div><div className="label">What you do</div><ol className="list-decimal ml-4 space-y-0.5 text-navy-700">{g.steps.map((s) => <li key={s}>{s}</li>)}</ol></div>
          <div><div className="label">Who decides</div><p className="text-navy-700">{g.decides}</p></div>
        </div>
      )}
    </div>
  )
}
