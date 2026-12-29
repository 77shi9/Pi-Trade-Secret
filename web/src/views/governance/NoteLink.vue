<template>
  <div class="page-view">
    <PageHeader
      title="OneNote管理"
      subtitle="粘贴 OneNote / SharePoint 分享链接 → 解析存储地址并自动归档去重 → 查看与管理对应文件权限"
    />

    <!-- 解析输入区 -->
    <el-card shadow="never" class="gov-card">
      <div class="parse-bar">
        <el-input
          v-model="linkInput"
          placeholder="粘贴 OneNote / SharePoint 分享链接（如 /:o:/r/sites/... 或直接存储地址）"
          style="flex:1;min-width:360px"
          clearable
          @keyup.enter="resolveAndSave"
        >
          <template #prefix>
            <RiLink class="inline-icon" style="color:var(--text-tertiary)" />
          </template>
        </el-input>
        <el-button type="primary" :loading="resolving" @click="resolveAndSave">
          <RiAddLine class="btn-icon" />
          解析并保存
        </el-button>
        <el-button @click="batchDialog = true">
          <RiFileList2Line class="btn-icon" />
          批量导入
        </el-button>
      </div>
      <div class="dim" style="font-size:12px;margin-top:8px">
        支持 /:o:/ 等原生分享链接（含只读 :b:）及直接 SharePoint 存储地址；若解析后的目标地址已存在，将保留原记录不覆盖。
      </div>
      <el-alert v-if="error" type="error" :closable="true" style="margin-top:12px" :title="error" @close="error = ''" />
      <el-alert
        v-if="lastNotice"
        :type="lastNotice.type"
        :closable="true"
        style="margin-top:12px"
        :title="lastNotice.text"
        @close="lastNotice = null"
      />
    </el-card>

    <!-- 已保存链接列表 -->
    <el-card shadow="never" class="gov-card" style="margin-top:16px">
      <template #header>
        <div class="card-header-bar">
          <span class="card-title">
            <RiBookmarkLine class="card-title-icon" />
            已解析链接列表
            <span class="count-badge">{{ savedLinks.length }}</span>
          </span>
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
            <el-input
              v-model="searchKeyword"
              placeholder="搜索对象名 / 站点 / 路径"
              clearable
              style="width:240px"
            >
              <template #prefix>
                <RiSearchLine class="inline-icon" style="color:var(--text-tertiary)" />
              </template>
            </el-input>
            <el-button @click="loadLinks" :loading="loadingList">
              <RiRefreshLine class="btn-icon" />
              刷新
            </el-button>
          </div>
        </div>
      </template>

      <el-table :data="filteredLinks" size="default" stripe v-loading="loadingList">
        <el-table-column label="对象名称" min-width="190">
          <template #default="{ row }">
            <div style="font-weight:600;color:var(--text-primary)">
              {{ row.object_name || row.library || '—' }}
            </div>
            <div style="margin-top:3px">
              <el-tag size="small" :type="row.form === 'native_share' ? 'primary' : 'info'">
                {{ row.form === 'native_share' ? '原生分享' : '存储地址' }}
              </el-tag>
            </div>
          </template>
        </el-table-column>
        <el-table-column label="站点 / 文档库" min-width="170">
          <template #default="{ row }">
            <div style="font-weight:500">{{ row.site_name }}</div>
            <div class="dim">{{ row.library || '—' }}</div>
          </template>
        </el-table-column>
        <el-table-column label="服务器相对路径" min-width="240">
          <template #default="{ row }">
            <PathText :path="row.server_relative_path" />
          </template>
        </el-table-column>
        <el-table-column label="保存时间" width="160">
          <template #default="{ row }">
            <span class="table-time">{{ fmt(row.created_at) }}</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="235" fixed="right">
          <template #default="{ row }">
            <div style="display:flex;align-items:center;gap:6px">
              <el-button size="small" plain @click="openDetail(row)">
                <RiEyeLine class="btn-icon" />
                查看
              </el-button>
              <el-button size="small" type="primary" plain @click="openPermissions(row)">
                <RiShieldKeyholeLine class="btn-icon" />
                权限管理
              </el-button>
              <el-button size="small" text type="danger" @click="confirmDelete(row)">
                删除
              </el-button>
            </div>
          </template>
        </el-table-column>
      </el-table>

      <el-empty
        v-if="!loadingList && !filteredLinks.length"
        :description="savedLinks.length ? '无匹配的链接记录' : '暂无已解析链接，在上方粘贴链接并点击「解析并保存」'"
        :image-size="56"
      />
    </el-card>

    <!-- 详情抽屉 -->
    <el-drawer v-model="detailDrawer" title="OneNote 详情" size="520px">
      <template v-if="detailRow">
        <div class="detail-row">
          <div class="detail-label">对象名称</div>
          <div class="detail-value" style="font-weight:600">{{ detailRow.object_name || '—' }}</div>
        </div>
        <div class="detail-row">
          <div class="detail-label">站点</div>
          <div class="detail-value">
            {{ detailRow.site_name }}
            <el-link type="primary" :href="detailRow.site_url" target="_blank" style="margin-left:8px">
              打开站点 ↗
            </el-link>
          </div>
        </div>
        <div class="detail-row">
          <div class="detail-label">文档库</div>
          <div class="detail-value">
            {{ detailRow.library || '—' }}
            <el-link
              v-if="detailRow.library_url"
              type="primary"
              :href="detailRow.library_url"
              target="_blank"
              style="margin-left:8px"
            >打开文档库 ↗</el-link>
          </div>
        </div>
        <div class="detail-row">
          <div class="detail-label">服务器相对路径</div>
          <div class="detail-value mono">
            {{ detailRow.server_relative_path }}
            <el-button size="small" text type="primary" @click="copy(detailRow.server_relative_path)">复制</el-button>
          </div>
        </div>
        <div class="detail-row highlight">
          <div class="detail-label">SharePoint 存储位置</div>
          <div class="detail-value">
            <el-link type="primary" :href="detailRow.storage_url" target="_blank">
              打开存储位置（父文件夹）↗
            </el-link>
            <el-button size="small" text type="primary" style="margin-left:8px" @click="copy(detailRow.storage_url)">
              复制
            </el-button>
          </div>
        </div>
        <div class="detail-row">
          <div class="detail-label">原始分享链接</div>
          <div class="detail-value mono" style="font-size:12px">
            {{ detailRow.raw_link }}
            <el-button size="small" text type="primary" @click="copy(detailRow.raw_link)">复制</el-button>
          </div>
        </div>
        <div class="detail-row" v-if="detailRow.item_guid">
          <div class="detail-label">DriveItem GUID</div>
          <div class="detail-value mono">{{ detailRow.item_guid }}</div>
        </div>
        <div class="detail-row" v-if="detailRow.graph_drive_id || detailRow.graph_item_id">
          <div class="detail-label">Graph 定位缓存</div>
          <div class="detail-value mono" style="font-size:12px">
            drive: {{ detailRow.graph_drive_id || '—' }}<br />
            item: {{ detailRow.graph_item_id || '—' }}
          </div>
        </div>
        <div class="detail-row">
          <div class="detail-label">保存时间</div>
          <div class="detail-value table-time">{{ fmt(detailRow.created_at) }}</div>
        </div>
        <div class="dim" style="font-size:12px;margin-top:12px;line-height:1.6">{{ detailRow.notes }}</div>
        <div style="margin-top:20px;display:flex;gap:10px">
          <el-button type="primary" @click="detailDrawer = false; openPermissions(detailRow)">
            <RiShieldKeyholeLine class="btn-icon" />
            查看与管理权限
          </el-button>
          <el-button type="danger" plain @click="confirmDelete(detailRow)">
            <RiDeleteBin6Line class="btn-icon" />
            删除记录
          </el-button>
        </div>
      </template>
    </el-drawer>

    <!-- 权限管理抽屉（独立子组件） -->
    <LinkAccessDialog
      v-model="permDrawer"
      :link="permLink"
      @link-updated="onLinkUpdated"
    />

    <!-- 批量导入弹窗（独立子组件） -->
    <BatchImportDialog
      v-model="batchDialog"
      @imported="loadLinks"
    />
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, fmt } from '@/api/governance'
import PageHeader from '@/components/governance/PageHeader.vue'
import PathText from '@/components/governance/PathText.vue'
import BatchImportDialog from '@/components/governance/BatchImportDialog.vue'
import LinkAccessDialog from '@/components/governance/LinkAccessDialog.vue'

