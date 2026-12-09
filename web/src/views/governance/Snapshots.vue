<template>
  <div class="page-view">
    <PageHeader title="快照管理" subtitle="快照 = 权限底账的时间点记录。对比任意两个快照可追溯清理前后的变化，支持审计留痕。">
      <template #actions>
        <el-button size="default" @click="load">刷新</el-button>
      </template>
    </PageHeader>

    <!-- KPI 概览条 -->
    <div class="kpi-row">
      <div class="kpi-card">
        <div class="kpi-icon">📸</div>
        <div><div class="kpi-num">{{ snapshots.length }}</div><div class="kpi-label">快照总数</div></div>
      </div>
      <div class="kpi-card">
        <div class="kpi-icon">🕐</div>
        <div><div class="kpi-num">{{ latest?.name || fmt(latest?.created_at) || '—' }}</div><div class="kpi-label">最新快照</div></div>
      </div>
      <div class="kpi-card">
        <div class="kpi-icon">📋</div>
        <div><div class="kpi-num">{{ latest?.row_count ?? '—' }}</div><div class="kpi-label">最新快照行数</div></div>
      </div>
      <div class="kpi-card">
        <div class="kpi-icon">🔄</div>
        <div><div class="kpi-num">{{ autoCount }}</div><div class="kpi-label">自动快照（扫描后）</div></div>
      </div>
    </div>

    <!-- 创建区域（卡片布局，左侧固定宽） -->
    <div class="content-row">
      <el-card class="create-card" shadow="never">
        <template #header>
          <span style="font-weight:700;font-size:16px">📷 创建新快照</span>
        </template>
        <el-form label-position="top">
          <el-form-item label="快照名称">
            <el-input v-model="newName" placeholder="留空则自动使用本地时间" clearable />
          </el-form-item>
          <el-form-item label="备注">
            <el-input v-model="newNotes" placeholder="如：清理张三前 / 年底审计" clearable />
          </el-form-item>
        </el-form>
        <el-button type="primary" style="width:100%" size="large" :loading="creating" @click="createNow">
          创建快照
        </el-button>
        <div style="margin-top:10px;font-size:12px;color:var(--el-text-color-secondary)">
          快照会记录当前底账的全部授权、组成员、共享链接（行数越多越完整）。每次成功扫描也会自动创建。
        </div>
      </el-card>

      <!-- 快照列表 -->
      <el-card class="list-card" shadow="never">
        <template #header>
          <div style="display:flex;justify-content:space-between;align-items:center">
            <span style="font-weight:700;font-size:16px">历史快照列表</span>
            <el-tag size="small" type="info">{{ snapshots.length }} 条</el-tag>
          </div>
        </template>
        <el-table :data="snapshots" size="default" :stripe="true">
          <el-table-column prop="snapshot_id" label="#" width="60" align="center" />
          <el-table-column label="名称" min-width="180">
            <template #default="{row}">
              <template v-if="editing === row.snapshot_id">
                <el-input v-model="editName" size="small" placeholder="快照名称" />
              </template>
              <span v-else style="font-weight:600">{{ row.name || fmt(row.created_at) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="备注" min-width="180">
            <template #default="{row}">
              <template v-if="editing === row.snapshot_id">
                <el-input v-model="editNotes" size="small" placeholder="备注" />
              </template>
              <span v-else class="table-note">{{ row.notes || '—' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="创建时间" width="160">
            <template #default="{row}">
              <span class="table-time">{{ fmt(row.created_at) }}</span>
            </template>
          </el-table-column>
          <el-table-column label="来源" width="100" align="center">
            <template #default="{row}">
              <span class="src-pill" :class="row.trigger?.startsWith('auto') ? 'auto' : 'manual'">
                {{ row.trigger?.startsWith('auto') ? '自动' : '手动' }}
              </span>
            </template>
          </el-table-column>
          <el-table-column prop="row_count" label="行数" width="80" align="right">
            <template #default="{row}">
              <span class="table-num">{{ row.row_count?.toLocaleString?.() || row.row_count }}</span>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="240">
            <template #default="{row}">
              <template v-if="editing === row.snapshot_id">
                <el-button size="small" type="primary" @click="saveEdit(row)">保存</el-button>
                <el-button size="small" @click="editing = null">取消</el-button>
              </template>
              <template v-else>
                <el-button size="small" type="primary" link @click="goDiff(row)">🔍 对比</el-button>
                <el-button size="small" link @click="startEdit(row)">✏️ 重命名</el-button>
                <el-popconfirm title="确定删除？删除后不可恢复" @confirm="remove(row)">
                  <template #reference>
                    <el-button size="small" type="danger" link :disabled="snapshots.length <= 1">🗑 删除</el-button>
                  </template>
                </el-popconfirm>
              </template>
            </template>
          </el-table-column>
        </el-table>
      </el-card>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api, fmt } from '@/api/governance'
import { onSiteChanged } from '@/siteState'
import PageHeader from '@/components/governance/PageHeader.vue'

const router = useRouter()
const snapshots = ref([])
const newName = ref('')
const newNotes = ref('')
const creating = ref(false)
const editing = ref(null)
const editName = ref('')
const editNotes = ref('')

const latest = computed(() => snapshots.value[snapshots.value.length - 1] || null)
const autoCount = computed(() => snapshots.value.filter(s => s.trigger?.startsWith('auto')).length)

async function load() {
  try { snapshots.value = (await api('/api/snapshots')).snapshots }
  catch (e) { ElMessage.error(String(e)) }
}

async function createNow() {
  creating.value = true
  try {
    await api('/api/snapshots', { method: 'POST',
      body: JSON.stringify({ trigger: 'manual', name: newName.value || undefined, notes: newNotes.value || undefined }) })
    newName.value = ''; newNotes.value = ''
    ElMessage.success('快照已创建')
    await load()
  } catch (e) { ElMessage.error(String(e)) }
  finally { creating.value = false }
}

function startEdit(row) {
  editing.value = row.snapshot_id
  editName.value = row.name || ''
  editNotes.value = row.notes || ''
}

async function saveEdit(row) {
  try {
    await api(`/api/snapshots/${row.snapshot_id}`, { method: 'PUT',
      body: JSON.stringify({ name: editName.value || null, notes: editNotes.value || null }) })
    editing.value = null
    ElMessage.success('已保存')
    await load()
  } catch (e) { ElMessage.error(String(e)) }
}

async function remove(row) {
  try {
    await api(`/api/snapshots/${row.snapshot_id}`, { method: 'DELETE' })
    ElMessage.success('已删除')
    await load()
  } catch (e) { ElMessage.error(String(e)) }
}

function goDiff(row) {
  router.push({ path: '/diff', query: { b: String(row.snapshot_id) } })
}

onMounted(load)
onSiteChanged(load)
</script>

<style scoped>
.kpi-row {
  display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px;
  margin-bottom: 20px;
}
.kpi-card {
  display: flex; gap: 14px; align-items: center;
  background: #fff; border: 1px solid #e5e7eb; border-radius: 14px;
  padding: 18px 22px; box-shadow: 0 1px 3px rgba(0,0,0,.04);
}
.kpi-icon { font-size: 28px; flex: none; }
.kpi-num {
  font-size: 24px; font-weight: 800; color: #111827;
  font-variant-numeric: tabular-nums; line-height: 1.2;
}
.kpi-label { font-size: 12px; color: #6b7280; margin-top: 2px; }

.content-row {
  display: grid; grid-template-columns: 320px 1fr; gap: 16px;
  align-items: start;
}
@media (max-width: 1100px) { .content-row { grid-template-columns: 1fr; } }

.create-card { position: sticky; top: 80px; }

.src-pill {
  display: inline-block; padding: 2px 10px; border-radius: 6px;
  font-size: 11px; font-weight: 600;
}
.src-pill.auto { background: #dcfce7; color: #15803d; }
.src-pill.manual { background: #dbeafe; color: #1d4ed8; }

.table-note { color: #6b7280; font-size: 13px; }
.table-time { color: #374151; font-size: 13px; font-variant-numeric: tabular-nums; }
.table-num { font-weight: 600; font-variant-numeric: tabular-nums; }
</style>
