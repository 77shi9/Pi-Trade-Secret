<template>
  <div>
    <PageHeader title="权限矩阵" subtitle="找到谁可以访问什么——细化到单个文档的例外权限" />

    <el-card>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <el-input v-model="keyword" placeholder="多关键字空格分隔，如：TS-L1 配方、test docx"
                  style="max-width:420px" clearable @keyup.enter="search" />
        <el-button type="primary" :loading="loading" @click="search">搜索文件</el-button>
        <span class="dim">命中后点"查看权限矩阵"，独立权限文件显示例外授权，继承文件显示继承来源</span>
      </div>
    </el-card>

    <el-card style="margin-top:12px" v-if="files.length">
      <el-table :data="paged" size="small" :stripe="true">
        <el-table-column label="类型" width="90">
          <template #default="{row}">
            <el-tag size="small">{{ row.object_type === 'folder' ? '文件夹' : row.object_type === 'file' ? '文件' : row.object_type }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="路径" min-width="420" class="mono">
          <template #default="{row}">{{ row.path }}</template>
        </el-table-column>
        <el-table-column label="权限" width="110">
          <template #default="{row}">
            <el-tag size="small" :type="row.unique_flag ? 'danger' : 'info'">
              {{ row.unique_flag ? '独立权限' : '继承' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="140" fixed="right">
          <template #default="{row}">
            <el-button size="small" link type="primary" @click="viewAccess(row)">查看权限矩阵</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="searched && !files.length" description="无命中文件" :image-size="40" />
    </el-card>

    <el-card style="margin-top:16px" v-if="access">
      <template #header>
        <span class="mono">{{ access.file.path }}</span>
      </template>

      <!-- 权限矩阵（参考 ShareGate Permissions Matrix） -->
      <PermissionMatrix :columns="matrixColumns" :rows="matrixRows" />
    </el-card>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '@/api/governance'
import { siteParam, onSiteChanged } from '@/siteState'
import PageHeader from '@/components/governance/PageHeader.vue'
import PermissionMatrix from '@/components/governance/PermissionMatrix.vue'

const keyword = ref('')
const files = ref([])
const page = ref(1)
const pageSize = 20
const access = ref(null)
const loading = ref(false)
const searched = ref(false)

const paged = computed(() => {
  const start = (page.value - 1) * pageSize
  return files.value.slice(start, start + pageSize)
})

/** 把授权行映射到矩阵列（Full Control / Contribute / Read） */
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
      label: `继承自上级：${access.value.scope.scope_path}`,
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

async function search() {
  if (!keyword.value.trim()) return
  loading.value = true
  access.value = null
  try {
    const q = new URLSearchParams({ keyword: keyword.value.trim(), ...siteParam() })
    files.value = await api(`/api/files/search?${q}`)
    searched.value = true
    page.value = 1
  } catch (e) { ElMessage.error(String(e)) }
  finally { loading.value = false }
}

async function viewAccess(row) {
  try {
    access.value = await api(`/api/files/access?key=${encodeURIComponent(row.object_key)}`)
  } catch (e) { ElMessage.error(String(e)) }
}

// 站点切换时重新加载
onSiteChanged(() => { if (typeof search === 'function') search() })
</script>
