<template>
  <div class="page">
    <PageHeader title="成员权限查询" subtitle="输入邮箱，查看其直接授权、所属组、共享链接与通过组的访问" />
    <el-card>
      <div style="display:flex;gap:10px">
        <el-input v-model="email" placeholder="输入成员邮箱，如 yong.hu@danfoss.com"
                  style="max-width:420px" @keyup.enter="search" clearable />
        <el-button type="primary" :loading="loading" @click="search">查询</el-button>
      </div>
    </el-card>

    <template v-if="report">
      <div class="section-title">直接授权（单独文件 / 文件夹权限）</div>
      <el-table :data="report.direct_grants" size="small" stripe border>
        <el-table-column label="类型" width="90">
          <template #default="{row}"><el-tag size="small">{{ row.scope_type }}</el-tag></template>
        </el-table-column>
        <el-table-column prop="root_path" label="位置" min-width="360" class="mono" />
        <el-table-column label="角色" width="120">
          <template #default="{row}"><el-tag size="small" :type="roleTagType(row.roles)">{{ row.roles }}</el-tag></template>
        </el-table-column>
      </el-table>

      <div class="section-title">所属站点组</div>
      <el-table :data="report.site_group_memberships" size="small" stripe border>
        <el-table-column prop="group_name" label="组" min-width="300" />
        <el-table-column prop="group_id" label="组 ID" width="90" />
        <el-table-column label="备注" width="120">
          <template #default="{row}">
            <el-tag v-if="row.is_system" size="small" type="info">系统组</el-tag>
            <el-tag v-else size="small" type="warning">可移除</el-tag>
          </template>
        </el-table-column>
      </el-table>

      <div class="section-title">共享链接</div>
      <el-empty v-if="!report.sharing_links.length" description="无" :image-size="40" />
      <el-table v-else :data="report.sharing_links" size="small" stripe border>
        <el-table-column label="位置" min-width="320"><template #default="{row}">{{ row.root_path }}</template></el-table-column>
        <el-table-column label="类型" width="140">
          <template #default="{row}">{{ row.link_type }} / {{ row.link_scope }}</template>
        </el-table-column>
        <el-table-column label="身份" width="160">
          <template #default="{row}">
            <el-tag v-if="row.is_recipient" size="small" :type="row.multi_recipient ? 'warning' : 'danger'">
              收件人{{ row.multi_recipient ? '(多人)' : '(唯一)' }}
            </el-tag>
            <el-tag v-if="row.is_owner" size="small">创建者</el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="web_url" label="链接" min-width="200" class="mono" />
      </el-table>

      <div class="section-title">通过组获得的访问</div>
      <el-table :data="report.via_group_access" size="small" stripe border>
        <el-table-column prop="group_name" label="组" min-width="200" />
        <el-table-column prop="roles" label="角色" width="110" />
        <el-table-column prop="root_path" label="作用域" min-width="300" />
        <el-table-column prop="inheriting_count" label="覆盖对象数" width="110" />
      </el-table>

      <div class="section-title">清除方案预览（只读，不执行）</div>
      <el-button size="small" type="warning" :loading="planning" @click="makePlan">
        生成清除方案
      </el-button>
      <el-table v-if="plan" :data="plan.operations" size="small" stripe border style="margin-top:8px">
        <el-table-column label="#" width="50"><template #default="{$index}">{{ $index + 1 }}</template></el-table-column>
        <el-table-column prop="op" label="操作" min-width="220" />
        <el-table-column label="方式" width="80"><template #default="{row}">{{ row.method || '—' }}</template></el-table-column>
        <el-table-column label="目标" min-width="280">
          <template #default="{row}">{{ row.path || row.group || row.link || '' }}</template>
        </el-table-column>
        <el-table-column label="说明" min-width="180">
          <template #default="{row}">{{ row.note || row.roles || '' }}</template>
        </el-table-column>
      </el-table>
    </template>
  </div>
</template>

<script setup>
import { ref, watch } from 'vue'
import { selectedSite, siteParam } from '../siteState'
import { ElMessage } from 'element-plus'
import { api, roleTagType } from '../api'
import PageHeader from './PageHeader.vue'

const props = defineProps({ initialEmail: { type: String, default: '' } })
const email = ref('')
const report = ref(null)
const plan = ref(null)
const loading = ref(false)
const planning = ref(false)

watch(() => props.initialEmail, (v) => {
  if (v) { email.value = v; search() }
}, { immediate: true })

// re-run the current query when the global site selection changes
watch(selectedSite, () => { if (email.value) search() })

async function search() {
  if (!email.value) return
  loading.value = true
  plan.value = null
  try {
    const q = new URLSearchParams(siteParam())
    const qs = q.toString() ? `?${q}` : ''
    report.value = await api(`/api/members/${encodeURIComponent(email.value)}/grants${qs}`)
  } catch (e) { ElMessage.error(String(e)) }
  finally { loading.value = false }
}

async function makePlan() {
  planning.value = true
  try { plan.value = await api('/api/plans', { method: 'POST', body: JSON.stringify({ email: email.value }) }) }
  finally { planning.value = false }
}
</script>
