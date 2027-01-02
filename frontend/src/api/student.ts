import http, { getCookie } from './http'

export interface Course {
  id: number
  name: string
  code: string
  language: string
  description: string | null
  enrolled: boolean
}

export interface Question {
  id: number
  kp_id: number | null
  type: string
  stem: string
  options: string[] | null
  language: string | null
  starter_code: string | null
  difficulty: number
  favorited?: boolean
}

export interface PathNode {
  id: number
  kp_id: number
  kp_name: string
  summary: string | null
  mastery: number
  status: string
  sort: number
  ease_factor: number
  interval_days: number
  next_review_at: string | null
}

export interface KnowledgeInfo {
  id: number
  course_id: number
  name: string
  summary: string | null
  difficulty: number
  mastery: number
  favorited?: boolean
}

export interface ReviewItem {
  node_id: number
  kp_id: number
  kp_name: string
  course_id: number
  course_name: string
  status: string
  next_review_at: string
  interval_days: number
  ease_factor: number
}

export interface GraphData {
  nodes: { id: number; name: string; mastery: number }[]
  edges: { from: number; to: number; type: string }[]
}

export interface ProblemItem {
  id: number
  course_id: number
  kp_id: number | null
  difficulty: number
  difficulty_label: string
  title: string
  language: string | null
  has_test_cases: boolean
  pass_rate: number | null
  passed_by_me: boolean
  favorited?: boolean
}

export interface ProfileData {
  user: { id: number; email: string; nickname: string | null }
  mastery: Record<string, number>
  streak_days: number
  progress: { course_id: number; course_name: string; total: number; mastered: number; learning: number; started: number; avg_mastery: number }[]
  review_today: ReviewItem[]
  review_upcoming: ReviewItem[]
  mistakes: { id: number; language: string; code: string; stderr: string; created_at: string | null }[]
}

export async function listCourses(): Promise<Course[]> {
  const { data } = await http.get('/student/courses')
  return data
}

export async function enroll(courseIds: number[]) {
  const { data } = await http.post('/student/enroll', { course_ids: courseIds })
  return data
}

export async function getOnboarding(courseId: number): Promise<Question[]> {
  const { data } = await http.get('/student/onboarding', { params: { course_id: courseId } })
  return data
}

export async function submitOnboarding(courseId: number, answers: { question_id: number; selected: string }[]) {
  const { data } = await http.post('/student/onboarding/submit', { course_id: courseId, answers })
  return data
}

export async function getPath(courseId: number): Promise<PathNode[]> {
  const { data } = await http.get('/student/path', { params: { course_id: courseId } })
  return data
}

export async function getGraph(courseId: number): Promise<GraphData> {
  const { data } = await http.get('/student/graph', { params: { course_id: courseId } })
  return data
}

export async function listProblems(courseId?: number): Promise<ProblemItem[]> {
  const { data } = await http.get('/student/problems', { params: courseId ? { course_id: courseId } : {} })
  return data
}

export interface ReferenceSolution {
  title: string
  language: string | null
  code: string
  explanation?: string
}

export interface QuestionDetail {
  id: number
  course_id: number
  kp_id: number | null
  type: string
  stem: string
  options_json: string | null
  difficulty: number
  language: string | null
  starter_code: string | null
  test_cases_json: string | null
  explanation: string | null
  has_test_cases: boolean
  case_count: number
  judge_mode: 'leetcode' | 'stdin' | 'free'
  supported_languages?: string[]
  starter_by_language?: Record<string, string | null>
  passed_before?: boolean
  reference_count?: number
  reference_solutions?: ReferenceSolution[] | null
}

export async function importTempPlan(planId: number) {
  const { data } = await http.post(`/student/temp-plans/${planId}/import`)
  return data as { ok: boolean; plan_id: number; title: string; node_count: number; imported_kps: number[] }
}

export async function getQuestionDetail(questionId: number): Promise<QuestionDetail> {
  const { data } = await http.get(`/student/question/${questionId}`)
  return data
}

export async function getExercises(kpId: number): Promise<Question[]> {
  const { data } = await http.get('/student/exercises', { params: { kp_id: kpId } })
  return data
}

export async function getKnowledge(kpId: number): Promise<KnowledgeInfo> {
  const { data } = await http.get(`/student/knowledge/${kpId}`)
  return data
}

