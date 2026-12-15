<template>
  <div class="page">
    <PageHeader title="变化对比" subtitle="任意两个快照之间的权限增删改（可按成员筛选）" />
    <el-card>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <span>快照 A</span>
        <el-select v-model="a" placeholder="较早" style="width:200px">
          <el-option v-for="s in snapshots" :key="s.snapshot_id" :label="`#${s.snapshot_id} ${s.name || fmt(s.created_at)}`" :value="s.snapshot_id" />
        </el-select>
        <span>→</span>
        <span>快照 B</span>
        <el-select v-model="b" placeholder="较近" style="width:200px">
          <el-option v-for="s in snapshots" :key="s.snapshot_id" :label="`#${s.snapshot_id} ${s.name || fmt(s.created_at)}`" :value="s.snapshot_id" />
        </el-select>
        <el-input v-model="email" placeholder="按邮箱筛选（可选）" style="width:240px" clearable />
        <el-button type="primary" :loading="loading" @click="run">对比</el-button>
      </div>
    </el-card>

    <template v-if="result">
      <el-row :gutter="12" style="margin-top:12px">
        <el-col :span="8"><el-card><div class="stat-card"><div class="num" style="color:#b91c1c">{{ result.summary.removed }}</div><div class="label">移除</div></div></el-card></el-col>
        <el-col :span="8"><el-card><div class="stat-card"><div class="num" style="color:#15803d">{{ result.summary.added }}</div><div class="label">新增</div></div></el-card></el-col>
        <el-col :span="8"><el-card><div class="stat-card"><div class="num" style="color:#b45309">{{ result.summary.changed }}</div><div class="label">变化</div></div></el-card></el-col>
      </el-row>

      <el-table :data="result.removed" size="small" stripe border style="margin-top:12px">
        <el-table-column label="🔴 移除" min-width="120"><template #default="{row}">{{ row.grant_kind }}</template></el-table-column>
        <el-table-column label="位置" min-width="170"><template #default="{row}"><PathText :path="row.object_path" /></template></el-table-column>
        <el-table-column prop="principal_email" label="成员" min-width="200">
          <template #default="{row}">{{ row.principal_email || row.principal_key }}</template>
        </el-table-column>
        <el-table-column prop="roles" label="角色" width="110" />
      </el-table>
      <el-table :data="result.added" size="small" stripe border style="margin-top:12px">
        <el-table-column label="🟢 新增" min-width="120"><template #default="{row}">{{ row.grant_kind }}</template></el-table-column>
        <el-table-column label="位置" min-width="170"><template #default="{row}"><PathText :path="row.object_path" /></template></el-table-column>
        <el-table-column prop="principal_email" label="成员" min-width="200">
          <template #default="{row}">{{ row.principal_email || row.principal_key }}</template>
        </el-table-column>
        <el-table-column prop="roles" label="角色" width="110" />
      </el-table>
      <el-table :data="result.changed" size="small" stripe border style="margin-top:12px">
        <el-table-column label="🟡 变化" min-width="120"><template #default="{row}">{{ row.before.grant_kind }}</template></el-table-column>
        <el-table-column label="位置" min-width="170"><template #default="{row}"><PathText :path="row.before.object_path" /></template></el-table-column>
        <el-table-column label="成员" min-width="200"><template #default="{row}">{{ row.before.principal_key }}</template></el-table-column>
        <el-table-column label="前 → 后" min-width="160">
          <template #default="{row}">{{ row.before.roles }} → {{ row.after.roles }}</template>
        </el-table-column>
      </el-table>
    </template>
  </div>
</template>

<script setup>
import { onSiteChanged } from '@/siteState'
import { onMounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api, fmt } from '@/api/governance'
import PageHeader from '@/components/governance/PageHeader.vue'
import PathText from '@/components/governance/PathText.vue'

import { useRoute, useRouter } from 'vue-router'
const route = useRoute()
const router = useRouter()
const snapshots = ref([])
const a = ref(null)
const b = ref(null)
const email = ref('')
const result = ref(null)
const loading = ref(false)

onMounted(async () => {
  try { snapshots.value = (await api('/api/snapshots')).snapshots }
  catch (e) { ElMessage.error(String(e)); return }
  const presetB = Number(route.query.b) || null
  if (presetB) {
    const idx = snapshots.value.findIndex(s => s.snapshot_id === presetB)
    b.value = presetB
    a.value = idx > 0 ? snapshots.value[idx - 1].snapshot_id : snapshots.value[0]?.snapshot_id
    if (a.value && a.value !== b.value) await run()
  } else if (snapshots.value.length >= 2) {
    a.value = snapshots.value[snapshots.value.length - 2].snapshot_id
    b.value = snapshots.value[snapshots.value.length - 1].snapshot_id
    await run()
  }
})

async function run() {
  if (!a.value || !b.value) { ElMessage.warning('需要至少两个快照'); return }
  loading.value = true
  try {
    const q = new URLSearchParams({ a: a.value, b: b.value })
    if (email.value) q.set('email', email.value)
    result.value = await api(`/api/snapshots/diff?${q}`)
  } finally { loading.value = false }
}

// 站点切换时刷新快照列表
onSiteChanged(async () => {
  try { snapshots.value = (await api('/api/snapshots')).snapshots }
  catch (e) { ElMessage.error(String(e)) }
})
</script>
