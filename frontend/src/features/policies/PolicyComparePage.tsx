import { useEffect, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { ArrowRight, BookOpenCheck, CalendarDays, FileText, GitCompareArrows, Sparkles } from 'lucide-react'
import { documentsApi, policiesApi, useMockApi } from '../../api'
import type { PolicyComparison } from '../../api/types'
import { Badge, Button, GlassCard, Input, Skeleton } from '../../components'
import './policy-compare.css'

function dateLabel(value: string) {
  const date = new Date(value.includes('T') ? value : `${value}T00:00:00`)
  return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat('en', { day: 'numeric', month: 'short', year: 'numeric' }).format(date)
}

function ImpactBadge({ level }: { level: PolicyComparison['changes'][number]['impact_level'] }) {
  return <Badge tone={level === 'high' ? 'red' : level === 'medium' ? 'amber' : 'emerald'}>{level} impact</Badge>
}

export default function PolicyComparePage() {
  const [oldId, setOldId] = useState('')
  const [newId, setNewId] = useState('')
  const [focusTopic, setFocusTopic] = useState('')
  const documents = useQuery({ queryKey: ['policy-documents'], queryFn: documentsApi.list })
  const compare = useMutation({ mutationFn: () => policiesApi.compare(oldId, newId, focusTopic.trim() || undefined) })

  useEffect(() => {
    if (!documents.data?.length || (oldId && newId)) return
    const attendance = documents.data.filter((document) => /attendance/i.test(document.name)).sort((a, b) => (a.issue_date || '').localeCompare(b.issue_date || ''))
    const oldDocument = attendance.find((document) => document.issue_date?.startsWith('2025')) || documents.data[0]
    const newDocument = attendance.find((document) => document.issue_date?.startsWith('2026')) || documents.data.find((document) => document.id !== oldDocument.id)
    if (oldDocument) setOldId(oldDocument.id)
    if (newDocument) setNewId(newDocument.id)
  }, [documents.data, oldId, newId])

  const oldDocument = documents.data?.find((document) => document.id === oldId)
  const newDocument = documents.data?.find((document) => document.id === newId)
  const result = compare.data
  return <main className="policy-compare-page container">
    <div className="policy-compare-intro"><div><span className="eyebrow"><span className="eyebrow__line" /> POLICY INTELLIGENCE</span><h1>Compare policy<br /><span>versions.</span></h1><p>See what changed between official documents and where each rule appears.</p></div><div className="compare-emblem"><GitCompareArrows size={23} /><span>VERSION<br />DIFF</span></div></div>
    <GlassCard className="policy-select-card"><div className="policy-select-card__heading"><span className="compare-step">01</span><div><h2>Choose two documents</h2><p>Compare an earlier version with a newer issue.</p></div>{useMockApi && <Badge tone="blue">SAMPLE DOCUMENTS</Badge>}</div>
      <div className="policy-select-grid"><label className="policy-select-field"><span><small>OLD VERSION</small><b><CalendarDays size={13} /> Earlier document</b></span><select value={oldId} onChange={(event) => { setOldId(event.target.value); compare.reset() }} disabled={documents.isPending}><option value="">Select a document…</option>{documents.data?.map((document) => <option value={document.id} key={document.id}>{document.name}{document.issue_date ? ` · ${dateLabel(document.issue_date)}` : ''}</option>)}</select>{oldDocument && <small className="selected-date">Issued {dateLabel(oldDocument.issue_date || '')}</small>}</label>
        <span className="compare-arrow"><ArrowRight size={17} /></span>
        <label className="policy-select-field"><span><small>NEW VERSION</small><b><CalendarDays size={13} /> Newer document</b></span><select value={newId} onChange={(event) => { setNewId(event.target.value); compare.reset() }} disabled={documents.isPending}><option value="">Select a document…</option>{documents.data?.map((document) => <option value={document.id} key={document.id}>{document.name}{document.issue_date ? ` · ${dateLabel(document.issue_date)}` : ''}</option>)}</select>{newDocument && <small className="selected-date">Issued {dateLabel(newDocument.issue_date || '')}</small>}</label>
      </div>
      <div className="policy-focus-row"><Input label="Focus topic (optional)" value={focusTopic} onChange={(event) => setFocusTopic(event.target.value)} placeholder="e.g., attendance requirement" leading={<FileText size={15} />} /><Button className="compare-submit" loading={compare.isPending} disabled={!oldId || !newId || oldId === newId || documents.isPending} icon={<GitCompareArrows size={15} />} onClick={() => compare.mutate()}>Compare policies</Button></div>
      {documents.isError && <p className="policy-inline-error">Could not load documents for comparison.</p>}{oldId && newId && oldId === newId && <p className="policy-inline-error">Choose two different document versions.</p>}
    </GlassCard>
    {compare.isPending && <GlassCard className="comparison-loading"><Skeleton lines={4} /></GlassCard>}
    {compare.isError && <GlassCard className="comparison-error"><span><FileText size={16} /> Comparison could not be generated.</span><small>Check that both documents are indexed and try again.</small><Button size="sm" variant="secondary" onClick={() => compare.mutate()}>Retry</Button></GlassCard>}
    {result && <ComparisonResult result={result} />}
    {!result && !compare.isPending && !compare.isError && <div className="compare-empty"><span><BookOpenCheck size={17} /></span><p>Choose two versions and CAMPUSIQ will prepare a clear, source-aware change summary.</p></div>}
  </main>
}

function ComparisonResult({ result }: { result: PolicyComparison }) {
  return <section className="comparison-result"><div className="comparison-result__heading"><div><span className="eyebrow"><span className="eyebrow__line" /> AI CHANGE SUMMARY</span><h2>What changed?</h2></div><Badge tone="orange"><Sparkles size={11} /> {result.changes.length} CHANGES FOUND</Badge></div>
    <GlassCard className="comparison-summary"><span className="summary-icon"><Sparkles size={16} /></span><div><span>SUMMARY</span><p>{result.summary}</p></div></GlassCard>
    <GlassCard className="comparison-table-card"><div className="comparison-doc-head"><div><small>OLD DOCUMENT</small><strong>{result.old_document.name}</strong><span>Issued {dateLabel(result.old_document.issue_date)}</span></div><ArrowRight size={16} /><div><small>NEW DOCUMENT</small><strong>{result.new_document.name}</strong><span>Issued {dateLabel(result.new_document.issue_date)}</span></div></div>
      <div className="comparison-table-scroll"><table className="comparison-table"><thead><tr><th>Parameter</th><th>Old rule</th><th>New rule</th><th>Impact</th><th>Page refs</th></tr></thead><tbody>{result.changes.map((change, index) => <tr key={`${change.parameter}-${index}`}><td><b>{change.parameter}</b></td><td>{change.old_rule}</td><td>{change.new_rule}</td><td><ImpactBadge level={change.impact_level} /></td><td><span className="page-ref">Old p. {change.old_page}</span><span className="page-ref">New p. {change.new_page}</span></td></tr>)}</tbody></table></div>
    </GlassCard><p className="comparison-footnote"><span className="status-dot" /> Page references point to the original documents. Confirm the full source passage before applying a changed rule.</p>
  </section>
}
