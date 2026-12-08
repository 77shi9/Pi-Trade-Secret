<template>
  <div class="page">
    <el-row :gutter="12" v-if="overview">
      <el-col :span="5"><el-card><div class="stat-card"><div class="num">{{ n(overview.last_run?.objects?.total) }}</div><div class="label">对象总数</div></div></el-card></el-col>
      <el-col :span="5"><el-card><div class="stat-card"><div class="num">{{ n(overview.last_run?.unique_scopes?.total) }}</div><div class="label">独立作用域（例外权限）</div></div></el-card></el-col>
      <el-col :span="4"><el-card><div class="stat-card"><div class="num">{{ overview.last_run?.inheritance_rate ?? '—' }}%</div><div class="label">继承率</div></div></el-card></el-col>
      <el-col :span="5"><el-card><div class="stat-card"><div class="num">{{ n(overview.tables.role_assignments) }}</div><div class="label">角色授权行</div></div></el-card></el-col>
      <el-col :span="5"><el-card><div class="stat-card"><div class="num" :style="{color: statusColor}">{{ overview.last_run?.status || '—' }}</div><div class="label">最近扫描状态</div></div></el-card></el-col>
    </el-row>
    <el-row :gutter="12" style="margin-top:12px">
      <el-col :span="6"><el-card><div class="stat-card"><div class="num" style="font-size:18px">{{ dbSize }}</div><div class="label">数据库大小</div></div></el-card></el-col>
      <el-col :span="6"><el-card><div class="stat-card"><div class="num" style="font-size:18px">{{ overview.groups_count }}</div><div class="label">站点组</div></div></el-card></el-col>
      <el-col :span="6"><el-card><div class="stat-card"><div class="num" style="font-size:18px">{{ n(overview.tables.site_group_members) }}</div><div class="label">组成员记录</div></div></el-card></el-col>
      <el-col :span="6"><el-card><div class="stat-card"><div class="num" style="font-size:16px">{{ fmt(overview.last_scan_time) }}</div><div class="label">上次扫描时间</div></div></el-card></el-col>
    </el-row>

    <el-alert v-if="overview?.scan_running" type="warning" :closable="false"
              style="margin-top:12px" title="后台扫描进行中…（见下方进度）" />

    <el-row :gutter="12" style="margin-top:12px">
      <el-col :span="14">
        <el-card>
          <template #header>独立作用域覆盖 TOP10</template>
          <div ref="scopeChart" style="height: 320px" />
        </el-card>
      </el-col>
      <el-col :span="10">
        <el-card>
          <template #header>最近扫描阶段耗时（秒）</template>
          <div ref="stageChart" style="height: 320px" />
        </el-card>
      </el-col>
    </el-row>

    <el-card style="margin-top:12px">
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span>扫描记录</span>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <el-input v-model="newSite" placeholder="新站点 URL（可选）" style="width:320px" size="small" clearable />
            <el-button size="small" type="primary" :loading="starting" @click="startScan">
              {{ overview?.scan_running ? '扫描进行中…' : '启动扫描' }}
            </el-button>
          </div>
          <div style="margin-top:4px;font-size:11px;color:#6b7280">
            留空 URL = 重新扫描当前站点；填写新站点 URL = 添加新站点（数据自动按站点隔离）
          </div>
        </div>
      </template>
      <el-table :data="scans" size="small" stripe>
        <el-table-column prop="run_id" label="运行 ID" min-width="200" />
        <el-table-column prop="status" label="状态" width="90">
          <template #default="{row}">
            <el-tag :type="row.status === 'success' ? 'success' : row.status === 'running' ? 'primary' : 'danger'" size="small">{{ row.status }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="开始" min-width="150"><template #default="{row}">{{ fmt(row.started_at) }}</template></el-table-column>
        <el-table-column label="结束" min-width="150"><template #default="{row}">{{ fmt(row.finished_at) }}</template></el-table-column>
        <el-table-column label="进度" min-width="280">
          <template #default="{row}">
            <span v-if="row.status === 'running'">{{ currentProgress(row.run_id) }}</span>
            <span v-else class="mono">—</span>
          </template>
        </el-table-column>
      </el-table>
      <div v-if="currentJob && currentJob.status === 'running'" style="margin-top:8px">
        <el-alert type="primary" :closable="false"
                  :title="`\u626b\u63cf\u8fdb\u884c\u4e2d ${currentJob.progress.elapsed} \u2014 ${currentJob.progress.phase} | \u5df2\u679a\u4e3e ${currentJob.progress.items} \u9879 | \u6743\u9650 ${currentJob.progress.permissions_done}/${currentJob.progress.permissions_total || '-'}`" />
      </div>
      <pre v-if="currentLines.length" class="progress-pre">{{ currentLines.join('\n') }}</pre>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref, computed, onUnmounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts'
import { api, fmt } from '../api'

const overview = ref(null)
const scans = ref([])
const starting = ref(false)
const newSite = ref('')
const scopeChart = ref(null)
const stageChart = ref(null)
let timer = null
let charts = []

const n = (v) => v ?? '—'
const dbSize = computed(() => {
  const b = overview.value?.db_size_bytes || 0
  return b > 1048576 ? (b / 1048576).toFixed(1) + ' MB'
                     : (b / 1024).toFixed(1) + ' KB'
})
const statusColor = computed(() => {
  const s = overview.value?.last_run?.status
  return s === 'success' ? '#1f7a33' : s ? '#b45309' : '#6b7280'
})

function renderCharts() {
  const top = overview.value?.top_scopes || []
  if (scopeChart.value && top.length) {
    let chart = charts[0] || echarts.init(scopeChart.value)
    charts[0] = chart
    chart.setOption({
      grid: { left: 260, right: 30, top: 10, bottom: 30 },
      xAxis: { type: 'value' },
      yAxis: { type: 'category', data: top.map(t => t.root_path?.split('/').pop() || t.root_path) },
      series: [{ type: 'bar', data: top.map(t => t.inheriting_count),
                 label: { show: true, position: 'right' } }],
      tooltip: { trigger: 'axis' }
    })
  }
  const st = overview.value?.last_run?.stage_seconds
  if (stageChart.value && st) {
    let chart = charts[1] || echarts.init(stageChart.value)
    charts[1] = chart
    const entries = Object.entries(st).sort((x, y) => y[1] - x[1])
    chart.setOption({
      tooltip: { trigger: 'axis', valueFormatter: (v) => v + ' s' },
      grid: { left: 60, right: 40, bottom: 30 },
      xAxis: { type: 'category', data: entries.map(([k]) => k),
               axisLabel: { rotate: 20, fontSize: 11 } },
      yAxis: { type: 'value', name: '秒' },
      series: [{ type: 'bar', data: entries.map(([, v]) => v),
                 label: { show: true, position: 'top', formatter: (p) => p.value + 's' } }]
    })
  }
}

async function load() {
  try {
    overview.value = await api('/api/overview')
    scans.value = (await api('/api/scans')).scans
  } catch (e) { ElMessage.error(`加载失败：${e}`); return }
  await nextTick()
  renderCharts()
}

async function startScan() {
  starting.value = true
  try {
    const body = newSite.value.trim() ? { site_url: newSite.value.trim() } : {}
    await api('/api/scan', { method: 'POST', body: JSON.stringify(body) })
    await pollUntilDone()
    await load()
    newSite.value = ''
  } catch (e) {
    const msg = String(e)
    ElMessage.warning(msg.startsWith('409') ? '已有扫描在运行中' : `启动失败：${msg}`)
  }
  starting.value = false
}

async function pollUntilDone() {
  for (let i = 0; i < 2400; i++) {
    await new Promise(r => setTimeout(r, 1500))
    await pollRunning()
    scans.value = (await api('/api/scans')).scans
    const still = scans.value.find(s => s.status === 'running')
    if (!still && currentJob.value && currentJob.value.status !== 'running') {
      await load()
      return
    }
  }
}

const currentJob = ref(null)          // live state of the running scan
const currentLines = computed(() => currentJob.value?.lines || [])

function currentProgress(run_id) {
  return currentJob.value?.run_id === run_id
    ? (currentJob.value.progress.phase || 'running')
    : 'running'
}

async function pollRunning() {
  const running = scans.value.find(s => s.status === 'running')
  if (!running) return
  try { currentJob.value = await api(`/api/scans/${running.run_id}`) } catch {}
}

function onResize() { charts.forEach(c => c.resize()) }

onMounted(async () => {
  await load()
  await pollRunning()
  timer = setInterval(pollRunning, 3000)
  window.addEventListener('resize', onResize)
})
onUnmounted(() => {
  clearInterval(timer)
  window.removeEventListener('resize', onResize)
  charts.forEach(c => c.dispose())
})
</script>
