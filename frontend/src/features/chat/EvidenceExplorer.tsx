import { useState } from 'react'
import { ChevronDown, ChevronUp, FileSearch, FileText } from 'lucide-react'
import { Badge, GlassCard } from '../../components'
import type { Citation } from '../../api/types'

export function EvidenceExplorer({ citations }: { citations: Citation[] }) {
  const [open, setOpen] = useState(false)
  if (!citations.length) return null
  return <GlassCard className="evidence-explorer">
    <button className="evidence-explorer__toggle" aria-expanded={open} onClick={() => setOpen((value) => !value)}><span className="result-icon result-icon--orange"><FileSearch size={16} /></span><span><strong>Evidence Explorer</strong><small>{citations.length} supporting {citations.length === 1 ? 'source' : 'sources'}</small></span><Badge tone="orange">{citations.length} SOURCES</Badge>{open ? <ChevronUp size={16} /> : <ChevronDown size={16} />}</button>
    {open && <div className="evidence-explorer__items">{citations.map((citation, index) => <article className="evidence-source" key={`${citation.document_id}-${index}`}>
      <div className="evidence-source__heading"><FileText size={15} /><strong>{citation.document_name}</strong><Badge tone={citation.is_superseded ? 'amber' : 'emerald'}>{citation.is_superseded ? 'SUPERSEDED' : 'CURRENT'}</Badge></div>
      <div className="evidence-source__meta"><span>PAGE <b>{citation.page_number}</b></span><span>ISSUED <b>{citation.issue_date}</b></span><span>EFFECTIVE <b>{citation.effective_date}</b></span><span>MATCH <b>{Math.round(citation.score * 100)}%</b></span></div>
      <blockquote>{citation.excerpt}</blockquote>
    </article>)}</div>}
  </GlassCard>
}
