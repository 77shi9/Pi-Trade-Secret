<template>
  <div class="page-view">
    <PageHeader title="仪表盘" subtitle="站点权限底账、例外权限健康度与扫描运行概览。数字代表整个治理面的现状。" />

    <!-- KPI 统计行 -->
    <div class="kpi-row" v-if="overview">
      <div class="kpi-card">
        <div class="kpi-icon">🗂</div>
        <div>
          <div class="kpi-num">{{ fmtNum(overview.last_run?.objects?.total) }}</div>
          <div class="kpi-label">底账对象总数</div>
        </div>
      </div>
      <div class="kpi-card warn">
        <div class="kpi-icon">⚠️</div>
        <div>
          <div class="kpi-num">{{ fmtNum(overview.last_run?.unique_scopes?.total) }}</div>
          <div class="kpi-label">例外权限作用域</div>
        </div>
      </div>
      <div class="kpi-card">
        <div class="kpi-icon">📊</div>
        <div>
          <div class="kpi-num">{{ overview.last_run?.inheritance_rate ?? '—' }}%</div>
          <div class="kpi-label">继承率（健康指标）</div>
        </div>
      </div>
      <div class="kpi-card">
        <div class="kpi-icon">🔗</div>
        <div>
          <div class="kpi-num">{{ fmtNum(overview.tables?.sharing_links) }}</div>
          <div class="kpi-label">共享链接</div>
        </div>
      </div>
      <div class="kpi-card">
        <div class="kpi-icon">👥</div>
        <div>
          <div class="kpi-num">{{ fmtNum(overview.groups_count) }}</div>
          <div class="kpi-label">站点组</div>
        </div>
      </div>
      <div class="kpi-card" :class="{ danger: complianceSevere > 0 }">
        <div class="kpi-icon">🛡️</div>
        <div>
          <div class="kpi-num">{{ complianceSevere }}</div>
          <div class="kpi-label">白名单高危违规</div>
        </div>
      </div>
      <div class="kpi-card">
        <div class="kpi-icon">💾</div>
        <div>
          <div class="kpi-num">{{ dbSize }}</div>
          <div class="kpi-label">数据库大小</div>
        </div>
      </div>
    </div>

    <!-- 图表行 -->
    <div class="chart-row" v-if="overview">
      <el-card shadow="never" class="chart-card">
        <template #header><span style="font-weight:700;font-size:16px">🕐 最近扫描阶段耗时</span></template>
        <div style="display:flex;align-items:center;gap:28px;flex-wrap:wrap">
          <div ref="donutChart" style="width:180px;height:180px;flex:none" />
          <div style="flex:1;min-width:200px">
            <div class="chart-legend" v-for="(item, i) in donutLegend" :key="item.name">
              <span class="legend-dot" :style="{ background: PALETTE[i] }" />
              <span class="legend-name">{{ item.name }}</span>
              <span class="legend-val">{{ Math.round(item.value) }}s</span>
            </div>
            <div style="margin-top:14px;font-size:12px;color:var(--text-tertiary)">
              总耗时 {{ Math.round(donutTotal) }}s · 数据来源 stage_seconds
            </div>
          </div>
        </div>
      </el-card>

      <el-card shadow="never" class="chart-card">
        <template #header><span style="font-weight:700;font-size:16px">📊 例外权限作用域 TOP5</span></template>
        <div ref="scopeChart" style="height:280px" />
      </el-card>
    </div>

    <!-- 新站点扫描 + 扫描记录 -->
    <el-card shadow="never" style="margin-top:16px">
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px">
          <span style="font-weight:700;font-size:16px">📋 扫描记录</span>
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
            <el-input v-model="newSite" placeholder="新站点 URL（可选）"
                      style="width:300px" size="default" clearable />
            <el-button size="default" @click="load">刷新</el-button>
            <el-button size="default" type="primary" :loading="starting" @click="startScan">
              {{ overview?.scan_running ? '⏳ 扫描中' : '▶ 启动扫描' }}
            </el-button>
          </div>
        </div>
      </template>
      <el-table :data="scans" size="default" :stripe="true">
        <el-table-column prop="run_id" label="运行 ID" min-width="180">
          <template #default="{row}"><span class="mono">{{ row.run_id }}</span></template>
        </el-table-column>
        <el-table-column label="状态" width="120" align="center">
          <template #default="{row}"><StatusTag :status="row.status" /></template>
        </el-table-column>
        <el-table-column label="开始时间" min-width="160">
          <template #default="{row}"><span class="table-time">{{ fmt(row.started_at) }}</span></template>
        </el-table-column>
        <el-table-column label="结束时间" min-width="160">
          <template #default="{row}"><span class="table-time">{{ fmt(row.finished_at) }}</span></template>
        </el-table-column>
        <el-table-column label="进度" min-width="200">
          <template #default="{row}">
            <span v-if="row.status === 'running'" style="color:var(--gov-info);font-weight:600">{{ currentProgress(row.run_id) }}</span>
            <span v-else class="dim">—</span>
          </template>
        </el-table-column>
      </el-table>

      <div v-if="currentJob && currentJob.status === 'running'" style="margin-top:16px">
        <el-alert type="info" :closable="false">
          <template #title>
            <span style="font-size:14px">
              🔄 扫描进行中 {{ currentJob.progress.elapsed }} — {{ currentJob.progress.phase }}
              | 已枚举 {{ currentJob.progress.items }} 项
              | 权限 {{ currentJob.progress.permissions_done }}/{{ currentJob.progress.permissions_total || '?' }}
            </span>
          </template>
        </el-alert>
      </div>
      <pre v-if="currentLines.length" class="progress-log">{{ currentLines.join('\n') }}</pre>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref, computed, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { api, fmt } from '@/api/governance'
