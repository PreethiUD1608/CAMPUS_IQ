import type { AdminStats, ChatResponse, ConversationSummary, Deadline, DocumentRecord, PolicyComparison, User } from './types'

export const mockUser: User = {
  id: 'usr-2048', name: 'Aarav Sharma', email: 'aarav.sharma@campus.edu', role: 'student',
  department: 'Computer Science', semester: 5,
}

export const mockDocuments: DocumentRecord[] = [
  { id: 'doc-attendance-2025', name: 'SAMPLE — Attendance Policy 2025.pdf', type: 'PDF', doc_category: 'Attendance', issue_date: '2025-05-20', effective_date: '2025-06-01', supersedes_doc: null, status: 'indexed', page_count: 22, chunk_count: 81, error: null, created_at: '2025-05-21T09:15:00Z' },
  { id: 'doc-attendance-2026', name: 'SAMPLE — Attendance Policy 2026.pdf', type: 'PDF', doc_category: 'Attendance', issue_date: '2026-05-18', effective_date: '2026-06-01', supersedes_doc: 'doc-attendance-2025', status: 'indexed', page_count: 24, chunk_count: 87, error: null, created_at: '2026-05-19T10:20:00Z' },
  { id: 'doc-scholarship-2026', name: 'SAMPLE — Merit Scholarship Guidelines 2026.pdf', type: 'PDF', doc_category: 'Scholarship', issue_date: '2026-01-12', effective_date: '2026-02-01', supersedes_doc: 'doc-scholarship-2025', status: 'indexed', page_count: 18, chunk_count: 64, error: null, created_at: '2026-01-13T09:15:00Z' },
  { id: 'doc-academic-2026', name: 'SAMPLE — Academic Calendar 2026–27.pdf', type: 'PDF', doc_category: 'Calendar', issue_date: '2026-05-08', effective_date: '2026-06-01', supersedes_doc: null, status: 'indexed', page_count: 12, chunk_count: 39, error: null, created_at: '2026-05-10T11:30:00Z' },
  { id: 'doc-exam-circular', name: 'SAMPLE — Examination Registration Circular.pdf', type: 'PDF', doc_category: 'Examinations', issue_date: '2026-09-01', effective_date: '2026-09-01', supersedes_doc: null, status: 'indexed', page_count: 4, chunk_count: 13, error: null, created_at: '2026-09-02T08:05:00Z' },
  { id: 'doc-processing-demo', name: 'SAMPLE — Lab Safety Circular.pdf', type: 'PDF', doc_category: 'Safety', issue_date: null, effective_date: null, supersedes_doc: null, status: 'processing', page_count: null, chunk_count: null, error: null, created_at: '2026-10-02T08:05:00Z' },
  { id: 'doc-failed-demo', name: 'SAMPLE — Internship Approval Guide.docx', type: 'DOCX', doc_category: 'Internships', issue_date: null, effective_date: null, supersedes_doc: null, status: 'failed', page_count: null, chunk_count: null, error: 'The sample document could not be parsed.', created_at: '2026-10-01T08:05:00Z' },
]

export const mockAttendanceComparison: PolicyComparison = {
  old_document: { id: 'doc-attendance-2025', name: 'SAMPLE — Attendance Policy 2025.pdf', issue_date: '2025-05-20' },
  new_document: { id: 'doc-attendance-2026', name: 'SAMPLE — Attendance Policy 2026.pdf', issue_date: '2026-05-18' },
  summary: 'SAMPLE COMPARISON — This fictional revision changes the required attendance threshold and clarifies how approved absences are recorded. It does not describe an actual college policy.',
  changes: [
    { parameter: 'Minimum attendance', old_rule: '75% in each course', new_rule: '80% in each course', impact_level: 'high', old_page: 6, new_page: 7 },
    { parameter: 'Approved absence', old_rule: 'No separate process described', new_rule: 'Submit supporting documents to the department office within five working days', impact_level: 'medium', old_page: 9, new_page: 10 },
    { parameter: 'Shortage review', old_rule: 'Refer to the department', new_rule: 'Submit a written request to the Academic Office', impact_level: 'low', old_page: 11, new_page: 12 },
  ],
}

