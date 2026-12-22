<template>
  <div class="page">
    <PageHeader title="治理操作日志"
                subtitle="清除操作的全量留痕：谁在何时对什么执行了什么、结果如何" />
    <el-card shadow="never">
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:12px">
        <el-select v-model="filters.result" clearable placeholder="结果" style="width:170px"
                   @change="reload">
          <el-option v-for="(label, key) in RESULT_LABELS" :key="key" :label="label" :value="key" />
        </el-select>
        <el-select v-model="filters.action_type" clearable filterable placeholder="操作类型"
                   style="width:230px" @change="reload">
          <el-option v-for="t in actionTypes" :key="t" :label="actionLabel(t)" :value="t" />
        </el-select>
        <el-input v-model="filters.target" clearable placeholder="目标成员关键字"
                  style="width:220px" @keyup.enter="reload" @clear="reload" />
        <el-button :loading="loading" @click="reload">刷新</el-button>
        <span class="dim">共 {{ total }} 条</span>
      </div>

      <el-table :data="entries" size="default" stripe border v-loading="loading">
        <el-table-column label="时间" width="160">
          <template #default="{row}">{{ fmt(row.acted_at, true) }}</template>
        </el-table-column>
        <el-table-column prop="target_email" label="目标成员" min-width="180" />
        <el-table-column label="操作" min-width="190">
          <template #default="{row}">{{ actionLabel(row.action_type) }}</template>
        </el-table-column>
        <el-table-column label="对象" min-width="170" class="mono">
          <template #default="{row}"><PathText :path="row.object_path" /></template>
        </el-table-column>
        <el-table-column label="方式" width="90">
          <template #default="{row}">
            <el-tag v-if="row.dry_run === 1" size="small" type="info">预览</el-tag>
            <span v-else>{{ row.http_method || '—' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="结果" width="110">
          <template #default="{row}">
            <el-tag size="small" :type="resultTagType(row.result)">{{ resultLabel(row.result) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column type="expand">
          <template #default="{row}">
            <div style="padding:8px 24px" class="mono">
              <div>operation_id: {{ row.operation_id }}
                <el-button v-if="row.dry_run === 0 && row.result === 'ok' &&
                                 UNDOABLE.includes(row.action_type)"
                           size="small" type="warning" style="margin-left:12px"
                           @click="undo(row)">撤销此清理</el-button>
              </div>
              <div v-if="row.url" style="word-break:break-all">URL: {{ row.url }}</div>
              <div v-if="row.response_status">HTTP: {{ row.response_status }}</div>
              <div v-if="row.request_json" style="word-break:break-all">
                请求体: {{ row.request_json }}</div>
              <div v-if="row.error" style="color:#b91c1c">{{ row.error }}</div>
            </div>
          </template>
        </el-table-column>
      </el-table>

      <el-pagination style="margin-top:14px;justify-content:flex-end"
                     layout="total, prev, pager, next" :total="total"
                     :page-size="50" v-model:current-page="page" />
    </el-card>
  </div>
</template>

<script setup>
import { onSiteChanged, selectedSite, siteParam } from '@/siteState'
import { onMounted, ref, watch } from 'vue'
import { api, fmt } from '@/api/governance'
import { ElMessage, ElMessageBox } from 'element-plus'
import { actionLabel, resultLabel, RESULT_LABELS } from '@/auditLabels'

const UNDOABLE = ['delete_role_assignment', 'remove_site_group_member',
                  'revoke_sharing_link', 'update_sharing_link_recipients']
import PathText from '@/components/governance/PathText.vue'
import PageHeader from '@/components/governance/PageHeader.vue'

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
      `将反向执行操作 ${row.operation_id}（重新授权 / 加回组成员 / 重建链接）。` +
      `撤销本身也会写入审计日志。确认撤销？`,
      '撤销确认', { type: 'warning', confirmButtonText: '确认撤销', cancelButtonText: '取消' })
  } catch { return }
  try {
    const res = await api('/api/undo', {
      method: 'POST',
      body: JSON.stringify({ operation_id: row.operation_id, confirm: true })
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
    const params = new URLSearchParams({ ...siteParam(), limit: '50',
                                         offset: String((page.value - 1) * 50) })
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
onMounted(load)

// 站点切换时重新加载（回到第一页）
onSiteChanged(() => { page.value = 1; load() })
</script>
