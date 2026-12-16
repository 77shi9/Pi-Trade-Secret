<template>
  <div class="page">
    <PageHeader title="组成员" subtitle="全部站点组及其成员明细。系统组（SharingLinks.*/Limited Access*）自动截断显示，悬停看完整名，点击复制。" />
    <el-card>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <el-input v-model="keyword" placeholder="搜索组名 / 成员邮箱 / 姓名" style="max-width:320px" clearable />
        <el-select v-model="typeFilter" size="default" style="width:150px" placeholder="全部组">
          <el-option label="全部组" value="all" />
          <el-option label="常规组" value="normal" />
          <el-option label="系统组" value="system" />
          <el-option label="空组" value="empty" />
        </el-select>
        <el-tag type="info">共 {{ filtered.length }} 组 / {{ totalMembers }} 成员</el-tag>
        <el-button size="small" :loading="loading" @click="load">刷新</el-button>
      </div>
    </el-card>

    <el-table :data="filtered" size="small" stripe border style="margin-top:12px"
              row-key="group_id">
      <el-table-column type="expand">
        <template #default="{row}">
          <div style="padding:8px 24px" v-if="row.members.length">
            <el-table :data="row.members" size="small" border>
              <el-table-column prop="email" label="邮箱" min-width="220" />
              <el-table-column prop="name" label="姓名" min-width="140" />
              <el-table-column prop="login" label="登录名" min-width="220" class="mono" />
              <el-table-column prop="type" label="类型" width="110" />
            </el-table>
          </div>
          <el-empty v-else description="无成员记录" :image-size="30" />
        </template>
      </el-table-column>
      <el-table-column prop="group_id" label="ID" width="70" />
      <el-table-column label="组名" min-width="280">
        <template #default="{row}">
          <el-tooltip v-if="isSystem(row)" placement="top" effect="light">
            <template #content>
              {{ row.group_name }}<br/>点击组名复制完整名称
            </template>
            <span class="mono sys-name" @click="copyName(row)">{{ shortName(row.group_name) }} ⧉</span>
          </el-tooltip>
          <template v-else>
            {{ row.group_name }}
            <el-tag v-if="row.is_system" size="small" type="info" style="margin-left:6px">系统组</el-tag>
          </template>
        </template>
      </el-table-column>
      <el-table-column label="类型" width="100" align="center">
        <template #default="{row}">
          <el-tag size="small" :type="isSystem(row) ? 'info' : 'success'">
            {{ isSystem(row) ? '系统组' : '常规组' }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="member_count" label="成员数" width="90" />
      <el-table-column label="关联链接" min-width="150">
        <template #default="{row}">
          <el-link v-if="row.link_url" type="primary" :href="row.link_url" target="_blank">
            🔗 {{ row.link_scope === 'anonymous' ? '任何人' : row.link_scope === 'organization' ? '全组织' : '指定人' }}链接 ↗
          </el-link>
          <span v-else-if="isSystem(row)" class="dim">—</span>
          <span v-else>—</span>
        </template>
      </el-table-column>
    </el-table>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { selectedSite, siteParam, onSiteChanged } from '@/siteState'
import { ElMessage } from 'element-plus'
import { api } from '@/api/governance'
import PageHeader from '@/components/governance/PageHeader.vue'

const groups = ref([])
const keyword = ref('')
const typeFilter = ref('all')
const totalMembers = ref(0)
const loading = ref(false)

function isSystem(row) { return !!row.is_system }

/** SharingLinks.<guid>.<scope>.<guid> -> SharingLinks.cb3d4348-66a2（前两段） */
function shortName(name) {
  const parts = String(name || '').split('.')
  if (name.startsWith('SharingLinks.') && parts.length >= 2) {
    const head = parts[1].split('-').slice(0, 2).join('-')
    return `${parts[0]}.${head}`
  }
  if (name.startsWith('Limited Access')) return 'Limited Access'
  return name
}

async function copyName(row) {
  try {
    await navigator.clipboard.writeText(row.group_name)
    ElMessage.success('已复制完整组名')
  } catch { ElMessage.error('复制失败') }
}

async function load() {
  loading.value = true
  try {
    const q = new URLSearchParams(siteParam())
    const data = await api(`/api/groups${q.toString() ? '?' + q : ''}`)
    groups.value = data.groups
    totalMembers.value = data.total_members
  } catch (e) { ElMessage.error(String(e)) }
  finally { loading.value = false }
}
onMounted(load)
watch(selectedSite, load)

const filtered = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  let list = groups.value
  if (typeFilter.value === 'system') list = list.filter(g => g.is_system)
  if (typeFilter.value === 'normal') list = list.filter(g => !g.is_system)
  if (typeFilter.value === 'empty') list = list.filter(g => !g.member_count)
  if (!q) return list
  return list.filter(g => {
    const haystacks = [g.group_name.toLowerCase(),
      ...g.members.map(m => `${(m.email || '')} ${(m.name || '')}`.toLowerCase())]
    return haystacks.some(h => h.includes(q))
  })
})

// 站点切换时重新加载
onSiteChanged(() => { if (typeof load === 'function') load() })
</script>

<style scoped>
.sys-name { cursor: pointer; font-size: 12px; }
.sys-name:hover { text-decoration: underline; }
</style>
