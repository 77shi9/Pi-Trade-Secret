<script setup lang="ts">
import { ref, onMounted, onUnmounted } from "vue";
import { api } from "@/api/governance";
import { selectedSite } from "@/siteState";

/** 顶栏全局站点选择器（ShareGate 模式）：
 *  必选——未选择时前端不发请求；切换后广播 site-changed 事件，各页面自行重载。
 *  "全部站点"仅在明确允许跨站对比时使用（默认不提供）。 */
const sites = ref<Array<{ site_id: string; title: string; site_url: string }>>([]);
const loading = ref(false);

async function loadSites() {
  loading.value = true;
  try {
    sites.value = (await api("/api/sites")).sites;
    if (sites.value.length && !selectedSite.value) {
      selectedSite.value = sites.value[0].site_id;
    }
  } catch (e) {
    console.warn("[site-selector] load failed", e);
  } finally {
    loading.value = false;
  }
}

function onChange(v: string) {
  selectedSite.value = v;
  window.dispatchEvent(new CustomEvent("site-changed", { detail: v }));
}

onMounted(loadSites);
const timer = setInterval(loadSites, 30000);
onUnmounted(() => clearInterval(timer));
</script>

<template>
  <el-select
    :model-value="selectedSite"
    placeholder="选择站点"
    size="default"
    style="width: 220px"
    :loading="loading"
    filterable
    class="site-selector"
    @change="onChange"
  >
    <el-option
      v-for="s in sites"
      :key="s.site_id"
      :label="s.title"
      :value="s.site_id"
    >
      <span>{{ s.title }}</span>
      <span class="site-url">{{ s.site_url }}</span>
    </el-option>
  </el-select>
</template>

<style scoped>
.site-url {
  float: right;
  color: var(--el-text-color-secondary);
  font-size: 11px;
  margin-left: 12px;
  max-width: 260px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.site-selector {
  margin-right: 8px;
}
</style>
