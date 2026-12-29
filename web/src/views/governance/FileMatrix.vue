<template>
  <div class="page-view">
    <PageHeader
      title="例外权限树"
      subtitle="资源管理器式展示站点目录结构 —— 仅独立权限节点带徽标，其余继承项折叠为覆盖数"
    >
      <el-button :loading="loading" @click="load">
        <RiRefreshLine class="btn-icon" />
        刷新
      </el-button>
    </PageHeader>

    <el-card shadow="never" class="gov-card">
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <el-input
          v-model="keyword"
          placeholder="过滤节点（名称/路径包含即可，如 General / 01_Technology）"
          style="max-width:340px"
          clearable
          @input="onFilter"
        >
          <template #prefix>
            <RiSearchLine class="inline-icon" style="color:var(--text-tertiary)" />
          </template>
        </el-input>
        <el-checkbox v-model="onlyUnique" @change="onFilter">仅看独立权限节点</el-checkbox>
        <el-tag type="info" v-if="tree">
          容器 {{ tree.stats.containers }} ｜ 独立权限对象 <b>{{ tree.stats.unique_objects }}</b> ｜ 受保护区域 {{ tree.stats.zones }}
        </el-tag>
        <span class="dim" style="font-size:12px">点击任意节点查看右侧授权明细</span>
      </div>
    </el-card>

    <div class="matrix-grid" v-loading="loading">
      <!-- 左：例外权限树 -->
      <el-card shadow="never" class="gov-card">
        <template #header>
          <div class="card-header-bar">
            <span class="card-title">
              <RiNodeTree class="card-title-icon" />
              目录结构（{{ tree?.site_id || '—' }}）
            </span>
          </div>
        </template>
        <el-tree-v2
          v-if="tree"
          ref="treeRef"
          :data="displayTree"
          :height="600"
          :props="treeProps"
          @node-click="onNodeClick"
          :default-expanded-keys="expandedKeys"
          :key="treeVersion"
        >
          <template #default="{ node, data }">
            <span class="tree-node" :class="{ matched: isMatched(data) }">
              <span class="tree-main">
                <component :is="nodeIcon(data)" class="tree-icon-svg" :class="`type-${data.type || 'other'}`" />
                <span :class="{ 'tree-unique': data.unique }">{{ node.label }}</span>
                <el-tag v-if="data.unique" size="small" type="danger" style="margin-left:6px">独立权限</el-tag>
                <el-tag v-if="data.zone" size="small" type="warning" style="margin-left:4px">
                  <RiShieldCheckLine class="tag-icon" />{{ data.zone }}
                </el-tag>
              </span>
              <span class="tree-sub" v-if="data.unique">
                <span class="tree-sub-item"><RiGroupLine class="sub-icon" />{{ data.grants }}</span>
                <span class="tree-sub-sep">｜</span>
                <span class="tree-sub-item"><RiLink class="sub-icon" />{{ data.links }}</span>
                <template v-if="data.anonymous_links">
                  <span class="tree-sub-sep">｜</span>
                  <span class="tree-sub-item" style="color:var(--gov-danger)">
                    <RiAlertLine class="sub-icon" />匿名 {{ data.anonymous_links }}
                  </span>
                </template>
                <span class="tree-sub-sep">｜</span>
                <span>覆盖 {{ data.covered }} 项继承</span>
              </span>
            </span>
          </template>
        </el-tree-v2>
        <el-empty v-else-if="!loading" description="选择站点后加载权限树" :image-size="60" />
      </el-card>

      <!-- 右：节点授权详情 -->
      <el-card shadow="never" class="gov-card" v-loading="loadingAccess">
        <template #header>
          <div class="card-header-bar">
            <span class="card-title">
              <RiSearchEyeLine class="card-title-icon" />
              节点授权详情
            </span>
          </div>
        </template>
        <template v-if="access">
          <div class="detail-path">
            <PathText :path="access.file?.path || selected?.path" />
            <el-button size="small" text type="primary" @click="copyFullPath">
              <RiFileCopyLine class="btn-icon" />
              复制完整路径
            </el-button>
          </div>
          <el-alert
            v-if="access.mode === 'inherited'"
            type="info"
            :closable="false"
            style="margin-bottom:10px"
            :title="`无例外权限 —— 继承自上级作用域：${access.scope?.scope_path || '—'}`"
          />
          <el-alert
            v-if="access.mode === 'unique'"
            type="warning"
            :closable="false"
            style="margin-bottom:10px"
            title="独立权限对象 —— 以下授权不随继承变化"
          />
          <PermissionMatrix :columns="matrixColumns" :rows="matrixRows" />
          <el-table v-if="access.links.length" :data="access.links" size="small" border style="margin-top:12px">
            <el-table-column label="链接类型" width="100">
              <template #default="{ row }">{{ row.link_type }}</template>
            </el-table-column>
            <el-table-column label="范围" width="110">
              <template #default="{ row }">
                <el-tag
                  size="small"
                  :type="row.link_scope === 'anonymous' ? 'danger' : row.link_scope === 'organization' ? 'warning' : 'info'"
                >
                  {{ { anonymous: '任何人', organization: '全组织', users: '指定人' }[row.link_scope] || row.link_scope }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="recipient_count" label="收件人" width="80" />
            <el-table-column label="链接" min-width="180">
              <template #default="{ row }">
                <el-link v-if="row.web_url" type="primary" :href="row.web_url" target="_blank">打开 ↗</el-link>
                <span v-else class="dim">—</span>
              </template>
            </el-table-column>
          </el-table>
        </template>
        <el-empty v-else description="点击左侧任意节点查看授权" :image-size="60" />
      </el-card>
    </div>
  </div>
</template>

<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api } from '@/api/governance'
import { siteParam, selectedSite, onSiteChanged } from '@/siteState'
import PageHeader from '@/components/governance/PageHeader.vue'
import PathText from '@/components/governance/PathText.vue'
import PermissionMatrix from '@/components/governance/PermissionMatrix.vue'

