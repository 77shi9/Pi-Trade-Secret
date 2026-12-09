<template>
  <div class="page">
    <PageHeader title="历史记录" subtitle="全部扫描运行记录与错误明细" />
    <el-card>
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span>全部扫描运行记录</span>
          <el-button size="small" @click="load">刷新</el-button>
        </div>
      </template>
      <el-table :data="paged" size="small" stripe border>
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
            <StatusTag :status="row.status" />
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
        <el-table-column label="开始时间" min-width="160"><template #default="{row}">{{ fmt(row.started_at, true) }}</template></el-table-column>
        <el-table-column label="快照" width="100" fixed="right">
          <template #default="{row}">
            <el-button v-if="row.status === 'success'" size="small" link type="primary"
                       :loading="snapping === row.run_id" @click="snapFrom(row)">建快照</el-button>
            <span v-else class="dim">—</span>
          </template>
        </el-table-column>
      </el-table>
      <el-pagination style="margin-top:10px;justify-content:flex-end" layout="total, prev, pager, next"
                     :total="runs.length" v-model:current-page="page" :page-size="30" />
    </el-card>
  </div>
</template>

<script setup>
import { onSiteChanged } from '@/siteState'
import { computed, onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api, fmt } from '@/api/governance'
import StatusTag from '@/components/governance/StatusTag.vue'
import PageHeader from '@/components/governance/PageHeader.vue'

const runs = ref([])
const snapping = ref(null)

async function snapFrom(row) {
  snapping.value = row.run_id
  try {
    await api('/api/snapshots/from-run', { method: 'POST',
      body: JSON.stringify({ run_id: row.run_id }) })
    ElMessage.success('已为该次扫描创建快照')
  } catch (e) { ElMessage.error(String(e)) }
  finally { snapping.value = null }
}
const page = ref(1)
const paged = computed(() => {
  const start = (page.value - 1) * 30
  return runs.value.slice(start, start + 30)
})

async function load() {
  try { runs.value = (await api('/api/history?limit=200')).runs }
  catch (e) { ElMessage.error(String(e)) }
}
onMounted(load)

// 站点切换时重新加载
onSiteChanged(() => { if (typeof load === 'function') load() })
</script>

<style scoped>
.dim { color: #9ca3af; }
</style>
