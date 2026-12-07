<template>
  <div class="page">
    <el-card>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
        <el-input v-model="keyword" placeholder="多关键字空格分隔，如：TS-L1 配方、test docx"
                  style="max-width:420px" clearable @keyup.enter="search" />
        <el-button type="primary" :loading="loading" @click="search">搜索文件</el-button>
        <span class="dim">命中后点"查看访问者"，独立权限文件显示例外授权，继承文件显示继承来源</span>
      </div>
    </el-card>

    <el-table :data="files" size="small" stripe border style="margin-top:12px" v-if="files.length">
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
      <el-table-column label="操作" width="120" fixed="right">
        <template #default="{row}">
          <el-button size="small" link type="primary" @click="viewAccess(row)">查看访问者</el-button>
        </template>
      </el-table-column>
    </el-table>
    <el-empty v-else-if="searched" description="无命中文件" :image-size="40" />

    <el-card v-if="access" style="margin-top:16px">
      <template #header>
        <span class="mono">{{ access.file.path }}</span>
      </template>
      <el-alert :type="access.mode === 'unique' ? 'warning' : 'info'" :closable="false"
                :title="access.inherited_note"
                :description="access.mode === 'inherited' ? `继承自：${access.scope.scope_path}` : '该对象拥有独立权限作用域'"
                style="margin-bottom:12px" />

      <div class="section-title">访问授权（{{ access.grants.length }}）</div>
      <el-table :data="access.grants" size="small" stripe border>
        <el-table-column label="主体" min-width="220">
          <template #default="{row}">{{ row.email || row.display_name || row.principal_key }}</template>
        </el-table-column>
        <el-table-column prop="principal_type" label="类型" width="110" />
        <el-table-column label="角色" width="140">
          <template #default="{row}">{{ row.roles }}</template>
        </el-table-column>
      </el-table>

      <template v-if="access.links.length">
        <div class="section-title">共享链接（{{ access.links.length }}）</div>
        <el-table :data="access.links" size="small" stripe border>
          <el-table-column label="类型" width="140">
            <template #default="{row}">{{ row.link_type }} / {{ row.link_scope }}</template>
          </el-table-column>
          <el-table-column prop="recipient_count" label="收件人数" width="90" />
          <el-table-column prop="web_url" label="链接" min-width="260" class="mono" />
        </el-table>
      </template>
    </el-card>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '../api'
import { siteParam } from '../siteState'

const keyword = ref('')
const files = ref([])
const access = ref(null)
const loading = ref(false)
const searched = ref(false)

async function search() {
  if (!keyword.value.trim()) return
  loading.value = true
  access.value = null
  try {
    const q = new URLSearchParams({ keyword: keyword.value.trim(), ...siteParam() })
    files.value = await api(`/api/files/search?${q}`)
    searched.value = true
  } catch (e) { ElMessage.error(String(e)) }
  finally { loading.value = false }
}

async function viewAccess(row) {
  try {
    access.value = await api(`/api/files/access?key=${encodeURIComponent(row.object_key)}`)
  } catch (e) { ElMessage.error(String(e)) }
}
</script>

<style scoped>
.dim { color: #6b7280; font-size: 12px; }
</style>