import RiRefreshLine from '~icons/ri/refresh-line'
import RiSearchLine from '~icons/ri/search-line'
import RiNodeTree from '~icons/ri/node-tree'
import RiSearchEyeLine from '~icons/ri/search-eye-line'
import RiShieldCheckLine from '~icons/ri/shield-check-line'
import RiGroupLine from '~icons/ri/group-line'
import RiLink from '~icons/ri/link'
import RiAlertLine from '~icons/ri/alert-line'
import RiFileCopyLine from '~icons/ri/file-copy-line'
import RiGlobalLine from '~icons/ri/global-line'
import RiBook2Line from '~icons/ri/book-2-line'
import RiFolder3Line from '~icons/ri/folder-3-line'
import RiFileTextLine from '~icons/ri/file-text-line'
import RiArchiveLine from '~icons/ri/archive-line'

const tree = ref(null)
const access = ref(null)
const selected = ref(null)
const route = useRoute()
const router = useRouter()
const loading = ref(false)
const loadingAccess = ref(false)
const keyword = ref(typeof route.query.q === 'string' ? route.query.q : '')
const treeRef = ref(null)
const onlyUnique = ref(route.query.unique === '1' || route.query.unique === 'true')
const treeVersion = ref(0)
const expandedKeys = ref([])

watch([keyword, onlyUnique], ([qVal, uVal]) => {
  const nextQuery = { ...route.query }
  const trimmed = String(qVal || '').trim()
  if (trimmed) nextQuery.q = trimmed
  else delete nextQuery.q
  if (uVal) nextQuery.unique = '1'
  else delete nextQuery.unique
  router.replace({ query: nextQuery }).catch(() => {})
})

const treeProps = { value: 'key', label: 'name', children: 'children' }

function nodeIcon(data) {
  return {
    site: RiGlobalLine,
    library: RiBook2Line,
    folder: RiFolder3Line,
    file: RiFileTextLine,
  }[data.type] || RiArchiveLine
}

function pruneToUnique(nodes) {
  const walk = (n) => {
    const kids = (n.children || []).map(walk).filter(Boolean)
    if (n.unique || kids.length || n.type === 'site') return { ...n, children: kids }
    return null
  }
  return nodes.map(walk).filter(Boolean)
}

const displayTree = computed(() => {
  if (!tree.value) return []
  return onlyUnique.value ? pruneToUnique(tree.value.roots) : tree.value.roots
})

const q = computed(() => keyword.value.trim().toLowerCase())
function isMatched(data) {
  const query = q.value
  if (!query) return false
  return (data.name || '').toLowerCase().includes(query) ||
         (data.path || '').toLowerCase().includes(query)
}

function collectExpanded(nodes, acc) {
  let any = false
  for (const n of nodes) {
    const self = isMatched(n)
    const kid = collectExpanded(n.children || [], acc)
    if (self || kid) { acc.push(n.key); any = true }
  }
  return any
}

