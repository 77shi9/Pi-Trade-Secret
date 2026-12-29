<template>
  <div class="page-view">
    <PageHeader title="成员目录" subtitle="站点全部成员：组关系、直接授权与共享链接汇总">
      <el-button :loading="loading" @click="load">
        <RiRefreshLine class="btn-icon" />
        刷新
      </el-button>
    </PageHeader>

    <el-card shadow="never" class="gov-card">
      <template #header>
        <div class="card-header-bar">
          <span class="card-title">
            <RiTeamLine class="card-title-icon" />
            成员列表
            <span class="dim" style="font-weight:500;font-size:13px">共 {{ filtered.length }} 名成员</span>
          </span>
          <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap">
            <el-input
              v-model="keyword"
              placeholder="搜索邮箱 / 姓名"
              style="width:280px"
              clearable
            >
              <template #prefix>
                <RiSearchLine class="inline-icon" style="color:var(--text-tertiary)" />
              </template>
            </el-input>
            <el-checkbox v-model="onlyException">只看有例外权限的成员</el-checkbox>
          </div>
        </div>
      </template>

      <el-table :data="paged" size="default" stripe v-loading="loading">
        <el-table-column type="expand">
          <template #default="{ row }">
            <div style="padding:10px 24px;background:#f8fafc">
              <div v-if="row.groups.length" class="expand-title">组成员关系</div>
              <div v-if="row.groups.length" style="margin-bottom:8px">
                <el-tag
                  v-for="g in row.groups"
                  :key="g.group_id"
                  size="small"
                  :type="isSystem(g.group_name) ? 'info' : 'warning'"
                  style="margin:0 6px 6px 0"
                >{{ g.group_name }}</el-tag>
              </div>
              <div v-if="row.direct_grants.length" class="expand-title">直接授权</div>
              <div v-for="(g, i) in row.direct_grants" :key="'d'+i" class="mono" style="margin-bottom:4px">
                <PathText :path="g.path" /> — {{ g.roles }}
              </div>
              <div v-if="row.links.length" class="expand-title">共享链接</div>
              <div v-for="(l, i) in row.links" :key="'l'+i" class="mono" style="margin-bottom:4px">
                <PathText :path="l.path" /> — {{ l.link_type }}/{{ l.link_scope }}
              </div>
              <div v-if="row.links_owned" class="dim" style="margin-top:6px;font-size:12px">
                创建过 {{ row.links_owned }} 条链接
              </div>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="邮箱" min-width="230">
          <template #default="{ row }">
            <span style="font-weight:600;color:var(--text-primary)">{{ row.email || row.key }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="name" label="姓名" min-width="130" />
        <el-table-column label="组" width="80" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.group_count - row.system_groups" size="small">
              {{ row.group_count - row.system_groups }}
            </el-tag>
            <span v-else class="dim">0</span>
          </template>
        </el-table-column>
        <el-table-column label="直接授权" width="96" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.direct_grant_count" size="small" type="danger">{{ row.direct_grant_count }}</el-tag>
            <span v-else class="dim">0</span>
          </template>
        </el-table-column>
        <el-table-column label="链接" width="80" align="center">
          <template #default="{ row }">
            <el-tag v-if="row.link_count" size="small" type="warning">{{ row.link_count }}</el-tag>
            <span v-else class="dim">0</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="120" align="right">
          <template #default="{ row }">
            <el-button
              size="small"
              link
              type="primary"
              @click="router.push({ path: '/member', query: { email: row.email } })"
            >
              查询详情
              <RiArrowRightSLine class="inline-icon" />
            </el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-empty v-if="!loading && !filtered.length" description="暂无匹配的成员记录" :image-size="56" />

      <el-pagination
        v-if="filtered.length > 0"
        style="margin-top:16px;justify-content:flex-end"
        layout="total, prev, pager, next, sizes"
        :total="filtered.length"
        v-model:current-page="page"
        v-model:page-size="pageSize"
        :page-sizes="[20, 50, 100, 200]"
      />
    </el-card>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { siteParam, onSiteChanged } from '@/siteState'
import { api } from '@/api/governance'
import PageHeader from '@/components/governance/PageHeader.vue'
import PathText from '@/components/governance/PathText.vue'

import RiRefreshLine from '~icons/ri/refresh-line'
import RiTeamLine from '~icons/ri/team-line'
import RiSearchLine from '~icons/ri/search-line'
import RiArrowRightSLine from '~icons/ri/arrow-right-s-line'

const route = useRoute()
const router = useRouter()

const members = ref([])
const keyword = ref(typeof route.query.q === 'string' ? route.query.q : '')
const onlyException = ref(route.query.exc === '1' || route.query.exc === 'true')
const loading = ref(false)
const page = ref(1)
const pageSize = ref(50)
const isSystem = (name) => name.startsWith('Limited Access') || name.startsWith('SharingLinks.')

watch([keyword, onlyException], ([q, exc]) => {
  page.value = 1
  const nextQuery = { ...route.query }
  if (q && q.trim()) nextQuery.q = q.trim()
  else delete nextQuery.q
  if (exc) nextQuery.exc = '1'
  else delete nextQuery.exc
  router.replace({ query: nextQuery }).catch(() => {})
})

const filtered = computed(() => {
  const tokens = keyword.value.trim().toLowerCase().split(/\s+/).filter(Boolean)
  let list = members.value
  if (onlyException.value) {
    list = list.filter(m => m.direct_grant_count > 0 || m.link_count > 0)
  }
  if (!tokens.length) return list
  return list.filter(m => {
    const hay = `${(m.email || '')} ${(m.name || '')}`.toLowerCase()
    return tokens.every(tk => hay.includes(tk))
  })
})

const paged = computed(() => {
  const start = (page.value - 1) * pageSize.value
  return filtered.value.slice(start, start + pageSize.value)
})

async function load() {
  loading.value = true
  try {
    const q = new URLSearchParams(siteParam())
    const data = await api(`/api/members${q.toString() ? '?' + q : ''}`)
    members.value = data.members
    page.value = 1
  } catch (e) {
    ElMessage.error(String(e))
  } finally { loading.value = false }
}

let unsubSite = null
onMounted(() => {
  unsubSite = onSiteChanged(load)
  load()
})
onUnmounted(() => { unsubSite?.() })
</script>

<style scoped>
.expand-title {
  font-size: 12px;
  font-weight: 700;
  color: var(--text-secondary);
  margin: 8px 0 6px;
}
.expand-title:first-child {
  margin-top: 0;
}
</style>