import RiLink from '~icons/ri/link'
import RiAddLine from '~icons/ri/add-line'
import RiBookmarkLine from '~icons/ri/bookmark-line'
import RiSearchLine from '~icons/ri/search-line'
import RiRefreshLine from '~icons/ri/refresh-line'
import RiEyeLine from '~icons/ri/eye-line'
import RiShieldKeyholeLine from '~icons/ri/shield-keyhole-line'
import RiDeleteBin6Line from '~icons/ri/delete-bin-6-line'
import RiFileList2Line from '~icons/ri/file-list-2-line'

const linkInput = ref('')
const resolving = ref(false)
const error = ref('')
const lastNotice = ref(null)

const batchDialog = ref(false)
const savedLinks = ref([])
const loadingList = ref(false)
const searchKeyword = ref('')

const detailDrawer = ref(false)
const detailRow = ref(null)

const permDrawer = ref(false)
const permLink = ref(null)

const filteredLinks = computed(() => {
  const q = searchKeyword.value.trim().toLowerCase()
  if (!q) return savedLinks.value
  return savedLinks.value.filter(item =>
    (item.object_name || '').toLowerCase().includes(q) ||
    (item.site_name || '').toLowerCase().includes(q) ||
    (item.library || '').toLowerCase().includes(q) ||
    (item.server_relative_path || '').toLowerCase().includes(q)
  )
})

