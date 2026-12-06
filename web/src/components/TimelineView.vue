<template>
  <div class="page">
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
        <el-table-column prop="removed_at" label="发现时间" width="180" />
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
import { onMounted, ref, onUnmounted, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts'
import { api } from '../api'

const chart = ref(null)
const removals = ref([])
let instance = null

function render(runs) {
  if (!chart.value || !runs.length) return
  instance = instance || echarts.init(chart.value)
  const x = runs.map(r => r.started_at.replace('T', ' ').slice(0, 16))
  instance.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['对象总数', '独立作用域'] },
    grid: { left: 70, right: 40, top: 40, bottom: 40 },
    xAxis: { type: 'category', data: x },
    yAxis: [{ type: 'value', name: '对象数' }, { type: 'value', name: '作用域' }],
    series: [
      { name: '对象总数', type: 'line', smooth: true, data: runs.map(r => r.objects) },
      { name: '独立作用域', type: 'line', yAxisIndex: 1, data: runs.map(r => r.unique_scopes) },
    ]
  })
}

function onResize() { instance?.resize() }

onMounted(async () => {
  let data
  try { data = await api('/api/timeline') }
  catch (e) { ElMessage.error(String(e)); return }
  removals.value = data.removals
  await nextTick()
  render(data.runs)
  window.addEventListener('resize', onResize)
})
onUnmounted(() => {
  window.removeEventListener('resize', onResize)
  instance?.dispose()
})
</script>
