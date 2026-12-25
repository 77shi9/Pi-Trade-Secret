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
        <el-button @click="openBatchDialog">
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

    <!-- 权限管理抽屉 -->
    <el-drawer v-model="permDrawer" :title="`权限管理 — ${permLink?.object_name || permLink?.server_relative_path || ''}`" size="820px">
      <div v-if="permLink" v-loading="loadingPerms">
        <div class="perm-header-box">
          <div style="min-width:0;flex:1">
            <div style="font-weight:700;font-size:15px;color:var(--text-primary)">
              {{ permLink.object_name || permLink.library }}
            </div>
            <div class="mono dim" style="margin-top:3px;word-break:break-all">
              {{ permLink.server_relative_path }}
            </div>
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <el-tag
              v-if="permData"
              size="small"
              :type="permData.source === 'live' ? 'success' : permData.source === 'baseline' ? 'primary' : 'warning'"
            >
              {{ permData.source === 'live' ? '实时 SharePoint/Graph' : permData.source === 'baseline' ? '本地扫描基线' : '底账未收录' }}
            </el-tag>
            <el-button size="small" @click="fetchPermissions('baseline')">基线读取</el-button>
            <el-button size="small" type="primary" @click="fetchPermissions('live')">
              <RiRadarLine class="btn-icon" />
              实时读取（SharePoint）
            </el-button>
          </div>
        </div>

        <el-alert
          v-if="permData?.note"
          :type="permData.source === 'not_in_baseline' ? 'warning' : 'info'"
          :closable="false"
          style="margin-bottom:14px"
          :title="permData.note"
        />

        <!-- 新增授权栏 -->
        <div class="grant-box">
          <div style="font-weight:600;font-size:13px;color:var(--gov-primary);margin-bottom:8px">
            添加成员权限（通过 Microsoft Graph Invite 写入并记录审计）
          </div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            <el-input
              v-model="grantEmail"
              placeholder="输入用户邮箱"
              style="flex:1;min-width:240px"
              clearable
            />
            <el-select v-model="grantRole" style="width:128px">
              <el-option label="只读 (read)" value="read" />
              <el-option label="可编辑 (write)" value="write" />
            </el-select>
            <el-button :loading="granting" @click="submitGrant(false)">预览</el-button>
            <el-button type="primary" :loading="granting" @click="confirmGrant">
              <RiUserAddLine class="btn-icon" />
              确认授权
            </el-button>
          </div>
        </div>

        <!-- 权限清单 -->
        <div class="section-title">主体授权（{{ permData?.grants?.length || 0 }}）</div>
        <el-table
          ref="permGrantTable"
          :data="permData?.grants || []"
          size="small"
          border
          @selection-change="s => selPermGrants = s"
        >
          <el-table-column type="selection" width="42" :selectable="row => row.removable" />
          <el-table-column label="主体" min-width="200">
            <template #default="{ row }">
              <div style="font-weight:600">{{ row.principal_name }}</div>
              <div v-if="row.principal_email && row.principal_email !== row.principal_name" class="dim">
                {{ row.principal_email }}
              </div>
            </template>
          </el-table-column>
          <el-table-column label="类型" width="90" align="center">
            <template #default="{ row }">
              <el-tag size="small" :type="row.principal_type === 'user' ? 'primary' : 'info'">
                {{ { user: '成员', spgroup: '站点组', m365group: 'M365组' }[row.principal_type] || row.principal_type }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column prop="roles" label="角色" width="120" />
          <el-table-column label="来源" width="110" align="center">
            <template #default="{ row }">
              <el-tag size="small" :type="row.inherited ? 'info' : 'warning'">
                {{ row.inherited ? '继承自上级' : '直接授权' }}
              </el-tag>
            </template>
          </el-table-column>
        </el-table>

        <!-- 共享链接 -->
        <div class="section-title">共享链接（{{ permData?.links?.length || 0 }}）</div>
        <el-table
          ref="permLinkTable"
          :data="permData?.links || []"
          size="small"
          border
          @selection-change="s => selPermLinks = s"
        >
          <el-table-column type="selection" width="42" :selectable="row => row.removable" />
          <el-table-column label="类型 / 范围" width="150">
            <template #default="{ row }">
              {{ row.link_type || '—' }} /
              {{ { anonymous: '任何人', organization: '全组织', users: '指定人' }[row.link_scope] || row.link_scope }}
            </template>
          </el-table-column>
          <el-table-column label="收件人 / 创建者" min-width="230">
            <template #default="{ row }">
              <div v-if="row.recipients?.length" class="recipient-tags">
                <el-tag
                  v-for="(rec, idx) in row.recipients"
                  :key="(rec.email || rec.name || idx)"
                  size="small"
                  :closable="Boolean(!row.inherited && row.removable && row.recipients.length > 1 && rec.email)"
                  :type="row.inherited ? 'info' : 'primary'"
                  @close="confirmRemoveRecipient(row, rec)"
                >
                  {{ rec.email || rec.name }}
                </el-tag>
              </div>
              <div v-else class="dim">{{ row.owner_email || row.owner_name || '无指定收件人' }}</div>
            </template>
          </el-table-column>
          <el-table-column label="来源" width="96" align="center">
            <template #default="{ row }">
              <el-tag size="small" :type="row.inherited ? 'info' : 'warning'">
                {{ row.inherited ? '继承' : '直接' }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column label="链接" width="84" align="center">
            <template #default="{ row }">
              <el-button v-if="row.web_url" size="small" text type="primary" @click="copy(row.web_url)">
                复制
              </el-button>
              <span v-else class="dim">—</span>
            </template>
          </el-table-column>
        </el-table>

        <!-- 抽屉底部撤销操作栏 -->
        <div v-if="selectedRevokeCount > 0" class="sticky-action-bar" style="margin-top:16px">
          <div class="sticky-action-info">
            <span class="sticky-count-pill">{{ selectedRevokeCount }}</span>
            <span>已勾选 {{ selectedRevokeCount }} 项直接权限 / 共享链接</span>
          </div>
          <div class="sticky-action-btns">
            <el-button size="small" plain @click="clearPermSelection">清空</el-button>
            <el-button size="small" :loading="revoking" @click="submitRevoke(false)">仅预览 (dry-run)</el-button>
            <el-button size="small" type="danger" :loading="revoking" @click="confirmRevoke">
              <RiDeleteBin6Line class="btn-icon" />
              撤销所选（{{ selectedRevokeCount }}）
            </el-button>
          </div>
        </div>
      </div>
    </el-drawer>

    <!-- 批量导入弹窗 -->
    <el-dialog v-model="batchDialog" title="批量导入 OneNote / SharePoint 链接" width="640px">
      <div class="dim" style="font-size:12px;margin-bottom:8px">
        每行粘贴一条链接，系统会自动忽略空行；若目标地址已存在，将保留原记录不覆盖。
      </div>
      <el-input
        v-model="batchText"
        type="textarea"
        :rows="7"
        placeholder="每行一条分享链接或直接存储地址"
      />
      <div v-if="batchResult" class="batch-result-box">
        <div style="display:flex;gap:8px;align-items:center;margin-bottom:8px;flex-wrap:wrap">
          <el-tag size="small" type="info">总计 {{ batchResult.total }}</el-tag>
          <el-tag size="small" type="success">新增 {{ batchResult.added }}</el-tag>
          <el-tag size="small" type="warning">重复跳过 {{ batchResult.skipped }}</el-tag>
          <el-tag size="small" type="danger">失败 {{ batchResult.failed }}</el-tag>
        </div>
        <div class="batch-result-list">
          <div v-for="(item, idx) in batchResult.results" :key="idx" class="batch-result-row">
            <el-tag
              size="small"
              :type="item.status === 'added' ? 'success' : item.status === 'skipped' ? 'warning' : 'danger'"
            >
              {{ { added: '新增', skipped: '跳过', failed: '失败' }[item.status] || item.status }}
            </el-tag>
            <span class="mono" style="font-size:12px;word-break:break-all;flex:1">
              {{ item.link?.server_relative_path || item.raw_link }}
            </span>
            <span v-if="item.error" class="dim" style="font-size:12px;color:var(--el-color-danger)">
              {{ item.error }}
            </span>
          </div>
        </div>
      </div>
      <template #footer>
        <el-button @click="batchDialog = false">关闭</el-button>
        <el-button type="primary" :loading="batchImporting" @click="submitBatchImport">
          开始导入
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, fmt } from '@/api/governance'
import PageHeader from '@/components/governance/PageHeader.vue'
import PathText from '@/components/governance/PathText.vue'

import RiLink from '~icons/ri/link'
import RiAddLine from '~icons/ri/add-line'
import RiBookmarkLine from '~icons/ri/bookmark-line'
import RiSearchLine from '~icons/ri/search-line'
import RiRefreshLine from '~icons/ri/refresh-line'
import RiEyeLine from '~icons/ri/eye-line'
import RiShieldKeyholeLine from '~icons/ri/shield-keyhole-line'
import RiDeleteBin6Line from '~icons/ri/delete-bin-6-line'
import RiRadarLine from '~icons/ri/radar-line'
import RiUserAddLine from '~icons/ri/user-add-line'
import RiFileList2Line from '~icons/ri/file-list-2-line'

const linkInput = ref('')
const resolving = ref(false)
const error = ref('')
const lastNotice = ref(null)

const batchDialog = ref(false)
const batchText = ref('')
const batchImporting = ref(false)
const batchResult = ref(null)

const savedLinks = ref([])
const loadingList = ref(false)
const searchKeyword = ref('')

const detailDrawer = ref(false)
const detailRow = ref(null)

const permDrawer = ref(false)
const permLink = ref(null)
const permData = ref(null)
const loadingPerms = ref(false)
const permGrantTable = ref(null)
const permLinkTable = ref(null)
const selPermGrants = ref([])
const selPermLinks = ref([])

const grantEmail = ref('')
const grantRole = ref('read')
const granting = ref(false)
const revoking = ref(false)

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

const selectedRevokeCount = computed(() =>
  selPermGrants.value.length + selPermLinks.value.length
)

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

async function openPermissions(row) {
  permLink.value = row
  permData.value = null
  selPermGrants.value = []
  selPermLinks.value = []
  grantEmail.value = ''
  grantRole.value = 'read'
  permDrawer.value = true
  await fetchPermissions('auto')
}

async function fetchPermissions(mode) {
  if (!permLink.value) return
  loadingPerms.value = true
  clearPermSelection()
  try {
    const res = await api(`/api/note/links/${permLink.value.link_id}/permissions?mode=${mode}`)
    permData.value = res
    if (res.link) permLink.value = res.link
  } catch (e) {
    ElMessage.error(`读取权限失败：${e}`)
  } finally {
    loadingPerms.value = false
  }
}

function clearPermSelection() {
  permGrantTable.value?.clearSelection()
  permLinkTable.value?.clearSelection()
  selPermGrants.value = []
  selPermLinks.value = []
}

async function submitGrant(confirm) {
  const email = grantEmail.value.trim()
  if (!email || !email.includes('@')) {
    ElMessage.warning('请输入有效的用户邮箱')
    return
  }
  granting.value = true
  try {
    const res = await api(`/api/note/links/${permLink.value.link_id}/permissions/grant`, {
      method: 'POST',
      body: JSON.stringify({ email, roles: grantRole.value, confirm }),
    })
    if (!confirm) {
      ElMessage.info(`预览完成：将为 ${email} 授予 ${grantRole.value} 权限（未实际写入）`)
    } else {
      const s = res.summary
      if (s.failed > 0) {
        ElMessage.error(`授权失败：${s.failed_details?.[0]?.error || '请查看审计日志'}`)
      } else {
        ElMessage.success(`已为 ${email} 授予 ${grantRole.value} 权限并写入审计日志`)
        grantEmail.value = ''
        await fetchPermissions('live')
      }
    }
  } catch (e) {
    ElMessage.error(`授权失败：${e}`)
  } finally {
    granting.value = false
  }
}

async function confirmGrant() {
  const email = grantEmail.value.trim()
  if (!email || !email.includes('@')) {
    ElMessage.warning('请输入有效的用户邮箱')
    return
  }
  try {
    await ElMessageBox.confirm(
      `确定为 ${email} 授予「${permLink.value?.object_name || permLink.value?.server_relative_path}」的 ${grantRole.value} 权限？操作将写入审计日志。`,
      '授权确认',
      { type: 'warning', confirmButtonText: '确认授权', cancelButtonText: '取消' }
    )
  } catch { return }
  await submitGrant(true)
}

function buildSelectedRevokeItems() {
  return [
    ...selPermGrants.value.map(g => ({
      kind: 'grant',
      permission_id: g.permission_id,
      principal_key: g.principal_key,
      principal_email: g.principal_email,
      roles: g.roles,
    })),
    ...selPermLinks.value.map(l => ({
      kind: 'link',
      link_id: l.link_id,
      permission_id: l.link_id,
      link_scope: l.link_scope,
      link_type: l.link_type,
    })),
  ]
}

async function submitRevoke(confirm) {
  const items = buildSelectedRevokeItems()
  if (!items.length) return
  revoking.value = true
  try {
    const res = await api(`/api/note/links/${permLink.value.link_id}/permissions/revoke`, {
      method: 'POST',
      body: JSON.stringify({ items, confirm }),
    })
    const s = res.summary
    if (!confirm) {
      ElMessage.info(`预览完成：将撤销 ${items.length} 项权限/链接（未实际写入）`)
    } else {
      ElMessage.success(`撤销完成：成功 ${s.ok} / 失败 ${s.failed} —— 已写入审计日志`)
      clearPermSelection()
      await fetchPermissions('live')
    }
  } catch (e) {
    ElMessage.error(`撤销失败：${e}`)
  } finally {
    revoking.value = false
  }
}

async function confirmRevoke() {
  const count = selectedRevokeCount.value
  if (!count) return
  try {
    await ElMessageBox.confirm(
      `确定撤销「${permLink.value?.object_name || permLink.value?.server_relative_path}」上选中的 ${count} 项直接权限/共享链接？操作将写入审计日志。`,
      '撤销确认',
      { type: 'warning', confirmButtonText: '确认撤销', cancelButtonText: '取消' }
    )
  } catch { return }
  await submitRevoke(true)
}

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制')
  } catch { ElMessage.error('复制失败') }
}

