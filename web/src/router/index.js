import { createRouter, createWebHashHistory } from 'vue-router'

/**
 * 路由表 = 页面注册表。meta: { title, icon, affix }
 * affix: 固定标签页（不可关闭）
 */
export const routes = [
  {
    path: '/dashboard', name: 'dashboard', component: () => import('../views/Dashboard.vue'),
    meta: { title: '仪表盘', icon: 'DataBoard', affix: true },
  },
  {
    path: '/members', name: 'members', component: () => import('../views/Members.vue'),
    meta: { title: '成员目录', icon: 'UserFilled' },
  },
  {
    path: '/member', name: 'member', component: () => import('../views/MemberGrants.vue'),
    meta: { title: '成员权限查询', icon: 'User' },
  },
  {
    path: '/groups', name: 'groups', component: () => import('../views/Groups.vue'),
    meta: { title: '组成员', icon: 'Collection' },
  },
  {
    path: '/files', name: 'files', component: () => import('../views/FileMatrix.vue'),
    meta: { title: '文件访问查询', icon: 'Document' },
  },
  {
    path: '/diff', name: 'diff', component: () => import('../views/Diff.vue'),
    meta: { title: '变化对比', icon: 'Switch' },
  },
  {
    path: '/snapshots', name: 'snapshots', component: () => import('../views/Snapshots.vue'),
    meta: { title: '快照管理', icon: 'Clock' },
  },
  {
    path: '/timeline', name: 'timeline', component: () => import('../views/Timeline.vue'),
    meta: { title: '时间线', icon: 'Histogram' },
  },
  {
    path: '/history', name: 'history', component: () => import('../views/History.vue'),
    meta: { title: '历史记录', icon: 'Tickets' },
  },
  {
    path: '/audit', name: 'audit', component: () => import('../views/Audit.vue'),
    meta: { title: '审计日志', icon: 'Notebook' },
  },
  {
    path: '/console', name: 'console', component: () => import('../views/Console.vue'),
    meta: { title: '治理操作台', icon: 'Setting' },
  },
]

const router = createRouter({
  history: createWebHashHistory(),
  routes,
})

export default router
