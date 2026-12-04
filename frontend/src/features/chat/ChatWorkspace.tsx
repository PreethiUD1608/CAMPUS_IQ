import { useEffect, useRef, useState, type FormEvent } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { motion } from 'framer-motion'
import { ArrowLeft, ArrowUp, BookOpen, CalendarClock, ChevronDown, Clock3, FilePlus2, GraduationCap, ListFilter, MessageSquare, Plus, Search, Send, Settings2, ShieldCheck, Sparkles, UserRound } from 'lucide-react'
import { chatApi, conversationsApi, deadlinesApi, statsApi, useMockApi } from '../../api'
import type { ChatMode, ChatResponse, StudentProfile } from '../../api/types'
import { Badge, Button, GlassCard, Spinner, useToast } from '../../components'
import { ActionChecklistCard } from './ActionChecklistCard'
import { ConflictWarning } from './ConflictWarning'
import { EscalationCard } from './EscalationCard'
import { EvidenceExplorer } from './EvidenceExplorer'
import './chat-workspace.css'

interface WorkspaceMessage {
  id: string
  role: 'user' | 'assistant'
  content: string
  response?: ChatResponse
}

const evidenceDisplay: Record<ChatResponse['evidence_level'], { label: string; tone: 'emerald' | 'amber' | 'red' | 'neutral' }> = {
  strong: { label: 'Strong evidence', tone: 'emerald' },
  partial: { label: 'Partial evidence', tone: 'amber' },
  conflicting: { label: 'Conflicting', tone: 'red' },
  none: { label: 'No evidence', tone: 'neutral' },
}

const suggestedQuestions = [
  'Am I eligible for the merit scholarship?',
  'Give me a checklist to request a fee waiver',
  'What is the attendance requirement?',
  'Can I extend my hostel stay after exams?',
]

function dateLabel(value: string) {
  return new Intl.DateTimeFormat('en', { month: 'short', day: 'numeric' }).format(new Date(`${value}T00:00:00`))
}

