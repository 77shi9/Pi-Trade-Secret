<template>
  <div class="page-view">
    <PageHeader title="仪表盘" subtitle="站点权限底账、例外权限健康度与扫描运行概览">
      <el-input
        v-model="newSite"
        placeholder="新站点 URL（留空扫描当前默认站点）"
        style="width:270px"
        clearable
      />
      <el-button @click="load">
        <RiRefreshLine class="btn-icon" />
        刷新
      </el-button>
      <el-button type="primary" :loading="starting" @click="startScan">
        <RiLoader4Line v-if="overview?.scan_running" class="btn-icon spin" />
        <RiPlayFill v-else class="btn-icon" />
        {{ overview?.scan_running ? '扫描中' : '启动扫描' }}
      </el-button>
    </PageHeader>

    <!-- 实时扫描进度横幅 -->
    <div v-if="currentJob && currentJob.status === 'running'" class="scan-banner">
      <div class="scan-banner-top">
        <div class="scan-banner-title">
          <RiLoader4Line class="inline-icon spin" style="color:var(--gov-info)" />
          <span>扫描进行中</span>
          <span class="scan-phase">{{ currentJob.progress?.phase || 'initializing' }}</span>
          <span class="dim">已耗时 {{ currentJob.progress?.elapsed || '0s' }}</span>
        </div>
        <div class="scan-banner-stats">
          <span>已枚举 <b>{{ fmtNum(currentJob.progress?.items) }}</b> 项</span>
          <span class="meta-divider" />
          <span>
            权限读取 <b>{{ fmtNum(currentJob.progress?.permissions_done) }}</b> /
            {{ currentJob.progress?.permissions_total ? fmtNum(currentJob.progress.permissions_total) : '?' }}
          </span>
          <el-button v-if="currentLines.length" link size="small" @click="showLog = !showLog">
            <RiTerminalBoxLine class="btn-icon" />
            {{ showLog ? '收起日志' : '展开日志' }}
          </el-button>
        </div>
      </div>
      <el-progress
        :percentage="scanPercent"
        :indeterminate="scanIndeterminate"
        :stroke-width="6"
        :show-text="!scanIndeterminate"
        color="#0d9488"
        style="margin-top:10px"
      />
      <pre v-if="showLog && currentLines.length" class="progress-log">{{ currentLines.join('\n') }}</pre>
    </div>

    <!-- 空数据库首次使用引导 -->
    <section v-if="isEmptyDb" class="onboarding-card">
      <div class="onboarding-hero">
        <div class="onboarding-badge">
          <RiRocket2Line />
        </div>
        <div>
          <h2 class="onboarding-title">欢迎使用 SharePoint 权限治理平台</h2>
          <p class="onboarding-desc">
            当前数据库尚无站点底账记录。输入目标 SharePoint 站点地址启动首次扫描，或先前往 OneNote 管理模块处理分享链接。
          </p>
        </div>
      </div>

      <div class="onboarding-action">
        <el-input
          v-model="newSite"
          size="large"
          placeholder="https://contoso.sharepoint.com/sites/your-site（留空则扫描默认配置站点）"
          clearable
          @keyup.enter="startScan"
        />
        <el-button type="primary" size="large" :loading="starting" @click="startScan">
          <RiPlayFill class="btn-icon" />
          启动首次扫描
        </el-button>
      </div>
      <div class="onboarding-hint">
        首次扫描会自动建立权限底账与初始快照，扫描期间可在本页实时查看枚举与权限读取进度。
      </div>

      <div class="onboarding-steps">
        <div class="step-box active">
          <div class="step-head">
            <span class="step-num">STEP 01</span>
            <el-tag size="small" type="primary" effect="light">推荐先执行</el-tag>
          </div>
          <div class="step-title">
            <RiRadarLine class="step-icon" />
            扫描站点权限底账
          </div>
          <p class="step-desc">
            在上方输入站点 URL 并启动扫描，自动采集目录树、例外权限作用域、站点组与共享链接。
          </p>
        </div>

        <div class="step-box">
          <div class="step-head">
            <span class="step-num">STEP 02</span>
          </div>
          <div class="step-title">
            <RiShieldUserLine class="step-icon" />
            配置白名单合规基线
          </div>
          <p class="step-desc">
            划定受保护的敏感目录并一键导入当前成员为基线，后续扫描自动识别越权与高危新增。
          </p>
          <el-button link type="primary" class="step-link" @click="router.push('/compliance')">
            前往白名单合规
            <RiArrowRightLine class="btn-icon-right" />
          </el-button>
        </div>

        <div class="step-box">
          <div class="step-head">
            <span class="step-num">STEP 03</span>
            <el-tag size="small" type="success" effect="light">可立即使用</el-tag>
          </div>
          <div class="step-title">
            <RiBookOpenLine class="step-icon" />
            管理 OneNote 分享链接
          </div>
          <p class="step-desc">
            支持批量粘贴多条 OneNote 链接，实时查询访问人员并从多人链接中精确移出单人权限。
          </p>
          <el-button link type="primary" class="step-link" @click="router.push('/note-link')">
            前往 OneNote 管理
            <RiArrowRightLine class="btn-icon-right" />
          </el-button>
        </div>
      </div>
    </section>

    <!-- 4 列核心 KPI -->
    <div class="kpi-grid-4" v-if="overview && !isEmptyDb">
      <div class="kpi-card">
        <div class="kpi-icon-badge"><RiDatabase2Line /></div>
        <div class="kpi-body">
          <div class="kpi-num">{{ fmtNum(overview.last_run?.objects?.total) }}</div>
          <div class="kpi-label">底账对象总数</div>
        </div>
      </div>
      <div class="kpi-card warn">
        <div class="kpi-icon-badge warn"><RiShieldKeyholeLine /></div>
        <div class="kpi-body">
          <div class="kpi-num">{{ fmtNum(overview.last_run?.unique_scopes?.total) }}</div>
          <div class="kpi-label">例外权限作用域</div>
        </div>
      </div>
      <div class="kpi-card teal">
        <div class="kpi-icon-badge teal"><RiGitBranchLine /></div>
        <div class="kpi-body">
          <div class="kpi-num">{{ overview.last_run?.inheritance_rate ?? '—' }}%</div>
          <div class="kpi-label">继承率（健康指标）</div>
        </div>
      </div>
      <div class="kpi-card" :class="complianceSevere > 0 ? 'danger' : 'teal'">
        <div class="kpi-icon-badge" :class="complianceSevere > 0 ? 'danger' : 'teal'">
          <RiAlarmWarningLine v-if="complianceSevere > 0" />
          <RiShieldCheckLine v-else />
        </div>
        <div class="kpi-body">
          <div class="kpi-num">{{ complianceSevere }}</div>
          <div class="kpi-label">白名单高危违规</div>
        </div>
      </div>
    </div>

    <!-- 次要元信息条 -->
    <div class="meta-strip" v-if="overview && !isEmptyDb">
      <span class="meta-item">
        <RiLink class="meta-item-icon" />
        <span>共享链接</span>
        <span class="meta-item-val">{{ fmtNum(overview.tables?.sharing_links) }}</span>
      </span>
      <span class="meta-divider" />
      <span class="meta-item">
        <RiGroupLine class="meta-item-icon" />
        <span>站点组</span>
        <span class="meta-item-val">{{ fmtNum(overview.groups_count) }}</span>
      </span>
      <span class="meta-divider" />
      <span class="meta-item">
        <RiHardDrive2Line class="meta-item-icon" />
        <span>数据库大小</span>
        <span class="meta-item-val">{{ dbSize }}</span>
      </span>
      <span class="meta-divider" />
      <span class="meta-item">
        <RiTimeLine class="meta-item-icon" />
        <span>最近扫描</span>
        <span class="meta-item-val">{{ fmt(overview.last_run?.finished_at || overview.last_run?.started_at) }}</span>
      </span>
    </div>

    <!-- 图表行 -->
    <div class="chart-row" v-if="overview && !isEmptyDb">
      <el-card shadow="never" class="gov-card">
        <template #header>
          <div class="card-header-bar">
            <span class="card-title">
              <RiTimeLine class="card-title-icon" />
              最近扫描阶段耗时
            </span>
            <span class="dim">总耗时 {{ Math.round(donutTotal) }}s</span>
          </div>
        </template>
        <div v-if="donutLegend.length" style="display:flex;align-items:center;gap:28px;flex-wrap:wrap">
          <div ref="donutChart" style="width:186px;height:186px;flex:none" />
          <div style="flex:1;min-width:190px">
            <div class="chart-legend" v-for="(item, i) in donutLegend" :key="item.name">
              <span class="legend-dot" :style="{ background: PALETTE[i % PALETTE.length] }" />
              <span class="legend-name">{{ item.name }}</span>
              <span class="legend-val">{{ Math.round(item.value) }}s</span>
            </div>
            <div style="margin-top:14px;font-size:12px;color:var(--text-tertiary)">
              数据来源 stage_seconds
            </div>
          </div>
        </div>
        <div v-else class="empty-state" style="padding:36px 0">暂无扫描耗时数据</div>
      </el-card>

      <el-card shadow="never" class="gov-card">
        <template #header>
          <div class="card-header-bar">
            <span class="card-title">
              <RiBarChartHorizontalLine class="card-title-icon" />
              例外权限作用域 TOP5
            </span>
            <span class="dim">按继承对象数量排序</span>
          </div>
        </template>
        <div v-if="(overview.top_scopes || []).length" ref="scopeChart" style="height:260px" />
        <div v-else class="empty-state" style="padding:36px 0">暂无例外权限作用域数据</div>
      </el-card>
    </div>

    <!-- 扫描记录 -->
    <el-card v-if="!isEmptyDb" shadow="never" class="gov-card" style="margin-top:16px">
      <template #header>
        <div class="card-header-bar">
          <span class="card-title">
            <RiHistoryLine class="card-title-icon" />
            扫描记录
          </span>
          <el-button
            v-if="currentLines.length && (!currentJob || currentJob.status !== 'running')"
            link
            size="small"
            @click="showLog = !showLog"
          >
            <RiTerminalBoxLine class="btn-icon" />
            {{ showLog ? '隐藏最近运行日志' : '查看最近运行日志' }}
          </el-button>
        </div>
      </template>

      <el-table :data="scans" size="default" :stripe="true">
        <el-table-column prop="run_id" label="运行 ID" min-width="190">
          <template #default="{ row }"><span class="mono">{{ row.run_id }}</span></template>
        </el-table-column>
        <el-table-column label="状态" width="120" align="center">
          <template #default="{ row }"><StatusTag :status="row.status" /></template>
        </el-table-column>
        <el-table-column label="开始时间" min-width="165">
          <template #default="{ row }"><span class="table-time">{{ fmt(row.started_at) }}</span></template>
        </el-table-column>
        <el-table-column label="结束时间" min-width="165">
          <template #default="{ row }"><span class="table-time">{{ fmt(row.finished_at) }}</span></template>
        </el-table-column>
        <el-table-column label="进度" min-width="180">
          <template #default="{ row }">
            <span v-if="row.status === 'running'" style="color:var(--gov-info);font-weight:600">
              {{ currentProgress(row.run_id) }}
            </span>
            <span v-else class="dim">—</span>
          </template>
        </el-table-column>
      </el-table>

      <pre
        v-if="showLog && currentLines.length && (!currentJob || currentJob.status !== 'running')"
        class="progress-log"
      >{{ currentLines.join('\n') }}</pre>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref, computed, onUnmounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { api, fmt } from '@/api/governance'
