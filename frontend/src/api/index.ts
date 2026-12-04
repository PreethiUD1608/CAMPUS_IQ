import { apiClient } from './client'
import { chooseMockAnswer, mockAttendanceComparison, mockConversations, mockDeadlines, mockDocuments, mockKnowledgeGaps, mockPendingDeadlines, mockPolicyComparison, mockScenarios, mockStats, mockUser } from './mock'
import type { AdminStats, AdminStatsSnapshot, ChatRequest, ChatResponse, ConversationDetail, ConversationSummary, Deadline, DocumentRecord, DocumentUploadResponse, KnowledgeGapRow, LoginRequest, LoginResponse, PolicyComparison, User } from './types'

export const useMockApi = import.meta.env.VITE_USE_MOCK === 'true'
const wait = <T,>(value: T, ms = 320) => new Promise<T>((resolve) => window.setTimeout(() => resolve(value), ms))

export const authApi = {
  async login(payload: LoginRequest): Promise<LoginResponse> {
    const data = useMockApi
      ? await wait({ access_token: 'demo-token-campusiq', user: { ...mockUser, email: payload.email || mockUser.email } })
      : (await apiClient.post<LoginResponse>('/auth/login', payload)).data
    localStorage.setItem('campusiq_access_token', data.access_token)
    return data
  },
  async me(): Promise<User> {
    if (useMockApi) return wait(mockUser)
    const { data } = await apiClient.get<User>('/auth/me')
    return data
  },
}

export const documentsApi = {
  async list(): Promise<DocumentRecord[]> {
    if (useMockApi) return wait(mockDocuments.map((document) => ({ ...document })))
    const { data } = await apiClient.get<DocumentRecord[]>('/documents')
    return data
  },
  async upload(file: File): Promise<DocumentUploadResponse> {
    if (useMockApi) {
      const id = `doc-${Date.now()}`
      const record: DocumentRecord = { id, name: file.name, type: file.name.toLowerCase().endsWith('.pdf') ? 'PDF' : 'DOCX', doc_category: 'Unclassified', issue_date: null, effective_date: null, supersedes_doc: null, status: 'processing', page_count: null, chunk_count: null, error: null, created_at: new Date().toISOString() }
      mockDocuments.unshift(record)
      window.setTimeout(() => { const target = mockDocuments.find((item) => item.id === id); if (target && target.status === 'processing') target.status = 'indexed' }, 5200)
      return wait({ id, name: file.name, status: record.status })
    }
    const form = new FormData()
    form.append('file', file)
    const { data } = await apiClient.post<DocumentUploadResponse>('/documents', form)
    return data
  },
  async remove(id: string): Promise<void> {
    if (useMockApi) { const index = mockDocuments.findIndex((document) => document.id === id); if (index >= 0) mockDocuments.splice(index, 1); return wait(undefined) }
    await apiClient.delete(`/documents/${id}`)
  },
}

export const chatApi = {
  async ask(payload: ChatRequest): Promise<ChatResponse> {
    if (useMockApi) {
      const response = chooseMockAnswer(payload.question)
      if (payload.mode === 'action_plan' && response.status === 'answered' && !response.action_plan) return wait(mockScenarios.actionChecklist, 540)
      return wait(response, 540)
    }
    const { data } = await apiClient.post<ChatResponse>('/chat', payload)
    return data
  },
}

export const conversationsApi = {
  async list(): Promise<ConversationSummary[]> {
    if (useMockApi) return wait(mockConversations)
    const { data } = await apiClient.get<ConversationSummary[]>('/conversations')
    return data
  },
  async get(id: string): Promise<ConversationDetail> {
    if (useMockApi) {
      const response = id.includes('attendance') ? mockScenarios.conflictWarning : id.includes('hostel') ? mockScenarios.notFound : id.includes('fee-waiver') ? mockScenarios.actionChecklist : mockScenarios.strongEvidence
      const question = id.includes('attendance') ? 'What is the attendance requirement?' : id.includes('hostel') ? 'Can I extend my hostel stay after exams?' : id.includes('fee-waiver') ? 'Give me a checklist to request a fee waiver' : 'Am I eligible for the merit scholarship?'
      return wait<ConversationDetail>({ id, messages: [
        { role: 'user', content: question, payload_json: null, created_at: new Date().toISOString() },
        { role: 'assistant', content: response.answer, payload_json: response, created_at: new Date().toISOString() },
      ] })
    }
    const { data } = await apiClient.get<ConversationDetail>(`/conversations/${id}`)
    return data
  },
}

export const policiesApi = {
  async compare(old_document_id: string, new_document_id: string, focus_topic?: string): Promise<PolicyComparison> {
    if (useMockApi) return wait(old_document_id.includes('attendance') || new_document_id.includes('attendance') ? mockAttendanceComparison : mockPolicyComparison)
    const { data } = await apiClient.post<PolicyComparison>('/policies/compare', { old_document_id, new_document_id, focus_topic })
    return data
  },
}

export const deadlinesApi = {
  async list(): Promise<Deadline[]> {
    if (useMockApi) return wait(mockDeadlines.map((deadline) => ({ ...deadline })))
    const { data } = await apiClient.get<Deadline[]>('/deadlines')
    return data
  },
  async pending(): Promise<Deadline[]> {
    if (useMockApi) return wait(mockPendingDeadlines.map((deadline) => ({ ...deadline })))
    const { data } = await apiClient.get<Deadline[]>('/deadlines/pending')
    return data
  },
  async update(id: string, patch: Pick<Deadline, 'event' | 'deadline_date' | 'description'>): Promise<Deadline> {
    if (useMockApi) { const current = mockPendingDeadlines.find((deadline) => deadline.id === id); if (!current) throw new Error('Draft deadline was not found.'); Object.assign(current, patch); return wait({ ...current }) }
    const { data } = await apiClient.patch<Deadline>(`/deadlines/${id}`, patch)
    return data
  },
  async publish(id: string): Promise<void> {
    if (useMockApi) { const index = mockPendingDeadlines.findIndex((deadline) => deadline.id === id); if (index >= 0) mockDeadlines.unshift({ ...mockPendingDeadlines.splice(index, 1)[0], status: 'published' }); return wait(undefined) }
    await apiClient.post(`/deadlines/${id}/publish`)
  },
  async remove(id: string): Promise<void> {
    if (useMockApi) { const pendingIndex = mockPendingDeadlines.findIndex((deadline) => deadline.id === id); if (pendingIndex >= 0) mockPendingDeadlines.splice(pendingIndex, 1); const publishedIndex = mockDeadlines.findIndex((deadline) => deadline.id === id); if (publishedIndex >= 0) mockDeadlines.splice(publishedIndex, 1); return wait(undefined) }
    await apiClient.delete(`/deadlines/${id}`)
  },
}

export const statsApi = {
  async get(): Promise<AdminStatsSnapshot> {
    if (useMockApi) return wait({ stats: mockStats, knowledge_gaps: mockKnowledgeGaps })
    const { data } = await apiClient.get<AdminStats & { knowledge_gaps?: KnowledgeGapRow[] }>('/stats')
    return { stats: data, knowledge_gaps: Array.isArray(data.knowledge_gaps) ? data.knowledge_gaps : [] }
  },
}
