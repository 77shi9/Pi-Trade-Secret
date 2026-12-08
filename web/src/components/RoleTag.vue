<template>
  <span class="tag" :class="cls">{{ label }}</span>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({ role: { type: String, default: '' } })

const MAP = [
  { re: /owner|full control/i, cls: 'full', label: 'Full Control' },
  { re: /write|contribute|edit|design/i, cls: 'edit', label: 'Contribute / Edit' },
  { re: /read|view/i, cls: 'read', label: 'Read' },
]

const info = computed(() => {
  const r = props.role || ''
  return MAP.find(x => x.re.test(r)) || { cls: 'none', label: r || '—' }
})
const cls = computed(() => info.value.cls)
const label = computed(() => info.value.label)
</script>