import { siteParam, onSiteChanged } from '@/siteState'
import PageHeader from '@/components/governance/PageHeader.vue'
import StatusTag from '@/components/governance/StatusTag.vue'

import RiDatabase2Line from '~icons/ri/database-2-line'
import RiShieldKeyholeLine from '~icons/ri/shield-keyhole-line'
import RiGitBranchLine from '~icons/ri/git-branch-line'
import RiAlarmWarningLine from '~icons/ri/alarm-warning-line'
import RiShieldCheckLine from '~icons/ri/shield-check-line'
import RiLink from '~icons/ri/link'
import RiGroupLine from '~icons/ri/group-line'
import RiHardDrive2Line from '~icons/ri/hard-drive-2-line'
import RiTimeLine from '~icons/ri/time-line'
import RiBarChartHorizontalLine from '~icons/ri/bar-chart-horizontal-line'
import RiHistoryLine from '~icons/ri/history-line'
import RiPlayFill from '~icons/ri/play-fill'
import RiRefreshLine from '~icons/ri/refresh-line'
import RiLoader4Line from '~icons/ri/loader-4-line'
import RiTerminalBoxLine from '~icons/ri/terminal-box-line'
import RiRocket2Line from '~icons/ri/rocket-2-line'
import RiRadarLine from '~icons/ri/radar-line'
import RiShieldUserLine from '~icons/ri/shield-user-line'
import RiBookOpenLine from '~icons/ri/book-open-line'
import RiArrowRightLine from '~icons/ri/arrow-right-line'