import { selectedSite, siteParam, onSiteChanged } from '@/siteState'
import PageHeader from '@/components/governance/PageHeader.vue'
import StatusTag from '@/components/governance/StatusTag.vue'

const PALETTE = ['#1e3a5f', '#00bfa5', '#ff9800', '#9ca3af', '#e53935', '#2196f3']
const overview = ref(null)
const scans = ref([])
const complianceSevere = ref(0)
const starting = ref(false)
const newSite = ref('')
const scopeChart = ref(null)
const donutChart = ref(null)
let charts = []
const currentJob = ref(null)
const currentLines = computed(() => currentJob.value?.lines || [])

const fmtNum = (v) => Number(v ?? 0).toLocaleString()
const dbSize = computed(() => {
  const b = overview.value?.db_size_bytes || 0
  return b > 1048576 ? (b / 1048576).toFixed(1) + ' MB' : (b / 1024).toFixed(1) + ' KB'
})
const donutLegend = computed(() => {
  const st = overview.value?.last_run?.stage_seconds
  if (!st) return []
  const nm = { file_enumeration: '文件枚举', permissions: '权限读取', id_map: 'id 映射', groups: '组展开', other: '其他' }
  return Object.entries(st).filter(([, v]) => v > 0).map(([name, value]) => ({ name: nm[name] || name, value }))
})
const donutTotal = computed(() => donutLegend.value.reduce((s, i) => s + i.value, 0))

function currentProgress(run_id) {
  return currentJob.value?.run_id === run_id
    ? (currentJob.value.progress.phase || 'running') : 'running'
}

