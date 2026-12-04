import { lazy, Suspense, useState, type FormEvent } from 'react'
import { Link, NavLink, Route, Routes, useNavigate } from 'react-router-dom'
import { useMutation, useQuery } from '@tanstack/react-query'
import { motion } from 'framer-motion'
import { ArrowDownRight, ArrowRight, ArrowUpRight, BookOpen, Bot, Check, CheckCheck, CircleHelp, Clock3, Command, FileText, Fingerprint, Flame, GraduationCap, LibraryBig, ListChecks, LockKeyhole, Menu, MessageCircle, MessageSquareText, ShieldAlert, Sparkles, Users, X } from 'lucide-react'
import { authApi, chatApi, policiesApi, statsApi, useMockApi } from './api'
import type { ChatResponse } from './api/types'
import { AnimatedBackground, Badge, Button, GlassCard, Input, Skeleton, Spinner, useToast } from './components'

const ChatWorkspace = lazy(() => import('./features/chat/ChatWorkspace'))
const AdminWorkspace = lazy(() => import('./features/admin/AdminWorkspace'))
const PolicyComparePage = lazy(() => import('./features/policies/PolicyComparePage'))

function Brand({ compact = false }: { compact?: boolean }) {
  return <Link className="brand" to="/" aria-label="CAMPUSIQ home"><span className="brand__mark"><Flame size={20} fill="currentColor" strokeWidth={1.6} /></span>{!compact && <span className="brand__word">CAMPUS<span>IQ</span></span>}</Link>
}

function Header() {
  const [menuOpen, setMenuOpen] = useState(false)
  return <header className="topbar"><Brand /><nav className={`topnav ${menuOpen ? 'topnav--open' : ''}`} aria-label="Main navigation">
    <NavLink to="/" end onClick={() => setMenuOpen(false)}>Overview</NavLink><a href="/#capabilities" onClick={() => setMenuOpen(false)}>Capabilities</a><NavLink to="/chat" onClick={() => setMenuOpen(false)}>Workspace</NavLink><NavLink to="/policies/compare" onClick={() => setMenuOpen(false)}>Compare policies</NavLink><NavLink to="/admin" onClick={() => setMenuOpen(false)}>Admin</NavLink>
  </nav><div className="topbar__actions"><Badge tone="emerald"><span className="status-dot" /> SYSTEM ONLINE</Badge><Link to="/login" className="avatar-link" aria-label="Sign in"><span>AS</span></Link><button className="mobile-menu" aria-label="Toggle navigation" onClick={() => setMenuOpen(!menuOpen)}>{menuOpen ? <X size={19} /> : <Menu size={19} />}</button></div></header>
}

function StatCard({ label, value, icon: Icon, delta, loading }: { label: string; value?: number; icon: typeof BookOpen; delta: string; loading?: boolean }) {
  return <GlassCard className="stat-card"><div className="stat-card__top"><span className="stat-icon"><Icon size={17} /></span><span className="stat-delta"><ArrowUpRight size={13} /> {delta}</span></div>{loading ? <Skeleton className="stat-skeleton" /> : <><strong className="stat-value">{value?.toLocaleString()}</strong><span className="stat-label">{label}</span></>}</GlassCard>
}

function CitationCard({ response }: { response: ChatResponse }) {
  if (!response.citations.length) return null
  return <div className="citation-list"><div className="mini-label"><Fingerprint size={14} /> EVIDENCE TRAIL</div>{response.citations.map((source, index) => <div key={`${source.document_id}-${index}`} className="citation"><div className="citation__top"><span><FileText size={13} /> {source.document_name}</span><Badge tone={source.is_superseded ? 'amber' : 'emerald'}>{source.is_superseded ? 'SUPERSEDED' : `${Math.round(source.score * 100)}% MATCH`}</Badge></div><p>“{source.excerpt}”</p><div className="citation__meta"><span>Page {source.page_number}</span><span>Effective {source.effective_date}</span></div></div>)}</div>
}

