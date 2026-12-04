import { useState } from 'react'
import { Clipboard, ClipboardCheck, Mail } from 'lucide-react'
import { Badge, Button, GlassCard, useToast } from '../../components'
import type { EscalationDraft } from '../../api/types'

export function EscalationCard({ escalation }: { escalation: EscalationDraft }) {
  const [copied, setCopied] = useState(false)
  const { notify } = useToast()
  const copyDraft = async () => {
    try {
      await navigator.clipboard.writeText(`To: ${escalation.target_office}\nSubject: ${escalation.draft_subject}\n\n${escalation.draft_body}`)
      setCopied(true)
      notify('Draft copied to clipboard.', 'success')
    } catch {
      notify('Clipboard access is unavailable in this browser.', 'error')
    }
  }
  return <GlassCard className="workspace-result-card escalation-card">
    <div className="result-card-heading"><span className="result-icon result-icon--blue"><Mail size={16} /></span><div><span className="result-eyebrow">NO CONFIRMED SOURCE</span><h3>Escalate to Department</h3></div><Badge tone="blue">SUGGESTED DRAFT</Badge></div>
    <p className="escalation-reason">{escalation.reason}</p>
    <div className="draft-fields"><div><span>TO</span><strong>{escalation.target_office}</strong></div><div><span>SUBJECT</span><strong>{escalation.draft_subject}</strong></div><div className="draft-fields__body"><span>MESSAGE</span><p>{escalation.draft_body}</p></div></div>
    <div className="escalation-card__bottom"><small>Review this draft and add any details before sending.</small><Button size="sm" variant="secondary" icon={copied ? <ClipboardCheck size={14} /> : <Clipboard size={14} />} onClick={copyDraft}>{copied ? 'Copied' : 'Copy draft'}</Button></div>
  </GlassCard>
}
