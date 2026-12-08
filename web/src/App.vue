<template>
  <el-container class="shell">
    <el-aside :width="collapsed ? '64px' : '240px'" class="side">
      <div class="brand">
        <div class="logo">D</div>
        <div v-if="!collapsed" class="brand-text">
          <div class="title">Danfoss</div>
          <div class="sub">权限治理平台</div>
        </div>
      </div>
      <el-menu :default-active="tab" class="menu" :collapse="collapsed"
               background-color="transparent" text-color="#d1d5db"
               active-text-color="#ffffff" @select="onSelect">
        <el-menu-item v-for="item in items" :key="item.key" :index="item.key">
          <el-icon><component :is="item.icon" /></el-icon>
          <template #title>{{ item.label }}</template>
        </el-menu-item>
      </el-menu>
      <div class="footer">
        <span class="status-dot" :class="dotClass" />
        <span v-if="!collapsed" class="dim">{{ statusText }}</span>
      </div>
    </el-aside>

    <el-container>
      <el-header class="topbar" height="56px">
        <div class="page-title">{{ currentLabel }}</div>
        <div class="topbar-right">
          <span class="dim">站点</span>
          <el-select v-model="selectedSite" style="width:230px" size="default"
                     placeholder="全部站点" @change="onSiteChange">
            <el-option label="全部站点" value="" />
            <el-option v-for="s in sites" :key="s.site_id" :label="s.title" :value="s.site_id" />
          </el-select>
          <StatusTag :status="overview?.last_run?.status || ''" v-if="overview?.last_run" />
          <span class="dim" v-if="overview?.last_scan_time">上次扫描 {{ fmt(overview.last_scan_time) }}</span>
        </div>
      </el-header>
      <el-main class="main">
        <div class="page">
          <Dashboard v-if="tab === 'dashboard'" />
          <MembersView v-else-if="tab === 'members'" @open-member="openMember" />
          <MemberView v-else-if="tab === 'member'" :initial-email="memberEmail" />
          <GroupsView v-else-if="tab === 'groups'" />
          <FilesView v-else-if="tab === 'files'" />
          <DiffView v-else-if="tab === 'diff'" :preset-b="diffPreset" />
          <SnapshotsView v-else-if="tab === 'snapshots'" @diff-with="diffWith" />
          <TimelineView v-else-if="tab === 'timeline'" />
          <HistoryView v-else-if="tab === 'history'" />
          <AuditView v-else-if="tab === 'audit'" />
          <ConsoleView v-else-if="tab === 'console'" />
        </div>
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import {
  DataBoard, User, UserFilled, Collection, Clock, Switch, Tickets, Histogram, Setting,
  Document, Notebook, Fold,
} from '@element-plus/icons-vue'
import { api, fmt } from './api'
import { selectedSite } from './siteState'
import StatusTag from './components/StatusTag.vue'
import Dashboard from './components/Dashboard.vue'
import MembersView from './components/MembersView.vue'
import MemberView from './components/MemberView.vue'
import GroupsView from './components/GroupsView.vue'
import FilesView from './components/FilesView.vue'
import DiffView from './components/DiffView.vue'
import SnapshotsView from './components/SnapshotsView.vue'
import TimelineView from './components/TimelineView.vue'
import HistoryView from './components/HistoryView.vue'
import AuditView from './components/AuditView.vue'
import ConsoleView from './components/ConsoleView.vue'

const items = [
  { key: 'dashboard', label: '仪表盘', icon: DataBoard },
  { key: 'members', label: '成员目录', icon: UserFilled },
  { key: 'member', label: '成员权限查询', icon: User },
  { key: 'groups', label: '组成员', icon: Collection },
  { key: 'files', label: '文件访问查询', icon: Document },
  { key: 'diff', label: '变化对比', icon: Switch },
  { key: 'snapshots', label: '快照管理', icon: Clock },
  { key: 'timeline', label: '时间线', icon: Histogram },
  { key: 'history', label: '历史记录', icon: Tickets },
  { key: 'audit', label: '审计日志', icon: Notebook },
  { key: 'console', label: '治理操作台', icon: Setting },
]

