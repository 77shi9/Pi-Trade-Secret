<template>
  <router-view v-slot="{ Component }">
    <keep-alive :max="12">
      <component :is="Component" />
    </keep-alive>
  </router-view>
</template>