function AnswerPreview({ response }: { response: ChatResponse }) {
  const status = response.status === 'conflicting' ? ['amber', 'CONFLICT'] : response.status === 'not_found' ? ['neutral', 'NO SOURCE'] : ['emerald', 'GROUNDED ANSWER']
  return <motion.div className="answer-preview" key={response.conversation_id + response.status} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }}>
    <div className="answer-preview__top"><span className="answer-avatar"><Sparkles size={14} /></span><div><strong>Campus assistant</strong><span>Just now · {response.evidence_level} evidence</span></div>{useMockApi && <Badge tone="blue">SAMPLE DATA</Badge>}<Badge tone={status[0] as 'amber' | 'neutral' | 'emerald'}>{status[1]}</Badge></div>
    <p className="answer-copy">{response.answer}</p>
    {response.action_plan && <div className="action-plan"><div className="action-plan__head"><div><span className="mini-label"><ListChecks size={14} /> ACTION CHECKLIST</span><h4>{response.action_plan.title}</h4></div><Badge tone="amber">{response.action_plan.eligibility_status.replace('_', ' ')}</Badge></div><div className="action-steps">{response.action_plan.steps.map((step) => <div className="action-step" key={step.step_number}><span>{step.step_number}</span><p>{step.task}</p><small>p. {step.source_page}</small></div>)}</div>{response.action_plan.missing_fields.length > 0 && <div className="missing-fields"><CircleHelp size={14} /> Confirm to check eligibility: {response.action_plan.missing_fields.join(', ')}</div>}</div>}
    {response.conflict && <div className="conflict-box"><div className="conflict-box__title"><ShieldAlert size={16} /> Policy conflict detected</div><p>{response.conflict.message}</p><small>{response.conflict.resolution_note}</small></div>}
    {response.escalation && <div className="escalation-box"><div className="escalation-box__title"><MessageCircle size={15} /> Suggested message · {response.escalation.target_office}</div><strong>{response.escalation.draft_subject}</strong><p>{response.escalation.draft_body}</p></div>}
    <CitationCard response={response} />
  </motion.div>
}

const exampleQuestions = [
  { icon: CheckCheck, text: 'Am I eligible for the merit scholarship?', tag: 'STRONG EVIDENCE' },
  { icon: ListChecks, text: 'Give me a checklist to request a fee waiver', tag: 'ACTION PLAN' },
  { icon: ShieldAlert, text: 'What is the attendance requirement?', tag: 'CONFLICT CHECK' },
  { icon: CircleHelp, text: 'Can I extend my hostel stay after exams?', tag: 'ESCALATION' },
]