function openBatchDialog() {
  batchResult.value = null
  batchDialog.value = true
}

async function submitBatchImport() {
  const lines = batchText.value.split(/\r?\n/).map(s => s.trim()).filter(Boolean)
  if (!lines.length) {
    ElMessage.warning('请至少粘贴一条链接')
    return
  }
  batchImporting.value = true
  try {
    const res = await api('/api/note/resolve/batch', {
      method: 'POST',
      body: JSON.stringify({ links: lines }),
    })
    batchResult.value = res
    ElMessage.success(`批量导入完成：新增 ${res.added}，跳过 ${res.skipped}，失败 ${res.failed}`)
    if (res.added > 0) {
      await loadLinks()
    }
  } catch (e) {
    ElMessage.error(`批量导入失败：${e}`)
  } finally {
    batchImporting.value = false
  }
}

async function confirmRemoveRecipient(linkRow, rec) {
  const email = (rec?.email || '').trim()
  if (!email || !permLink.value) return
  try {
    await ElMessageBox.confirm(
      `确定从该共享链接中移出 ${email}？移出后其余 ${(linkRow.recipients || []).length - 1} 人仍可访问，操作将写入审计日志。`,
      '移出单人确认',
      { type: 'warning', confirmButtonText: '确认移出', cancelButtonText: '取消' }
    )
  } catch { return }
  revoking.value = true
  try {
    const res = await api(`/api/note/links/${permLink.value.link_id}/permissions/remove-recipient`, {
      method: 'POST',
      body: JSON.stringify({
        sharing_link_id: linkRow.link_id,
        remove_email: email,
        current_recipients: linkRow.recipients || [],
        link_type: linkRow.link_type,
        link_scope: linkRow.link_scope,
        confirm: true,
      }),
    })
    const s = res.summary
    if (s.failed > 0) {
      ElMessage.error(`移出失败：${s.failed_details?.[0]?.error || '请查看审计日志'}`)
    } else {
      ElMessage.success(`已从共享链接中移出 ${email} 并写入审计日志`)
      await fetchPermissions('live')
    }
  } catch (e) {
    ElMessage.error(`移出失败：${e}`)
  } finally {
    revoking.value = false
  }
}