const collapsed = ref(false)
const tab = ref('dashboard')
const memberEmail = ref('')
const overview = ref(null)
const sites = ref([])
const currentLabel = computed(() => items.find(i => i.key === tab.value)?.label || '')
const dotClass = computed(() => {
  const s = overview.value?.last_run?.status
  return s === 'success' ? 'ok' : s === 'running' ? 'run' : s ? 'err' : 'idle'
})
const statusText = computed(() => {
  const s = overview.value?.last_run?.status
  if (!s) return '尚无扫描'
  return s === 'running' ? '扫描进行中' : `最近扫描 ${s}`
})

function onSelect(key) { tab.value = key }
function openMember(email) { memberEmail.value = email; tab.value = 'member' }
const diffPreset = ref(null)
function diffWith(snapshotId) { diffPreset.value = snapshotId; tab.value = 'diff' }

async function loadOverview() {
  try { overview.value = await api('/api/overview') } catch {}
}
async function loadSites() {
  try { sites.value = (await api('/api/sites')).sites } catch {}
}
function onSiteChange() { loadOverview() }

let timer = null
onMounted(() => {
  loadOverview(); loadSites()
  timer = setInterval(() => { loadOverview(); loadSites() }, 10000)
})
onUnmounted(() => clearInterval(timer))
</script>

<style scoped>
.shell { height: 100vh; }
.side { background: var(--ink-900); color: #fff; display: flex; flex-direction: column;
        transition: width .2s; }
.brand { display: flex; gap: 12px; align-items: center; padding: 18px 16px 14px;
         border-bottom: 1px solid rgba(255,255,255,.08); }
.logo { width: 38px; height: 38px; border-radius: var(--radius-md); background: var(--brand);
        display: grid; place-items: center; font-weight: 800; font-size: 16px; flex: none; }
.title { font-weight: 700; font-size: 15px; line-height: 1.2; letter-spacing: .3px; }
.sub { font-size: 10px; color: var(--ink-500); margin-top: 3px; }
.menu { border: none; flex: 1; padding-top: var(--sp-2); }
.menu :deep(.el-menu-item) {
  height: 40px; margin: 2px 10px; border-radius: var(--radius-md);
  transition: all .15s; position: relative;
}
.menu :deep(.el-menu-item:hover) { background: rgba(255,255,255,.06); color: #fff; }
.menu :deep(.el-menu-item.is-active) {
  background: rgba(255,255,255,.08); color: #fff;
}
.menu :deep(.el-menu-item.is-active)::before {
  content: ""; position: absolute; left: 0; top: 8px; bottom: 8px;
  width: 3px; background: var(--brand); border-radius: 2px;
}
.menu :deep(.el-icon) { font-size: 17px; margin-right: 10px; }
.footer { padding: 14px 16px; font-size: var(--fs-small); color: var(--ink-500);
          border-top: 1px solid rgba(255,255,255,.08); display: flex; gap: 8px; align-items: center; }
.status-dot { width: 8px; height: 8px; border-radius: 50%; background: var(--ink-500); }
.status-dot.ok { background: var(--ok); }
.status-dot.run { background: #2563eb; animation: blink 1.2s infinite; }
.status-dot.err { background: var(--danger); }
.status-dot.idle { background: var(--ink-500); }
@keyframes blink { 50% { opacity: .25; } }
.topbar { background: var(--surface); border-bottom: 1px solid var(--ink-200);
          display: flex; align-items: center; justify-content: space-between; }
.page-title { font-size: var(--fs-h2); font-weight: 700; color: var(--ink-900); }
.topbar-right { display: flex; gap: var(--sp-3); align-items: center; }
.main { padding: var(--sp-6); overflow: auto; }
.page { max-width: 1600px; margin: 0 auto; }
.dim { color: var(--ink-500); font-size: var(--fs-small); }
</style>
