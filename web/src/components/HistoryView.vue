<template>
  <div class="page">
    <el-card>
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span>全部扫描运行记录</span>
          <el-button size="small" @click="load">刷新</el-button>
        </div>
      </template>
      <el-table :data="runs" size="small" stripe border>
        <el-table-column type="expand">
          <template #default="{row}">
            <div style="padding:8px 24px" v-if="row.errors.length">
              <div v-for="(e, i) in row.errors" :key="i" class="mono"
                   style="color:#b91c1c;margin-bottom:6px">
                [{{ e.stage }}] {{ e.target }} — {{ e.error }}
              </div>
            </div>
            <div style="padding:8px 24px" v-else>
              <el-tag size="small" type="success">无错误</el-tag>
            </div>
          </template>
        </el-table-column>
        <el-table-column prop="run_id" label="运行 ID" min-width="190" class="mono" />
        <el-table-column label="状态" width="90">
          <template #default="{row}">
            <el-tag size="small" :type="row.status === 'success' ? 'success' : row.status === 'running' ? 'primary' : 'danger'">
              {{ row.status }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="对象" width="90"><template #default="{row}">{{ row.objects ?? '—' }}</template></el-table-column>
        <el-table-column label="作用域" width="90"><template #default="{row}">{{ row.unique_scopes ?? '—' }}</template></el-table-column>
        <el-table-column label="请求" width="80"><template #default="{row}">{{ row.requests ?? '—' }}</template></el-table-column>
        <el-table-column label="权限读取" width="90"><template #default="{row}">{{ row.permission_reads ?? '—' }}</template></el-table-column>
        <el-table-column label="错误" width="80">
          <template #default="{row}">
            <el-tag size="small" :type="row.error_count ? 'danger' : 'success'">{{ row.error_count }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="耗时" width="90">
          <template #default="{row}">{{ row.duration_seconds ? row.duration_seconds + 's' : '—' }}</template>
        </el-table-column>
        <el-table-column prop="started_at" label="开始时间" min-width="170" />
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api'

const runs = ref([])

async function load() {
  runs.value = (await api('/api/history?limit=200')).runs
}
onMounted(load)
</script>