const router = useRouter()
const PALETTE = ['#0f2942', '#0d9488', '#d97706', '#64748b', '#dc2626', '#2563eb']
const overview = ref(null)
const scans = ref([])
const complianceSevere = ref(0)
const starting = ref(false)
const newSite = ref('')
const scopeChart = ref(null)
const donutChart = ref(null)
let scopeChartInst = null
let donutChartInst = null
const currentJob = ref(null)
const showLog = ref(true)
const currentLines = computed(() => currentJob.value?.lines || [])

const isEmptyDb = computed(() => {
  if (!overview.value) return false
  if (overview.value.scan_running || currentJob.value?.status === 'running') return false
  const hasObjects = (overview.value.tables?.objects || 0) > 0
  return !overview.value.last_run && !hasObjects && scans.value.length === 0
})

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

const scanIndeterminate = computed(() => {
  const p = currentJob.value?.progress
  return !p || !p.permissions_total || p.permissions_total <= 0
})
const scanPercent = computed(() => {
  const p = currentJob.value?.progress
  if (!p || !p.permissions_total || p.permissions_total <= 0) return 50
  return Math.min(100, Math.max(0, Math.round((p.permissions_done / p.permissions_total) * 100)))
})

function currentProgress(run_id) {
  return currentJob.value?.run_id === run_id
    ? (currentJob.value.progress?.phase || 'running') : 'running'
}