function WorkspaceSidebar({ profile, setProfile, mode, setMode, onNewChat, onOpenConversation, activeConversation }: {
  profile: StudentProfile
  setProfile: (profile: StudentProfile) => void
  mode: ChatMode
  setMode: (mode: ChatMode) => void
  onNewChat: () => void
  onOpenConversation: (id: string) => void
  activeConversation?: string
}) {
  const conversations = useQuery({ queryKey: ['conversations'], queryFn: conversationsApi.list })
  const deadlines = useQuery({ queryKey: ['deadlines'], queryFn: deadlinesApi.list })
  const upcoming = (deadlines.data || []).filter((deadline) => deadline.status === 'published' && new Date(`${deadline.deadline_date}T23:59:59`) >= new Date()).sort((a, b) => a.deadline_date.localeCompare(b.deadline_date))
  const role = localStorage.getItem('campusiq_demo_role') || 'student'
  return <aside className="workspace-sidebar">
    <div className="workspace-side-top"><a className="workspace-back" href="/"><ArrowLeft size={14} /> CAMPUSIQ</a><button className="new-chat-button" onClick={onNewChat}><Plus size={14} /> New conversation</button></div>
    <div className="sidebar-section">
      <div className="sidebar-label"><span><UserRound size={13} /> STUDENT PROFILE</span><button title="Profile settings"><Settings2 size={13} /></button></div>
      <GlassCard className="profile-card"><div className="profile-card__top"><span className="profile-avatar"><GraduationCap size={16} /></span><div><strong>{role === 'admin' ? 'Admin demo' : role === 'faculty' ? 'Faculty demo' : 'Student demo'}</strong><small>Personalized context</small></div><Badge tone="emerald">ACTIVE</Badge></div>
        <label className="select-field"><span>DEPARTMENT</span><span className="select-wrap"><select value={profile.department} onChange={(event) => setProfile({ ...profile, department: event.target.value })}><option value="CSE">CSE</option><option value="ECE">ECE</option><option value="Mechanical Engineering">Mechanical Engineering</option><option value="Business Administration">Business Administration</option><option value="Computer Science">Computer Science</option></select><ChevronDown size={13} /></span></label>
        <div className="profile-select-row"><label className="select-field"><span>SEMESTER</span><span className="select-wrap"><select value={profile.semester} onChange={(event) => setProfile({ ...profile, semester: Number(event.target.value) })}>{Array.from({ length: 8 }, (_, index) => <option key={index + 1} value={index + 1}>{index + 1}</option>)}</select><ChevronDown size={13} /></span></label><label className="select-field"><span>ACADEMIC YEAR</span><span className="select-wrap"><select value={profile.academic_year} onChange={(event) => setProfile({ ...profile, academic_year: event.target.value })}><option>2026-27</option><option>2025-26</option><option>2027-28</option></select><ChevronDown size={13} /></span></label></div>
      </GlassCard>
    </div>
    <div className="sidebar-section"><div className="sidebar-label"><span><ListFilter size={13} /> RESPONSE MODE</span></div><div className="mode-toggle" role="group" aria-label="Response mode"><button className={mode === 'qa' ? 'is-selected' : ''} onClick={() => setMode('qa')}><Search size={13} /> Ask Policy</button><button className={mode === 'action_plan' ? 'is-selected' : ''} onClick={() => setMode('action_plan')}><FilePlus2 size={13} /> Generate Action Plan</button></div><p className="mode-hint">{mode === 'qa' ? 'Get a sourced answer from campus policy.' : 'Turn an official circular into clear steps.'}</p></div>
    <div className="sidebar-section recent-section"><div className="sidebar-label"><span><Clock3 size={13} /> RECENT CONVERSATIONS</span><span className="sidebar-count">{conversations.data?.length || '—'}</span></div>{conversations.isPending ? <div className="sidebar-loading"><Spinner size={14} /> Loading conversations…</div> : <div className="conversation-list">{conversations.data?.map((conversation) => <button key={conversation.id} className={`conversation-link ${activeConversation === conversation.id ? 'conversation-link--active' : ''}`} onClick={() => onOpenConversation(conversation.id)}><MessageSquare size={13} /><span>{conversation.title}</span></button>)}</div>}</div>
    <div className="sidebar-section deadlines-section"><div className="sidebar-label"><span><CalendarClock size={13} /> UPCOMING DEADLINES {useMockApi && '· SAMPLE'}</span><span className="sidebar-count">{upcoming.length}</span></div>{deadlines.isPending ? <div className="sidebar-loading"><Spinner size={14} /> Loading deadlines…</div> : upcoming.length === 0 ? <p className="empty-deadline">No upcoming published deadlines.</p> : <div className="deadline-list">{upcoming.slice(0, 4).map((deadline) => <div className="deadline-item" key={deadline.id}><span className="deadline-date"><b>{dateLabel(deadline.deadline_date).split(' ')[1]}</b><small>{dateLabel(deadline.deadline_date).split(' ')[0]}</small></span><div><strong>{deadline.event}</strong><small><span className="status-dot" /> PUBLISHED</small></div></div>)}</div>}</div>
    <div className="workspace-sidebar__bottom"><span className="secure-mark"><ShieldCheck size={13} /> Official sources, clearly cited</span></div>
  </aside>
}

function AssistantMessage({ response, question, content }: { response?: ChatResponse; question: string; content: string }) {
  if (!response) return <article className="workspace-message workspace-message--assistant"><div className="message-avatar message-avatar--assistant"><Sparkles size={15} /></div><div className="workspace-message__content"><div className="message-meta"><strong>CAMPUSIQ</strong><Badge tone="neutral">No evidence</Badge></div><p className="message-answer">{content}</p></div></article>
  const evidence = evidenceDisplay[response.evidence_level]
  const escalation = response.escalation || (response.status === 'not_found' ? {
    recommended: true as const,
    target_office: 'Relevant department office',
    reason: 'No official indexed source was found for this question.',
    draft_subject: 'Request for clarification',
    draft_body: `Hello,\n\nCould you please clarify: “${question}”? I could not find an official source for this in CAMPUSIQ.\n\nThank you.`,
  } : null)
  return <article className="workspace-message workspace-message--assistant"><div className="message-avatar message-avatar--assistant"><Sparkles size={15} /></div><div className="workspace-message__content"><div className="message-meta"><strong>CAMPUSIQ</strong><span>·</span><Badge tone={evidence.tone}>{evidence.label}</Badge>{useMockApi && <Badge tone="blue">SAMPLE</Badge>}</div><p className="message-answer">{response.answer}</p>
      {response.action_plan && <ActionChecklistCard plan={response.action_plan} />}
      {response.conflict?.detected && <ConflictWarning conflict={response.conflict} />}
      {escalation?.recommended && <EscalationCard escalation={escalation} />}
      <EvidenceExplorer citations={response.citations} />
      {response.followups.length > 0 && <div className="followup-prompts"><span>YOU COULD ALSO ASK</span><div>{response.followups.map((followup) => <span className="followup-chip" key={followup}>{followup}</span>)}</div></div>}
    </div></article>
}

