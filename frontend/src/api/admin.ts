import http from './http'

// ==================== 用户管理 ====================

export interface AdminUser {
  id: number
  email: string
  role: string
  nickname: string | null
  status: number
  created_at: string | null
}

export async function listUsers(keyword = ''): Promise<AdminUser[]> {
  const { data } = await http.get('/admin/users', { params: { keyword } })
  return data
}

export async function toggleUser(id: number) {
  const { data } = await http.post(`/admin/users/${id}/toggle`)
  return data
}

export async function resetPassword(id: number, password: string) {
  const { data } = await http.post(`/admin/users/${id}/reset-password`, { password })
  return data
}

// ==================== 课程方向 ====================

export interface AdminCourse {
  id: number
  name: string
  code: string
  language: string
  description: string | null
  kp_count: number
  question_count: number
}

export async function listAdminCourses(): Promise<AdminCourse[]> {
  const { data } = await http.get('/admin/courses')
  return data
}

export async function createCourse(payload: { name: string; code: string; language: string; description?: string }) {
  const { data } = await http.post('/admin/courses', payload)
  return data
}

export async function updateCourse(id: number, payload: { name?: string; language?: string; description?: string }) {
  const { data } = await http.put(`/admin/courses/${id}`, payload)
  return data
}

export async function deleteCourse(id: number) {
  const { data } = await http.delete(`/admin/courses/${id}`)
  return data
}

export interface BatchDeleteResult {
  deleted: { id: number; name: string }[]
  skipped: { id: number; name: string | null; reason: string }[]
}

export async function batchDeleteCourses(ids: number[]): Promise<BatchDeleteResult> {
  const { data } = await http.post('/admin/courses/batch-delete', { ids })
  return data
}

// ==================== 知识点与图谱边 ====================

export interface AdminKp {
  id: number
  course_id: number
  name: string
  difficulty: number
  summary: string | null
}

export interface AdminRelation {
  id: number
  from_kp_id: number
  to_kp_id: number
  relation_type: string
}

export async function listKps(courseId: number): Promise<AdminKp[]> {
  const { data } = await http.get('/admin/kp', { params: { course_id: courseId } })
  return data
}

export async function createKp(payload: { course_id: number; name: string; difficulty?: number; summary?: string }) {
  const { data } = await http.post('/admin/kp', payload)
  return data
}

export async function updateKp(id: number, payload: { name?: string; difficulty?: number; summary?: string }) {
  const { data } = await http.put(`/admin/kp/${id}`, payload)
  return data
}

export async function deleteKp(id: number) {
  const { data } = await http.delete(`/admin/kp/${id}`)
  return data
}

export async function listRelations(courseId: number): Promise<AdminRelation[]> {
  const { data } = await http.get('/admin/kp/relations', { params: { course_id: courseId } })
  return data
}

export async function createRelation(payload: { from_kp_id: number; to_kp_id: number; relation_type?: string }) {
  const { data } = await http.post('/admin/kp/relations', payload)
  return data
}

export async function deleteRelation(id: number) {
  const { data } = await http.delete(`/admin/kp/relations/${id}`)
  return data
}

// ==================== 路径模板 ====================

export interface AdminTemplate {
  course_id: number
  name: string
  node_sequence: number[]
}

export async function getTemplate(courseId: number): Promise<AdminTemplate> {
  const { data } = await http.get('/admin/template', { params: { course_id: courseId } })
  return data
}

export async function saveTemplate(courseId: number, payload: { name?: string; node_sequence: number[] }) {
  const { data } = await http.put('/admin/template', payload, { params: { course_id: courseId } })
  return data
}

// ==================== 题库管理 ====================

export interface ReferenceSolution {
  title?: string
  language?: string | null
  code: string
  explanation?: string
}

export interface AdminQuestion {
  id: number
  course_id: number
  kp_id: number | null
  type: string
  difficulty: number
  stem: string
  options: string[] | null
  answer: string | null
  language: string | null
  starter_code: string | null
  test_cases: { input: string; expected: string }[] | null
  reference_solutions: ReferenceSolution[] | null
  concept_rubric: string | null
  explanation: string | null
  source?: string | null
  generation_id?: number | null
  candidate_id?: number | null
  version?: number | null
}

export interface QuestionPayload {
  course_id: number
  kp_id?: number | null
  type: string
  difficulty?: number
  stem: string
  options?: string[] | null
  answer?: string | null
  language?: string | null
  starter_code?: string | null
  test_cases?: { input: string; expected: string }[] | null
  reference_solutions?: ReferenceSolution[] | null
  concept_rubric?: string | null
  explanation?: string | null
}

export async function listQuestions(courseId: number | null, type: string | null): Promise<AdminQuestion[]> {
  const params: Record<string, any> = {}
  if (courseId) params.course_id = courseId
  if (type) params.type = type
  const { data } = await http.get('/admin/questions', { params })
  return data
}

export async function createQuestion(payload: QuestionPayload) {
  const { data } = await http.post('/admin/questions', payload)
  return data
}

export async function updateQuestion(id: number, payload: QuestionPayload) {
  const { data } = await http.put(`/admin/questions/${id}`, payload)
  return data
}

