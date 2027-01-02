import { createRouter, createWebHistory } from 'vue-router'
import { useUserStore } from '../store/user'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/student' },
    { path: '/login', name: 'login', component: () => import('../views/Login.vue') },
    {
      path: '/student',
      component: () => import('../views/student/Layout.vue'),
      redirect: '/student/dashboard',
      children: [
        { path: 'dashboard', name: 'dashboard', component: () => import('../views/student/Dashboard.vue') },
        { path: 'review', name: 'review', component: () => import('../views/student/Review.vue') },
        { path: 'courses', name: 'courses', component: () => import('../views/student/CourseSelect.vue') },
        { path: 'onboarding/:courseId', name: 'onboarding', component: () => import('../views/student/Onboarding.vue') },
        { path: 'path/:courseId', name: 'path', component: () => import('../views/student/LearningPath.vue') },
        { path: 'graph/:courseId', name: 'graph', component: () => import('../views/student/KnowledgeGraph.vue') },
        { path: 'learn/:nodeId', name: 'learn', component: () => import('../views/student/NodeLearn.vue') },
        { path: 'chat', name: 'chat', component: () => import('../views/student/AiChat.vue') },
        { path: 'code', name: 'code', component: () => import('../views/student/CodeEditor.vue') },
        { path: 'problems', name: 'problems', component: () => import('../views/student/ProblemList.vue') },
        { path: 'generate', name: 'generate', component: () => import('../views/student/Generate.vue') },
        { path: 'profile', name: 'profile', component: () => import('../views/student/Profile.vue') },
        { path: 'account', name: 'account', component: () => import('../views/student/Account.vue') },
      ],
    },
    {
      path: '/admin',
      component: () => import('../views/admin/Layout.vue'),
      redirect: '/admin/dashboard',
      children: [
        { path: 'dashboard', name: 'admin-dashboard', component: () => import('../views/admin/Dashboard.vue') },
        { path: 'users', name: 'admin-users', component: () => import('../views/admin/Users.vue') },
        { path: 'courses', name: 'admin-courses', component: () => import('../views/admin/Courses.vue') },
        { path: 'kb', name: 'admin-kb', component: () => import('../views/admin/Kb.vue') },
        { path: 'graph', name: 'admin-graph', component: () => import('../views/admin/Graph.vue') },
        { path: 'questions', name: 'admin-questions', component: () => import('../views/admin/Questions.vue') },
        { path: 'question-review', name: 'admin-question-review', component: () => import('../views/admin/QuestionReview.vue') },
        { path: 'messages', name: 'admin-messages', component: () => import('../views/admin/Messages.vue') },
        { path: 'template', name: 'admin-template', component: () => import('../views/admin/Template.vue') },
        { path: 'account', name: 'admin-account', component: () => import('../views/admin/Account.vue') },
      ],
    },
  ],
})

router.beforeEach(async (to) => {
  const store = useUserStore()
  const user = await store.fetchCurrentUser()
  if (!user && to.path !== '/login') return { path: '/login' }
  if (user && to.path === '/login') {
    return { path: user.role === 'admin' ? '/admin/dashboard' : '/student/dashboard' }
  }
  return true
})

export default router
