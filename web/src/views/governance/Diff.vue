<template>
  <div class="page-view">
    <PageHeader title="变化对比" subtitle="任意两个快照之间的权限增删改（可按成员邮箱筛选）" />

    <el-card shadow="never" class="gov-card">
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <span class="dim" style="font-weight:600">快照 A</span>
        <el-select v-model="a" placeholder="较早快照" style="width:210px">
          <el-option
            v-for="s in snapshots"
            :key="s.snapshot_id"
            :label="`#${s.snapshot_id} ${s.name || fmt(s.created_at)}`"
            :value="s.snapshot_id"
          />
        </el-select>
        <RiArrowRightLine class="inline-icon" style="color:var(--text-tertiary)" />
        <span class="dim" style="font-weight:600">快照 B</span>
        <el-select v-model="b" placeholder="较近快照" style="width:210px">
          <el-option
            v-for="s in snapshots"
            :key="s.snapshot_id"
            :label="`#${s.snapshot_id} ${s.name || fmt(s.created_at)}`"
            :value="s.snapshot_id"
          />
        </el-select>
        <el-input v-model="email" placeholder="按邮箱筛选（可选）" style="width:230px" clearable>
          <template #prefix>
            <RiSearchLine class="inline-icon" style="color:var(--text-tertiary)" />
          </template>
        </el-input>
        <el-button type="primary" :loading="loading" @click="run">
          <RiGitBranchLine class="btn-icon" />
          开始对比
        </el-button>
      </div>
    </el-card>

    <template v-if="result">
      <div class="kpi-row" style="margin-top:16px">
        <div class="kpi-card danger">
          <div class="kpi-icon-badge danger"><RiIndeterminateCircleLine /></div>
          <div class="kpi-body">
            <div class="kpi-num">{{ result.summary.removed }}</div>
            <div class="kpi-label">移除权限</div>
          </div>
        </div>
        <div class="kpi-card teal">
          <div class="kpi-icon-badge teal"><RiAddCircleLine /></div>
          <div class="kpi-body">
            <div class="kpi-num">{{ result.summary.added }}</div>
            <div class="kpi-label">新增权限</div>
          </div>
        </div>
        <div class="kpi-card warn">
          <div class="kpi-icon-badge warn"><RiExchangeLine /></div>
          <div class="kpi-body">
            <div class="kpi-num">{{ result.summary.changed }}</div>
            <div class="kpi-label">角色变更</div>
          </div>
        </div>
      </div>

      <el-card shadow="never" class="gov-card" style="margin-top:16px">
        <template #header>
          <div class="card-header-bar">
            <span class="card-title">
              <RiIndeterminateCircleLine class="card-title-icon" style="color:var(--gov-danger)" />
              移除（{{ result.removed.length }}）
            </span>
          </div>
        </template>
        <el-table :data="result.removed" size="small" stripe>
          <el-table-column label="类型" width="140">
            <template #default="{ row }">{{ row.grant_kind }}</template>
          </el-table-column>
          <el-table-column label="位置" min-width="200">
            <template #default="{ row }"><PathText :path="row.object_path" /></template>
          </el-table-column>
          <el-table-column label="成员" min-width="200">
            <template #default="{ row }">{{ row.principal_email || row.principal_key }}</template>
          </el-table-column>
          <el-table-column prop="roles" label="角色" width="120" />
        </el-table>
        <el-empty v-if="!result.removed.length" description="无移除项" :image-size="40" />
      </el-card>

      <el-card shadow="never" class="gov-card" style="margin-top:16px">
        <template #header>
          <div class="card-header-bar">
            <span class="card-title">
              <RiAddCircleLine class="card-title-icon" style="color:var(--gov-accent)" />
              新增（{{ result.added.length }}）
            </span>
          </div>
        </template>
        <el-table :data="result.added" size="small" stripe>
          <el-table-column label="类型" width="140">
            <template #default="{ row }">{{ row.grant_kind }}</template>
          </el-table-column>
          <el-table-column label="位置" min-width="200">
            <template #default="{ row }"><PathText :path="row.object_path" /></template>
          </el-table-column>
          <el-table-column label="成员" min-width="200">
            <template #default="{ row }">{{ row.principal_email || row.principal_key }}</template>
          </el-table-column>
          <el-table-column prop="roles" label="角色" width="120" />
        </el-table>
        <el-empty v-if="!result.added.length" description="无新增项" :image-size="40" />
      </el-card>

      <el-card shadow="never" class="gov-card" style="margin-top:16px">
        <template #header>
          <div class="card-header-bar">
            <span class="card-title">
              <RiExchangeLine class="card-title-icon" style="color:var(--gov-warning)" />
              角色变更（{{ result.changed.length }}）
            </span>
          </div>
        </template>
        <el-table :data="result.changed" size="small" stripe>
          <el-table-column label="类型" width="140">
            <template #default="{ row }">{{ row.before.grant_kind }}</template>
          </el-table-column>
          <el-table-column label="位置" min-width="200">
            <template #default="{ row }"><PathText :path="row.before.object_path" /></template>
          </el-table-column>
          <el-table-column label="成员" min-width="200">
            <template #default="{ row }">{{ row.before.principal_key }}</template>
          </el-table-column>
          <el-table-column label="前 → 后" min-width="160">
            <template #default="{ row }">{{ row.before.roles }} → {{ row.after.roles }}</template>
          </el-table-column>
        </el-table>
        <el-empty v-if="!result.changed.length" description="无角色变更" :image-size="40" />
      </el-card>
    </template>

    <el-card v-else shadow="never" class="gov-card" style="margin-top:16px">
      <el-empty
        :description="snapshots.length < 2 ? '至少需要 2 个快照才能对比变化，请先在「仪表盘」完成扫描或创建快照' : '请选择两个快照并点击「开始对比」'"
        :image-size="56"
      />
    </el-card>
  </div>
</template>

<script setup>
import { onSiteChanged } from '@/siteState'
import { onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api, fmt } from '@/api/governance'
import PageHeader from '@/components/governance/PageHeader.vue'
import PathText from '@/components/governance/PathText.vue'

import RiArrowRightLine from '~icons/ri/arrow-right-line'
import RiSearchLine from '~icons/ri/search-line'
import RiGitBranchLine from '~icons/ri/git-branch-line'
import RiIndeterminateCircleLine from '~icons/ri/indeterminate-circle-line'
import RiAddCircleLine from '~icons/ri/add-circle-line'
import RiExchangeLine from '~icons/ri/exchange-line'

const route = useRoute()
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

const unsubSite = onSiteChanged(async () => {
  try { snapshots.value = (await api('/api/snapshots')).snapshots }
  catch (e) { ElMessage.error(String(e)) }
})
onUnmounted(() => { unsubSite?.() })
</script>
