<template>
  <div class="page-view">
    <PageHeader title="历史记录" subtitle="全部扫描运行的完整记录与错误详情，展示运行健康度">
      <el-button :loading="loading" @click="load">
        <RiRefreshLine class="btn-icon" />
        刷新
      </el-button>
    </PageHeader>

    <!-- 4 列 KPI 统计行 -->
    <div class="kpi-grid-4">
      <div class="kpi-card">
        <div class="kpi-icon-badge"><RiRadarLine /></div>
        <div class="kpi-body">
          <div class="kpi-num">{{ runs.length }}</div>
          <div class="kpi-label">总扫描次数</div>
        </div>
      </div>
      <div class="kpi-card teal">
        <div class="kpi-icon-badge teal"><RiCheckboxCircleLine /></div>
        <div class="kpi-body">
          <div class="kpi-num">{{ successRate }}%</div>
          <div class="kpi-label">成功率</div>
        </div>
      </div>
      <div class="kpi-card" :class="errorRuns > 0 ? 'warn' : ''">
        <div class="kpi-icon-badge" :class="errorRuns > 0 ? 'warn' : 'neutral'"><RiAlertLine /></div>
        <div class="kpi-body">
          <div class="kpi-num">{{ errorRuns }}</div>
          <div class="kpi-label">含错误的运行</div>
        </div>
      </div>
      <div class="kpi-card">
        <div class="kpi-icon-badge info"><RiTimeLine /></div>
        <div class="kpi-body">
          <div class="kpi-num">{{ avgDuration }}</div>
          <div class="kpi-label">平均耗时</div>
        </div>
      </div>
    </div>

    <el-card shadow="never" class="gov-card">
      <template #header>
        <div class="card-header-bar">
          <span class="card-title">
            <RiHistoryLine class="card-title-icon" />
            运行明细
          </span>
        </div>
      </template>
      <el-table :data="paged" size="default" stripe v-loading="loading">
        <el-table-column prop="run_id" label="运行 ID" min-width="185">
          <template #default="{ row }"><span class="mono">{{ row.run_id }}</span></template>
        </el-table-column>
        <el-table-column label="状态" width="110" align="center">
          <template #default="{ row }"><StatusTag :status="row.status" /></template>
        </el-table-column>
        <el-table-column label="对象数" width="100" align="right">
          <template #default="{ row }"><span class="t-num">{{ row.objects ?? '—' }}</span></template>
        </el-table-column>
        <el-table-column label="作用域" width="90" align="right">
          <template #default="{ row }"><span class="t-num">{{ row.unique_scopes ?? '—' }}</span></template>
        </el-table-column>
        <el-table-column label="请求" width="80" align="right">
          <template #default="{ row }"><span class="t-num">{{ row.requests ?? '—' }}</span></template>
        </el-table-column>
        <el-table-column label="权限读取" width="100" align="right">
          <template #default="{ row }"><span class="t-num">{{ row.permission_reads ?? '—' }}</span></template>
        </el-table-column>
        <el-table-column label="错误" width="70" align="center">
          <template #default="{ row }">
            <span v-if="row.error_count" style="color:var(--gov-danger);font-weight:700">{{ row.error_count }}</span>
            <span v-else class="dim">0</span>
          </template>
        </el-table-column>
        <el-table-column label="耗时" width="90" align="right">
          <template #default="{ row }">
            <span class="t-num">{{ row.duration_seconds ? row.duration_seconds + 's' : '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="开始时间" min-width="165">
          <template #default="{ row }"><span class="table-time">{{ fmt(row.started_at, true) }}</span></template>
        </el-table-column>
        <el-table-column type="expand">
          <template #default="{ row }">
            <div style="padding:10px 28px;background:#f8fafc">
              <div v-if="row.errors?.length" style="color:var(--gov-danger)">
                <div v-for="(e, i) in row.errors" :key="i" class="mono" style="margin-bottom:6px">
                  [{{ e.stage }}] {{ e.target }} — {{ e.error }}
                </div>
              </div>
              <div v-else style="color:var(--gov-accent);font-weight:600;display:inline-flex;align-items:center;gap:4px">
                <RiCheckboxCircleLine class="inline-icon" />
                无错误
              </div>
              <div v-if="row.status === 'success'" style="margin-top:10px">
                <el-button
                  size="small"
                  type="primary"
                  plain
                  :loading="snapping === row.run_id"
                  @click="snapFrom(row)"
                >
                  <RiCameraLine class="btn-icon" />
                  为此运行创建快照
                </el-button>
              </div>
            </div>
          </template>
        </el-table-column>
      </el-table>

      <el-empty v-if="!loading && !runs.length" description="暂无扫描历史记录" :image-size="56" />

      <el-pagination
        v-if="runs.length > 0"
        style="margin-top:16px;justify-content:flex-end"
        layout="total, prev, pager, next"
        :total="runs.length"
        v-model:current-page="page"
        :page-size="30"
      />
    </el-card>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api, fmt } from '@/api/governance'
import { siteParam, onSiteChanged } from '@/siteState'
import PageHeader from '@/components/governance/PageHeader.vue'
import StatusTag from '@/components/governance/StatusTag.vue'

import RiRefreshLine from '~icons/ri/refresh-line'
import RiRadarLine from '~icons/ri/radar-line'
import RiCheckboxCircleLine from '~icons/ri/checkbox-circle-line'
import RiAlertLine from '~icons/ri/alert-line'
import RiTimeLine from '~icons/ri/time-line'
import RiHistoryLine from '~icons/ri/history-line'
import RiCameraLine from '~icons/ri/camera-line'

const runs = ref([])
const page = ref(1)
const loading = ref(false)
const snapping = ref(null)

const successRate = computed(() => {
  if (!runs.value.length) return '—'
  return (runs.value.filter(r => r.status === 'success').length / runs.value.length * 100).toFixed(1)
})
const errorRuns = computed(() => runs.value.filter(r => r.error_count > 0).length)
const avgDuration = computed(() => {
  const ds = runs.value.map(r => r.duration_seconds).filter(Boolean)
  if (!ds.length) return '—'
  const avg = ds.reduce((a, b) => a + b, 0) / ds.length
  return avg > 60 ? (avg / 60).toFixed(1) + ' 分' : Math.round(avg) + ' 秒'
})
const paged = computed(() => {
  const s = (page.value - 1) * 30
  return runs.value.slice(s, s + 30)
})

async function load() {
  loading.value = true
  try {
    const qp = new URLSearchParams({ limit: '200', ...siteParam() }).toString()
    runs.value = (await api(`/api/history?${qp}`)).runs
  } catch (e) { ElMessage.error(String(e)) }
  finally { loading.value = false }
}

async function snapFrom(row) {
  snapping.value = row.run_id
  try {
    await api('/api/snapshots/from-run', {
      method: 'POST',
      body: JSON.stringify({ run_id: row.run_id }),
    })
    ElMessage.success('已为该次扫描创建快照')
  } catch (e) { ElMessage.error(String(e)) }
  finally { snapping.value = null }
}

let unsubSite = null
onMounted(() => {
  unsubSite = onSiteChanged(load)
  load()
})
onUnmounted(() => { unsubSite?.() })
</script>

<style scoped>
.t-num {
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
</style>
