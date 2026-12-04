import { AlertTriangle, ArrowRight, FileText } from 'lucide-react'
import { Badge, GlassCard } from '../../components'
import type { ConflictNotice } from '../../api/types'

export function ConflictWarning({ conflict }: { conflict: ConflictNotice }) {
  return <GlassCard className="workspace-result-card conflict-warning">
    <div className="result-card-heading"><span className="result-icon result-icon--red"><AlertTriangle size={16} /></span><div><span className="result-eyebrow">CONFLICTING POLICY SOURCES</span><h3>Two sources need review</h3></div><Badge tone="red">CONFLICT</Badge></div>
    <p className="conflict-message">{conflict.message}</p>
    <div className="conflict-sources">{conflict.sources.map((source, index) => <div className="conflict-source" key={`${source.document_name}-${source.issue_date}`}><div className="conflict-source__head"><span className="conflict-source__index">0{index + 1}</span><FileText size={14} /><strong>{source.document_name}</strong><Badge tone={index === 0 ? 'amber' : 'red'}>Issued {source.issue_date}</Badge></div><p>“{source.excerpt}”</p><small>Page {source.page_number}</small></div>)}</div>
    <div className="resolution-note"><ArrowRight size={14} /><p>{conflict.resolution_note}</p></div>
  </GlassCard>
}