onMounted(() => { loadLinks() })
</script>

<style scoped>
.recipient-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.batch-result-box {
  margin-top: 14px;
  padding: 10px 12px;
  border: 1px solid var(--el-border-color-lighter);
  border-radius: 6px;
  background: var(--el-fill-color-blank);
}
.batch-result-list {
  max-height: 220px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.batch-result-row {
  display: flex;
  align-items: center;
  gap: 8px;
}
.parse-bar {
  display: flex;
  gap: 10px;
  align-items: center;
  flex-wrap: wrap;
}
.count-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 22px;
  height: 20px;
  padding: 0 7px;
  border-radius: 999px;
  background: #eef3f8;
  color: var(--gov-primary);
  font-size: 12px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}
.detail-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px 0;
  border-bottom: 1px solid var(--border-muted);
}
.detail-row.highlight {
  background: #f0fdfa;
  padding: 12px;
  border-radius: var(--radius-sm);
  border-bottom: none;
  margin: 6px 0;
}
.detail-label {
  font-size: 12px;
  color: var(--text-tertiary);
  font-weight: 600;
}
.detail-value {
  word-break: break-all;
  font-size: 14px;
  color: var(--text-primary);
}
.perm-header-box {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 12px;
  flex-wrap: wrap;
  padding: 12px 14px;
  border-radius: var(--radius-sm);
  background: var(--bg-page);
  border: 1px solid var(--border-subtle);
  margin-bottom: 14px;
}
.grant-box {
  padding: 12px 14px;
  border-radius: var(--radius-sm);
  background: #f8fafc;
  border: 1px solid var(--border-subtle);
  margin-bottom: 16px;
}
</style>