function HomePage() {
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<ChatResponse | null>(null)
  const statsQuery = useQuery({ queryKey: ['stats'], queryFn: statsApi.get })
  const compareQuery = useQuery({ queryKey: ['policy-preview'], queryFn: () => policiesApi.compare('policy-2025', 'policy-2026'), enabled: false })
  const askMutation = useMutation({ mutationFn: chatApi.ask, onSuccess: setAnswer })
  const { notify } = useToast()
  const ask = (text = question) => {
    if (!text.trim()) return
    setQuestion(text)
    askMutation.mutate({ question: text, mode: /checklist|steps|fee waiver|action/i.test(text) ? 'action_plan' : 'qa', profile: { department: 'Computer Science', semester: 5, academic_year: '2026–27' } })
  }
  const stats = statsQuery.data?.stats
  return <main>
    <section className="hero container">
      <motion.div className="hero__copy" initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6 }}>
        <Badge tone="orange" className="landing-hero-badge"><Sparkles size={12} /> AI-Powered College Knowledge &amp; Decision Support</Badge>
        <h1>Your College.<br />Your Policies.<br /><span className="hero-braced"><i>{'{'}</i> One Intelligent System <i>{'}'}</i></span></h1>
        <p className="hero__description">A calmer way to find the right answer. CAMPUSIQ connects official college knowledge to decisions you can trust.</p>
        <div className="hero__buttons"><Link className="button button--primary button--lg landing-cta" to="/chat"><span>Ask CAMPUSIQ</span><ArrowRight size={17} /></Link><a className="button button--ghost button--lg" href="#capabilities"><span>Explore the system</span><ArrowDownRight size={17} /></a></div>
        <div className="hero__trust"><div className="avatar-stack"><span>AS</span><span>MK</span><span>PD</span><span>+</span></div><span>Built around <b>official sources</b><br />for every campus community</span></div>
      </motion.div>
      <motion.div className="hero__visual" initial={{ opacity: 0, scale: 0.97 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.7, delay: 0.15 }}>
        <div className="orbit orbit--outer" /><div className="orbit orbit--mid" /><div className="orbit orbit--inner" />
        <div className="core-card"><span className="core-card__icon"><Sparkles size={20} /></span><span className="core-card__title">KNOWLEDGE<br />IN MOTION</span><span className="core-card__line" /><span className="core-card__caption">Context in. Clarity out.</span><span className="core-card__meter"><i /><i /><i /><i /><i /></span></div>
        <div className="orbit-node orbit-node--one"><BookOpen size={17} /><span>POLICY</span></div><div className="orbit-node orbit-node--two"><MessageSquareText size={17} /><span>ANSWERS</span></div><div className="orbit-node orbit-node--three"><ListChecks size={17} /><span>ACTIONS</span></div>
        <div className="visual-note visual-note--top"><span className="pulse-dot" /> GROUNDED IN YOUR CAMPUS</div><div className="visual-note visual-note--bottom"><span>01</span> EVERY ANSWER HAS A SOURCE</div>
      </motion.div>
    </section>

    <section className="dashboard-section container" aria-label="Campus knowledge snapshot">
      <div className="section-kicker"><span>LIVE KNOWLEDGE GRAPH</span><span className="section-kicker__rule" /><span>LAST SYNC 2 MIN AGO</span></div>
      <div className="stats-grid"><StatCard label="Indexed documents" value={stats?.documents_indexed} icon={LibraryBig} delta="12 this month" loading={statsQuery.isPending} /><StatCard label="Knowledge chunks" value={stats?.chunks} icon={Fingerprint} delta="+8.4%" loading={statsQuery.isPending} /><StatCard label="Questions resolved" value={stats?.questions_asked} icon={MessageSquareText} delta="This semester" loading={statsQuery.isPending} /><StatCard label="Upcoming deadlines" value={stats?.deadlines_published} icon={Clock3} delta="Published" loading={statsQuery.isPending} /></div>
    </section>

    <section id="ask" className="ask-section container"><div className="ask-heading"><div><span className="eyebrow"><span className="eyebrow__line" /> THE CAMPUS ASSISTANT</span><h2>Ask with confidence.</h2></div><Badge tone="orange"><span className="status-dot" /> EVIDENCE MODE</Badge></div>
      <GlassCard className="chat-card"><div className="chat-card__top"><span className="chat-orb"><Bot size={19} /></span><div><strong>Ask anything about campus</strong><span>Answers are grounded in official college documents.</span></div><span className="shortcut"><Command size={12} /> K</span></div>
        <form className="ask-form" onSubmit={(event: FormEvent) => { event.preventDefault(); ask() }}><textarea value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Try: Am I eligible for the merit scholarship?" rows={2} aria-label="Ask a campus question" /><div className="ask-form__bottom"><span><LockKeyhole size={13} /> Your profile filters the answer to your context</span><Button type="submit" loading={askMutation.isPending} icon={<ArrowRight size={16} />}>Ask CAMPUSIQ</Button></div></form>
        <div className="question-chips">{exampleQuestions.map(({ icon: Icon, text, tag }) => <button key={text} className="question-chip" onClick={() => ask(text)}><Icon size={15} /><span>{text}</span><small>{tag}</small></button>)}</div>
        {askMutation.isPending && <div className="answer-loading"><Spinner /><span>Finding the most relevant campus sources…</span></div>}
        {answer && !askMutation.isPending && <AnswerPreview response={answer} />}
      </GlassCard>
      {askMutation.isError && <p className="error-inline">Couldn’t reach the assistant. Try again in a moment.</p>}
      <div className="demo-note"><span className="demo-note__spark"><Sparkles size={14} /></span><span>{useMockApi ? 'Demo mode is on — sample answers show how citations, conflicts, and action plans appear.' : 'Connected to the CAMPUSIQ API.'}</span><button onClick={() => { setAnswer(null); setQuestion(''); askMutation.reset(); notify('Conversation cleared', 'info') }}>Clear conversation <X size={13} /></button></div>
    </section>

    <section id="capabilities" className="capabilities-section container"><div className="section-heading"><div><span className="eyebrow"><span className="eyebrow__line" /> DECISION SUPPORT, END TO END</span><h2>Not another search box.</h2></div><p>Campus documents become clear, useful guidance — with the evidence and context to make a good call.</p></div>
      <div className="capability-grid">
        <GlassCard className="capability-card capability-card--large"><div className="capability-card__top"><span className="capability-icon"><Fingerprint size={18} /></span><span className="capability-index">01</span></div><div><h3>Evidence-grounded answers</h3><p>See the exact source, page, and policy date behind every answer. Know when evidence is strong, partial, or missing.</p></div><div className="evidence-meter"><span>ANSWER CONFIDENCE</span><div><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /></div><b>92%</b></div></GlassCard>
        <GlassCard className="capability-card"><div className="capability-card__top"><span className="capability-icon capability-icon--amber"><ListChecks size={18} /></span><span className="capability-index">02</span></div><h3>Circular to action</h3><p>Turn dense notices into ordered steps, required documents, deadlines, and the right office.</p><div className="mini-checklist"><span><Check size={13} /> Gather supporting documents</span><span><Check size={13} /> Submit to Student Welfare</span><span className="mini-checklist__pending">3 steps · page references included</span></div></GlassCard>
        <GlassCard className="capability-card"><div className="capability-card__top"><span className="capability-icon capability-icon--blue"><ArrowUpRight size={18} /></span><span className="capability-index">03</span></div><h3>Policy version comparison</h3><p>Compare revisions side by side and understand what changed, where, and who it affects.</p><div className="diff-peek"><span>MINIMUM CGPA</span><b><del>7.5</del><ArrowRight size={13} /><em>8.0</em></b><Badge tone="amber">HIGH IMPACT</Badge></div><button className="text-action" onClick={() => { compareQuery.refetch(); document.getElementById('policy-preview')?.scrollIntoView({ behavior: 'smooth' }) }}>See a sample diff <ArrowRight size={14} /></button></GlassCard>
        <GlassCard className="capability-card capability-card--wide"><div className="capability-card__top"><span className="capability-icon capability-icon--red"><ShieldAlert size={18} /></span><span className="capability-index">04</span></div><div className="wide-card__copy"><h3>Conflicts surfaced early</h3><p>When documents disagree or a notice supersedes an older rule, the assistant makes the difference visible and points you to the right place to confirm.</p></div><div className="conflict-preview"><span className="conflict-preview__icon"><ShieldAlert size={15} /></span><div><b>Different attendance thresholds found</b><small>Handbook: 75% <span>·</span> Circular: 80%</small></div><Badge tone="amber">REVIEW</Badge></div></GlassCard>
      </div>
      <div id="policy-preview" className="policy-preview-anchor">{compareQuery.data && <GlassCard className="policy-preview"><div className="policy-preview__head"><div><span className="eyebrow"><span className="eyebrow__line" /> POLICY VERSION COMPARISON</span><h3>{compareQuery.data.old_document.name} <ArrowRight size={16} /> {compareQuery.data.new_document.name}</h3></div><Badge tone="orange">{compareQuery.data.changes.length} CHANGES</Badge></div><p>{compareQuery.data.summary}</p><div className="diff-table"><div className="diff-table__row diff-table__header"><span>PARAMETER</span><span>2025 POLICY</span><span>2026 POLICY</span><span>IMPACT</span></div>{compareQuery.data.changes.map((change) => <div className="diff-table__row" key={change.parameter}><span>{change.parameter}</span><span>{change.old_rule} <small>p. {change.old_page}</small></span><span>{change.new_rule} <small>p. {change.new_page}</small></span><span><Badge tone={change.impact_level === 'high' ? 'red' : 'amber'}>{change.impact_level}</Badge></span></div>)}</div></GlassCard>}</div>
    </section>

    <section className="gap-section container"><GlassCard className="gap-card"><div className="gap-card__copy"><span className="eyebrow"><span className="eyebrow__line" /> FOR CAMPUS TEAMS</span><h2>See what students<br />can’t find yet.</h2><p>Admin knowledge gap analytics surface repeated unanswered questions so your team can fill the right gaps with trusted information.</p><Button variant="secondary" icon={<ArrowRight size={15} />} onClick={() => notify('Admin analytics preview is coming soon', 'info')}>Explore admin view</Button></div><div className="gap-list"><div className="gap-list__head"><span>TOP KNOWLEDGE GAPS {useMockApi && '· SAMPLE DATA'}</span><span>THIS MONTH</span></div>{statsQuery.data?.knowledge_gaps.map((gap, index) => <div className="gap-row" key={gap.topic}><span className="gap-row__num">0{index + 1}</span><div><b>{gap.topic}</b><small>{gap.signal} · {gap.department}</small></div><span className="gap-row__count">{gap.questions}<small>questions</small></span></div>) || <Skeleton lines={3} />}</div></GlassCard></section>

    <section className="closing-cta container"><div className="closing-cta__glow" /><span className="eyebrow"><span className="eyebrow__line" /> ONE CAMPUS. CLEARER ANSWERS.</span><h2>Find your next<br /><span>right step.</span></h2><Link className="button button--primary button--lg landing-cta" to="/chat"><span>Start a conversation</span><ArrowRight size={17} /></Link></section>
    <Footer />
  </main>
}

