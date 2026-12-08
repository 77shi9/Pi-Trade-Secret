<template>
  <div>
    <PageHeader title="权限治理总览" subtitle="站点权限底账、例外权限与扫描运行状态" />

    <!-- 深色统计带（参考图 5：橙色竖条 + 大号白字） -->
    <div class="stats-band" v-if="overview?.last_run">
      <div class="band-item">
        <div class="num">{{ fmtNum(overview.last_run?.objects?.total) }}</div>
        <div class="label">底账对象总数</div>
      </div>
      <div class="band-item">
        <div class="num">{{ fmtNum(overview.last_run?.unique_scopes?.total) }}</div>
        <div class="label">独立权限作用域（例外）</div>
      </div>
      <div class="band-item">
        <div class="num">{{ overview.last_run?.inheritance_rate ?? '—' }}%</div>
        <div class="label">继承率</div>
      </div>
      <div class="band-item">
        <div class="num">{{ fmtNum(overview.last_run?.requests?.total) }}</div>
        <div class="label">最近扫描 API 请求</div>
      </div>
    </div>

    <!-- 清点卡片（参考图 3：图标 + 大数字 + 药丸） -->
    <el-row :gutter="14" style="margin-top:14px" v-if="overview">
      <el-col :span="6">
        <el-card>
          <div class="inv-card">
            <div class="inv-icon">🗂</div>
            <div>
              <div class="num">{{ fmtNum(overview.tables.role_assignments) }}</div>
              <div class="label">角色授权行</div>
              <span class="pill" style="margin-top:6px">{{ overview.tables.permission_scopes }} 作用域</span>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card>
          <div class="inv-card">
            <div class="inv-icon">🔗</div>
            <div>
              <div class="num">{{ fmtNum(overview.tables.sharing_links) }}</div>
              <div class="label">共享链接</div>
              <span class="pill" style="margin-top:6px">收件人已记录</span>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card>
          <div class="inv-card">
            <div class="inv-icon">👥</div>
            <div>
              <div class="num">{{ fmtNum(overview.groups_count) }}</div>
              <div class="label">站点组</div>
              <span class="pill gray" style="margin-top:6px">{{ fmtNum(overview.tables.site_group_members) }} 成员</span>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="6">
        <el-card>
          <div class="inv-card">
            <div class="inv-icon">💾</div>
            <div>
              <div class="num">{{ dbSize }}</div>
              <div class="label">数据库大小</div>
              <span class="pill warn" style="margin-top:6px"
                    v-if="overview.last_run?.error_count">错误 {{ overview.last_run.error_count }}</span>
              <span class="pill" style="margin-top:6px" v-else>schema v{{ overview.schema_version }}</span>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <!-- 图表行：环形图（阶段耗时构成，参考图 4） + TOP10 橙色条形 -->
    <el-row :gutter="14" style="margin-top:14px">
      <el-col :span="11">
        <el-card>
          <template #header>最近扫描阶段耗时构成</template>
          <div style="display:flex;align-items:center;gap:18px">
            <div ref="donutChart" style="width:190px;height:190px;flex:none" />
            <div style="flex:1">
              <div class="legend-row" v-for="(item, i) in donutLegend" :key="item.name">
                <span class="dot" :style="{ background: palette[i % palette.length] }" />
                <span class="name">{{ item.name }}</span>
                <span class="val">{{ item.value }}s</span>
              </div>
              <div class="dim" style="margin-top:10px">数据来自最近一次成功扫描（stage_seconds）</div>
            </div>
          </div>
        </el-card>
      </el-col>
      <el-col :span="13">
        <el-card>
          <template #header>独立作用域覆盖 TOP10</template>
          <div ref="scopeChart" style="height:300px" />
        </el-card>
      </el-col>
    </el-row>

    <!-- 扫描记录 -->
    <el-card style="margin-top:14px">
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
          <span>扫描记录</span>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <el-input v-model="newSite" placeholder="新站点 URL（可选）" style="width:300px" size="small" clearable />
            <el-button size="small" @click="load">刷新</el-button>
            <el-button size="small" type="primary" :loading="starting" @click="startScan">
              {{ overview?.scan_running ? '扫描进行中…' : '启动扫描' }}
            </el-button>
          </div>
        </div>
        <div style="margin-top:6px;font-size:11px;color:#6b7280">
          留空 URL = 重新扫描当前站点；填写新站点 URL = 添加新站点（数据自动按站点隔离）
        </div>
      </template>
      <el-table :data="scans" size="small" :stripe="true">
        <el-table-column prop="run_id" label="运行 ID" min-width="200" class="mono" />
        <el-table-column label="状态" width="100">
          <template #default="{row}">
            <el-tag :type="row.status === 'success' ? 'success' : row.status === 'running' ? 'primary' : 'danger'" size="small" effect="light">
              {{ row.status }}
            </el-tag>
          </template>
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
      <div v-if="currentJob && currentJob.status === 'running'" style="margin-top:10px">
        <el-alert type="primary" :closable="false"
                  :title="`扫描进行中 ${currentJob.progress.elapsed} — ${currentJob.progress.phase} | 已枚举 ${currentJob.progress.items} 项 | 权限 ${currentJob.progress.permissions_done}/${currentJob.progress.permissions_total || '-'}`" />
      </div>
      <pre v-if="currentLines.length" class="progress-pre">{{ currentLines.join('\n') }}</pre>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref, computed, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { api, fmt } from '../api'
