<template>
  <div class="page-view">
    <PageHeader title="时间线" subtitle="站点内容变更趋势与扫描差异记录，仅完整扫描计入趋势线">
      <el-button @click="load">
        <RiRefreshLine class="btn-icon" />
        刷新
      </el-button>
    </PageHeader>

    <el-card shadow="never" class="gov-card">
      <template #header>
        <div class="card-header-bar">
          <span class="card-title">
            <RiLineChartLine class="card-title-icon" />
            底账走势（仅完整扫描）
          </span>
          <div class="legend-note">
            <span class="legend-pill"><i class="dot solid" /> 实线 = 完整扫描（success）</span>
            <span class="legend-pill"><i class="dot warn" /> 橙色散点 = 非完整扫描（partial / failed）</span>
          </div>
        </div>
      </template>
      <div v-if="hasRuns" ref="chart" style="height: 320px" />
      <el-empty v-else description="暂无扫描走势数据，完成首次站点扫描后自动绘制趋势图" />
    </el-card>

    <el-card shadow="never" class="gov-card" style="margin-top:16px">
      <template #header>
        <div class="card-header-bar">
          <span class="card-title">
            <RiSearchEyeLine class="card-title-icon" />
            扫描差异记录
          </span>
          <el-tag v-if="removals.length" size="small" type="warning">{{ removals.length }} 条</el-tag>
        </div>
      </template>
      <el-alert
        type="info"
        :closable="false"
        style="margin-bottom:14px"
        title="某次扫描未再次发现的对象会记录在此。它可能已从 SharePoint 删除，也可能是扫描未采集到（如部分完成）或对象被移动/重命名。本记录不等同于「已确认删除」。"
      />
      <el-table v-if="removals.length" :data="removals" size="default" :stripe="true" max-height="420">
        <el-table-column label="发现时间" width="170">
          <template #default="{ row }"><span class="table-time">{{ fmt(row.removed_at) }}</span></template>
        </el-table-column>
        <el-table-column label="类型" width="100" align="center">
          <template #default="{ row }">
            <el-tag size="small" type="info" effect="plain">
              {{ row.object_type === 'folder' ? '文件夹' : row.object_type === 'file' ? '文件' : row.object_type }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="路径" min-width="420">
          <template #default="{ row }"><PathText :path="row.path" /></template>
        </el-table-column>
        <el-table-column label="来源扫描" min-width="200">
          <template #default="{ row }">
            <span v-if="row.run_id" class="mono">{{ row.run_id }}</span>
            <span v-else class="dim">—</span>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-else description="暂无记录——历次扫描均完整覆盖" />
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { api, fmt } from '@/api/governance'
import { siteParam, onSiteChanged } from '@/siteState'
import PageHeader from '@/components/governance/PageHeader.vue'
import PathText from '@/components/governance/PathText.vue'

import RiRefreshLine from '~icons/ri/refresh-line'
import RiLineChartLine from '~icons/ri/line-chart-line'
import RiSearchEyeLine from '~icons/ri/search-eye-line'

const chart = ref(null)
const removals = ref([])
const hasRuns = ref(false)
let instance = null

function render(runs) {
  const validRuns = (runs || []).filter(r => r.objects != null)
  hasRuns.value = validRuns.length > 0
  if (!hasRuns.value) {
    if (instance) {
      instance.dispose()
      instance = null
    }
    return
  }
  nextTick(() => {
    if (!chart.value) return
    instance = instance || echarts.init(chart.value)
    const fmtTime = (r) => fmt(r.started_at)
    // 完整扫描：实线趋势；非完整扫描：孤立散点，不连入折线
    const complete = validRuns.filter(r => r.status === 'success')
    const incomplete = validRuns.filter(r => r.status !== 'success')
    const xAll = validRuns.map(fmtTime)
    const point = (r, v) => (v == null ? null : { value: [fmtTime(r), v] })
    instance.setOption({
      color: ['#0f2942', '#0d9488'],
      tooltip: { trigger: 'axis' },
      legend: { data: ['对象总数', '独立作用域', '非完整扫描'], top: 6, textStyle: { fontSize: 13, color: '#334155' } },
      grid: { left: 70, right: 54, top: 48, bottom: 38 },
      xAxis: { type: 'category', data: xAll, axisLabel: { fontSize: 12, color: '#64748b' } },
      yAxis: [
        { type: 'value', name: '对象数', axisLabel: { fontSize: 12, color: '#64748b' } },
        { type: 'value', name: '作用域', axisLabel: { fontSize: 12, color: '#64748b' }, splitLine: { show: false } },
      ],
      series: [
        {
          name: '对象总数',
          type: 'line',
          smooth: true,
          showSymbol: true,
          connectNulls: true,
          data: complete.map(r => point(r, r.objects)),
          lineStyle: { width: 2.5 },
          areaStyle: { opacity: 0.06 },
        },
        {
          name: '独立作用域',
          type: 'line',
          yAxisIndex: 1,
          connectNulls: true,
          data: complete.map(r => point(r, r.unique_scopes)),
          lineStyle: { width: 2, type: 'dashed' },
        },
        {
          name: '非完整扫描',
          type: 'scatter',
          symbolSize: 9,
          itemStyle: { color: '#d97706' },
          data: incomplete.map(r => point(r, r.objects)),
        },
      ],
    }, true)
  })
}

async function load() {
  let data
  try {
    const qp = new URLSearchParams(siteParam()).toString()
    data = await api(`/api/timeline${qp ? '?' + qp : ''}`)
  } catch (e) {
    ElMessage.error(String(e))
    return
  }
  removals.value = data.removals || []
  render(data.runs || [])
}

let unsubSite = null
function onResize() { instance?.resize() }
onMounted(async () => {
  unsubSite = onSiteChanged(load)
  await load()
  window.addEventListener('resize', onResize)
})
onUnmounted(() => {
  unsubSite?.()
  window.removeEventListener('resize', onResize)
  instance?.dispose()
})
</script>

<style scoped>
.legend-note {
  display: inline-flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
  font-size: 12px;
  color: var(--text-tertiary);
}
.legend-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
}
.dot.solid { background: var(--gov-primary); }
.dot.warn { background: var(--gov-warning); }
</style>