const citation = (document_id: string, document_name: string, page_number: number, excerpt: string, issue_date: string, effective_date: string, score: number, is_superseded = false) => ({ document_id, document_name, page_number, excerpt, issue_date, effective_date, is_superseded, score })

export const mockScenarios: Record<string, ChatResponse> = {
  strongEvidence: {
    conversation_id: 'conv-scholarship', status: 'answered', evidence_level: 'strong',
    answer: 'SAMPLE RESPONSE — The fictional example policy says students with a CGPA of at least 8.0 and no active disciplinary action may apply through the Student Portal during its published window.',
    action_plan: null,
    citations: [citation('doc-scholarship-2026', 'SAMPLE — Merit Scholarship Guidelines 2026.pdf', 4, 'SAMPLE EXCERPT: Students with a cumulative grade point average of 8.0 or above and no active disciplinary action may apply through the Student Portal.', '2026-01-12', '2026-02-01', 0.93)],
    conflict: null, escalation: null, followups: ['What documents should I prepare?', 'When does the application window close?'],
  },
  actionChecklist: {
    conversation_id: 'conv-fee-waiver', status: 'answered', evidence_level: 'strong',
    answer: 'SAMPLE RESPONSE — Here is an example checklist for a fictional fee waiver policy. Confirm requirements against your college’s official documents before acting.',
    action_plan: {
      title: 'Request a need-based fee waiver', deadline: '2026-11-20', responsible_office: 'Student Welfare Office',
      steps: [
        { step_number: 1, task: 'Download and complete the fee waiver application form.', required_docs: ['Fee waiver application form'], source_page: 7 },
        { step_number: 2, task: 'Attach proof of household income and your latest semester marksheet.', required_docs: ['Income certificate', 'Latest marksheet'], source_page: 8 },
        { step_number: 3, task: 'Submit the application to the Student Welfare Office and keep the receipt.', required_docs: ['Completed application', 'Supporting documents'], source_page: 8 },
      ],
      eligibility_status: 'missing_info', missing_fields: ['Household income', 'Current CGPA'],
    },
    citations: [citation('doc-fee-support', 'SAMPLE — Student Financial Support Policy.pdf', 7, 'SAMPLE EXCERPT: Applications must include household income documentation and the latest semester marksheet.', '2026-04-14', '2026-05-01', 0.89)],
    conflict: null, escalation: null, followups: ['Where can I download the form?'],
  },
  conflictWarning: {
    conversation_id: 'conv-attendance', status: 'conflicting', evidence_level: 'conflicting',
    answer: 'SAMPLE RESPONSE — This fictional example has two documents with different attendance thresholds. It does not establish the rule for your course.',
    action_plan: null,
    citations: [citation('doc-attendance-handbook', 'SAMPLE — Student Handbook 2025–26.pdf', 32, 'SAMPLE EXCERPT: A minimum of 75% attendance is required to appear for end-semester examinations.', '2025-06-02', '2025-07-01', 0.82, true), citation('doc-attendance-circular', 'SAMPLE — Attendance Policy Circular 2026.pdf', 2, 'SAMPLE EXCERPT: Students must maintain a minimum attendance of 80% in each course.', '2026-02-10', '2026-02-15', 0.88)],
    conflict: { detected: true, message: 'SAMPLE CONFLICT — One fictional sample states 75%, while another states 80%.', resolution_note: 'This illustrates how the interface displays conflicting sample sources; it is not an actual college policy. Confirm real requirements with the Academic Office.', sources: [{ document_name: 'SAMPLE — Student Handbook 2025–26.pdf', issue_date: '2025-06-02', page_number: 32, excerpt: 'SAMPLE EXCERPT: A minimum of 75% attendance is required to appear for end-semester examinations.' }, { document_name: 'SAMPLE — Attendance Policy Circular 2026.pdf', issue_date: '2026-02-10', page_number: 2, excerpt: 'SAMPLE EXCERPT: Students must maintain a minimum attendance of 80% in each course.' }] },
    escalation: null, followups: ['Can you draft a message to the Academic Office?'],
  },
  notFound: {
    conversation_id: 'conv-hostel', status: 'not_found', evidence_level: 'none',
    answer: 'SAMPLE RESPONSE — This mock scenario has no source confirming whether students can extend their hostel stay after exams.',
    action_plan: null, citations: [], conflict: null,
    escalation: { recommended: true, target_office: 'Hostel Administration', reason: 'No indexed source confirms the post-examination stay policy.', draft_subject: 'Clarification on hostel stay after final examinations', draft_body: 'Hello Hostel Administration,\n\nCould you please confirm whether final-year students may remain in the hostel after their final examinations, and what approval or steps are required?\n\nThank you.' },
    followups: ['Would you like to review the current hostel policies?'],
  },
}