import { selectedSite } from '../siteState'
import PageHeader from './PageHeader.vue'

const palette = ['#ED9B40', '#5FA98F', '#6C4BB8', '#E2726B', '#1F3864', '#2E75B6']
const overview = ref(null)
const scans = ref([])
const starting = ref(false)
const newSite = ref('')
const scopeChart = ref(null)
const donutChart = ref(null)
let charts = []
const currentJob = ref(null)
const currentLines = computed(() => currentJob.value?.lines || [])

const n = (v) => v ?? '—'
const fmtNum = (v) => (v ?? '—').toLocaleString ? Number(v ?? 0).toLocaleString() : v
const dbSize = computed(() => {
  const b = overview.value?.db_size_bytes || 0
  return b > 1048576 ? (b / 1048576).toFixed(1) + ' MB' : (b / 1024).toFixed(1) + ' KB'
})

const donutLegend = computed(() => {
  const st = overview.value?.last_run?.stage_seconds
  if (!st) return []
  return Object.entries(st).filter(([, v]) => v > 0).map(([name, value]) => ({ name, value }))
})

function currentProgress(run_id) {
  return currentJob.value?.run_id === run_id
    ? (currentJob.value.progress.phase || 'running')
    : 'running'
}

function renderCharts() {
  const top = overview.value?.top_scopes || []
  if (scopeChart.value && top.length) {
    const chart = charts[0] || echarts.init(scopeChart.value)
    charts[0] = chart
    chart.setOption({
      grid: { left: 240, right: 50, top: 10, bottom: 20 },
      xAxis: { type: 'value', splitLine: { show: false } },
      yAxis: { type: 'category', inverse: true,
               data: top.map(t => (t.root_path?.split('/').pop() || t.root_path)),
               axisLine: { show: false }, axisTick: { show: false } },
      series: [{ type: 'bar', data: top.map(t => t.inheriting_count),
                 barWidth: 16, itemStyle: { color: '#ED9B40', borderRadius: [0, 8, 8, 0] },
                 label: { show: true, position: 'right', color: '#1f2937' } }],
      tooltip: { trigger: 'axis' }
    })
  }
  const st = overview.value?.last_run?.stage_seconds
  if (donutChart.value && st && donutLegend.value.length) {
    const chart = charts[1] || echarts.init(donutChart.value)
    charts[1] = chart
    chart.setOption({
      color: palette,
      tooltip: { trigger: 'item', valueFormatter: (v) => v + ' s' },
      series: [{
        type: 'pie', radius: ['55%', '80%'], center: ['50%', '50%'],
        label: { show: false },
        data: donutLegend.value.map(item => ({ name: item.name, value: item.value }))
      }]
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
