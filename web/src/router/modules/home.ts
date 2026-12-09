const Layout = () => import("@/layout/index.vue");

/** 治理平台 11 页 —— 全部挂在 Layout 下 */
const children = [
  {
    path: "/dashboard",
    name: "Dashboard",
    component: () => import("@/views/governance/Dashboard.vue"),
    meta: { title: "仪表盘", icon: "ep/data-board", showLink: true }
  },
  {
    path: "/members",
    name: "Members",
    component: () => import("@/views/governance/Members.vue"),
    meta: { title: "成员目录", icon: "ep/user-filled", showLink: true }
  },
  {
    path: "/member",
    name: "MemberGrants",
    component: () => import("@/views/governance/MemberGrants.vue"),
    meta: { title: "成员权限查询", icon: "ep/user", showLink: false }
  },
  {
    path: "/groups",
    name: "Groups",
    component: () => import("@/views/governance/Groups.vue"),
    meta: { title: "组成员", icon: "ep/collection", showLink: true }
  },
  {
    path: "/files",
    name: "FileMatrix",
    component: () => import("@/views/governance/FileMatrix.vue"),
    meta: { title: "文件访问查询", icon: "ep/document", showLink: true }
  },
  {
    path: "/diff",
    name: "Diff",
    component: () => import("@/views/governance/Diff.vue"),
    meta: { title: "变化对比", icon: "ep/switch", showLink: false }
  },
  {
    path: "/snapshots",
    name: "Snapshots",
    component: () => import("@/views/governance/Snapshots.vue"),
    meta: { title: "快照管理", icon: "ep/clock", showLink: true }
  },
  {
    path: "/timeline",
    name: "Timeline",
    component: () => import("@/views/governance/Timeline.vue"),
    meta: { title: "时间线", icon: "ep/histogram", showLink: true }
  },
  {
    path: "/history",
    name: "History",
    component: () => import("@/views/governance/History.vue"),
    meta: { title: "历史记录", icon: "ep/tickets", showLink: true }
  },
  {
    path: "/audit",
    name: "Audit",
    component: () => import("@/views/governance/Audit.vue"),
    meta: { title: "审计日志", icon: "ep/notebook", showLink: true }
  },
  {
    path: "/console",
    name: "Console",
    component: () => import("@/views/governance/Console.vue"),
    meta: { title: "治理操作台", icon: "ep/setting", showLink: true }
  }
];

export default {
  path: "/",
  name: "Home",
  component: Layout,
  redirect: "/dashboard",
  meta: {
    icon: "ep/home-filled",
    title: "权限治理",
    rank: 0
  },
  children
} satisfies RouteConfigsTable;