export async function updateTestCases(id: number, testCases: Record<string, any>[]) {
  const { data } = await http.put(`/admin/questions/${id}/test-cases`, { test_cases: testCases })
  return data
}

export async function deleteQuestion(id: number) {
  const { data } = await http.delete(`/admin/questions/${id}`)
  return data
}

// ==================== 知识库管理 ====================

export interface AdminDoc {
  id: number
  title: string
  course_id: number
  chapter: string | null
  status: string
  error_msg: string | null
  created_at: string | null
}

export async function listDocs(): Promise<AdminDoc[]> {
  const { data } = await http.get('/admin/kb/documents')
  return data
}

export async function uploadDoc(courseId: number, title: string, chapter: string, file: File) {
  const form = new FormData()
  form.append('course_id', String(courseId))
  form.append('title', title)
  form.append('chapter', chapter)
  form.append('file', file)
  const { data } = await http.post('/admin/kb/documents', form)
  return data
}

export async function deleteDoc(id: number) {
  const { data } = await http.delete(`/admin/kb/documents/${id}`)
  return data
}

export interface BatchDeleteDocResult {
  deleted: { id: number; title: string }[]
  skipped: { id: number; title: string | null; reason: string }[]
}

export async function batchDeleteDocs(ids: number[]): Promise<BatchDeleteDocResult> {
  const { data } = await http.post('/admin/kb/documents/batch-delete', { ids })
  return data
}

export async function listChunks(docId: number): Promise<{ id: number; index: number; content: string; source_loc: string | null }[]> {
  const { data } = await http.get('/admin/kb/chunks', { params: { doc_id: docId } })
  return data
}

export async function testRetrieval(query: string, courseId: number | null, topK = 5) {
  const { data } = await http.post('/admin/kb/test-retrieval', { query, course_id: courseId, top_k: topK })
  return data
}

// ==================== 数据看板 ====================

export interface StatsOverview {
  total_students: number
  total_courses: number
  total_documents: number
  total_chunks: number
  total_questions: number
  total_qa: number
  total_code_runs: number
  today_active: number
  daily: { date: string; qa: number; runs: number; new_users: number }[]
  per_course: { course_id: number; name: string; kp_count: number; question_count: number; doc_count: number }[]
  guard_stats: Record<string, number>
}

export async function getStatsOverview(): Promise<StatsOverview> {
  const { data } = await http.get('/admin/stats/overview')
  return data
}

// ==================== 学生留言 ====================

export interface AdminMessage {
  id: number
  student_id: number
  student_email: string | null
  question_id: number | null
  question_title: string | null
  kind?: 'question' | 'kb_miss'
  course_id?: number | null
  course_name?: string | null
  content: string
  admin_reply: string | null
  status: 'pending' | 'replied'
  created_at: string | null
  replied_at: string | null
}

export async function listMessages(status?: string): Promise<AdminMessage[]> {
  const params: Record<string, any> = {}
  if (status) params.status = status
  const { data } = await http.get('/admin/messages', { params })
  return data
}

export async function replyMessage(id: number, reply: string) {
  const { data } = await http.post(`/admin/messages/${id}/reply`, { reply })
  return data
}

// ==================== 出题审核与版本发布 ====================

export interface AdminCandidate {
  id: number
  generation_id: number
  user_id: number
  course_id: number
  course_name?: string
  kp_id: number | null
  kp_name?: string
  question_type: string
  language: string | null
  difficulty: number | null
  status: string
  version: number
  root_id: number | null
  parent_candidate_id: number | null
  question_id: number | null
  title: string
  validation: Record<string, any> | null
  review: Record<string, any> | null
  created_at: string | null
  updated_at: string | null
  published_at: string | null
}

export interface AdminCandidateDetail extends AdminCandidate {
  payload: Record<string, any>
  version_chain: {
    id: number
    version: number
    status: string
    question_id: number | null
    created_at: string | null
    published_at: string | null
    review: Record<string, any> | null
    is_current: boolean
  }[]
  generation?: { id: number; status: string; created_at: string | null; duration_ms: number | null } | null
  generation_trace?: Record<string, any>[]
  rag?: { query: string; citations: Record<string, any>[]; max_similarity: number }
}

export async function listQuestionCandidates(params: { status?: string; course_id?: number; limit?: number } = {}) {
  const { data } = await http.get('/admin/question-candidates', { params })
  return data as AdminCandidate[]
}

export async function getQuestionCandidate(id: number) {
  const { data } = await http.get(`/admin/question-candidates/${id}`)
  return data as AdminCandidateDetail
}

export async function approveQuestionCandidate(id: number, comment = '') {
  const { data } = await http.post(`/admin/question-candidates/${id}/approve`, { comment })
  return data as AdminCandidate
}

export async function rejectQuestionCandidate(id: number, reason: string) {
  const { data } = await http.post(`/admin/question-candidates/${id}/reject`, { reason })
  return data as AdminCandidate
}

export async function publishQuestionCandidate(id: number) {
  const { data } = await http.post(`/admin/question-candidates/${id}/publish`)
  return data as { question_id: number; version: number; source: string; candidate: AdminCandidate }
}
