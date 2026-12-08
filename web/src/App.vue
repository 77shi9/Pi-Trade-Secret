<template>
  <AppShell>
    <router-view v-slot="{ Component }">
      <keep-alive :max="12">
        <component :is="Component" />
      </keep-alive>
    </router-view>
  </AppShell>
</template>

<script setup>
import AppShell from './layouts/AppShell.vue'
</script>
