<template>
  <div class="page-view">
    <PageHeader title="时间线" subtitle="站点内容变更趋势与对象消失记录。折线图展示历次扫描的对象数与作用域数走势。">
      <template #actions><el-button @click="load">刷新</el-button></template>
    </PageHeader>

    <el-card shadow="never">
      <template #header><span style="font-weight:700;font-size:16px">📈 底账走势</span></template>
      <div ref="chart" style="height: 320px" />
    </el-card>

    <div style="margin-top:16px" />

    <el-card shadow="never">
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span style="font-weight:700;font-size:16px">🗑 对象消失记录</span>
          <el-tag v-if="removals.length" size="small" type="warning">{{ removals.length }} 条</el-tag>
        </div>
      </template>
      <template v-if="removals.length">
        <el-table :data="removals" size="default" :stripe="true" max-height="420">
          <el-table-column label="发现时间" width="170">
            <template #default="{row}"><span class="t-time">{{ fmt(row.removed_at) }}</span></template>
          </el-table-column>
          <el-table-column label="类型" width="100" align="center">
            <template #default="{row}">
              <span class="type-pill">{{ row.object_type === 'folder' ? '📁 文件夹' : row.object_type === 'file' ? '📄 文件' : row.object_type }}</span>
            </template>
          </el-table-column>
          <el-table-column label="路径" min-width="500">
            <template #default="{row}"><PathText :path="row.path" /></template>
          </el-table-column>
        </el-table>
      </template>
      <div v-else class="empty-state">
        <div class="empty-icon">📭</div>
        <div>暂无消失记录——站点内容稳定</div>
      </div>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import { ElMessage } from 'element-plus'
import { api, fmt } from '@/api/governance'
import { onSiteChanged } from '@/siteState'
import PageHeader from '@/components/governance/PageHeader.vue'
import PathText from '@/components/governance/PathText.vue'

const chart = ref(null)
const removals = ref([])
let instance = null

function render(runs) {
  const clean = runs.filter(r => r.objects != null)
  if (!clean.length || !chart.value) return
  instance = instance || echarts.init(chart.value)
  instance.setOption({
    color: ['#1e3a5f', '#00bfa5'],
    tooltip: { trigger: 'axis' },
    legend: { data: ['对象总数', '独立作用域'], top: 8, textStyle: { fontSize: 13 } },
    grid: { left: 70, right: 50, top: 50, bottom: 40 },
    xAxis: { type: 'category', data: clean.map(r => fmt(r.started_at)),
             axisLabel: { rotate: 0, fontSize: 12, color: '#6b7280' } },
    yAxis: [
      { type: 'value', name: '对象数', axisLabel: { fontSize: 12 } },
      { type: 'value', name: '作用域', axisLabel: { fontSize: 12 }, splitLine: { show: false } }
    ],
    series: [
      { name: '对象总数', type: 'line', smooth: true, showSymbol: true,
        data: clean.map(r => r.objects),
        lineStyle: { width: 2.5 }, areaStyle: { opacity: .06 } },
      { name: '独立作用域', type: 'line', yAxisIndex: 1, data: clean.map(r => r.unique_scopes),
        lineStyle: { width: 2, type: 'dashed' } }
    ]
  })
}

async function load() {
  let data
  try { data = await api('/api/timeline') }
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
.type-pill {
  display: inline-block; padding: 2px 10px; border-radius: 6px;
  font-size: 12px; font-weight: 600; background: #f0f4f8; color: #374151;
}
</style>