function LoginPage() {
  const [email, setEmail] = useState('aarav.sharma@campus.edu')
  const [password, setPassword] = useState('')
  const navigate = useNavigate()
  const { notify } = useToast()
  const login = useMutation({ mutationFn: authApi.login, onSuccess: (result) => { localStorage.setItem('campusiq_access_token', result.access_token); localStorage.setItem('campusiq_demo_role', result.user.role); notify(`Welcome back, ${result.user.name.split(' ')[0]}.`); navigate(result.user.role === 'admin' ? '/admin' : '/chat') } })
  const enterDemo = (role: 'admin' | 'faculty' | 'student') => {
    localStorage.setItem('campusiq_demo_role', role)
    localStorage.setItem('campusiq_access_token', 'demo-token-campusiq')
    navigate(role === 'admin' ? '/admin' : '/chat')
  }
  return <main className="login-page container"><GlassCard className="login-card"><Link to="/" className="login-back">← Back to CAMPUSIQ</Link><span className="login-icon"><GraduationCap size={21} /></span><span className="eyebrow"><span className="eyebrow__line" /> YOUR CAMPUS, IN CONTEXT</span><h1>Welcome back.</h1><p>Sign in to continue to your campus knowledge space.</p><form onSubmit={(event) => { event.preventDefault(); login.mutate({ email, password }) }}><Input label="Campus email" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} leading={<Users size={15} />} /><Input label="Password" type="password" autoComplete="current-password" placeholder="Enter your password" value={password} onChange={(event) => setPassword(event.target.value)} leading={<LockKeyhole size={15} />} /><Button className="login-submit" type="submit" loading={login.isPending}>Continue <ArrowRight size={15} /></Button></form>{login.isError && <p className="error-inline">Sign in didn’t work. Check your details and try again.</p>}<div className="demo-login-divider"><span /> QUICK DEMO ACCESS <span /></div><div className="demo-login-buttons"><button onClick={() => enterDemo('admin')}><ShieldAlert size={14} /> Admin <ArrowRight size={13} /></button><button onClick={() => enterDemo('faculty')}><Users size={14} /> Faculty <ArrowRight size={13} /></button><button onClick={() => enterDemo('student')}><GraduationCap size={14} /> Student <ArrowRight size={13} /></button></div><p className="demo-login-note">Demo access uses sample data; no password is needed.</p><div className="login-foot"><LockKeyhole size={13} /> Secure access for your campus community</div></GlassCard></main>
}

function Footer() {
  return <footer className="footer container"><Brand /><span>Knowledge, with context.</span><span>© 2026 CAMPUSIQ · Built for campus communities</span></footer>
}

function NotFound() {
  return <main className="not-found container"><span className="eyebrow"><span className="eyebrow__line" /> PAGE NOT FOUND</span><h1>That page is<br /><span>out of context.</span></h1><Link className="button button--primary" to="/">Back to overview <ArrowRight size={15} /></Link></main>
}

export default function App() {
  return <div className="app-shell"><AnimatedBackground /><Header /><Suspense fallback={<main className="route-loading"><Spinner label="Opening workspace" size={26} /></main>}><Routes><Route path="/" element={<HomePage />} /><Route path="/login" element={<LoginPage />} /><Route path="/chat" element={<ChatWorkspace />} /><Route path="/policies/compare" element={<PolicyComparePage />} /><Route path="/admin" element={<AdminWorkspace />} /><Route path="*" element={<NotFound />} /></Routes></Suspense></div>
}