function ChatWorkspace() {
  const [profile, setProfile] = useState<StudentProfile>({ department: 'CSE', semester: 2, academic_year: '2026-27' })
  const [mode, setMode] = useState<ChatMode>('qa')
  const [draft, setDraft] = useState('')
  const [messages, setMessages] = useState<WorkspaceMessage[]>([])
  const [activeConversation, setActiveConversation] = useState<string>()
  const [conversationId, setConversationId] = useState<string>()
  const endRef = useRef<HTMLDivElement>(null)
  const { notify } = useToast()
  const detail = useQuery({ queryKey: ['conversation', activeConversation], queryFn: () => conversationsApi.get(activeConversation!), enabled: Boolean(activeConversation) })
  const ask = useMutation({ mutationFn: chatApi.ask, onSuccess: (response, variables) => {
    setConversationId(response.conversation_id)
    setMessages((current) => [...current, { id: `${Date.now()}-assistant`, role: 'assistant', content: response.answer, response }])
    if (variables.conversation_id) setActiveConversation(variables.conversation_id)
  }, onError: () => notify('Could not reach the campus assistant. Please try again.', 'error') })

  useEffect(() => {
    if (!detail.data) return
    const nextMessages: WorkspaceMessage[] = detail.data.messages.map((message, index) => ({ id: `${detail.data!.id}-${index}`, role: message.role, content: message.content, response: message.payload_json || undefined }))
    setMessages(nextMessages)
    setConversationId(detail.data.id)
  }, [detail.data])

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }) }, [messages, ask.isPending])

  const startNew = () => { setActiveConversation(undefined); setConversationId(undefined); setMessages([]); setDraft(''); ask.reset() }
  const selectConversation = (id: string) => { setMessages([]); setActiveConversation(id); setConversationId(id) }
  const submitQuestion = (event?: FormEvent, prompt = draft) => {
    event?.preventDefault()
    const question = prompt.trim()
    if (!question || ask.isPending) return
    setMessages((current) => [...current, { id: `${Date.now()}-user`, role: 'user', content: question }])
    setDraft('')
    ask.mutate({ question, conversation_id: conversationId, mode, profile })
  }

  return <main className="workspace-layout">
    <WorkspaceSidebar profile={profile} setProfile={setProfile} mode={mode} setMode={setMode} onNewChat={startNew} onOpenConversation={selectConversation} activeConversation={activeConversation} />
    <section className="workspace-main">
      <div className="workspace-toolbar"><div><span className="workspace-toolbar__crumb"><BookOpen size={13} /> KNOWLEDGE ASSISTANT</span><h1>{mode === 'qa' ? 'Ask Policy' : 'Generate Action Plan'}</h1></div><div className="workspace-toolbar__right"><Badge tone="emerald"><span className="status-dot" /> GROUNDED MODE</Badge><span className="profile-pill"><span>{profile.department}</span><span>·</span><span>Semester {profile.semester}</span></span></div></div>
      <div className={`message-stream ${messages.length === 0 ? 'message-stream--empty' : ''}`}>
        {messages.length === 0 && <div className="workspace-welcome"><motion.div className="welcome-emblem" initial={{ opacity: 0, scale: .92 }} animate={{ opacity: 1, scale: 1 }}><Sparkles size={20} /></motion.div><Badge tone="orange">YOUR CAMPUS KNOWLEDGE, CONNECTED</Badge><h2>What do you need<br />to figure out?</h2><p>Ask a campus policy question or turn a circular into a practical checklist. Every answer shows its evidence.</p><div className="welcome-suggestions">{suggestedQuestions.map((question, index) => <button key={question} onClick={() => submitQuestion(undefined, question)}><span>0{index + 1}</span>{question}<ArrowUp size={13} /></button>)}</div>{useMockApi && <small className="sample-disclaimer">Demo mode uses labeled sample policies and sample citations.</small>}</div>}
        {messages.map((message, index) => message.role === 'user' ? <article className="workspace-message workspace-message--user" key={message.id}><div className="message-avatar message-avatar--user"><UserRound size={14} /></div><div className="workspace-message__content"><div className="message-meta"><strong>You</strong></div><p className="message-user-text">{message.content}</p></div></article> : <AssistantMessage key={message.id} response={message.response} question={messages[index - 1]?.content || ''} content={message.content} />)}
        {ask.isPending && <article className="workspace-message workspace-message--assistant"><div className="message-avatar message-avatar--assistant"><Sparkles size={15} /></div><div className="answer-thinking"><Spinner /><span>Checking the most relevant campus sources…</span></div></article>}
        {ask.isError && <div className="workspace-error">The answer could not be loaded. Your question is still here; please retry.</div>}
        <div ref={endRef} />
      </div>
      <div className="composer-area"><div className="composer-wrap"><form className="workspace-composer" onSubmit={(event) => submitQuestion(event)}><textarea value={draft} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); submitQuestion() } }} placeholder={mode === 'qa' ? 'Ask about a policy, deadline, or campus process…' : 'Which circular or process should become a checklist?'} rows={1} aria-label="Message CAMPUSIQ" /><Button type="submit" aria-label="Send message" disabled={!draft.trim() || ask.isPending} loading={ask.isPending} icon={<Send size={15} />} /></form><div className="composer-caption"><span><ShieldCheck size={12} /> Your profile: {profile.department} · Semester {profile.semester} · {profile.academic_year}</span><span>Enter to send · Shift + Enter for a new line</span></div></div></div>
    </section>
  </main>
}