function onFilter() {
  const acc = []
  if (q.value && tree.value) collectExpanded(displayTree.value, acc)
  expandedKeys.value = acc
  treeVersion.value += 1
}

async function load() {
  if (!selectedSite.value) return
  loading.value = true
  access.value = null
  selected.value = null
  try {
    const params = new URLSearchParams(siteParam())
    tree.value = await api(`/api/tree${params.toString() ? '?' + params : ''}`)
    onFilter()
  } catch (e) { ElMessage.error(String(e)) }
  finally { loading.value = false }
}

function onNodeClick(data) {
  selected.value = data
  loadAccess(data)
}

async function loadAccess(data) {
  loadingAccess.value = true
  try {
    access.value = await api(`/api/files/access?key=${encodeURIComponent(data.key)}`)
  } catch (e) { ElMessage.error(String(e)) }
  finally { loadingAccess.value = false }
}

async function copyFullPath() {
  const p = access.value?.file?.path || selected.value?.path
  if (!p) return
  try {
    await navigator.clipboard.writeText(p)
    ElMessage.success('已复制完整路径')
  } catch { ElMessage.error('复制失败') }
}

function roleToColumns(roles) {
  const r = String(roles || '').toLowerCase()
  const cols = {}
  if (/owner|full control/.test(r)) cols.fc = true
  if (/write|contribute|edit|design/.test(r)) cols.edit = true
  if (/read|view/.test(r)) cols.read = true
  if (!Object.keys(cols).length && r) cols.other = true
  return cols
}

const matrixColumns = [
  { key: 'fc', label: 'Full Control', width: '120px' },
  { key: 'edit', label: 'Contribute / Edit', width: '150px' },
  { key: 'read', label: 'Read', width: '110px' },
]

const matrixRows = computed(() => {
  if (!access.value) return []
  const rows = []
  if (access.value.mode === 'inherited') {
    rows.push({
      label: `继承自上级：${access.value.scope?.scope_path}`,
      kind: 'parent', indent: 0, roles: {},
    })
  }
  for (const g of access.value.grants) {
    const isGroup = (g.principal_type || '').includes('group')
    rows.push({
      label: g.email || g.display_name || g.principal_key,
      kind: isGroup ? 'group' : 'user',
      indent: access.value.mode === 'inherited' ? 1 : 0,
      roles: roleToColumns(g.roles),
    })
  }
  for (const l of access.value.links) {
    rows.push({
      label: `共享链接：${l.link_type} / ${l.link_scope}（${l.recipient_count} 人）`,
      kind: 'parent', indent: access.value.mode === 'inherited' ? 1 : 0, roles: {},
    })
  }
  return rows
})

watch(selectedSite, load)
const unsubSite = onSiteChanged(() => load())
onUnmounted(() => { unsubSite?.() })
load()
</script>

<style scoped>
.matrix-grid {
  display: grid;
  grid-template-columns: 11fr 9fr;
  gap: 16px;
  margin-top: 16px;
}
@media (max-width: 1080px) {
  .matrix-grid {
    grid-template-columns: 1fr;
  }
}
.tree-node { display: inline-flex; flex-direction: column; padding: 2px 0; }
.tree-main { display: inline-flex; align-items: center; gap: 5px; font-size: 13.5px; }
.tree-icon-svg { width: 15px; height: 15px; flex: none; color: var(--text-secondary); }
.tree-icon-svg.type-site { color: var(--gov-primary); }
.tree-icon-svg.type-library { color: var(--gov-info); }
.tree-icon-svg.type-folder { color: var(--gov-warning); }
.tree-icon-svg.type-file { color: var(--gov-accent); }
.tree-unique { font-weight: 700; color: var(--text-primary); }
.tag-icon { width: 12px; height: 12px; vertical-align: -2px; margin-right: 2px; }
.tree-sub {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 11px;
  color: var(--text-tertiary);
  margin-left: 20px;
  line-height: 1.4;
  font-variant-numeric: tabular-nums;
}
.tree-sub-item { display: inline-flex; align-items: center; gap: 3px; }
.sub-icon { width: 12px; height: 12px; }
.tree-sub-sep { opacity: 0.5; }
.tree-node.matched .tree-main > span:nth-child(2) {
  color: var(--gov-info);
  background: #eff6ff;
  padding: 0 4px;
  border-radius: 4px;
}
.detail-path {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
  font-family: ui-monospace, Consolas, monospace;
  font-size: 13px;
  word-break: break-all;
}
</style>