async function loadLinks() {
  loadingList.value = true
  try {
    const res = await api('/api/note/links')
    savedLinks.value = res.links || []
  } catch (e) {
    ElMessage.error(`加载链接列表失败：${e}`)
  } finally {
    loadingList.value = false
  }
}

async function resolveAndSave() {
  const value = linkInput.value.trim()
  if (!value) return
  resolving.value = true
  error.value = ''
  lastNotice.value = null
  try {
    const res = await api('/api/note/resolve', {
      method: 'POST',
      body: JSON.stringify({ link: value }),
    })
    if (res.already_exists) {
      lastNotice.value = {
        type: 'info',
        text: `目标地址「${res.server_relative_path}」已在列表中，已保留原记录未覆盖。`,
      }
      ElMessage.info('该地址已在列表中，保留原记录未覆盖')
    } else {
      lastNotice.value = {
        type: 'success',
        text: `已解析并保存「${res.object_name || res.server_relative_path}」。`,
      }
      ElMessage.success('解析成功并已保存到列表')
      linkInput.value = ''
    }
    await loadLinks()
    detailRow.value = res
    detailDrawer.value = true
  } catch (e) {
    error.value = String(e)
  } finally {
    resolving.value = false
  }
}

function openDetail(row) {
  detailRow.value = row
  detailDrawer.value = true
}

function openPermissions(row) {
  permLink.value = row
  permDrawer.value = true
}

function onLinkUpdated(updated) {
  if (!updated) return
  permLink.value = updated
  const idx = savedLinks.value.findIndex(item => item.link_id === updated.link_id)
  if (idx >= 0) savedLinks.value[idx] = { ...savedLinks.value[idx], ...updated }
}

async function confirmDelete(row) {
  try {
    await ElMessageBox.confirm(
      `确定从列表中删除「${row.object_name || row.server_relative_path}」？此操作仅删除本地解析记录，不影响 SharePoint 文件。`,
      '删除确认',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }
    )
  } catch { return }
  try {
    await api(`/api/note/links/${row.link_id}`, { method: 'DELETE' })
    ElMessage.success('已删除')
    if (detailRow.value?.link_id === row.link_id) detailDrawer.value = false
    if (permLink.value?.link_id === row.link_id) permDrawer.value = false
    await loadLinks()
  } catch (e) {
    ElMessage.error(`删除失败：${e}`)
  }
}

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制')
  } catch { ElMessage.error('复制失败') }
}

onMounted(loadLinks)
</script>

<style scoped>
.parse-bar {
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
}
.count-badge {
  font-size: 12px;
  font-weight: 600;
  padding: 1px 8px;
  border-radius: 999px;
  background: #f1f5f9;
  color: var(--text-secondary);
  margin-left: 4px;
}
.detail-row {
  padding: 10px 0;
  border-bottom: 1px solid var(--border-subtle);
}
.detail-row.highlight {
  background: #f0f9ff;
  margin: 0 -12px;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
}
.detail-label {
  font-size: 12px;
  color: var(--text-tertiary);
  margin-bottom: 4px;
}
.detail-value {
  font-size: 13px;
  color: var(--text-primary);
  word-break: break-all;
}
</style>
