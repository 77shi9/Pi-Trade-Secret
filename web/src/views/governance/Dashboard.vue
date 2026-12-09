<template>
  <div>
    <PageHeader title="仪表盘" subtitle="站点权限底账、例外权限与扫描运行状态" />

    <div class="dim" style="margin-top:-14px;margin-bottom:16px">
      留空 URL = 重新扫描当前站点；填写新站点 URL = 添加新站点（数据自动按站点隔离）
    </div>

    <!-- 统计卡 -->
    <div class="stats-row" v-if="overview">
      <div class="stat-card">
        <div class="stat-label">底账对象总数</div>
        <div class="stat-num">{{ n(overview.last_run?.objects?.total) }}</div>
        <div class="stat-sub">最近一次完整扫描</div>
      </div>
      <div class="stat-card accent">
        <div class="stat-label">独立权限作用域（例外）</div>
        <div class="stat-num">{{ n(overview.last_run?.unique_scopes?.total) }}</div>
        <div class="stat-sub">治理重点：权限与底账不同的对象</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">继承率</div>
        <div class="stat-num">{{ overview.last_run?.inheritance_rate ?? '—' }}%</div>
        <div class="stat-sub">继承对象 {{ n(overview.last_run?.objects?.total) - n(overview.last_run?.unique_scopes?.total) }} 个</div>
      </div>
      <div class="stat-card">
        <div class="stat-label">最近扫描</div>
        <div class="stat-num" style="font-size:20px;line-height:1.4">
          <StatusTag :status="overview.last_run?.status || '—'" />
        </div>
        <div class="stat-sub">{{ fmt(overview.last_run?.started_at) }}</div>
      </div>
    </div>

    <!-- 图表行 -->
    <div class="charts-row" v-if="overview">
      <el-card>
        <template #header>最近扫描阶段耗时构成（秒）</template>
        <div style="display:flex;align-items:center;gap:24px;flex-wrap:wrap">
          <div ref="donutChart" style="width:180px;height:180px;flex:none" />
          <div style="flex:1;min-width:200px">
            <div class="legend-row" v-for="(item, i) in donutLegend" :key="item.name">
              <span class="dot" :style="{ background: palette[i % palette.length] }" />
              <span class="name">{{ item.name }}</span>
              <span class="val num">{{ item.value }}s</span>
            </div>
            <div class="dim" style="margin-top:12px">来源：最近一次扫描的 stage_seconds</div>
          </div>
        </div>
      </el-card>
      <el-card>
        <template #header>独立作用域覆盖 TOP5</template>
        <div ref="scopeChart" style="height:300px" />
      </el-card>
    </div>

    <!-- 扫描记录 -->
    <el-card style="margin-top:16px">
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
          <span>扫描记录</span>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <el-input v-model="newSite"
                      placeholder="新站点 URL（可选）https://x.sharepoint.com/sites/Site"
                      style="width:300px" size="small" clearable />
            <el-button size="small" @click="load">刷新</el-button>
            <el-button size="small" type="primary" :loading="starting" @click="startScan">
              {{ overview?.scan_running ? '扫描进行中…' : '启动扫描' }}
            </el-button>
          </div>
        </div>
        <div style="margin-top:4px;font-size:11px;color:#6b7280">
          留空 URL = 重新扫描当前站点；填写新站点 URL = 添加新站点（数据自动按站点隔离）
        </div>
      </template>
      <el-table :data="scans" size="small">
        <el-table-column prop="run_id" label="运行 ID" min-width="200" class-name="mono" />
        <el-table-column label="状态" width="110">
          <template #default="{row}"><StatusTag :status="row.status" /></template>
        </el-table-column>
        <el-table-column label="开始" min-width="140">
          <template #default="{row}">{{ fmt(row.started_at) }}</template>
        </el-table-column>
        <el-table-column label="结束" min-width="140">
          <template #default="{row}">{{ fmt(row.finished_at) }}</template>
        </el-table-column>
        <el-table-column label="进度" min-width="240">
          <template #default="{row}">
            <span v-if="row.status === 'running'">{{ currentProgress(row.run_id) }}</span>
            <span v-else class="dim">—</span>
          </template>
        </el-table-column>
      </el-table>
      <div v-if="currentJob && currentJob.status === 'running'" style="margin-top:12px">
        <el-alert type="primary" :closable="false"
                  :title="`扫描进行中 ${currentJob.progress.elapsed} — ${currentJob.progress.phase} | 已枚举 ${currentJob.progress.items} 项 | 权限 ${currentJob.progress.permissions_done}/${currentJob.progress.permissions_total || '-'}`" />
      </div>
      <pre v-if="currentLines.length" class="progress-pre">{{ currentLines.join('\n') }}</pre>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref, computed, onUnmounted, nextTick, watch } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { api, fmt } from '@/api/governance'