function renderCharts() {
  const top = (overview.value?.top_scopes || []).slice(0, 5)
  if (scopeChart.value && top.length) {
    if (!scopeChartInst) scopeChartInst = echarts.init(scopeChart.value)
    scopeChartInst.setOption({
      grid: { left: 168, right: 68, top: 8, bottom: 8 },
      xAxis: { type: 'value', splitLine: { show: false }, axisLabel: { show: false } },
      yAxis: {
        type: 'category',
        inverse: true,
        data: top.map(t => (t.root_path?.split('/').pop() || t.root_path)),
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: '#334155', fontSize: 13, width: 156, overflow: 'truncate' }
      },
      series: [{
        type: 'bar',
        barWidth: 16,
        showBackground: true,
        backgroundStyle: { color: '#f1f5f9', borderRadius: 6 },
        data: top.map(t => ({ value: t.inheriting_count, fullPath: t.root_path })),
        itemStyle: {
          borderRadius: [0, 6, 6, 0],
          color: new echarts.graphic.LinearGradient(0, 0, 1, 0, [
            { offset: 0, color: '#0f2942' },
            { offset: 1, color: '#0d9488' }
          ])
        },
        label: {
          show: true,
          position: 'right',
          color: '#0f172a',
          fontSize: 13,
          fontWeight: 600,
          formatter: (p) => Number(p.value).toLocaleString()
        }
      }],
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'none' },
        formatter: (params) => {
          const item = params?.[0]
          if (!item) return ''
          const fp = item.data?.fullPath || item.name
          return `<div style="max-width:360px;word-break:break-all;font-size:12px">
            <div style="font-weight:600;color:#0f172a;margin-bottom:4px">${fp}</div>
            <div>继承对象数：<b>${Number(item.value).toLocaleString()}</b></div>
          </div>`
        }
      }
    }, true)
  } else if (scopeChartInst) {
    scopeChartInst.dispose()
    scopeChartInst = null
  }

  if (donutChart.value && donutLegend.value.length) {
    if (!donutChartInst) donutChartInst = echarts.init(donutChart.value)
    donutChartInst.setOption({
      color: PALETTE,
      tooltip: { trigger: 'item', valueFormatter: (v) => Math.round(v) + ' s' },
      title: {
        text: Math.round(donutTotal.value) + 's',
        subtext: '总耗时',
        left: 'center',
        top: '39%',
        textStyle: { fontSize: 22, fontWeight: 800, color: '#0f172a' },
        subtextStyle: { fontSize: 11, color: '#94a3b8' }
      },
      series: [{
        type: 'pie',
        radius: ['66%', '84%'],
        label: { show: false },
        itemStyle: { borderColor: '#ffffff', borderWidth: 3 },
        data: donutLegend.value.map(i => ({ name: i.name, value: i.value }))
      }]
    }, true)
  } else if (donutChartInst) {
    donutChartInst.dispose()
    donutChartInst = null
  }
}

