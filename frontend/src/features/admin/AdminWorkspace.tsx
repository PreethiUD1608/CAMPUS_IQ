import { useRef, useState, type ChangeEvent, type DragEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { Activity, AlertCircle, ArrowDownToLine, ArrowLeft, BookOpen, CalendarClock, Check, ChevronRight, CircleHelp, Clock3, FileText, FileUp, FolderOpen, LayoutDashboard, Menu, Settings2, ShieldCheck, Trash2, UploadCloud, Users, X } from 'lucide-react'
import { deadlinesApi, documentsApi, statsApi, useMockApi } from '../../api'
import type { Deadline, DocumentRecord } from '../../api/types'
import { Badge, Button, GlassCard, Input, Modal, Skeleton, Spinner, useToast } from '../../components'
import './admin-workspace.css'

type AdminTab = 'overview' | 'documents' | 'deadlines' | 'preferences'
const tabs: { id: AdminTab; label: string; icon: typeof LayoutDashboard }[] = [
  { id: 'overview', label: 'Overview & gaps', icon: LayoutDashboard },
  { id: 'documents', label: 'Documents', icon: FolderOpen },
  { id: 'deadlines', label: 'Deadlines', icon: Clock3 },
  { id: 'preferences', label: 'Preferences', icon: Settings2 },
]

function formatDate(value: string | null) {
  if (!value) return '—'
  const date = new Date(value.includes('T') ? value : `${value}T00:00:00`)
  return Number.isNaN(date.getTime()) ? '—' : new Intl.DateTimeFormat('en', { day: 'numeric', month: 'short', year: 'numeric' }).format(date)
}

function DocumentStatus({ status }: { status: string }) {
  if (status === 'processing' || status === 'queued') return <Badge tone="amber"><span className="status-dot" /> Processing</Badge>
  if (status === 'indexed' || status === 'published') return <Badge tone="emerald"><span className="status-dot" /> Indexed</Badge>
  if (status === 'failed' || status === 'error') return <Badge tone="red"><span className="status-dot" /> Failed</Badge>
  return <Badge>{status}</Badge>
}

function AdminSidebar({ active, onSelect, open, onClose }: { active: AdminTab; onSelect: (tab: AdminTab) => void; open: boolean; onClose: () => void }) {
  return <>
    {open && <button className="admin-drawer-scrim" aria-label="Close admin navigation" onClick={onClose} />}
    <aside className={`admin-sidebar ${open ? 'admin-sidebar--open' : ''}`}>
      <div className="admin-sidebar__brand"><span className="admin-brand-mark"><BookOpen size={16} /></span><div><b>CampusIQ</b><small>KNOWLEDGE ADMIN</small></div><button className="admin-drawer-close" aria-label="Close navigation" onClick={onClose}><X size={17} /></button></div>
      <div className="admin-profile"><span className="admin-profile__avatar"><ShieldCheck size={15} /></span><div><b>Campus administrator</b><small>Knowledge operations</small></div><Badge tone="blue">ADMIN</Badge></div>
      <span className="admin-nav-label">WORKSPACE</span>
      <nav className="admin-nav" aria-label="Admin tabs">{tabs.map(({ id, label, icon: Icon }) => <button key={id} className={active === id ? 'admin-nav__item admin-nav__item--active' : 'admin-nav__item'} onClick={() => { onSelect(id); onClose() }}><Icon size={15} /><span>{label}</span><ChevronRight size={13} /></button>)}</nav>
      <div className="admin-sidebar__bottom"><div className="admin-online"><span className="status-dot" /> Connected to campus knowledge</div><Link to="/"><ArrowLeft size={13} /> Return to CAMPUSIQ</Link></div>
    </aside>
  </>
}

function AdminOverview() {
  const overview = useQuery({ queryKey: ['stats'], queryFn: statsApi.get })
  const gaps = [...(overview.data?.knowledge_gaps || [])].sort((a, b) => b.questions - a.questions)
  const metrics = [
    { label: 'Indexed documents', value: overview.data?.stats.documents_indexed, icon: FileText, tone: 'orange' },
    { label: 'Knowledge chunks', value: overview.data?.stats.chunks, icon: BookOpen, tone: 'blue' },
    { label: 'Student questions', value: overview.data?.stats.questions_asked, icon: Users, tone: 'amber' },
    { label: 'Published deadlines', value: overview.data?.stats.deadlines_published, icon: Clock3, tone: 'emerald' },
  ] as const
  return <div className="admin-content">
    <div className="admin-page-heading"><div><span className="admin-eyebrow">CAMPUS KNOWLEDGE · OVERVIEW</span><h1>Knowledge, at a glance.</h1><p>See what students are asking and where official guidance can improve.</p></div>{useMockApi && <Badge tone="blue">SAMPLE DATA</Badge>}</div>
    <div className="admin-metric-grid">{metrics.map(({ label, value, icon: Icon, tone }) => <GlassCard className="admin-metric-card" key={label}><span className={`admin-metric-icon admin-metric-icon--${tone}`}><Icon size={16} /></span><small>{label}</small>{overview.isPending ? <Skeleton className="admin-metric-skeleton" /> : <strong>{value?.toLocaleString() ?? '—'}</strong>}</GlassCard>)}</div>
    <div className="admin-overview-grid"><GlassCard className="admin-panel top-topics-panel"><div className="admin-panel-heading"><div><span className="admin-eyebrow"><Activity size={12} /> STUDENT QUERY SIGNALS</span><h2>Top query topics</h2><p>Topics with the highest student question volume.</p></div><Badge tone="orange">TOP {Math.min(gaps.length, 5)}</Badge></div>
      {overview.isPending ? <Skeleton lines={4} /> : gaps.length ? <div className="topic-list">{gaps.slice(0, 5).map((gap, index) => <div className="topic-row" key={gap.topic}><span className="topic-rank">0{index + 1}</span><div className="topic-row__copy"><b>{gap.topic}</b><small>{gap.department}</small><span className="topic-bar"><i style={{ width: `${Math.max(13, gap.questions / Math.max(gaps[0].questions, 1) * 100)}%` }} /></span></div><strong>{gap.questions}<small>queries</small></strong></div>)}</div> : <div className="admin-empty"><CircleHelp size={18} /><span>No query topic details were returned by the available stats response.</span></div>}
    </GlassCard>
      <GlassCard className="admin-panel overview-note"><span className="overview-note__icon"><AlertCircle size={16} /></span><span className="admin-eyebrow">KNOWLEDGE COVERAGE</span><h2>{gaps.filter((gap) => gap.unanswered > 0).length} topics need attention</h2><p>Review unanswered questions with the departments that own each policy. Recommended circulars are listed below.</p><div className="overview-note__footer"><span><span className="status-dot" /> Live from campus stats</span><span>{useMockApi ? 'DEMO' : 'API'}</span></div></GlassCard>
    </div>
    <GlassCard className="admin-panel knowledge-report"><div className="admin-panel-heading"><div><span className="admin-eyebrow"><CircleHelp size={12} /> KNOWLEDGE GAP REPORT</span><h2>Guidance students are missing</h2><p>Use repeated unanswered questions to plan future campus circulars.</p></div><Button size="sm" variant="secondary" icon={<ArrowDownToLine size={13} />} onClick={() => downloadGapReport(gaps)}>Export report</Button></div>
      <div className="admin-table-scroll"><table className="admin-table"><thead><tr><th>Unanswered topic</th><th>Query count</th><th>Unanswered</th><th>Recommended circular to publish</th><th>Signal</th></tr></thead><tbody>{overview.isPending ? <tr><td colSpan={5}>Loading knowledge gap data…</td></tr> : gaps.length ? gaps.map((gap) => <tr key={gap.topic}><td><b>{gap.topic}</b><small>{gap.department}</small></td><td>{gap.questions}</td><td><span className="unanswered-count">{gap.unanswered}</span></td><td>{gap.recommended_circular}</td><td><Badge tone={gap.unanswered >= 20 ? 'red' : 'amber'}>{gap.signal}</Badge></td></tr>) : <tr><td className="admin-table__empty" colSpan={5}>No knowledge gap report fields are available in the current stats response.</td></tr>}</tbody></table></div>
    </GlassCard>
  </div>
}

function downloadGapReport(gaps: { topic: string; questions: number; unanswered: number; department: string; signal: string; recommended_circular: string }[]) {
  if (!gaps.length) return
  const header = ['Topic', 'Queries', 'Unanswered', 'Department', 'Signal', 'Recommended circular']
  const rows = gaps.map((gap) => [gap.topic, gap.questions, gap.unanswered, gap.department, gap.signal, gap.recommended_circular])
  const csv = [header, ...rows].map((row) => row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(',')).join('\n')
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  link.download = 'campusiq-knowledge-gap-report.csv'
  link.click()
  URL.revokeObjectURL(link.href)
}

function DocumentsTab() {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  const [deleteTarget, setDeleteTarget] = useState<DocumentRecord | null>(null)
  const documents = useQuery({ queryKey: ['admin-documents'], queryFn: documentsApi.list, refetchInterval: (query) => query.state.data?.some((document) => document.status === 'processing' || document.status === 'queued') ? 3000 : false })
  const upload = useMutation({ mutationFn: documentsApi.upload, onSuccess: (result) => { void queryClient.invalidateQueries({ queryKey: ['admin-documents'] }); notify(`${result.name} added to the processing queue.`, 'success') }, onError: (error: unknown) => { const status = typeof error === 'object' && error && 'response' in error ? (error as { response?: { status?: number } }).response?.status : undefined; notify(status === 409 ? 'This document already exists (duplicate SHA-256).' : 'The document could not be uploaded.', 'error') } })
  const remove = useMutation({ mutationFn: documentsApi.remove, onSuccess: () => { void queryClient.invalidateQueries({ queryKey: ['admin-documents'] }); setDeleteTarget(null); notify('Document removed.', 'success') }, onError: () => notify('The document could not be deleted.', 'error') })
  const addFiles = (files: FileList | File[]) => {
    const file = Array.from(files)[0]
    if (!file) return
    if (!/\.(pdf|docx)$/i.test(file.name)) { notify('Choose a PDF or DOCX file.', 'error'); return }
    upload.mutate(file)
  }
  const onDrop = (event: DragEvent<HTMLDivElement>) => { event.preventDefault(); setDragging(false); addFiles(event.dataTransfer.files) }
  return <div className="admin-content">
    <div className="admin-page-heading"><div><span className="admin-eyebrow">KNOWLEDGE BASE · DOCUMENTS</span><h1>Manage campus sources.</h1><p>Upload official material and follow it through indexing.</p></div><Badge tone="orange">{documents.data?.length ?? 0} DOCUMENTS</Badge></div>
    <div className={`document-dropzone ${dragging ? 'document-dropzone--active' : ''}`} onDragOver={(event) => { event.preventDefault(); setDragging(true) }} onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget as Node)) setDragging(false) }} onDrop={onDrop}>
      <input ref={inputRef} className="visually-hidden" type="file" accept=".pdf,.docx,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document" onChange={(event: ChangeEvent<HTMLInputElement>) => { if (event.target.files) addFiles(event.target.files); event.target.value = '' }} />
      <span className="upload-cloud"><UploadCloud size={20} /></span><div><strong>Drop a PDF or DOCX to upload</strong><small>Documents will be indexed for CAMPUSIQ search and answers.</small></div><Button variant="secondary" size="sm" onClick={() => inputRef.current?.click()} loading={upload.isPending} icon={<FileUp size={14} />}>Choose file</Button>
    </div>
    {upload.isPending && <div className="upload-queue"><Spinner size={14} /> Uploading document…</div>}
    <GlassCard className="admin-panel documents-panel"><div className="admin-panel-heading"><div><span className="admin-eyebrow"><FolderOpen size={12} /> DOCUMENT LIBRARY</span><h2>Indexed and incoming documents</h2></div><span className="poll-indicator"><span className="status-dot" /> Refreshes every 3s while processing</span></div>
      <div className="admin-table-scroll"><table className="admin-table documents-table"><thead><tr><th>Document</th><th>Status</th><th>Issue / effective date</th><th>Coverage</th><th></th></tr></thead><tbody>{documents.isPending ? <tr><td colSpan={5}>Loading documents…</td></tr> : documents.data?.map((document) => <tr key={document.id}><td><div className="document-name"><span className="document-file-icon"><FileText size={15} /></span><div><b>{document.name}</b><small>{document.type} · {document.page_count ?? '—'} pages · Added {formatDate(document.created_at)}</small>{document.error && <small className="document-error">{document.error}</small>}</div></div></td><td><DocumentStatus status={document.status} /></td><td><div className="document-dates"><span><small>ISSUED</small>{formatDate(document.issue_date)}</span><span><small>EFFECTIVE</small>{formatDate(document.effective_date)}</span></div></td><td><span className="document-chunks">{document.chunk_count ?? '—'} chunks</span>{document.supersedes_doc && <Badge tone="amber" className="superseded-tag">Supersedes prior</Badge>}</td><td><button className="admin-icon-button admin-icon-button--delete" aria-label={`Delete ${document.name}`} onClick={() => setDeleteTarget(document)}><Trash2 size={14} /></button></td></tr>)}</tbody></table></div>
      {documents.isError && <div className="admin-inline-error">Could not load documents. Refresh and try again.</div>}
    </GlassCard>
    <Modal open={Boolean(deleteTarget)} onClose={() => setDeleteTarget(null)} title="Delete this document?" footer={<><Button variant="ghost" onClick={() => setDeleteTarget(null)}>Cancel</Button><Button variant="danger" loading={remove.isPending} icon={<Trash2 size={14} />} onClick={() => deleteTarget && remove.mutate(deleteTarget.id)}>Delete document</Button></>}><p className="admin-modal-copy">This removes <b>{deleteTarget?.name}</b> from the knowledge library.</p></Modal>
  </div>
}

