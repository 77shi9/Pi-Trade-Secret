<template>
  <div>
    <PageHeader title="例外权限树"
                subtitle="资源管理器式展示站点目录结构 —— 只有独立权限的节点带徽标，继承的 99.95% 折叠为覆盖数" />

    <el-card>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <el-input v-model="keyword" placeholder="过滤节点（名称/路径包含即可，如 General / 01_Technology）"
                  style="max-width:380px" clearable @input="onFilter" />
        <el-tag type="info" v-if="tree">容器 {{ tree.stats.containers }} ｜ 独立权限对象
          <b>{{ tree.stats.unique_objects }}</b> ｜ 受保护区域 {{ tree.stats.zones }}</el-tag>
        <el-button size="default" :loading="loading" @click="load">刷新</el-button>
        <span class="dim">点击任意节点 → 右侧显示该作用域的授权人 / 组 / 链接</span>
      </div>
    </el-card>

    <div style="display:grid;grid-template-columns: 11fr 9fr;gap:16px;margin-top:12px"
         v-loading="loading">
      <!-- 左：例外权限树 -->
      <el-card shadow="never">
        <template #header>
          <span style="font-weight:700;font-size:16px">🌳 目录结构（{{ tree?.site_id || '—' }}）</span>
        </template>
        <el-tree-v2 v-if="tree" ref="treeRef" :data="tree.roots" :height="640"
                    :props="treeProps" @node-click="onNodeClick">
          <template #default="{ node, data }">
            <span class="tree-node">
              <span class="tree-icon">{{ icon(data) }}</span>
              <span :class="{ 'tree-unique': data.unique }">{{ node.label }}</span>
              <el-tag v-if="data.unique" size="small" type="danger" style="margin-left:6px">独立权限</el-tag>
              <el-tag v-if="data.zone" size="small" type="warning" style="margin-left:4px">🛡️ {{ data.zone }}</el-tag>
              <span v-if="data.grants" class="tree-badge user">👥 {{ data.grants }}</span>
              <span v-if="data.links" class="tree-badge link">
                🔗 {{ data.links }}<template v-if="data.anonymous_links"> ⚠️{{ data.anonymous_links }}匿名</template>
              </span>
              <span v-if="data.covered" class="tree-badge covered">覆盖 {{ data.covered }} 项继承</span>
              <span v-if="!data.unique && !data.children.length" class="tree-badge inherit">继承上级</span>
            </span>
          </template>
        </el-tree-v2>
        <el-empty v-else-if="!loading" description="选择站点后加载权限树" :image-size="60" />
      </el-card>

      <!-- 右：节点授权详情 -->
      <el-card shadow="never">
        <template #header>
          <span style="font-weight:700;font-size:16px">🔎 节点授权详情</span>
        </template>
        <template v-if="access">
          <div class="mono" style="font-size:13px;margin-bottom:10px;word-break:break-all">
            <PathText :path="access.file?.path || selected?.path" />
          </div>
          <el-alert v-if="access.mode === 'inherited'" type="info" :closable="false"
                    style="margin-bottom:10px"
                    :title="`无例外权限 —— 继承自上级作用域：${access.scope?.scope_path || '—'}`" />
          <el-alert v-if="access.mode === 'unique'" type="warning" :closable="false"
                    style="margin-bottom:10px" title="独立权限对象 —— 以下授权不随继承变化" />
          <PermissionMatrix :columns="matrixColumns" :rows="matrixRows" />
          <el-table v-if="access.links.length" :data="access.links" size="small" border
                    style="margin-top:12px">
            <el-table-column label="链接类型" width="100">
              <template #default="{row}">{{ row.link_type }}</template>
            </el-table-column>
            <el-table-column label="范围" width="110">
              <template #default="{row}">
                <el-tag size="small" :type="row.link_scope === 'anonymous' ? 'danger' : row.link_scope === 'organization' ? 'warning' : 'info'">
                  {{ { anonymous: '任何人', organization: '全组织', users: '指定人' }[row.link_scope] || row.link_scope }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="recipient_count" label="收件人" width="80" />
            <el-table-column label="链接" min-width="180">
              <template #default="{row}">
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
import { computed, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '@/api/governance'
import { siteParam, selectedSite, onSiteChanged } from '@/siteState'
import PageHeader from '@/components/governance/PageHeader.vue'
import PathText from '@/components/governance/PathText.vue'
import PermissionMatrix from '@/components/governance/PermissionMatrix.vue'

const tree = ref(null)
const access = ref(null)
const selected = ref(null)
const loading = ref(false)
const keyword = ref('')
const treeRef = ref(null)

const treeProps = { value: 'key', label: 'name', children: 'children' }

function icon(data) {
  return { site: '🌐', library: '📚', folder: '📁', file: '📄' }[data.type] || '📦'
}

async function load() {
  if (!selectedSite.value) return
  loading.value = true
  access.value = null
  selected.value = null
  try {
    const q = new URLSearchParams(siteParam())
    tree.value = await api(`/api/tree${q.toString() ? '?' + q : ''}`)
    setTimeout(() => onFilter(), 50)
  } catch (e) { ElMessage.error(String(e)) }
  finally { loading.value = false }
}

function onNodeClick(data) {
  selected.value = data
  loadAccess(data)
}

async function loadAccess(data) {
  try {
    access.value = await api(`/api/files/access?key=${encodeURIComponent(data.key)}`)
  } catch (e) { ElMessage.error(String(e)) }
}

function onFilter() {
  treeRef.value?.filter(keyword.value.trim())
}

function filterMethod(query, node) {
  if (!query) return true
  const q = query.toLowerCase()
  const match = (n) => {
    const d = n.data || n
    if ((d.name || '').toLowerCase().includes(q)) return true
    if ((d.path || '').toLowerCase().includes(q)) return true
    return (n.children || d.children || []).some(match)
  }
  return match(node)
}

/** 授权行 → 矩阵列（Full Control / Contribute / Read） */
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
onSiteChanged(() => load())
load()
</script>

<style scoped>
.tree-node { display: inline-flex; align-items: center; gap: 4px; font-size: 14px; }
.tree-icon { margin-right: 2px; }
.tree-unique { font-weight: 700; }
.tree-badge {
  margin-left: 6px; font-size: 12px; padding: 0 6px; border-radius: 10px;
  background: #f3f4f6; color: #6b7280; font-variant-numeric: tabular-nums;
}
.tree-badge.user { background: #eff6ff; color: #1e40af; }
.tree-badge.link { background: #fff7ed; color: #9a3412; }
.tree-badge.covered { background: #f0fdf4; color: #15803d; }
.tree-badge.inherit { background: transparent; color: #cbd5e1; }
.mono { font-family: ui-monospace, Consolas, monospace; }
</style>