async function load() {
  try {
    const qp = new URLSearchParams(siteParam()).toString()
    const qs = qp ? `?${qp}` : ''
    overview.value = await api(`/api/overview${qs}`)
    scans.value = (await api('/api/scans')).scans
    try {
      const cs = await api(`/api/compliance/summary${qs}`)
      complianceSevere.value = (cs.by_severity?.critical || 0) + (cs.by_severity?.high || 0)
    } catch { complianceSevere.value = 0 }
  } catch (e) { ElMessage.error(`加载失败：${e}`); return }
  await nextTick()
  renderCharts()
}

async function startScan() {
  starting.value = true
  try {
    const body = newSite.value.trim() ? { site_url: newSite.value.trim() } : {}
    await api('/api/scan', { method: 'POST', body: JSON.stringify(body) })
    showLog.value = true
    await pollUntilDone()
    if (disposed) return
    await load()
    newSite.value = ''
  } catch (e) {
    if (!disposed) {
      ElMessage.warning(String(e).startsWith('409') ? '已有扫描在运行中' : `启动失败：${e}`)
    }
  }
  starting.value = false
}

async function pollUntilDone() {
  for (let i = 0; i < 2400; i++) {
    if (disposed) return
    await new Promise(r => setTimeout(r, 1500))
    if (disposed) return
    await pollRunning()
    if (disposed) return
    scans.value = (await api('/api/scans')).scans
    if (disposed) return
    if (!scans.value.find(s => s.status === 'running')
        && currentJob.value && currentJob.value.status !== 'running') {
      await load(); return
    }
  }
}

async function pollRunning() {
  if (disposed) return
  const r = scans.value.find(s => s.status === 'running')
  if (!r) return
  try {
    const job = await api(`/api/scans/${r.run_id}`)
    if (!disposed) currentJob.value = job
  } catch {}
}

function onResize() {
  scopeChartInst?.resize()
  donutChartInst?.resize()
}

let timer = null
let unsubSite = null
let disposed = false

