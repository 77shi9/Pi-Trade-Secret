<template>
  <el-drawer
    :model-value="modelValue"
    :title="`权限管理 — ${activeLink?.object_name || activeLink?.server_relative_path || ''}`"
    size="820px"
    @update:model-value="v => emit('update:modelValue', v)"
  >
    <div v-if="activeLink" v-loading="loadingPerms">
      <div class="perm-header-box">
        <div style="min-width:0;flex:1">
          <div style="font-weight:700;font-size:15px;color:var(--text-primary)">
            {{ activeLink.object_name || activeLink.library }}
          </div>
          <div class="mono dim" style="margin-top:3px;word-break:break-all">
            {{ activeLink.server_relative_path }}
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

      <!-- 主体授权清单 -->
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
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api } from '@/api/governance'

import RiRadarLine from '~icons/ri/radar-line'
import RiUserAddLine from '~icons/ri/user-add-line'
import RiDeleteBin6Line from '~icons/ri/delete-bin-6-line'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  link: { type: Object, default: null },
})

const emit = defineEmits(['update:modelValue', 'link-updated'])

const activeLink = ref(null)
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

const selectedRevokeCount = computed(() =>
  selPermGrants.value.length + selPermLinks.value.length
)

watch(
  [() => props.modelValue, () => props.link?.link_id],
  async ([open]) => {
    if (open && props.link) {
      activeLink.value = props.link
      permData.value = null
      selPermGrants.value = []
      selPermLinks.value = []
      grantEmail.value = ''
      grantRole.value = 'read'
      await fetchPermissions('auto')
    }
  },
  { immediate: true }
)

function clearPermSelection() {
  permGrantTable.value?.clearSelection()
  permLinkTable.value?.clearSelection()
  selPermGrants.value = []
  selPermLinks.value = []
}

async function fetchPermissions(mode) {
  if (!activeLink.value) return
  loadingPerms.value = true
  clearPermSelection()
  try {
    const res = await api(`/api/note/links/${activeLink.value.link_id}/permissions?mode=${mode}`)
    permData.value = res
    if (res.link) {
      activeLink.value = res.link
      emit('link-updated', res.link)
    }
  } catch (e) {
    ElMessage.error(`读取权限失败：${e}`)
  } finally {
    loadingPerms.value = false
  }
}

async function submitGrant(confirm) {
  const email = grantEmail.value.trim()
  if (!email || !email.includes('@')) {
    ElMessage.warning('请输入有效的用户邮箱')
    return
  }
  granting.value = true
  try {
    const res = await api(`/api/note/links/${activeLink.value.link_id}/permissions/grant`, {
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
      `确定为 ${email} 授予「${activeLink.value?.object_name || activeLink.value?.server_relative_path}」的 ${grantRole.value} 权限？操作将写入审计日志。`,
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
    const res = await api(`/api/note/links/${activeLink.value.link_id}/permissions/revoke`, {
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
      `确定撤销「${activeLink.value?.object_name || activeLink.value?.server_relative_path}」上选中的 ${count} 项直接权限/共享链接？操作将写入审计日志。`,
      '撤销确认',
      { type: 'warning', confirmButtonText: '确认撤销', cancelButtonText: '取消' }
    )
  } catch { return }
  await submitRevoke(true)
}

async function confirmRemoveRecipient(linkRow, rec) {
  const email = (rec?.email || '').trim()
  if (!email || !activeLink.value) return
  try {
    await ElMessageBox.confirm(
      `确定从该共享链接中移出 ${email}？移出后其余 ${(linkRow.recipients || []).length - 1} 人仍可访问，操作将写入审计日志。`,
      '移出单人确认',
      { type: 'warning', confirmButtonText: '确认移出', cancelButtonText: '取消' }
    )
  } catch { return }
  revoking.value = true
  try {
    const res = await api(`/api/note/links/${activeLink.value.link_id}/permissions/remove-recipient`, {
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

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制')
  } catch { ElMessage.error('复制失败') }
}
</script>

<style scoped>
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
  background: #f0f9ff;
  border: 1px solid #bae6fd;
  margin-bottom: 16px;
}
.recipient-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
</style>
