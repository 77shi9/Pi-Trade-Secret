<template>
  <div class="page-header">
    <div class="titles">
      <el-tooltip
        :content="subtitle"
        placement="bottom-start"
        effect="light"
        :disabled="!subtitle"
      >
        <h2 :class="{ hoverable: !!subtitle }">
          <span>{{ title }}</span>
          <RiInformationLine v-if="subtitle" class="info-mark" />
        </h2>
      </el-tooltip>
    </div>
    <div class="actions"><slot /></div>
  </div>
</template>

<script setup>
import RiInformationLine from '~icons/ri/information-line'

defineProps({ title: String, subtitle: String })
</script>

<style scoped>
.hoverable {
  cursor: help;
}
.info-mark {
  width: 16px;
  height: 16px;
  color: var(--text-tertiary);
  transition: color 0.15s ease;
}
.hoverable:hover .info-mark {
  color: var(--gov-primary);
}
</style>
