<template>
  <div class="page-view">
    <PageHeader
      title="成员权限查询"
      subtitle="输入成员邮箱，查看其直接授权、所属站点组、共享链接与通过组获得的访问"
    />

    <el-card shadow="never" class="gov-card">
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <el-input
          v-model="email"
          placeholder="输入成员邮箱，如 alice@company.com"
          style="max-width:420px;flex:1"
          @keyup.enter="search"
          clearable
        >
          <template #prefix>
            <RiUserSearchLine class="inline-icon" style="color:var(--text-tertiary)" />
          </template>
        </el-input>
        <el-button type="primary" :loading="loading" @click="search">
          <RiSearchLine class="btn-icon" />
          查询
        </el-button>
      </div>
    </el-card>

    <template v-if="report">
      <div class="kpi-grid-4" style="margin-top:16px">
        <div class="kpi-card" :class="report.direct_grants?.length ? 'danger' : ''">
          <div class="kpi-icon-badge" :class="report.direct_grants?.length ? 'danger' : 'neutral'">
            <RiShieldKeyholeLine />
          </div>
          <div class="kpi-body">
            <div class="kpi-num">{{ report.direct_grants?.length || 0 }}</div>
            <div class="kpi-label">直接授权</div>
          </div>
        </div>
        <div class="kpi-card">
          <div class="kpi-icon-badge info"><RiGroupLine /></div>
          <div class="kpi-body">
            <div class="kpi-num">{{ report.site_group_memberships?.length || 0 }}</div>
            <div class="kpi-label">所属站点组</div>
          </div>
        </div>
        <div class="kpi-card" :class="report.sharing_links?.length ? 'warn' : ''">
          <div class="kpi-icon-badge" :class="report.sharing_links?.length ? 'warn' : 'neutral'">
            <RiLink />
          </div>
          <div class="kpi-body">
            <div class="kpi-num">{{ report.sharing_links?.length || 0 }}</div>
            <div class="kpi-label">共享链接</div>
          </div>
        </div>
        <div class="kpi-card teal">
          <div class="kpi-icon-badge teal"><RiFolderShield2Line /></div>
          <div class="kpi-body">
            <div class="kpi-num">{{ report.via_group_access?.length || 0 }}</div>
            <div class="kpi-label">通过组访问作用域</div>
          </div>
        </div>
      </div>

      <el-card shadow="never" class="gov-card" style="margin-top:16px">
        <template #header>
          <span class="card-title">
            <RiShieldKeyholeLine class="card-title-icon" />
            直接授权（单独文件 / 文件夹权限）
          </span>
        </template>
        <el-table :data="report.direct_grants" size="small" stripe>
          <el-table-column label="类型" width="96" align="center">
            <template #default="{ row }"><el-tag size="small">{{ row.scope_type }}</el-tag></template>
          </el-table-column>
          <el-table-column label="位置" min-width="200">
            <template #default="{ row }"><PathText :path="row.root_path" /></template>
          </el-table-column>
          <el-table-column label="角色" width="130">
            <template #default="{ row }"><RoleTag :role="row.roles" /></template>
          </el-table-column>
        </el-table>
        <el-empty v-if="!report.direct_grants?.length" description="无直接授权" :image-size="40" />
      </el-card>

      <el-card shadow="never" class="gov-card" style="margin-top:16px">
        <template #header>
          <span class="card-title">
            <RiGroupLine class="card-title-icon" />
            所属站点组
          </span>
        </template>
        <el-table :data="report.site_group_memberships" size="small" stripe>
          <el-table-column prop="group_name" label="组" min-width="300" />
          <el-table-column prop="group_id" label="组 ID" width="90" />
          <el-table-column label="备注" width="120" align="center">
            <template #default="{ row }">
              <span v-if="row.is_system" class="tag sys">系统组</span>
              <span v-else class="tag edit">可移除</span>
            </template>
          </el-table-column>
        </el-table>
        <el-empty v-if="!report.site_group_memberships?.length" description="未加入任何站点组" :image-size="40" />
      </el-card>

      <el-card shadow="never" class="gov-card" style="margin-top:16px">
        <template #header>
          <span class="card-title">
            <RiLink class="card-title-icon" />
            共享链接
          </span>
        </template>
        <el-empty v-if="!report.sharing_links.length" description="无相关共享链接" :image-size="40" />
        <el-table v-else :data="report.sharing_links" size="small" stripe>
          <el-table-column label="位置" min-width="190">
            <template #default="{ row }"><PathText :path="row.root_path" /></template>
          </el-table-column>
          <el-table-column label="类型" width="140">
            <template #default="{ row }">{{ row.link_type }} / {{ row.link_scope }}</template>
          </el-table-column>
          <el-table-column label="身份" width="170">
            <template #default="{ row }">
              <span class="tag" :class="row.multi_recipient ? 'edit' : 'full'">
                收件人{{ row.multi_recipient ? '(多人)' : '(唯一)' }}
              </span>
              <span v-if="row.is_owner" class="tag none" style="margin-left:4px">创建者</span>
            </template>
          </el-table-column>
          <el-table-column label="链接" min-width="200">
            <template #default="{ row }">
              <span class="mono" style="word-break:break-all">{{ row.web_url || '—' }}</span>
            </template>
          </el-table-column>
        </el-table>
      </el-card>

      <el-card shadow="never" class="gov-card" style="margin-top:16px">
        <template #header>
          <span class="card-title">
            <RiFolderShield2Line class="card-title-icon" />
            通过组获得的访问
          </span>
        </template>
        <el-table :data="report.via_group_access" size="small" stripe>
          <el-table-column prop="group_name" label="组" min-width="200" />
          <el-table-column prop="roles" label="角色" width="120" />
          <el-table-column label="作用域" min-width="190">
            <template #default="{ row }"><PathText :path="row.root_path" /></template>
          </el-table-column>
          <el-table-column prop="inheriting_count" label="覆盖对象数" width="110" align="right" />
        </el-table>
        <el-empty v-if="!report.via_group_access?.length" description="无通过组获得的访问" :image-size="40" />
      </el-card>

      <el-card shadow="never" class="gov-card" style="margin-top:16px">
        <template #header>
          <div class="card-header-bar">
            <span class="card-title">
              <RiFileList2Line class="card-title-icon" />
              清除方案预览（只读，不执行）
            </span>
            <el-button size="small" type="warning" :loading="planning" @click="makePlan">
              <RiMagicLine class="btn-icon" />
              生成清除方案
            </el-button>
          </div>
        </template>
        <el-table v-if="plan" :data="plan.operations" size="small" stripe>
          <el-table-column label="#" width="50">
            <template #default="{ $index }">{{ $index + 1 }}</template>
          </el-table-column>
          <el-table-column prop="op" label="操作" min-width="210" />
          <el-table-column label="方式" width="84" align="center">
            <template #default="{ row }"><span class="mono">{{ row.method || '—' }}</span></template>
          </el-table-column>
          <el-table-column label="目标" min-width="260">
            <template #default="{ row }">
              <PathText v-if="row.path" :path="row.path" />
              <span v-else>{{ row.group || row.link || '' }}</span>
            </template>
          </el-table-column>
          <el-table-column label="说明" min-width="180">
            <template #default="{ row }">{{ row.note || row.roles || '' }}</template>
          </el-table-column>
        </el-table>
        <el-empty v-else description="点击右上角「生成清除方案」预览离线离职回收步骤" :image-size="44" />
      </el-card>
    </template>

    <el-card v-else shadow="never" class="gov-card" style="margin-top:16px">
      <el-empty description="请输入成员邮箱并点击「查询」查看其完整权限画像" :image-size="56" />
    </el-card>
  </div>
