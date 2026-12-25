<template>
  <div class="page-view">
    <PageHeader
      title="组成员"
      subtitle="全部站点组及其成员明细；系统组（SharingLinks.*/Limited Access*）自动截断显示，点击可复制完整名称"
    >
      <el-button :loading="loading" @click="load">
        <RiRefreshLine class="btn-icon" />
        刷新
      </el-button>
    </PageHeader>

    <el-card shadow="never" class="gov-card">
      <template #header>
        <div class="card-header-bar">
          <span class="card-title">
            <RiGroupLine class="card-title-icon" />
            站点组清单
            <span class="dim" style="font-weight:500;font-size:13px">
              共 {{ filtered.length }} 组 / {{ totalMembers }} 成员
            </span>
          </span>
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
            <el-input
              v-model="keyword"
              placeholder="搜索组名 / 成员邮箱 / 姓名"
              style="width:280px"
              clearable
            >
              <template #prefix>
                <RiSearchLine class="inline-icon" style="color:var(--text-tertiary)" />
              </template>
            </el-input>
            <el-select v-model="typeFilter" style="width:140px" placeholder="全部组">
              <el-option label="全部组" value="all" />
              <el-option label="常规组" value="normal" />
              <el-option label="系统组" value="system" />
              <el-option label="空组" value="empty" />
            </el-select>
          </div>
        </div>
      </template>

      <el-table :data="filtered" size="default" stripe row-key="group_id" v-loading="loading">
        <el-table-column type="expand">
          <template #default="{ row }">
            <div style="padding:10px 24px;background:#f8fafc" v-if="row.members.length">
              <el-table :data="row.members" size="small" border>
                <el-table-column prop="email" label="邮箱" min-width="220" />
                <el-table-column prop="name" label="姓名" min-width="140" />
                <el-table-column prop="login" label="登录名" min-width="220">
                  <template #default="{ row: m }"><span class="mono">{{ m.login || '—' }}</span></template>
                </el-table-column>
                <el-table-column prop="type" label="类型" width="110" />
              </el-table>
            </div>
            <el-empty v-else description="无成员记录" :image-size="36" />
          </template>
        </el-table-column>
        <el-table-column prop="group_id" label="ID" width="74" />
        <el-table-column label="组名" min-width="280">
          <template #default="{ row }">
            <el-tooltip v-if="isSystem(row)" placement="top" effect="light">
              <template #content>
                {{ row.group_name }}<br />点击组名复制完整名称
              </template>
              <span class="mono sys-name" @click="copyName(row)">
                {{ shortName(row.group_name) }}
                <RiFileCopyLine class="inline-icon" style="margin-left:4px;color:var(--text-tertiary)" />
              </span>
            </el-tooltip>
            <span v-else style="font-weight:600;color:var(--text-primary)">{{ row.group_name }}</span>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="100" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="isSystem(row) ? 'info' : 'success'">
              {{ isSystem(row) ? '系统组' : '常规组' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="member_count" label="成员数" width="90" align="right" />
        <el-table-column label="关联链接" min-width="160">
          <template #default="{ row }">
            <el-link v-if="row.link_url" type="primary" :href="row.link_url" target="_blank">
              <RiLink class="inline-icon" style="margin-right:4px" />
              {{ row.link_scope === 'anonymous' ? '任何人' : row.link_scope === 'organization' ? '全组织' : '指定人' }}链接 ↗
            </el-link>
            <span v-else class="dim">—</span>
          </template>
        </el-table-column>
      </el-table>

      <el-empty v-if="!loading && !filtered.length" description="暂无匹配的站点组" :image-size="56" />
    </el-card>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { siteParam, onSiteChanged } from '@/siteState'
import { ElMessage } from 'element-plus'
import { api } from '@/api/governance'
import PageHeader from '@/components/governance/PageHeader.vue'

import RiRefreshLine from '~icons/ri/refresh-line'
import RiGroupLine from '~icons/ri/group-line'
import RiSearchLine from '~icons/ri/search-line'
import RiFileCopyLine from '~icons/ri/file-copy-line'
import RiLink from '~icons/ri/link'

const groups = ref([])
const keyword = ref('')
const typeFilter = ref('all')
const totalMembers = ref(0)
const loading = ref(false)

function isSystem(row) { return !!row.is_system }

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

const filtered = computed(() => {
  const q = keyword.value.trim().toLowerCase()
  let list = groups.value
  if (typeFilter.value === 'system') list = list.filter(g => g.is_system)
  if (typeFilter.value === 'normal') list = list.filter(g => !g.is_system)
  if (typeFilter.value === 'empty') list = list.filter(g => !g.member_count)
  if (!q) return list
  return list.filter(g => {
    const haystacks = [
      g.group_name.toLowerCase(),
      ...g.members.map(m => `${(m.email || '')} ${(m.name || '')}`.toLowerCase()),
    ]
    return haystacks.some(h => h.includes(q))
  })
})

let unsubSite = null
onMounted(() => {
  unsubSite = onSiteChanged(load)
  load()
})
onUnmounted(() => { unsubSite?.() })
</script>

<style scoped>
.sys-name {
  display: inline-flex;
  align-items: center;
  cursor: pointer;
  font-size: 12px;
  color: var(--text-secondary);
}
.sys-name:hover {
  color: var(--gov-primary);
  text-decoration: underline;
}
</style>
