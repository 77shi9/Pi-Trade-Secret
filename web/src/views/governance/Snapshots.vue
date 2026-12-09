<template>
  <div>
    <PageHeader title="快照管理" subtitle="创建、重命名、删除快照；快照是变化对比与审计留痕的基础" />
    <el-card>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <el-input v-model="newName" placeholder="新快照名称（默认本地时间）" style="width:240px" />
        <el-input v-model="newNotes" placeholder="备注（可选）" style="width:280px" />
        <el-button type="primary" :loading="creating" @click="createNow">立即创建快照</el-button>
        <span class="dim">快照记录当前底账状态（最近一次扫描），用于前后对比与审计留痕</span>
      </div>
    </el-card>

    <el-card style="margin-top:12px">
      <template #header>
        <div style="display:flex;justify-content:space-between;align-items:center">
          <span>全部快照（{{ snapshots.length }}）</span>
          <el-button size="small" @click="load">刷新</el-button>
        </div>
      </template>
      <el-table :data="snapshots" size="small" stripe border>
        <el-table-column prop="snapshot_id" label="#" width="60" />
        <el-table-column label="名称" min-width="200">
          <template #default="{row}">
            <span v-if="editing !== row.snapshot_id">{{ row.name || '（未命名）' }}</span>
            <el-input v-else v-model="editName" size="small" />
          </template>
        </el-table-column>
        <el-table-column label="备注" min-width="220">
          <template #default="{row}">
            <span v-if="editing !== row.snapshot_id" class="dim">{{ row.notes || '—' }}</span>
            <el-input v-else v-model="editNotes" size="small" />
          </template>
        </el-table-column>
        <el-table-column label="时间" width="160">
          <template #default="{row}">{{ fmt(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="来源" width="110">
          <template #default="{row}">
            <el-tag size="small" :type="row.trigger.startsWith('auto') ? 'success' : 'info'">
              {{ row.trigger.startsWith('auto') ? '自动' : row.trigger.split(':')[0] }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="row_count" label="行数" width="80" />
        <el-table-column prop="source_run_id" label="来源扫描" min-width="180" class="mono" />
        <el-table-column label="操作" width="200" fixed="right">
          <template #default="{row}">
            <template v-if="editing === row.snapshot_id">
              <el-button size="small" type="primary" link @click="saveEdit(row)">保存</el-button>
              <el-button size="small" link @click="editing = null">取消</el-button>
            </template>
            <template v-else>
              <el-button size="small" link type="primary" @click="startEdit(row)">重命名</el-button>
              <el-button size="small" link type="primary" @click="$emit('diff-with', row.snapshot_id)">对比</el-button>
              <el-popconfirm title="删除此快照？（至少保留一个）" @confirm="remove(row)">
                <template #reference>
                  <el-button size="small" link type="danger" :disabled="snapshots.length <= 1">删除</el-button>
                </template>
              </el-popconfirm>
            </template>
          </template>
        </el-table-column>
      </el-table>
    </el-card>
  </div>
</template>

<script setup>
import { onSiteChanged } from '@/siteState'
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api, fmt } from '@/api/governance'
import PageHeader from '@/components/governance/PageHeader.vue'

defineEmits(['diff-with'])

const snapshots = ref([])
const newName = ref('')
const newNotes = ref('')
const creating = ref(false)
const editing = ref(null)
const editName = ref('')
const editNotes = ref('')

async function load() {
  try { snapshots.value = (await api('/api/snapshots')).snapshots.reverse() }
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

onMounted(load)

// 站点切换时重新加载
onSiteChanged(() => { if (typeof load === 'function') load() })
</script>

<style scoped>
.dim { color: #6b7280; font-size: 12px; }
</style>