export function AdminDemoPage() {
  const stats = useQuery({ queryKey: ['stats'], queryFn: statsApi.get })
  const gaps = stats.data?.knowledge_gaps || []
  return <main className="admin-demo container"><div className="admin-demo__top"><a href="/login"><ArrowLeft size={14} /> Demo sign-in</a><Badge tone="blue">ADMIN DEMO</Badge></div><span className="eyebrow"><span className="eyebrow__line" /> KNOWLEDGE OPERATIONS</span><h1>Knowledge gap<br /><span>overview.</span></h1><p className="admin-demo__intro">A sample view of questions that need better official coverage. All figures shown here are demo data.</p><div className="admin-metrics">{[['Indexed documents', stats.data?.stats.documents_indexed], ['Knowledge chunks', stats.data?.stats.chunks], ['Questions asked', stats.data?.stats.questions_asked], ['Published deadlines', stats.data?.stats.deadlines_published]].map(([label, value]) => <GlassCard className="admin-metric" key={label as string}><small>{label}</small><strong>{stats.isPending ? '—' : Number(value).toLocaleString()}</strong></GlassCard>)}</div><GlassCard className="admin-gaps"><div className="admin-gaps__head"><div><span className="mini-label"><ListFilter size={13} /> MOST ASKED, LEAST ANSWERED</span><h2>Knowledge gaps</h2></div><Badge tone="amber">SAMPLE DATA</Badge></div>{gaps.map((gap, index) => <div className="admin-gap-row" key={gap.topic}><span>0{index + 1}</span><div><strong>{gap.topic}</strong><small>{gap.department} · {gap.signal}</small></div><b>{gap.questions}<small>questions</small></b></div>)}</GlassCard><a className="admin-back-link" href="/">Return to landing <ArrowUp size={13} /></a></main>
}

export default ChatWorkspace

