<template>
  <div class="page">
    <PageHeader title="时间线" subtitle="历次扫描走势与站点内容变更记录" />
    <el-card>
      <template #header>扫描历史（对象数与独立作用域）</template>
      <div ref="chart" style="height: 340px" />
    </el-card>

    <el-card style="margin-top:12px">
      <template #header>
        <span>对象消失记录（站点上被删除/移动的内容，自动留痕）
          <el-tag size="small" style="margin-left:8px">{{ removals.length }} 条（最多显示 300）</el-tag>
        </span>
      </template>
      <el-empty v-if="!removals.length" description="暂无消失记录" :image-size="40" />
      <el-table v-else :data="removals" size="small" stripe border max-height="420">
        <el-table-column label="发现时间" width="170"><template #default="{row}">{{ fmt(row.removed_at) }}</template></el-table-column>
        <el-table-column label="类型" width="90">
          <template #default="{row}">
            <el-tag size="small">{{ row.object_type === 'folder' ? '文件夹' : row.object_type === 'file' ? '文件' : row.object_type }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="path" label="路径" min-width="480" class="mono" />
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { onSiteChanged } from '@/siteState'
import { onMounted, ref, onUnmounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts'
import { api, fmt } from '@/api/governance'
import PageHeader from '@/components/governance/PageHeader.vue'

const chart = ref(null)
const removals = ref([])
let instance = null

function render(runs) {
  if (!chart.value || !runs.length) return
  instance = instance || echarts.init(chart.value)
  const clean = runs.filter(r => r.objects != null)
  if (!clean.length) return
  const x = clean.map(r => fmt(r.started_at))
  instance.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['对象总数', '独立作用域'] },
    grid: { left: 70, right: 60, top: 40, bottom: 60 },
    xAxis: { type: 'category', data: x, axisLabel: { rotate: 45, fontSize: 11 } },
    yAxis: [{ type: 'value', name: '对象数' }, { type: 'value', name: '作用域' }],
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 18 }],
    series: [
      { name: '对象总数', type: 'line', smooth: true, showSymbol: true, data: clean.map(r => r.objects) },
      { name: '独立作用域', type: 'line', yAxisIndex: 1, data: clean.map(r => r.unique_scopes) },
    ]
  })
}

function onResize() { instance?.resize() }

async function load() {
  let data
  try { data = await api('/api/timeline') }
  catch (e) { ElMessage.error(String(e)); return }
  removals.value = data.removals
  await nextTick()
  render(data.runs)
  window.addEventListener('resize', onResize)
}
onMounted(load)
onUnmounted(() => {
  window.removeEventListener('resize', onResize)
  instance?.dispose()
})

onSiteChanged(() => load())
</script>