export const mockPolicyComparison: PolicyComparison = {
  old_document: { id: 'policy-2025', name: 'SAMPLE — Merit Scholarship Guidelines 2025.pdf', issue_date: '2025-01-10' },
  new_document: { id: 'policy-2026', name: 'SAMPLE — Merit Scholarship Guidelines 2026.pdf', issue_date: '2026-01-12' },
  summary: 'SAMPLE COMPARISON — This fictional 2026 revision changes the minimum CGPA and adds an example application window. It does not describe an actual college policy.',
  changes: [
    { parameter: 'Minimum CGPA', old_rule: '7.5 or above', new_rule: '8.0 or above', impact_level: 'high', old_page: 3, new_page: 4 },
    { parameter: 'Application window', old_rule: 'Dates announced by the department', new_rule: '1 February–15 March each academic year', impact_level: 'medium', old_page: 5, new_page: 6 },
    { parameter: 'Disciplinary status', old_rule: 'No stated condition', new_rule: 'No active disciplinary action at the time of application', impact_level: 'medium', old_page: 3, new_page: 4 },
  ],
}

export const mockDeadlines: Deadline[] = [
  { id: 'deadline-1', event: 'Merit scholarship applications close', deadline_date: '2027-01-20', description: 'Sample deadline. Check the official scholarship notice for current dates.', status: 'published' },
  { id: 'deadline-2', event: 'Exam registration deadline', deadline_date: '2027-02-05', description: 'Sample deadline. Check the official examination circular for current dates.', status: 'published' },
]

export const mockPendingDeadlines: Deadline[] = [
  { id: 'deadline-draft-1', event: 'Spring semester add/drop window', deadline_date: '2027-01-18', description: 'Draft pending review of the registrar circular.', status: 'draft' },
]

export const mockStats: AdminStats = { documents_indexed: 148, chunks: 5824, questions_asked: 2361, deadlines_published: 12 }

export const mockKnowledgeGaps = [
  { topic: 'Hostel extension after exams', questions: 38, unanswered: 31, department: 'All departments', signal: 'No current source', recommended_circular: 'Hostel stay after examinations guidance' },
  { topic: 'International student fee waiver', questions: 24, unanswered: 17, department: 'International Relations', signal: 'Low evidence coverage', recommended_circular: 'International student financial support circular' },
  { topic: 'Lab access during semester break', questions: 19, unanswered: 14, department: 'Engineering', signal: 'Repeated unresolved questions', recommended_circular: 'Semester break laboratory access notice' },
]

export const mockConversations: ConversationSummary[] = [
  { id: 'conv-scholarship', title: 'Merit scholarship eligibility', updated_at: '2026-10-14T09:32:00Z' },
  { id: 'conv-attendance', title: 'Attendance requirement', updated_at: '2026-10-13T16:20:00Z' },
  { id: 'conv-hostel', title: 'Hostel stay after exams', updated_at: '2026-10-12T11:04:00Z' },
]

export const mockAnswers = [mockScenarios.strongEvidence, mockScenarios.actionChecklist, mockScenarios.conflictWarning, mockScenarios.notFound]

export function chooseMockAnswer(question: string): ChatResponse {
  const q = question.toLowerCase()
  if (/hostel|extension|after exam/.test(q)) return { ...mockScenarios.notFound, conversation_id: 'conv-hostel' }
  if (/attendance|conflict|contradict/.test(q)) return { ...mockScenarios.conflictWarning, conversation_id: 'conv-attendance' }
  if (/checklist|steps|apply|application|fee waiver|action/.test(q)) return { ...mockScenarios.actionChecklist, conversation_id: 'conv-fee-waiver' }
  return { ...mockScenarios.strongEvidence, conversation_id: 'conv-scholarship' }
}
