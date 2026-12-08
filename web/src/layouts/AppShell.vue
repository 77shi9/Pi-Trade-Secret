<template>
  <el-container class="shell">
    <el-aside :width="collapsed ? '64px' : '232px'" class="side">
      <div class="brand">
        <div class="logo">D</div>
        <div v-if="!collapsed" class="brand-text">
          <div class="title">Danfoss</div>
          <div class="sub">权限治理平台</div>
        </div>
      </div>
      <el-menu :default-active="route.path" :collapse="collapsed" class="menu"
               background-color="transparent" text-color="#d1d5db"
               active-text-color="#ffffff" :collapse-transition="false"
               @select="go">
        <el-menu-item v-for="r in menuRoutes" :key="r.path" :index="r.path">
          <el-icon><component :is="iconComp(r.meta.icon)" /></el-icon>
          <template #title>{{ r.meta.title }}</template>
        </el-menu-item>
      </el-menu>
      <div class="footer">
        <span class="status-dot" :class="dotClass" />
        <span v-if="!collapsed" class="dim">{{ statusText }}</span>
      </div>
    </el-aside>

    <el-container>
      <el-header class="topbar" height="56px">
        <div class="left">
          <el-button text :icon="collapsed ? Expand : Fold" class="collapse-btn" @click="collapsed = !collapsed" />
          <el-breadcrumb separator="/">
            <el-breadcrumb-item :to="{ path: '/dashboard' }">首页</el-breadcrumb-item>
            <el-breadcrumb-item>{{ route.meta.title }}</el-breadcrumb-item>
          </el-breadcrumb>
        </div>
        <div class="right">
          <span class="dim">站点</span>
          <el-select v-model="selectedSite" style="width:220px" size="default"
                     placeholder="全部站点" @change="onSiteChange">
            <el-option label="全部站点" value="" />
            <el-option v-for="s in sites" :key="s.site_id" :label="s.title" :value="s.site_id" />
          </el-select>
          <StatusTag v-if="overview?.last_run" :status="overview.last_run.status" />
          <span class="dim" v-if="overview?.last_scan_time">上次扫描 {{ fmt(overview.last_scan_time) }}</span>
        </div>
      </el-header>

      <!-- 多标签页栏（Soybean 式，可关闭） -->
      <div class="tabbar">
        <div v-for="t in tabs" :key="t.path"
             class="tab" :class="{ active: active === t.path }" @click="go(t.path)">
          <span class="tab-dot" />
          <span class="tab-title">{{ t.title }}</span>
          <span v-if="!t.affix" class="tab-close" @click.stop="close(t.path)">✕</span>
        </div>
        <div class="tabbar-actions">
          <el-dropdown trigger="click" @command="cmd => cmd === 'others' && closeOthers(active)">
            <span class="tabbar-more">▾</span>
            <template #dropdown>
              <el-dropdown-item command="others">关闭其他标签</el-dropdown-item>
            </template>
          </el-dropdown>
        </div>
      </div>

      <el-main class="main">
        <router-view v-slot="{ Component }">
          <keep-alive :max="12">
            <component :is="Component" />
          </keep-alive>
        </router-view>
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import * as Icons from '@element-plus/icons-vue'
import { api, fmt } from '../api'
import { selectedSite } from '../siteState'
import StatusTag from '../components/StatusTag.vue'
import { useTabs } from '../composables/useTabs'

const route = useRoute()
const router = useRouter()
const { tabs, active, addTab, initFromRoute, close, closeOthers, go } = useTabs()

const menuRoutes = routes.filter(r => r.meta?.title)
const collapsed = ref(false)
const overview = ref(null)
const sites = ref([])

function iconComp(name) { return Icons[name] || DataBoard }
const dotClass = computed(() => {
  const s = overview.value?.last_run?.status
  return s === 'success' ? 'ok' : s === 'running' ? 'run' : s ? 'err' : 'idle'
})
const statusText = computed(() => {
  const s = overview.value?.last_run?.status
  if (!s) return '尚无扫描'
  return s === 'running' ? '扫描进行中' : `最近扫描 ${s}`
})

async function loadOverview() {
  try { overview.value = await api('/api/overview') } catch {}
}
async function loadSites() {
  try { sites.value = (await api('/api/sites')).sites } catch {}
}
function onSiteChange() { loadOverview() }

watch(() => route.path, () => addTab(route), { immediate: true })
initFromRoute()

let timer = null
onMounted(() => { loadOverview(); loadSites(); timer = setInterval(loadOverview, 10000) })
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
.title { font-weight: 700; font-size: 15px; letter-spacing: .3px; }
.sub { font-size: 10px; color: var(--ink-500); margin-top: 3px; }
.menu { border: none; flex: 1; padding-top: var(--sp-2); }
.menu :deep(.el-menu-item) { height: 40px; margin: 2px 10px; border-radius: var(--radius-md);
  transition: all .15s; position: relative; }
.menu :deep(.el-menu-item:hover) { background: rgba(255,255,255,.06); color: #fff; }
.menu :deep(.el-menu-item.is-active) { background: rgba(255,255,255,.08); color: #fff; }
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
          display: flex; align-items: center; justify-content: space-between; padding: 0 var(--sp-6); }
.left { display: flex; align-items: center; gap: var(--sp-3); }
.collapse-btn { font-size: 16px; }
.right { display: flex; gap: var(--sp-3); align-items: center; }
.tabbar { background: var(--surface); border-bottom: 1px solid var(--ink-200);
          display: flex; align-items: center; padding: 4px var(--sp-4); gap: 6px; overflow-x: auto; }
.tab { display: flex; align-items: center; gap: 6px; padding: 5px 12px;
       border: 1px solid var(--ink-200); border-radius: var(--radius-sm);
       cursor: pointer; font-size: var(--fs-small); color: var(--ink-700);
       user-select: none; transition: all .15s; white-space: nowrap; }
.tab:hover { color: var(--brand); border-color: var(--brand); }
.tab.active { background: var(--brand); border-color: var(--brand); color: #fff; }
.tab-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--brand); }
.tab.active .tab-dot { background: #fff; }
.tab-close { border-radius: 50%; width: 14px; height: 14px; display: grid; place-items: center;
             font-size: 10px; line-height: 1; }
.tab-close:hover { background: rgba(0,0,0,.15); color: #fff; }
.tab.active .tab-close:hover { background: rgba(255,255,255,.3); }
.tabbar-actions { margin-left: auto; }
.tabbar-more { cursor: pointer; color: var(--ink-500); padding: 0 6px; }
.main { padding: var(--sp-4) var(--sp-6); overflow: auto;
        background: var(--ink-50); }
</style>
