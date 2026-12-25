<template>
  <div class="page-view">
    <PageHeader
      title="治理操作日志"
      subtitle="清除与授权操作的全量留痕：谁在何时对什么执行了什么、结果如何"
    >
      <el-button :loading="loading" @click="reload">
        <RiRefreshLine class="btn-icon" />
        刷新
      </el-button>
    </PageHeader>

    <el-card shadow="never" class="gov-card">
      <template #header>
        <div class="card-header-bar">
          <span class="card-title">
            <RiFileList3Line class="card-title-icon" />
            审计记录
            <span class="dim" style="font-weight:500;font-size:13px">共 {{ total }} 条</span>
          </span>
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
            <el-select
              v-model="filters.result"
              clearable
              placeholder="执行结果"
              style="width:150px"
              @change="reload"
            >
              <el-option v-for="(label, key) in RESULT_LABELS" :key="key" :label="label" :value="key" />
            </el-select>
            <el-select
              v-model="filters.action_type"
              clearable
              filterable
              placeholder="操作类型"
              style="width:210px"
              @change="reload"
            >
              <el-option v-for="t in actionTypes" :key="t" :label="actionLabel(t)" :value="t" />
            </el-select>
            <el-input
              v-model="filters.target"
              clearable
              placeholder="目标成员关键字"
              style="width:210px"
              @keyup.enter="reload"
              @clear="reload"
            >
              <template #prefix>
                <RiSearchLine class="inline-icon" style="color:var(--text-tertiary)" />
              </template>
            </el-input>
          </div>
        </div>
      </template>

      <el-table :data="entries" size="default" stripe v-loading="loading">
        <el-table-column label="时间" width="165">
          <template #default="{ row }">
            <span class="table-time">{{ fmt(row.acted_at, true) }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="target_email" label="目标成员" min-width="180" />
        <el-table-column label="操作" min-width="185">
          <template #default="{ row }">{{ actionLabel(row.action_type) }}</template>
        </el-table-column>
        <el-table-column label="对象" min-width="190">
          <template #default="{ row }"><PathText :path="row.object_path" /></template>
        </el-table-column>
        <el-table-column label="方式" width="96" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.dry_run === 1" size="small" type="info">预览</el-tag>
            <span v-else class="mono">{{ row.http_method || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="结果" width="110" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="resultTagType(row.result)">{{ resultLabel(row.result) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column type="expand">
          <template #default="{ row }">
            <div class="audit-expand mono">
              <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">
                <span>operation_id: {{ row.operation_id }}</span>
                <el-button
                  v-if="row.dry_run === 0 && row.result === 'ok' && UNDOABLE.includes(row.action_type)"
                  size="small"
                  type="warning"
                  plain
                  @click="undo(row)"
                >
                  <RiArrowGoBackLine class="btn-icon" />
                  撤销此清理
                </el-button>
              </div>
              <div v-if="row.url" style="word-break:break-all">URL: {{ row.url }}</div>
              <div v-if="row.response_status">HTTP: {{ row.response_status }}</div>
              <div v-if="row.request_json" style="word-break:break-all">请求体: {{ row.request_json }}</div>
              <div v-if="row.error" style="color:var(--gov-danger)">{{ row.error }}</div>
            </div>
          </template>
        </el-table-column>
      </el-table>

      <el-empty v-if="!loading && !entries.length" description="暂无审计日志记录" :image-size="56" />

      <el-pagination
        v-if="total > 0"
        style="margin-top:16px;justify-content:flex-end"
        layout="total, prev, pager, next"
        :total="total"
        :page-size="50"
        v-model:current-page="page"
      />
    </el-card>
  </div>
</template>

<script setup>
import { onSiteChanged, siteParam } from '@/siteState'
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { api, fmt } from '@/api/governance'
import { ElMessage, ElMessageBox } from 'element-plus'
import { actionLabel, resultLabel, RESULT_LABELS } from '@/auditLabels'
import PathText from '@/components/governance/PathText.vue'
import PageHeader from '@/components/governance/PageHeader.vue'

import RiRefreshLine from '~icons/ri/refresh-line'
import RiFileList3Line from '~icons/ri/file-list-3-line'
import RiSearchLine from '~icons/ri/search-line'
import RiArrowGoBackLine from '~icons/ri/arrow-go-back-line'

const UNDOABLE = [
  'delete_role_assignment',
  'remove_site_group_member',
  'revoke_sharing_link',
  'update_sharing_link_recipients',
]

const entries = ref([])
const total = ref(0)
const actionTypes = ref([])
const page = ref(1)
const loading = ref(false)
const filters = ref({ result: '', action_type: '', target: '' })

function resultTagType(r) {
  if (r === 'ok') return 'success'
  if (r === 'failed') return 'danger'
  return 'info'
}

async function undo(row) {
  try {
    await ElMessageBox.confirm(
      `将反向执行操作 ${row.operation_id}（重新授权 / 加回组成员 / 重建链接）。撤销本身也会写入审计日志。确认撤销？`,
      '撤销确认',
      { type: 'warning', confirmButtonText: '确认撤销', cancelButtonText: '取消' }
    )
  } catch { return }
  try {
    const res = await api('/api/undo', {
      method: 'POST',
      body: JSON.stringify({ operation_id: row.operation_id, confirm: true }),
    })
    const s = res.summary
    if (s.executed) {
      ElMessage.success(`撤销完成：成功 ${s.ok} / 失败 ${s.failed}（已入审计）`)
      load()
    } else {
      ElMessage.warning('没有可自动撤销的项——全部需人工处理')
    }
  } catch (e) { ElMessage.error(String(e)) }
}

async function load() {
  loading.value = true
  try {
    const params = new URLSearchParams({
      ...siteParam(),
      limit: '50',
      offset: String((page.value - 1) * 50),
    })
    if (filters.value.result) params.set('result', filters.value.result)
    if (filters.value.action_type) params.set('action_type', filters.value.action_type)
    if (filters.value.target) params.set('target', filters.value.target)
    const data = await api(`/api/audit?${params}`)
    entries.value = data.entries
    total.value = data.total
    actionTypes.value = data.action_types || []
  } catch (e) { ElMessage.error(String(e)) }
  finally { loading.value = false }
}

function reload() { page.value = 1; load() }

watch(page, load)
let unsubSite = null
onMounted(() => {
  unsubSite = onSiteChanged(() => { page.value = 1; load() })
  load()
})
onUnmounted(() => { unsubSite?.() })
</script>

<style scoped>
.audit-expand {
  padding: 10px 24px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--text-secondary);
  background: #f8fafc;
}
</style>