function DeadlinesTab() {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  const pending = useQuery({ queryKey: ['admin-pending-deadlines'], queryFn: deadlinesApi.pending })
  const published = useQuery({ queryKey: ['admin-published-deadlines'], queryFn: deadlinesApi.list })
  const [editing, setEditing] = useState<string | null>(null)
  const [form, setForm] = useState({ event: '', deadline_date: '', description: '' })
  const [deleteTarget, setDeleteTarget] = useState<Deadline | null>(null)
  const invalidate = () => { void queryClient.invalidateQueries({ queryKey: ['admin-pending-deadlines'] }); void queryClient.invalidateQueries({ queryKey: ['admin-published-deadlines'] }); void queryClient.invalidateQueries({ queryKey: ['deadlines'] }); void queryClient.invalidateQueries({ queryKey: ['stats'] }) }
  const update = useMutation({ mutationFn: ({ id, values }: { id: string; values: typeof form }) => deadlinesApi.update(id, values), onSuccess: () => { invalidate(); setEditing(null); notify('Draft deadline updated.', 'success') }, onError: () => notify('Could not save deadline changes.', 'error') })
  const publish = useMutation({ mutationFn: deadlinesApi.publish, onSuccess: () => { invalidate(); notify('Deadline published.', 'success') }, onError: () => notify('Could not publish this deadline.', 'error') })
  const remove = useMutation({ mutationFn: deadlinesApi.remove, onSuccess: () => { invalidate(); setDeleteTarget(null); notify('Deadline deleted.', 'success') }, onError: () => notify('Could not delete this deadline.', 'error') })
  const beginEdit = (deadline: Deadline) => { setEditing(deadline.id); setForm({ event: deadline.event, deadline_date: deadline.deadline_date, description: deadline.description }) }
  const publishedRows = (published.data || []).filter((deadline) => deadline.status === 'published').sort((a, b) => a.deadline_date.localeCompare(b.deadline_date))
  return <div className="admin-content">
    <div className="admin-page-heading"><div><span className="admin-eyebrow">CAMPUS CALENDAR · DEADLINES</span><h1>Keep important dates clear.</h1><p>Review draft dates, then publish confirmed deadlines for campus users.</p></div>{useMockApi && <Badge tone="blue">SAMPLE DATA</Badge>}</div>
    <GlassCard className="admin-panel deadlines-panel"><div className="admin-panel-heading"><div><span className="admin-eyebrow"><Clock3 size={12} /> NEEDS REVIEW</span><h2>Pending deadline drafts</h2><p>Make edits inline before publishing.</p></div><Badge tone="amber">{pending.data?.length ?? 0} DRAFTS</Badge></div>
      <div className="deadline-draft-list">{pending.isPending ? <Skeleton lines={3} /> : pending.data?.length ? pending.data.map((deadline) => <div className="deadline-draft-row" key={deadline.id}>{editing === deadline.id ? <div className="deadline-edit-grid"><Input aria-label="Deadline event" value={form.event} onChange={(event) => setForm({ ...form, event: event.target.value })} /><Input aria-label="Deadline date" type="date" value={form.deadline_date} onChange={(event) => setForm({ ...form, deadline_date: event.target.value })} /><Input aria-label="Deadline description" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} /><div className="deadline-row-actions"><Button size="sm" onClick={() => update.mutate({ id: deadline.id, values: form })} loading={update.isPending} icon={<Check size={13} />}>Save</Button><Button size="sm" variant="ghost" onClick={() => setEditing(null)}>Cancel</Button></div></div> : <><div className="deadline-draft-main"><span className="deadline-draft-date">{formatDate(deadline.deadline_date)}</span><div><b>{deadline.event}</b><small>{deadline.description}</small></div><Badge tone="amber">DRAFT</Badge></div><div className="deadline-row-actions"><Button size="sm" variant="secondary" onClick={() => beginEdit(deadline)}>Edit</Button><Button size="sm" onClick={() => publish.mutate(deadline.id)} loading={publish.isPending} icon={<Check size={13} />}>Publish</Button><button className="admin-icon-button admin-icon-button--delete" aria-label={`Delete ${deadline.event}`} onClick={() => setDeleteTarget(deadline)}><Trash2 size={14} /></button></div></>}</div>) : <div className="admin-empty"><Check size={16} /> There are no draft deadlines awaiting review.</div>}</div>
    </GlassCard>
    <GlassCard className="admin-panel published-panel"><div className="admin-panel-heading"><div><span className="admin-eyebrow"><CalendarClock size={12} /> CAMPUS DATES</span><h2>Published deadlines</h2><p>Visible to students, faculty, and staff.</p></div><Badge tone="emerald">{publishedRows.length} PUBLISHED</Badge></div><div className="published-deadline-list">{published.isPending ? <Skeleton lines={2} /> : publishedRows.length ? publishedRows.map((deadline) => <div className="published-deadline-row" key={deadline.id}><span className="published-deadline-icon"><CalendarClock size={15} /></span><div><b>{deadline.event}</b><small>{deadline.description}</small></div><strong>{formatDate(deadline.deadline_date)}</strong><button className="admin-icon-button admin-icon-button--delete" aria-label={`Delete ${deadline.event}`} onClick={() => setDeleteTarget(deadline)}><Trash2 size={14} /></button></div>) : <div className="admin-empty">No deadlines have been published yet.</div>}</div></GlassCard>
    <Modal open={Boolean(deleteTarget)} onClose={() => setDeleteTarget(null)} title="Delete this deadline?" footer={<><Button variant="ghost" onClick={() => setDeleteTarget(null)}>Cancel</Button><Button variant="danger" loading={remove.isPending} icon={<Trash2 size={14} />} onClick={() => deleteTarget && remove.mutate(deleteTarget.id)}>Delete deadline</Button></>}><p className="admin-modal-copy">Remove <b>{deleteTarget?.event}</b> from the campus calendar?</p></Modal>
  </div>
}