function renderCharts() {
  const top = (overview.value?.top_scopes || []).slice(0, 5)
  if (scopeChart.value && top.length) {
    const c = charts[0] || echarts.init(scopeChart.value); charts[0] = c
    c.setOption({
      grid: { left: 180, right: 60, top: 8, bottom: 8 },
      xAxis: { type: 'value', splitLine: { show: false }, axisLabel: { show: false } },
      yAxis: { type: 'category', inverse: true,
               data: top.map(t => (t.root_path?.split('/').pop() || t.root_path)),
               axisLine: { show: false }, axisTick: { show: false },
               axisLabel: { color: '#4b5563', fontSize: 13 } },
      series: [{ type: 'bar', barWidth: 18,
                 data: top.map(t => t.inheriting_count),
                 itemStyle: { color: '#00bfa5', borderRadius: [0, 6, 6, 0] },
                 label: { show: true, position: 'right', color: '#111827', fontSize: 13, fontWeight: 600 } }],
      tooltip: { trigger: 'axis' }
    })
  }
  if (donutChart.value && donutLegend.value.length) {
    const c = charts[1] || echarts.init(donutChart.value); charts[1] = c
    c.setOption({
      color: PALETTE,
      tooltip: { trigger: 'item', valueFormatter: (v) => v + ' s' },
      title: { text: Math.round(donutTotal.value) + 's', subtext: '总计',
               left: 'center', top: '42%',
               textStyle: { fontSize: 22, fontWeight: 800, color: '#111827' },
               subtextStyle: { fontSize: 11, color: '#9ca3af' } },
      series: [{ type: 'pie', radius: ['62%', '82%'],
                 label: { show: false },
                 data: donutLegend.value.map(i => ({ name: i.name, value: i.value })) }]
    })
  }
}

async function load() {
  try {
    const qp = new URLSearchParams(siteParam()).toString()
    overview.value = await api(`/api/overview${qp ? '?' + qp : ''}`)
    scans.value = (await api('/api/scans')).scans
    try {
      const cs = await api('/api/compliance/summary')
      complianceSevere.value = (cs.by_severity?.critical || 0) + (cs.by_severity?.high || 0)
    } catch { complianceSevere.value = 0 }
  } catch (e) { ElMessage.error(`加载失败：${e}`); return }
  await nextTick(); renderCharts()
}

async function startScan() {
  starting.value = true
  try {
    const body = newSite.value.trim() ? { site_url: newSite.value.trim() } : {}
    await api('/api/scan', { method: 'POST', body: JSON.stringify(body) })
    await pollUntilDone(); await load(); newSite.value = ''
  } catch (e) {
    ElMessage.warning(String(e).startsWith('409') ? '已有扫描在运行中' : `启动失败：${e}`)
  }
  starting.value = false
}
async function pollUntilDone() {
  for (let i = 0; i < 2400; i++) {
    await new Promise(r => setTimeout(r, 1500))
    await pollRunning()
    scans.value = (await api('/api/scans')).scans
    if (!scans.value.find(s => s.status === 'running')
        && currentJob.value && currentJob.value.status !== 'running') {
      await load(); return
    }
  }
}
async function pollRunning() {
  const r = scans.value.find(s => s.status === 'running')
  if (!r) return
  try { currentJob.value = await api(`/api/scans/${r.run_id}`) } catch {}
}
function onResize() { charts.forEach(c => c.resize()) }

onMounted(async () => { await load(); await pollRunning()
  timer = setInterval(pollRunning, 3000); window.addEventListener('resize', onResize) })
onUnmounted(() => { clearInterval(timer)
  window.removeEventListener('resize', onResize); charts.forEach(c => c.dispose()) })
let timer = null
</script>

<style scoped>
.chart-row { display: grid; grid-template-columns: 5fr 7fr; gap: 16px; }
@media (max-width: 1100px) { .chart-row { grid-template-columns: 1fr; } }
.chart-card { border: 1px solid #e5e7eb; border-radius: 12px; }
.chart-legend { display: flex; align-items: center; gap: 10px; margin: 8px 0; }
.legend-dot { width: 10px; height: 10px; border-radius: 50%; flex: none; }
.legend-name { flex: 1; color: #374151; font-size: 13px; }
.legend-val { font-weight: 700; font-variant-numeric: tabular-nums; }
.table-time { color: #4b5563; font-size: 13px; font-variant-numeric: tabular-nums; }
</style>