import { selectedSite } from '@/siteState'
import PageHeader from '@/components/governance/PageHeader.vue'
import StatusTag from '@/components/governance/StatusTag.vue'

const palette = ['#E8730C', '#2563EB', '#15803D', '#6B7280', '#B91C1C']
const overview = ref(null)
const scans = ref([])
const starting = ref(false)
const newSite = ref('')
const scopeChart = ref(null)
const donutChart = ref(null)
let charts = []
const currentJob = ref(null)
const currentLines = computed(() => currentJob.value?.lines || [])

const n = (v) => (v ?? '—').toLocaleString ? Number(v ?? 0).toLocaleString() : v

const dbSize = computed(() => {
  const b = overview.value?.db_size_bytes || 0
  return b > 1048576 ? (b / 1048576).toFixed(1) + ' MB' : (b / 1024).toFixed(1) + ' KB'
})

const donutLegend = computed(() => {
  const st = overview.value?.last_run?.stage_seconds
  if (!st) return []
  const nameMap = { file_enumeration: '文件枚举', permissions: '权限读取',
                    id_map: 'id 映射', groups: '组展开', other: '其他' }
  return Object.entries(st).filter(([, v]) => v > 0)
    .map(([name, value]) => ({ name: nameMap[name] || name, value }))
})
const donutTotal = computed(() => donutLegend.value.reduce((s, i) => s + i.value, 0))

function currentProgress(run_id) {
  return currentJob.value?.run_id === run_id
    ? (currentJob.value.progress.phase || 'running')
    : 'running'
}

function renderCharts() {
  const top = (overview.value?.top_scopes || []).slice(0, 5)
  if (scopeChart.value && top.length) {
    const chart = charts[0] || echarts.init(scopeChart.value)
    charts[0] = chart
    chart.setOption({
      grid: { left: 200, right: 60, top: 8, bottom: 8, containLabel: false },
      xAxis: { type: 'value', splitLine: { show: false }, axisLabel: { show: false } },
      yAxis: { type: 'category', inverse: true,
               data: top.map(t => (t.root_path?.split('/').pop() || t.root_path)),
               axisLine: { show: false }, axisTick: { show: false },
               axisLabel: { color: '#374151', fontSize: 12 } },
      series: [{ type: 'bar', barWidth: 14,
                 data: top.map(t => t.inheriting_count),
                 itemStyle: { color: '#E8730C', borderRadius: [0, 4, 4, 0] },
                 label: { show: true, position: 'right', color: '#374151' } }],
      tooltip: { trigger: 'axis' }
    })
  }
  const st = overview.value?.last_run?.stage_seconds
  if (donutChart.value && donutLegend.value.length) {
    const chart = charts[1] || echarts.init(donutChart.value)
    charts[1] = chart
    chart.setOption({
      color: palette,
      tooltip: { trigger: 'item', valueFormatter: (v) => v + ' s' },
      title: { text: donutTotal.value + 's', subtext: '总计', left: 'center', top: '42%',
               textStyle: { fontSize: 18, fontWeight: 700 }, subtextStyle: { fontSize: 11, color: '#6b7280' } },
      series: [{ type: 'pie', radius: ['62%', '82%'],
                 label: { show: false }, silent: false,
                 data: donutLegend.value.map(item => ({ name: item.name, value: item.value })) }]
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
      await load(); return
    }
  }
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
let timer = null
</script>

<style scoped>
.stats-row { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; }
.charts-row { display: grid; grid-template-columns: 11fr 13fr; gap: 16px; margin-top: 16px; }
@media (max-width: 1100px) {
  .stats-row { grid-template-columns: repeat(2, 1fr); }
  .charts-row { grid-template-columns: 1fr; }
}
</style>
