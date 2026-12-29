import http from './http'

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

export interface ProfileData {
  user: { id: number; email: string; nickname: string | null }
  mastery: Record<string, number>
  streak_days: number
  progress: { course_id: number; course_name: string; total: number; mastered: number }[]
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

export async function getExercises(kpId: number): Promise<Question[]> {
  const { data } = await http.get('/student/exercises', { params: { kp_id: kpId } })
  return data
}

export async function getKnowledge(kpId: number): Promise<KnowledgeInfo> {
  const { data } = await http.get(`/student/knowledge/${kpId}`)
  return data
}

export async function submitAnswer(payload: { question_id: number; selected?: string; code?: string }) {
  const { data } = await http.post('/student/answer/submit', payload)
  return data
}

export async function getProfile(): Promise<ProfileData> {
  const { data } = await http.get('/profile/me')
  return data
}

export async function runCode(language: string, code: string) {
  const { data } = await http.post('/code/run', { language, code })
  return data
}

// AI 答疑（SSE 流式）：用 fetch 直接消费 text/event-stream
export async function askStream(
  question: string,
  courseId: number | null,
  onDelta: (text: string) => void,
  onMeta: (meta: { guard: string; sources: number }) => void,
): Promise<void> {
  const token = localStorage.getItem('token') || ''
  const res = await fetch('/api/v1/chat/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
    body: JSON.stringify({ question, course_id: courseId, code: '' }),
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
        else if (obj.type === 'meta') onMeta({ guard: obj.guard, sources: obj.sources })
      } catch {
        // 忽略无法解析的分片
      }
    }
  }
}
