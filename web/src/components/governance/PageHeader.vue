<template>
  <div class="page-header">
    <div class="titles">
      <el-tooltip :content="subtitle" placement="bottom-start" effect="light"
                  :disabled="!subtitle">
        <h2 class="hoverable">{{ title }}<span class="info-mark">ⓘ</span></h2>
      </el-tooltip>
    </div>
    <div class="actions"><slot /></div>
  </div>
</template>

<script setup>
defineProps({ title: String, subtitle: String })
</script>

<style scoped>
.hoverable { cursor: help; }
.info-mark {
  font-size: 12px; color: #9ca3af; margin-left: 8px;
  font-weight: 400; vertical-align: middle;
}
</style>
