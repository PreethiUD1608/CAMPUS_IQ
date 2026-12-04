export type UserRole = 'admin' | 'faculty' | 'student'
export type ChatMode = 'qa' | 'action_plan'
export type ChatStatus = 'answered' | 'partial' | 'conflicting' | 'not_found'
export type EvidenceLevel = 'strong' | 'partial' | 'conflicting' | 'none'

export interface User {
  id: string
  name: string
  email: string
  role: UserRole
  department?: string
  semester?: number
}

export interface LoginRequest {
  email: string
  password: string
}

export interface LoginResponse {
  access_token: string
  user: User
}

export interface DocumentRecord {
  id: string
  name: string
  type: string
  doc_category: string
  issue_date: string | null
  effective_date: string | null
  supersedes_doc: string | null
  status: string
  page_count: number | null
  chunk_count: number | null
  error: string | null
  created_at: string
}

export interface DocumentUploadResponse {
  id: string
  name: string
  status: string
}

export interface StudentProfile {
  department: string
  semester: number
  academic_year: string
}

export interface ChatRequest {
  question: string
  conversation_id?: string
  mode?: ChatMode
  profile?: StudentProfile
}

export interface ActionStep {
  step_number: number
  task: string
  required_docs: string[]
  source_page: number
}

export interface ActionPlan {
  title: string
  deadline: string | null
  responsible_office: string
  steps: ActionStep[]
  eligibility_status: 'eligible' | 'missing_info' | 'not_eligible' | 'general'
  missing_fields: string[]
}

export interface Citation {
  document_id: string
  document_name: string
  page_number: number
  excerpt: string
  issue_date: string
  effective_date: string
  is_superseded: boolean
  score: number
}

export interface ConflictSource {
  document_name: string
  issue_date: string
  page_number: number
  excerpt: string
}

export interface ConflictNotice {
  detected: true
  message: string
  resolution_note: string
  sources: ConflictSource[]
}

export interface EscalationDraft {
  recommended: true
  target_office: string
  reason: string
  draft_subject: string
  draft_body: string
}

export interface ChatResponse {
  conversation_id: string
  status: ChatStatus
  evidence_level: EvidenceLevel
  answer: string
  action_plan: ActionPlan | null
  citations: Citation[]
  conflict: ConflictNotice | null
  escalation: EscalationDraft | null
  followups: string[]
}

export interface ConversationSummary {
  id: string
  title: string
  updated_at: string
}

export interface ConversationMessage {
  role: 'user' | 'assistant'
  content: string
  payload_json: ChatResponse | null
  created_at: string
}

export interface ConversationDetail {
  id: string
  messages: ConversationMessage[]
}

export interface PolicyDocumentRef {
  id: string
  name: string
  issue_date: string
}

export interface PolicyChange {
  parameter: string
  old_rule: string
  new_rule: string
  impact_level: 'high' | 'medium' | 'low'
  old_page: number
  new_page: number
}

export interface PolicyComparison {
  old_document: PolicyDocumentRef
  new_document: PolicyDocumentRef
  summary: string
  changes: PolicyChange[]
}

export interface Deadline {
  id: string
  event: string
  deadline_date: string
  description: string
  status: 'published' | 'draft'
}

// The contract only documents the stats response prefix; remaining fields are intentionally unspecified.
export interface AdminStats {
  documents_indexed: number
  chunks: number
  questions_asked: number
  deadlines_published: number
}

export interface KnowledgeGapRow {
  topic: string
  questions: number
  unanswered: number
  department: string
  signal: string
  recommended_circular: string
}

export interface AdminStatsSnapshot {
  stats: AdminStats
  knowledge_gaps: KnowledgeGapRow[]
}