export async function submitAnswer(payload: { question_id: number; selected?: string; code?: string; source?: string; stdin?: string; language?: string }) {
  const { data } = await http.post('/student/answer/submit', payload)
  return data
}

export async function getProfile(): Promise<ProfileData> {
  const { data } = await http.get('/profile/me')
  return data
}

export interface AccountBadge {
  key: string
  name: string
  desc: string
  icon: string
  earned: boolean
}

export interface AccountOverview {
  user: {
    id: number
    email: string
    nickname: string | null
    bio: string | null
    avatar_url: string | null
    created_at: string | null
  }
  courses: { id: number; name: string; code: string }[]
  stats: {
    streak_days: number
    mastered_kps: number
    passed_problems: number
    qa_count: number
    onboarding_done: number
  }
  badges: AccountBadge[]
  recent: { type: string; title: string; time: string | null; link?: string }[]
  security: { status: number; last_login_at: string | null; password_changed_at: string | null }
}

export async function getAccountOverview(): Promise<AccountOverview> {
  const { data } = await http.get('/student/account/overview')
  return data
}

export interface PreferencesData {
  daily_target: number
  weekly_target: number
  ai_style: 'concise' | 'detailed' | 'encouraging'
  show_decorations: boolean
  progress: { daily_done: number; daily_target: number; weekly_done: number; weekly_target: number }
}

export async function getPreferences(): Promise<PreferencesData> {
  const { data } = await http.get('/student/preferences')
  return data
}

export async function updatePreferences(payload: Partial<Omit<PreferencesData, 'progress'>>): Promise<PreferencesData> {
  const { data } = await http.put('/student/preferences', payload)
  return data
}

export interface FavoriteItem {
  id: number
  target_type: 'question' | 'knowledge'
  target_id: number
  title: string
  subtitle: string
  link: string
  created_at: string | null
}

export async function listFavorites(): Promise<FavoriteItem[]> {
  const { data } = await http.get('/student/favorites')
  return data
}

export async function addFavorite(target_type: 'question' | 'knowledge', target_id: number) {
  const { data } = await http.post('/student/favorites', { target_type, target_id })
  return data as { id: number; target_type: string; target_id: number; favorited: boolean }
}

export async function removeFavorite(target_type: 'question' | 'knowledge', target_id: number) {
  await http.delete(`/student/favorites/${target_type}/${target_id}`)
}

export interface MistakeBook {
  wrong_questions: {
    question_id: number
    title: string
    question_type: string
    course_name: string
    kp_name: string | null
    wrong_count: number
    last_wrong_at: string | null
    link: string
  }[]
  due_reviews: {
    node_id: number
    kp_id: number
    kp_name: string
    course_name: string
    next_review_at: string
    interval_days: number
    ease_factor: number
    link: string
  }[]
  wrong_count: number
  due_count: number
}

export async function getMistakeBook(): Promise<MistakeBook> {
  const { data } = await http.get('/student/mistake-book')
  return data
}

export interface NoteItem {
  kp_id: number
  kp_name: string
  course_id?: number
  course_name?: string
  content: string
  updated_at: string | null
}

export async function listNotes(): Promise<NoteItem[]> {
  const { data } = await http.get('/student/notes')
  return data
}

export async function getNote(kpId: number): Promise<NoteItem> {
  const { data } = await http.get(`/student/notes/${kpId}`)
  return data
}

export async function saveNote(kpId: number, content: string): Promise<NoteItem> {
  const { data } = await http.put(`/student/notes/${kpId}`, { content })
  return data
}

export async function deleteNote(kpId: number): Promise<void> {
  await http.delete(`/student/notes/${kpId}`)
}

export interface CodeCheck {
  language: string
  status: string
  message: string
  duration: number
  cached?: boolean
}

export interface BehaviorInfo {
  type: string
  label: string
  advice: string
  run_seq?: number | null
  diff_span?: number | null
  elapsed_sec?: number | null
}

export interface BehaviorSummary {
  latest: (BehaviorInfo & {
    id?: number
    language?: string
    behavior_type?: string
    created_at?: string
    behavior?: BehaviorInfo
  }) | null
  stats: { type: string; label: string; count: number }[]
  recent: {
    id: number
    language: string
    behavior_type: string
    behavior_label: string
    advice: string
    run_seq: number | null
    diff_span: number | null
    elapsed_sec: number | null
    created_at: string | null
  }[]
}

