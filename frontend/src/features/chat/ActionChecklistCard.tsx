import { useState } from 'react'
import { Badge, GlassCard } from '../../components'
import type { ActionPlan } from '../../api/types'
import { CalendarDays, Check, Circle, ClipboardList, FileText, Landmark } from 'lucide-react'

export function ActionChecklistCard({ plan }: { plan: ActionPlan }) {
  const [complete, setComplete] = useState<number[]>([])
  const toggle = (step: number) => setComplete((current) => current.includes(step) ? current.filter((item) => item !== step) : [...current, step])
  const eligibilityTone = plan.eligibility_status === 'eligible' ? 'emerald' : plan.eligibility_status === 'not_eligible' ? 'red' : 'amber'
  return <GlassCard className="workspace-result-card checklist-card">
    <div className="result-card-heading"><span className="result-icon result-icon--amber"><ClipboardList size={16} /></span><div><span className="result-eyebrow">CIRCULAR TO ACTION</span><h3>{plan.title}</h3></div><Badge tone={eligibilityTone}>{plan.eligibility_status.replace('_', ' ')}</Badge></div>
    <div className="plan-meta"><span><Landmark size={14} /> {plan.responsible_office}</span>{plan.deadline && <Badge tone="amber"><CalendarDays size={12} /> Due {plan.deadline}</Badge>}</div>
    <div className="checklist-items">{plan.steps.map((step) => {
      const checked = complete.includes(step.step_number)
      return <div className={`checklist-step ${checked ? 'checklist-step--done' : ''}`} key={step.step_number}>
        <button className="check-toggle" aria-label={`${checked ? 'Mark incomplete' : 'Complete'}: ${step.task}`} aria-pressed={checked} onClick={() => toggle(step.step_number)}>{checked ? <Check size={13} /> : <Circle size={15} />}</button>
        <div className="checklist-step__body"><div className="checklist-step__task"><span>{step.task}</span><small>p. {step.source_page}</small></div>
          {step.required_docs.length > 0 && <div className="document-tags">{step.required_docs.map((document) => <span className="document-tag" key={document}><FileText size={11} /> {document}</span>)}</div>}
        </div>
      </div>
    })}</div>
    {plan.missing_fields.length > 0 && <div className="eligibility-note"><span>ELIGIBILITY CHECK</span><p>Share these details to check your eligibility: {plan.missing_fields.join(', ')}.</p></div>}
  </GlassCard>
}
