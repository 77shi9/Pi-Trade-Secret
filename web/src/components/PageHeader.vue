<template>
  <div class="page-header">
    <h2>{{ title }}</h2>
    <div class="subtitle">{{ subtitle }}</div>
  </div>
</template>

<script setup>
defineProps({ title: String, subtitle: String })
</script>
