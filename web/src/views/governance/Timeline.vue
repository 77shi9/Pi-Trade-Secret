<template>
  <div class="page-view">
    <PageHeader title="时间线" subtitle="站点内容变更趋势与扫描差异记录。仅完整扫描计入趋势线。">
      <template #actions><el-button @click="load">刷新</el-button></template>
    </PageHeader>

    <el-card shadow="never">
      <template #header><span style="font-weight:700;font-size:16px">📈 底账走势（仅完整扫描）</span></template>
      <div class="legend-note">
        <span>● 实整线 = 完整扫描（success）</span>
        <span style="margin-left:16px">◌ 橙色散点 = 非完整扫描（partial / failed），不连入趋势</span>
      </div>
      <div ref="chart" style="height: 320px" />
    </el-card>

    <div style="margin-top:16px" />

    <el-card shadow="never">
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span style="font-weight:700;font-size:16px">🔍 扫描差异记录</span>
          <el-tag v-if="removals.length" size="small" type="warning">{{ removals.length }} 条</el-tag>
        </div>
      </template>
      <el-alert type="info" :closable="false" style="margin-bottom:12px"
                title="某次扫描未再次发现的对象会记录在此。它可能已从 SharePoint 删除，也可能是扫描未采集到（如部分完成）、或对象被移动/重命名。本记录不等同于“已确认删除”。" />
      <template v-if="removals.length">
        <el-table :data="removals" size="default" :stripe="true" max-height="420">
          <el-table-column label="发现时间" width="170">
            <template #default="{row}"><span class="t-time">{{ fmt(row.removed_at) }}</span></template>
          </el-table-column>
          <el-table-column label="类型" width="100" align="center">
            <template #default="{row}">
              <span class="type-pill">{{ row.object_type === 'folder' ? '文件夹' : row.object_type === 'file' ? '文件' : row.object_type }}</span>
            </template>
          </el-table-column>
          <el-table-column label="路径" min-width="420">
            <template #default="{row}"><PathText :path="row.path" /></template>
          </el-table-column>
          <el-table-column label="来源扫描" min-width="200">
            <template #default="{row}"><span v-if="row.run_id" class="mono">{{ row.run_id }}</span><span v-else class="dim">—</span></template>
          </el-table-column>
        </el-table>
      </template>
      <div v-else class="empty-state">
        <div class="empty-icon">🔍</div>
        <div>暂无记录——历次扫描均完整覆盖</div>
      </div>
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

const chart = ref(null)
const removals = ref([])
let instance = null

function render(runs) {
  if (!chart.value) return
  instance = instance || echarts.init(chart.value)
  const fmtTime = (r) => fmt(r.started_at)
  // 完整扫描：实线趋势；非完整扫描：孤立散点，不连入折线
  const complete = runs.filter(r => r.objects != null && r.status === 'success')
  const incomplete = runs.filter(r => r.objects != null && r.status !== 'success')
  if (!complete.length && !incomplete.length) return
  const xAll = runs.filter(r => r.objects != null).map(fmtTime)
  const point = (r, v) => (v == null ? null : { value: [fmtTime(r), v] })
  instance.setOption({
    color: ['#1e3a5f', '#00bfa5'],
    tooltip: { trigger: 'axis' },
    legend: { data: ['对象总数', '独立作用域', '非完整扫描'], top: 8, textStyle: { fontSize: 13 } },
    grid: { left: 70, right: 50, top: 50, bottom: 40 },
    xAxis: { type: 'category', data: xAll, axisLabel: { fontSize: 12, color: '#6b7280' } },
    yAxis: [
      { type: 'value', name: '对象数', axisLabel: { fontSize: 12 } },
      { type: 'value', name: '作用域', axisLabel: { fontSize: 12 }, splitLine: { show: false } },
    ],
    series: [
      { name: '对象总数', type: 'line', smooth: true, showSymbol: true, connectNulls: true,
        data: complete.map(r => point(r, r.objects)),
        lineStyle: { width: 2.5 }, areaStyle: { opacity: .06 } },
      { name: '独立作用域', type: 'line', yAxisIndex: 1, connectNulls: true,
        data: complete.map(r => point(r, r.unique_scopes)),
        lineStyle: { width: 2, type: 'dashed' } },
      { name: '非完整扫描', type: 'scatter', symbolSize: 9, itemStyle: { color: '#f59e0b' },
        data: incomplete.map(r => point(r, r.objects)) },
    ],
  }, true)
}

async function load() {
  let data
  try { const qp = new URLSearchParams(siteParam()).toString()
    data = await api(`/api/timeline${qp ? '?' + qp : ''}`) }
  catch (e) { ElMessage.error(String(e)); return }
  removals.value = data.removals
  await nextTick()
  render(data.runs)
}

function onResize() { instance?.resize() }
onMounted(async () => {
  await load()
  window.addEventListener('resize', onResize)
})
onUnmounted(() => { window.removeEventListener('resize', onResize); instance?.dispose() })
</script>

<style scoped>
.t-time { color: #4b5563; font-size: 13px; font-variant-numeric: tabular-nums; }
.legend-note { font-size: 12px; color: #6b7280; margin-bottom: 8px; }
.type-pill {
  display: inline-block; padding: 2px 10px; border-radius: 6px;
  font-size: 12px; font-weight: 600; background: #f0f4f8; color: #374151;
}
</style>