export async function runCode(language: string, code: string, stdin?: string) {
  const { data } = await http.post('/code/run', { language, code, stdin })
  return data as any & { behavior?: BehaviorInfo }
}

// AI 分析错误：把代码 + 报错 / 输出 / 未通过用例交给 Coach
export async function analyzeCode(payload: {
  language: string
  code: string
  stderr?: string
  stdout?: string
  question_id?: number | null
  cases?: any[]
}): Promise<{
  feedback: string
  agent_chain?: string[]
  sources?: number
  guard?: string
  code_checks?: CodeCheck[]
  behavior?: BehaviorInfo | null
}> {
  const { data } = await http.post('/code/analyze', payload)
  return data
}

export async function getBehavior(): Promise<BehaviorSummary> {
  const { data } = await http.get('/student/behavior')
  return data
}

export async function getChatVerify(qaLogId: number): Promise<{ status: string; code_checks: CodeCheck[] }> {
  const { data } = await http.get(`/chat/verify/${qaLogId}`)
  return data
}

// AI 答疑（SSE 流式）：用 fetch 直接消费 text/event-stream
export interface ChatCitation {
  chunk_id: number | null
  source: string
  content: string
}

export interface ChatContextMeta {
  history_rounds?: number
  weak_kps?: number
  chunks?: number
  chars_used?: number
  chars_budget?: number
  truncated?: boolean
}

export interface TempPlanItem {
  day: number
  kp_id: number | null
  kp_name: string
  minutes: number
  task: string
  mastery: number | null
  reason: string
}

export interface TempPlanMeta {
  id: number
  title: string
  days: number
  daily_minutes: number
  summary: string
  items: TempPlanItem[]
  status: string
  source?: string
}

export async function askStream(
  question: string,
  courseId: number | null,
  history: { q: string; a: string }[],
  onDelta: (text: string) => void,
  onMeta: (meta: {
    guard: string
    sources: number
    citations?: ChatCitation[]
    context?: ChatContextMeta
    temp_plan?: TempPlanMeta | null
    kb_miss?: boolean
    qa_log_id?: number | null
    verify_pending?: boolean
  }) => void,
): Promise<void> {
  const res = await fetch('/api/v1/chat/ask', {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': getCookie('csrf_token') },
    body: JSON.stringify({ question, course_id: courseId, code: '', history }),
  })
  if (!res.ok || !res.body) {
    const text = await res.text()
    throw new Error(text || '请求失败')
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop() || ''
    for (const part of parts) {
      const line = part.trim()
      if (!line.startsWith('data:')) continue
      const payload = line.slice(5).trim()
      if (payload === '[DONE]') return
      try {
        const obj = JSON.parse(payload)
        if (obj.type === 'delta') onDelta(obj.text)
        else if (obj.type === 'meta')
          onMeta({
            guard: obj.guard,
            sources: obj.sources,
            citations: obj.citations || [],
            context: obj.context || {},
            temp_plan: obj.temp_plan || null,
            kb_miss: !!obj.kb_miss,
            qa_log_id: obj.qa_log_id ?? null,
            verify_pending: !!obj.verify_pending,
          })
      } catch {
        // 忽略无法解析的分片
      }
    }
  }
}

// ---------- 学生留言（对题目有疑问 → 向管理员提问） ----------

