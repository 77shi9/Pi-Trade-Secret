<template>
  <div class="page">
    <el-card>
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span>清除操作审计日志（最新 {{ entries.length }} 条）</span>
          <el-button size="small" @click="load">刷新</el-button>
        </div>
      </template>
      <el-table :data="entries" size="small" stripe border>
        <el-table-column label="时间" width="160">
          <template #default="{row}">{{ fmt(row.acted_at, true) }}</template>
        </el-table-column>
        <el-table-column prop="target_email" label="目标成员" min-width="180" />
        <el-table-column prop="action_type" label="操作" min-width="220" />
        <el-table-column label="对象" min-width="260">
          <template #default="{row}"><PathText :path="row.object_path" /></template>
        </el-table-column>
        <el-table-column label="方式" width="80">
          <template #default="{row}">{{ row.http_method || '—' }}</template>
        </el-table-column>
        <el-table-column label="结果" width="90">
          <template #default="{row}">
            <el-tag size="small" :type="row.result === 'ok' ? 'success' : row.result === 'failed' ? 'danger' : 'info'">
              {{ row.result }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column type="expand">
          <template #default="{row}">
            <div style="padding:8px 24px" class="mono">
              <div>operation_id: {{ row.operation_id }}</div>
              <div v-if="row.url">URL: {{ row.url }}</div>
              <div v-if="row.response_status">HTTP: {{ row.response_status }}</div>
              <div v-if="row.error" style="color:#b91c1c">{{ row.error }}</div>
            </div>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { onSiteChanged } from '@/siteState'
import { onMounted, ref } from 'vue'
import { api, fmt } from '@/api/governance'
import PathText from '@/components/governance/PathText.vue'

const entries = ref([])

async function load() {
  try { entries.value = (await api('/api/audit?limit=200')).entries }
  catch (e) { ElMessage.error(String(e)) }
}
onMounted(load)

// 站点切换时重新加载
onSiteChanged(() => { if (typeof load === 'function') load() })
</script>
