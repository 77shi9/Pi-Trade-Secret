<template>
  <div class="page-view">
    <PageHeader title="快照管理" subtitle="快照记录权限底账的时间点状态，对比任意两个快照可追溯清理前后变化并留痕审计">
      <el-button @click="load">
        <RiRefreshLine class="btn-icon" />
        刷新
      </el-button>
    </PageHeader>

    <!-- KPI 概览条 -->
    <div class="kpi-grid-4">
      <div class="kpi-card">
        <div class="kpi-icon-badge"><RiCameraLine /></div>
        <div class="kpi-body">
          <div class="kpi-num">{{ snapshots.length }}</div>
          <div class="kpi-label">快照总数</div>
        </div>
      </div>
      <div class="kpi-card teal">
        <div class="kpi-icon-badge teal"><RiTimeLine /></div>
        <div class="kpi-body">
          <div class="kpi-num kpi-num-text" :title="latestLabel">{{ latestLabel }}</div>
          <div class="kpi-label">最新快照</div>
        </div>
      </div>
      <div class="kpi-card">
        <div class="kpi-icon-badge info"><RiFileList3Line /></div>
        <div class="kpi-body">
          <div class="kpi-num">{{ latest?.row_count != null ? latest.row_count.toLocaleString() : '—' }}</div>
          <div class="kpi-label">最新快照行数</div>
        </div>
      </div>
      <div class="kpi-card">
        <div class="kpi-icon-badge neutral"><RiLoopRightLine /></div>
        <div class="kpi-body">
          <div class="kpi-num">{{ autoCount }}</div>
          <div class="kpi-label">自动快照（扫描后）</div>
        </div>
      </div>
    </div>

    <!-- 创建区域 + 快照列表 -->
    <div class="content-row">
      <el-card class="gov-card create-card" shadow="never">
        <template #header>
          <div class="card-header-bar">
            <span class="card-title">
              <RiAddCircleLine class="card-title-icon" />
              创建新快照
            </span>
          </div>
        </template>
        <el-form label-position="top">
          <el-form-item label="快照名称">
            <el-input v-model="newName" placeholder="留空则自动使用本地时间" clearable />
          </el-form-item>
          <el-form-item label="备注">
            <el-input v-model="newNotes" placeholder="如：权限清理前 / 年度审计" clearable />
          </el-form-item>
        </el-form>
        <el-button type="primary" style="width:100%" :loading="creating" @click="createNow">
          <RiCameraLine class="btn-icon" />
          创建快照
        </el-button>
        <div class="create-hint">
          快照会记录当前底账的全部授权、组成员与共享链接。每次成功扫描也会自动创建一条快照。
        </div>
      </el-card>

      <el-card class="gov-card list-card" shadow="never">
        <template #header>
          <div class="card-header-bar">
            <span class="card-title">
              <RiHistoryLine class="card-title-icon" />
              历史快照列表
            </span>
            <el-tag size="small" type="info">{{ snapshots.length }} 条</el-tag>
          </div>
        </template>

        <el-table v-if="snapshots.length" :data="snapshots" size="default" :stripe="true">
          <el-table-column prop="snapshot_id" label="#" width="60" align="center" />
          <el-table-column label="名称" min-width="180">
            <template #default="{ row }">
              <template v-if="editing === row.snapshot_id">
                <el-input v-model="editName" size="small" placeholder="快照名称" />
              </template>
              <span v-else class="snap-name">{{ row.name || fmt(row.created_at) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="备注" min-width="180">
            <template #default="{ row }">
              <template v-if="editing === row.snapshot_id">
                <el-input v-model="editNotes" size="small" placeholder="备注" />
              </template>
              <span v-else class="table-note">{{ row.notes || '—' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="创建时间" width="160">
            <template #default="{ row }">
              <span class="table-time">{{ fmt(row.created_at) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="来源" width="90" align="center">
            <template #default="{ row }">
              <el-tag size="small" :type="row.trigger?.startsWith('auto') ? 'success' : 'primary'" effect="light">
                {{ row.trigger?.startsWith('auto') ? '自动' : '手动' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="row_count" label="行数" width="90" align="right">
            <template #default="{ row }">
              <span class="table-num">{{ row.row_count?.toLocaleString?.() || row.row_count }}</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="230">
            <template #default="{ row }">
              <template v-if="editing === row.snapshot_id">
                <el-button size="small" type="primary" @click="saveEdit(row)">保存</el-button>
                <el-button size="small" @click="editing = null">取消</el-button>
              </template>
              <template v-else>
                <el-button size="small" type="primary" link @click="goDiff(row)">
                  <RiArrowLeftRightLine class="btn-icon" />
                  对比
                </el-button>
                <el-button size="small" link @click="startEdit(row)">
                  <RiEditLine class="btn-icon" />
                  重命名
                </el-button>
                <el-popconfirm title="确定删除？删除后不可恢复" @confirm="remove(row)">
                  <template #reference>
                    <el-button size="small" type="danger" link :disabled="snapshots.length <= 1">
                      <RiDeleteBinLine class="btn-icon" />
                      删除
                    </el-button>
                  </template>
                </el-popconfirm>
              </template>
            </template>
          </el-table-column>
        </el-table>
        <el-empty v-else description="暂无快照记录，可在左侧手动创建或完成首次扫描后自动生成" />
      </el-card>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api, fmt } from '@/api/governance'
import { onSiteChanged } from '@/siteState'
import PageHeader from '@/components/governance/PageHeader.vue'

import RiRefreshLine from '~icons/ri/refresh-line'
import RiCameraLine from '~icons/ri/camera-line'
import RiTimeLine from '~icons/ri/time-line'
import RiFileList3Line from '~icons/ri/file-list-3-line'
import RiLoopRightLine from '~icons/ri/loop-right-line'
import RiAddCircleLine from '~icons/ri/add-circle-line'
import RiHistoryLine from '~icons/ri/history-line'
import RiArrowLeftRightLine from '~icons/ri/arrow-left-right-line'
import RiEditLine from '~icons/ri/edit-line'
import RiDeleteBinLine from '~icons/ri/delete-bin-line'

const router = useRouter()
const snapshots = ref([])
const newName = ref('')
const newNotes = ref('')
const creating = ref(false)
const editing = ref(null)
const editName = ref('')
const editNotes = ref('')

const latest = computed(() => snapshots.value[snapshots.value.length - 1] || null)
const latestLabel = computed(() => latest.value?.name || fmt(latest.value?.created_at) || '—')
const autoCount = computed(() => snapshots.value.filter(s => s.trigger?.startsWith('auto')).length)

async function load() {
  try {
    snapshots.value = (await api('/api/snapshots')).snapshots
  } catch (e) {
    ElMessage.error(String(e))
  }
}

async function createNow() {
  creating.value = true
  try {
    await api('/api/snapshots', {
      method: 'POST',
      body: JSON.stringify({
        trigger: 'manual',
        name: newName.value || undefined,
        notes: newNotes.value || undefined,
      }),
    })
    newName.value = ''
    newNotes.value = ''
    ElMessage.success('快照已创建')
    await load()
  } catch (e) {
    ElMessage.error(String(e))
  } finally {
    creating.value = false
  }
}

function startEdit(row) {
  editing.value = row.snapshot_id
  editName.value = row.name || ''
  editNotes.value = row.notes || ''
}

async function saveEdit(row) {
  try {
    await api(`/api/snapshots/${row.snapshot_id}`, {
      method: 'PUT',
      body: JSON.stringify({
        name: editName.value || null,
        notes: editNotes.value || null,
      }),
    })
    editing.value = null
    ElMessage.success('已保存')
    await load()
  } catch (e) {
    ElMessage.error(String(e))
  }
}

async function remove(row) {
  try {
    await api(`/api/snapshots/${row.snapshot_id}`, { method: 'DELETE' })
    ElMessage.success('已删除')
    await load()
  } catch (e) {
    ElMessage.error(String(e))
  }
}

function goDiff(row) {
  router.push({ path: '/diff', query: { b: String(row.snapshot_id) } })
}

let unsubSite = null
onMounted(() => {
  unsubSite = onSiteChanged(load)
  load()
})
onUnmounted(() => { unsubSite?.() })
</script>

<style scoped>
.kpi-num-text {
  font-size: 16px;
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  max-width: 190px;
}

.content-row {
  display: grid;
  grid-template-columns: 320px 1fr;
  gap: 16px;
  align-items: start;
}
@media (max-width: 1100px) {
  .content-row { grid-template-columns: 1fr; }
}

.create-card {
  position: sticky;
  top: 80px;
}
.create-hint {
  margin-top: 12px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--text-tertiary);
}

.snap-name {
  font-weight: 600;
  color: var(--text-primary);
}
.table-note {
  color: var(--text-secondary);
  font-size: 13px;
}
.table-num {
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  color: var(--text-primary);
}
</style>