onMounted(async () => {
  disposed = false
  unsubSite = onSiteChanged(() => { load(); pollRunning() })
  await load()
  await pollRunning()
  timer = setInterval(pollRunning, 3000)
  window.addEventListener('resize', onResize)
})

onUnmounted(() => {
  disposed = true
  clearInterval(timer)
  unsubSite?.()
  window.removeEventListener('resize', onResize)
  scopeChartInst?.dispose()
  donutChartInst?.dispose()
})
</script>

<style scoped>
.scan-banner {
  background: var(--bg-card);
  border: 1px solid #bfdbfe;
  border-left: 4px solid var(--gov-info);
  border-radius: var(--radius-md);
  padding: 14px 18px;
  margin-bottom: var(--sp-4);
  box-shadow: var(--shadow-card);
}
.scan-banner-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
.scan-banner-title {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-weight: 700;
  color: var(--text-primary);
}
.scan-phase {
  font-size: 12px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 6px;
  background: #eff6ff;
  color: var(--gov-info);
}
.scan-banner-stats {
  display: inline-flex;
  align-items: center;
  gap: 12px;
  font-size: 13px;
  color: var(--text-secondary);
}
.chart-row { display: grid; grid-template-columns: 5fr 7fr; gap: 16px; }
@media (max-width: 1100px) { .chart-row { grid-template-columns: 1fr; } }
.chart-legend { display: flex; align-items: center; gap: 10px; margin: 8px 0; }
.legend-dot { width: 10px; height: 10px; border-radius: 50%; flex: none; }
.legend-name { flex: 1; color: var(--text-secondary); font-size: 13px; }
.legend-val { font-weight: 700; color: var(--text-primary); font-variant-numeric: tabular-nums; }

/* 空数据库首次使用引导 */
.onboarding-card {
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
  border-top: 3px solid var(--gov-primary);
  border-radius: var(--radius-md);
  padding: 28px 30px;
  box-shadow: var(--shadow-card);
}
.onboarding-hero {
  display: flex;
  align-items: flex-start;
  gap: 16px;
}
.onboarding-badge {
  width: 48px;
  height: 48px;
  border-radius: 12px;
  background: linear-gradient(135deg, #0f2942 0%, #0d9488 100%);
  color: #ffffff;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 24px;
  flex: none;
}
.onboarding-title {
  margin: 0 0 6px;
  font-size: 20px;
  font-weight: 800;
  color: var(--text-primary);
}
.onboarding-desc {
  margin: 0;
  font-size: 14px;
  line-height: 1.6;
  color: var(--text-secondary);
}
.onboarding-action {
  display: flex;
  gap: 12px;
  margin-top: 22px;
}
@media (max-width: 768px) {
  .onboarding-action { flex-direction: column; }
}
.onboarding-hint {
  margin-top: 8px;
  font-size: 12px;
  color: var(--text-tertiary);
}
.onboarding-steps {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 16px;
  margin-top: 24px;
  padding-top: 22px;
  border-top: 1px solid var(--border-subtle);
}
@media (max-width: 960px) {
  .onboarding-steps { grid-template-columns: 1fr; }
}
.step-box {
  background: #f8fafc;
  border: 1px solid var(--border-subtle);
  border-radius: var(--radius-sm);
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
}
.step-box.active {
  background: #f0f9ff;
  border-color: #bae6fd;
}
.step-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 10px;
}
.step-num {
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.06em;
  color: var(--gov-primary);
}
.step-title {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: 15px;
  font-weight: 700;
  color: var(--text-primary);
  margin-bottom: 6px;
}
.step-icon {
  font-size: 17px;
  color: var(--gov-accent);
}
.step-desc {
  margin: 0;
  font-size: 13px;
  line-height: 1.55;
  color: var(--text-secondary);
  flex: 1;
}
.step-link {
  margin-top: 12px;
  align-self: flex-start;
  padding: 0;
  font-weight: 600;
}
.btn-icon-right {
  margin-left: 4px;
  font-size: 15px;
}
</style>
