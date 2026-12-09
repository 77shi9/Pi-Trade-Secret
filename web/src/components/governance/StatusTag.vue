<template>
  <span class="tag" :class="cls">
    <span v-if="status === 'running'" class="dot running" />{{ status }}
  </span>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({ status: { type: String, default: '' } })

const cls = computed(() => ({
  success: 'full',       /* 绿系：复用 full 底色 */
  partial: 'edit',       /* 橙系 */
  failed: 'none',        /* 灰红 */
  running: 'read',       /* 蓝 */
}[props.status] || 'none'))
</script>

<style scoped>
.tag { border: 1px solid transparent; }
.dot { display: inline-block; width: 6px; height: 6px; border-radius: 50%;
       margin-right: 6px; background: #2563eb; animation: blink 1.2s infinite; }
@keyframes blink { 50% { opacity: .25; } }
</style>
