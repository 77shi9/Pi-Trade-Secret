<template>
  <el-container class="shell">
    <el-aside width="232px" class="side">
      <div class="brand">
        <div class="logo">S3</div>
        <div>
          <div class="title">Danfoss 权限治理平台</div>
          <div class="sub">Permission Scope Governance · Base 3.0</div>
        </div>
      </div>
      <el-menu :default-active="tab" class="menu" @select="onSelect"
               background-color="transparent" text-color="#c7d2e3" active-text-color="#ffffff">
        <el-menu-item v-for="item in items" :key="item.key" :index="item.key">
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.label }}</span>
        </el-menu-item>
      </el-menu>
      <div class="footer">
        <div>Base 3.0 · v13.2</div>
        <div class="dim">{{ overview?.last_run?.status ? `扫描 ${overview.last_run.status}` : '' }}</div>
      </div>
    </el-aside>

    <el-container>
      <el-header class="topbar">
        <div class="page-title">{{ currentLabel }}</div>
        <div class="right" v-if="overview">
          <el-tag size="small" :type="overview.scan_running ? 'primary' : 'success'" effect="plain">
            {{ overview.scan_running ? '扫描进行中' : '上次扫描 ' + fmt(overview.last_scan_time) }}
          </el-tag>
        </div>
      </el-header>
      <el-main class="main">
        <Dashboard v-if="tab === 'dashboard'" />
        <MembersView v-else-if="tab === 'members'" @open-member="openMember" />
        <MemberView v-else-if="tab === 'member'" :initial-email="memberEmail" />
        <GroupsView v-else-if="tab === 'groups'" />
        <DiffView v-else-if="tab === 'diff'" :preset-b="diffPreset" />
        <SnapshotsView v-else-if="tab === 'snapshots'" @diff-with="diffWith" />
        <TimelineView v-else-if="tab === 'timeline'" />
        <HistoryView v-else-if="tab === 'history'" />
        <ConsoleView v-else-if="tab === 'console'" />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import {
  DataBoard, User, UserFilled, Collection, Clock, Switch, Tickets, Histogram, Setting,
} from '@element-plus/icons-vue'
import { api, fmt } from './api'
import Dashboard from './components/Dashboard.vue'
import MembersView from './components/MembersView.vue'
import MemberView from './components/MemberView.vue'
import GroupsView from './components/GroupsView.vue'
import DiffView from './components/DiffView.vue'
import SnapshotsView from './components/SnapshotsView.vue'
import TimelineView from './components/TimelineView.vue'
import HistoryView from './components/HistoryView.vue'
import ConsoleView from './components/ConsoleView.vue'
import FilesView from './components/FilesView.vue'
import AuditView from './components/AuditView.vue'

const items = [
  { key: 'dashboard', label: '仪表盘', icon: DataBoard },
  { key: 'members', label: '成员目录', icon: UserFilled },
  { key: 'member', label: '成员权限查询', icon: User },
  { key: 'groups', label: '组成员', icon: Collection },
  { key: 'diff', label: '变化对比', icon: Switch },
  { key: 'snapshots', label: '快照管理', icon: Clock },
  { key: 'timeline', label: '时间线', icon: Histogram },
  { key: 'history', label: '历史记录', icon: Tickets },
  { key: 'console', label: '治理操作台', icon: Setting },
]

const tab = ref('dashboard')
const memberEmail = ref('')
const overview = ref(null)
const currentLabel = computed(() => items.find(i => i.key === tab.value)?.label || '')

function onSelect(key) { tab.value = key }
function openMember(email) { memberEmail.value = email; tab.value = 'member' }
const diffPreset = ref(null)
function diffWith(snapshotId) { diffPreset.value = snapshotId; tab.value = 'diff' }

let timer = null
async function loadOverview() {
  try { overview.value = await api('/api/overview') } catch {}
}
onMounted(() => { loadOverview(); timer = setInterval(loadOverview, 10000) })
onUnmounted(() => clearInterval(timer))
</script>

<style scoped>
.shell { height: 100vh; }
.side { background: linear-gradient(180deg, #1f3864 0%, #16294a 100%); color: #fff; display: flex; flex-direction: column; }
.brand { display: flex; gap: 12px; align-items: center; padding: 20px 18px 16px; border-bottom: 1px solid rgba(255,255,255,.08); }
.logo { width: 40px; height: 40px; border-radius: 10px; background: #2e75b6; display: grid; place-items: center; font-weight: 800; font-size: 15px; letter-spacing: .5px; }
.title { font-weight: 700; font-size: 17px; line-height: 1.1; }
.sub { font-size: 11px; opacity: .65; margin-top: 3px; }
.menu { border: none; flex: 1; padding-top: 8px; }
.menu :deep(.el-menu-item) { height: 44px; margin: 2px 10px; border-radius: 8px; transition: all .15s; }
.menu :deep(.el-menu-item:hover) { background: rgba(255,255,255,.07); color: #fff; }
.menu :deep(.el-menu-item.is-active) { background: linear-gradient(90deg, #2e75b6, #3b8bd9); color: #fff; box-shadow: 0 4px 12px rgba(46,117,182,.35); }
.menu :deep(.el-icon) { font-size: 18px; margin-right: 10px; }
.footer { padding: 14px 18px; font-size: 11px; opacity: .55; border-top: 1px solid rgba(255,255,255,.08); }
.dim { margin-top: 3px; }
.topbar { background: #fff; border-bottom: 1px solid #e5e7eb; display: flex; align-items: center; justify-content: space-between; }
.page-title { font-size: 17px; font-weight: 600; color: #1f2937; }
.main { background: #f5f7fa; padding: 16px 20px; overflow: auto; }
</style>
