<template>
  <div class="page-header">
    <div class="titles">
      <h2>{{ title }}</h2>
      <div class="subtitle">{{ subtitle }}</div>
    </div>
    <div class="actions"><slot /></div>
  </div>
</template>

<script setup>
defineProps({ title: String, subtitle: String })
</script>
