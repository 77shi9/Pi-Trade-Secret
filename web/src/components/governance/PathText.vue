<template>
  <span class="path-text" :title="tooltip" @click.stop="togglePath">{{ display }}</span>
</template>

<script setup>
import { computed } from 'vue'
import { pathFull, togglePath } from '@/pathMode'

const props = defineProps({ path: { type: String, default: '' } })

const display = computed(() => {
  if (!props.path) return '—'
  const s = String(props.path)
  return pathFull.value ? s : (s.split('/').filter(Boolean).pop() || s)
})

const tooltip = computed(() => {
  if (!props.path) return ''
  return pathFull.value
    ? '点击恢复仅名称显示'
    : `${props.path}（点击显示完整路径）`
})
</script>

<style scoped>
.path-text {
  cursor: pointer;
  font-family: ui-monospace, Consolas, monospace;
  font-size: 12px;
  word-break: break-all;
}
.path-text:hover { text-decoration: underline; }
</style>