export interface StudentMessage {
  id: number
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

export async function createMessage(payload: {
  question_id?: number | null
  kind?: 'question' | 'kb_miss'
  course_id?: number | null
  content: string
}) {
  const { data } = await http.post('/student/messages', payload)
  return data as StudentMessage
}

export async function listMyMessages() {
  const { data } = await http.get('/student/messages')
  return data as StudentMessage[]
}

// ---------- 智能出题与过程可视化 ----------

export interface GenerateKpBrief {
  id: number
  name: string
  difficulty: number
  summary: string
}

export interface GenerateCourseOption {
  id: number
  name: string
  code: string
  language: string | null
  question_types: string[]
  kps: GenerateKpBrief[]
}

export interface WeakKpRecommendation {
  kp_id: number
  kp_name: string
  course_id: number
  course_name: string
  mastery: number
  reason: string
}

export interface GenerateContext {
  courses: GenerateCourseOption[]
  weak_kps: WeakKpRecommendation[]
  question_type_labels: Record<string, string>
}

export interface GenerateRequestPayload {
  mode: 'request' | 'example' | 'weak'
  course_id: number
  kp_id?: number | null
  question_type: 'quiz' | 'code'
  difficulty?: number | null
  count?: number
  user_request?: string | null
  base_question_id?: number | null
  variant_axes?: string[]
  weak_kp_ids?: number[]
}

export interface GenerateNodeEvent {
  type?: string
  trace_id?: number | null
  node: string
  label: string
  status: string
  attempt?: number
  duration_ms?: number
  summary?: string
  detail?: Record<string, any>
}

export interface GeneratePayloadPreview {
  stem: string
  options?: string[] | null
  language?: string | null
  starter_code?: string | null
}

export interface GenerateCandidate {
  candidate_id: number
  status: string
  question_type: string
  difficulty: number
  language: string | null
  kp_id: number | null
  title: string
  question_id: number | null
  version?: number
  root_id?: number | null
  review?: Record<string, any> | null
  updated_at?: string | null
  published_at?: string | null
  payload_preview?: GeneratePayloadPreview | null
}

export interface GenerateResultEvent {
  type: 'result'
  trace_id: number | null
  status: string
  candidates: GenerateCandidate[]
  rejected: { title: string; reasons: string[] }[]
  trace: GenerateNodeEvent[]
  duration_ms: number
  lifecycle?: Record<string, any>
  message?: string
}

export interface GenerateTraceSummary {
  id: number
  mode: string
  course_id: number | null
  kp_id: number | null
  status: string
  duration_ms: number | null
  created_at: string | null
  candidates_count: number
  status_counts: Record<string, number>
}

export interface GenerateTraceDetail {
  id: number
  mode: string
  course_id: number | null
  kp_id: number | null
  status: string
  duration_ms: number | null
  created_at: string | null
  request: Record<string, any>
  trace: GenerateNodeEvent[]
  candidates: GenerateCandidate[]
  question_ids: number[]
}

export interface GenerateStreamHandlers {
  onTraceStart?: (data: { trace_id: number; mode: string; started_at: string }) => void
  onNode?: (event: GenerateNodeEvent) => void
  onResult?: (result: GenerateResultEvent) => void
  onError?: (err: { trace_id: number | null; message: string }) => void
}

export async function getGenerateContext(): Promise<GenerateContext> {
  const { data } = await http.get('/student/questions/generate/context')
  return data
}

export async function generateQuestionsStream(
  payload: GenerateRequestPayload,
  handlers: GenerateStreamHandlers,
): Promise<void> {
  const res = await fetch('/api/v1/student/questions/generate', {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': getCookie('csrf_token') },
    body: JSON.stringify(payload),
  })
  if (!res.ok || !res.body) {
    let message = '出题请求失败'
    try {
      const text = await res.text()
      const parsed = JSON.parse(text)
      if (parsed?.detail) {
        message = typeof parsed.detail === 'string' ? parsed.detail : JSON.stringify(parsed.detail)
      } else if (text) {
        message = text.slice(0, 200)
      }
    } catch {
      // 保留默认提示
    }
    throw new Error(message)
  }
  const reader = res.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split('\n\n')
    buffer = parts.pop() || ''
    for (const part of parts) {
      const line = part.trim()
      if (!line.startsWith('data:')) continue
      const raw = line.slice(5).trim()
      if (raw === '[DONE]') return
      try {
        const obj = JSON.parse(raw)
        if (obj.type === 'trace_start') handlers.onTraceStart?.(obj)
        else if (obj.type === 'node') handlers.onNode?.(obj)
        else if (obj.type === 'result') handlers.onResult?.(obj)
        else if (obj.type === 'error') handlers.onError?.({ trace_id: obj.trace_id ?? null, message: obj.message || '出题服务暂时不可用' })
      } catch {
        // 忽略无法解析的分片
      }
    }
  }
}

export async function listGenerateTraces(): Promise<GenerateTraceSummary[]> {
  const { data } = await http.get('/student/questions/generate/traces', { params: { limit: 10 } })
  return data
}

export async function getGenerateTrace(id: number): Promise<GenerateTraceDetail> {
  const { data } = await http.get(`/student/questions/generate/traces/${id}`)
  return data
}