</template>

<script setup>
import { onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { siteParam, onSiteChanged } from '@/siteState'
import { ElMessage } from 'element-plus'
import { api } from '@/api/governance'
import RoleTag from '@/components/governance/RoleTag.vue'
import PageHeader from '@/components/governance/PageHeader.vue'
import PathText from '@/components/governance/PathText.vue'

import RiUserSearchLine from '~icons/ri/user-search-line'
import RiSearchLine from '~icons/ri/search-line'
import RiShieldKeyholeLine from '~icons/ri/shield-keyhole-line'
import RiGroupLine from '~icons/ri/group-line'
import RiLink from '~icons/ri/link'
import RiFolderShield2Line from '~icons/ri/folder-shield-2-line'
import RiFileList2Line from '~icons/ri/file-list-2-line'
import RiMagicLine from '~icons/ri/magic-line'

const route = useRoute()
const email = ref('')
const report = ref(null)
const plan = ref(null)
const loading = ref(false)
const planning = ref(false)

watch(() => route.query.email, (v) => {
  if (v) { email.value = String(v); search() }
}, { immediate: true })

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
  try {
    plan.value = await api('/api/plans', {
      method: 'POST',
      body: JSON.stringify({ email: email.value }),
    })
  } finally { planning.value = false }
}

const unsubSite = onSiteChanged(() => { if (email.value) search() })
onUnmounted(() => { unsubSite?.() })
</script>