function PreferencesTab() {
  const [preferences, setPreferences] = useState({ processingAlerts: true, gapSignals: true, weeklyDigest: false })
  return <div className="admin-content"><div className="admin-page-heading"><div><span className="admin-eyebrow">WORKSPACE · PREFERENCES</span><h1>Set up your admin view.</h1><p>These controls are local to this browser in the current frontend build.</p></div><Badge tone="blue">LOCAL ONLY</Badge></div><GlassCard className="admin-panel preferences-panel"><h2>Workspace notifications</h2>{([['processingAlerts', 'Document processing updates', 'Show status updates as uploads finish indexing.'], ['gapSignals', 'Knowledge gap signals', 'Highlight topics with repeated unanswered questions.'], ['weeklyDigest', 'Weekly knowledge digest', 'Prepare a weekly summary for your admin workspace.']] as const).map(([key, title, description]) => <label className="preference-row" key={key}><span><b>{title}</b><small>{description}</small></span><input type="checkbox" checked={preferences[key]} onChange={(event) => setPreferences({ ...preferences, [key]: event.target.checked })} /></label>)}</GlassCard></div>
}

export default function AdminWorkspace() {
  const [tab, setTab] = useState<AdminTab>('overview')
  const [drawerOpen, setDrawerOpen] = useState(false)
  return <main className="admin-workspace"><AdminSidebar active={tab} onSelect={setTab} open={drawerOpen} onClose={() => setDrawerOpen(false)} /><section className="admin-workspace__main"><header className="admin-mobile-toolbar"><button className="admin-menu-button" aria-label="Open admin navigation" aria-expanded={drawerOpen} onClick={() => setDrawerOpen(true)}><Menu size={18} /></button><span><b>CampusIQ</b><small>ADMIN WORKSPACE</small></span><Badge tone="emerald"><span className="status-dot" /> ONLINE</Badge></header>{tab === 'overview' ? <AdminOverview /> : tab === 'documents' ? <DocumentsTab /> : tab === 'deadlines' ? <DeadlinesTab /> : <PreferencesTab />}<footer className="admin-workspace-footer"><span><ShieldCheck size={12} /> CAMPUSIQ knowledge operations</span><span>{useMockApi ? 'Sample workspace' : 'Connected workspace'}</span></footer></section></main>
}
