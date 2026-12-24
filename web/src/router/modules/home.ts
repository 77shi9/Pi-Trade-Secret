const Layout = () => import("@/layout/index.vue");

/** 治理平台 11 页 —— 全部挂在 Layout 下 */
const children = [
  {
    path: "/dashboard",
    name: "Dashboard",
    component: () => import("@/views/governance/Dashboard.vue"),
    meta: { title: "仪表盘", icon: "ri/dashboard-line", showLink: true }
  },
  {
    path: "/members",
    name: "Members",
    component: () => import("@/views/governance/Members.vue"),
    meta: { title: "成员目录", icon: "ri/user-3-line", showLink: true }
  },
  {
    path: "/member",
    name: "MemberGrants",
    component: () => import("@/views/governance/MemberGrants.vue"),
    meta: { title: "成员权限查询", icon: "ri/user-line", showLink: false }
  },
  {
    path: "/groups",
    name: "Groups",
    component: () => import("@/views/governance/Groups.vue"),
    meta: { title: "组成员", icon: "ri/team-line", showLink: true }
  },
  {
    path: "/files",
    name: "FileMatrix",
    component: () => import("@/views/governance/FileMatrix.vue"),
    meta: { title: "例外权限树", icon: "ri/node-tree", showLink: true }
  },
  {
    path: "/compliance",
    name: "Compliance",
    component: () => import("@/views/governance/Compliance.vue"),
    meta: { title: "白名单合规", icon: "ri/shield-check-line", showLink: true }
  },
  {
    path: "/note-link",
    name: "NoteLink",
    component: () => import("@/views/governance/NoteLink.vue"),
    meta: { title: "OneNote管理", icon: "ri/link-m", showLink: true }
  },
  {
    path: "/diff",
    name: "Diff",
    component: () => import("@/views/governance/Diff.vue"),
    meta: { title: "变化对比", icon: "ri/arrow-left-right-line", showLink: false }
  },
  {
    path: "/snapshots",
    name: "Snapshots",
    component: () => import("@/views/governance/Snapshots.vue"),
    meta: { title: "快照管理", icon: "ri/time-line", showLink: true }
  },
  {
    path: "/timeline",
    name: "Timeline",
    component: () => import("@/views/governance/Timeline.vue"),
    meta: { title: "时间线", icon: "ri/line-chart-line", showLink: true }
  },
  {
    path: "/history",
    name: "History",
    component: () => import("@/views/governance/History.vue"),
    meta: { title: "历史记录", icon: "ri/file-text-line", showLink: true }
  },
  {
    path: "/audit",
    name: "Audit",
    component: () => import("@/views/governance/Audit.vue"),
    meta: { title: "治理操作日志", icon: "ri/book-2-line", showLink: true }
  },
  {
    path: "/console",
    name: "Console",
    component: () => import("@/views/governance/Console.vue"),
    meta: { title: "治理操作台", icon: "ri/settings-line", showLink: true }
  }
];

export default {
  path: "/",
  name: "Home",
  component: Layout,
  redirect: "/dashboard",
  meta: {
    icon: "ri/home-4-line",
    title: "权限治理",
    rank: 0
  },
  children
} satisfies RouteConfigsTable;
