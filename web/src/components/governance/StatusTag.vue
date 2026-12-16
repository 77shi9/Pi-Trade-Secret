<template>
  <span class="tag" :class="cls" :title="hint">
    <span v-if="status === 'running'" class="dot running" />{{ label }}
  </span>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({ status: { type: String, default: '' } })

const MAP = {
  success: { cls: 'run-success', label: '成功',   hint: '扫描完整执行' },
  partial: { cls: 'run-partial', label: '部分完成', hint: '扫描执行但部分数据未采集到，统计值不完整' },
  failed:  { cls: 'run-failed',  label: '失败',   hint: '扫描未能完成' },
  running: { cls: 'run-running', label: '进行中', hint: '扫描正在执行' },
}
const cls = computed(() => (MAP[props.status] || { cls: 'none' }).cls)
const label = computed(() => (MAP[props.status] || { label: props.status }).label)
const hint = computed(() => (MAP[props.status] || { hint: '' }).hint)
</script>

<style scoped>
.tag { border: 1px solid transparent; }
.dot { display: inline-block; width: 6px; height: 6px; border-radius: 50%;
       margin-right: 6px; background: #2563eb; animation: blink 1.2s infinite; }
@keyframes blink { 50% { opacity: .25; } }
</style>
