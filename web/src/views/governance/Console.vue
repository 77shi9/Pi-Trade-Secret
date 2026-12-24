<template>
  <div class="page-view">
    <PageHeader
      title="治理操作台"
      subtitle="选成员或组 → 查看其全部权限 → 勾选清理（预览默认，执行需二次确认并写入审计）"
    />

    <el-alert
      type="warning"
      :closable="false"
      style="margin-bottom:16px"
      title="安全说明：勾选只生成方案；执行前可 dry-run 预览。组授权移除影响组内全部成员，界面会显示影响面。"
    />

    <div class="console-grid">
      <!-- 左：成员 / 组列表 -->
      <el-card shadow="never" class="gov-card">
        <template #header>
          <el-tabs v-model="listTab" style="margin-bottom:-14px">
            <el-tab-pane name="members">
              <template #label>
                <span class="tab-label">
                  <RiUserLine class="inline-icon" />
                  成员
                  <span class="tab-count">{{ members.length }}</span>
                </span>
              </template>
            </el-tab-pane>
            <el-tab-pane name="groups">
              <template #label>
                <span class="tab-label">
                  <RiGroupLine class="inline-icon" />
                  组
                  <span class="tab-count">{{ groups.length }}</span>
                </span>
              </template>
            </el-tab-pane>
          </el-tabs>
        </template>

        <el-input
          v-model="listFilter"
          placeholder="搜索邮箱 / 姓名 / 组名"
          clearable
          style="margin-bottom:12px"
        >
          <template #prefix>
            <RiSearchLine class="inline-icon" style="color:var(--text-tertiary)" />
          </template>
        </el-input>

        <div class="pick-list">
          <template v-if="listTab === 'members'">
            <div
              v-for="m in filteredMembers"
              :key="m.key"
              class="pick-row"
              :class="{ active: selectedKey === m.key }"
              @click="selectPrincipal(m.key)"
            >
              <div class="pick-avatar">{{ initials(m.name || m.email || m.key) }}</div>
              <div class="pick-info">
                <div class="pick-name">{{ m.name || m.email || m.key }}</div>
                <div class="pick-sub">{{ m.email || m.key }}</div>
                <div class="pick-tags" v-if="m.group_count || m.direct_grant_count || m.links_owned">
                  <el-tag size="small" type="info" v-if="m.group_count">{{ m.group_count }} 组</el-tag>
                  <el-tag size="small" type="warning" v-if="m.direct_grant_count">
                    {{ m.direct_grant_count }} 直接授权
                  </el-tag>
                  <el-tag size="small" v-if="m.links_owned">{{ m.links_owned }} 链接</el-tag>
                </div>
              </div>
            </div>
            <el-empty v-if="!filteredMembers.length" description="无匹配成员" :image-size="44" />
          </template>
          <template v-else>
            <div
              v-for="g in filteredGroups"
              :key="g.group_id"
              class="pick-row"
              :class="{ active: selectedKey === groupKey(g) }"
              @click="selectPrincipal(groupKey(g))"
            >
              <div class="pick-avatar group"><RiGroupLine /></div>
              <div class="pick-info">
                <div class="pick-name">
                  <span>{{ g.group_name }}</span>
                  <el-tag v-if="g.is_system" size="small" type="info" style="margin-left:6px">系统组</el-tag>
                </div>
                <div class="pick-sub">ID {{ g.group_id }} · {{ g.member_count }} 名成员</div>
              </div>
            </div>
            <el-empty v-if="!filteredGroups.length" description="无匹配站点组" :image-size="44" />
          </template>
        </div>
      </el-card>

      <!-- 右：权限清单 + 勾选 -->
      <el-card shadow="never" class="gov-card" v-loading="loadingGrants">
        <template #header>
          <div class="card-header-bar">
            <span class="card-title">
              <RiShieldKeyholeLine class="card-title-icon" />
              {{ selectedPrincipal ? `权限清单 — ${selectedPrincipal.display_name || selectedPrincipal.principal_key}` : '权限清单（先在左侧选择成员或组）' }}
            </span>
            <span v-if="selectionCount" class="dim">已勾选 {{ selectionCount }} 项</span>
          </div>
        </template>

        <template v-if="selectedKey && grantsReport">
          <!-- 直接授权 -->
          <div class="section-title" style="margin-top:0">直接授权（{{ grantsReport.grants.length }}）</div>
          <el-table
            :data="grantsReport.grants"
            size="small"
            border
            @selection-change="s => selGrants = s"
            ref="grantTable"
          >
            <el-table-column type="selection" width="42" />
            <el-table-column label="位置" min-width="180">
              <template #default="{ row }"><PathText :path="row.root_path" /></template>
            </el-table-column>
            <el-table-column prop="roles" label="角色" width="110" />
            <el-table-column label="方式" width="84" align="center">
              <template #default="{ row }">
                <el-tag size="small" :type="row.auto === 'graph' ? 'success' : row.auto === 'rest' ? 'primary' : 'info'">
                  {{ { graph: '自动', rest: '自动', manual: '手动' }[row.auto] }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="影响面" width="130">
              <template #default="{ row }">覆盖 {{ row.covered_objects }} 项</template>
            </el-table-column>
          </el-table>

          <!-- 组成员身份（仅用户） -->
          <template v-if="grantsReport.group_memberships.length">
            <div class="section-title">
              站点组成员身份（{{ grantsReport.group_memberships.length }}）
            </div>
            <el-table
              :data="grantsReport.group_memberships"
              size="small"
              border
              @selection-change="s => selGroups = s"
              ref="groupTable"
            >
              <el-table-column type="selection" width="42" />
              <el-table-column prop="group_name" label="组" min-width="180" />
              <el-table-column label="方式" width="84" align="center">
                <template #default><el-tag size="small" type="primary">自动</el-tag></template>
              </el-table-column>
              <el-table-column label="说明" min-width="180">
                <template #default>将此人移出该组（影响组内全部访问）</template>
              </el-table-column>
            </el-table>
          </template>

          <!-- 共享链接（仅用户） -->
          <template v-if="grantsReport.links.length">
            <div class="section-title">共享链接（{{ grantsReport.links.length }}）</div>
            <el-table
              :data="grantsReport.links"
              size="small"
              border
              @selection-change="s => selLinks = s"
              ref="linkTable"
            >
              <el-table-column type="selection" width="42" />
              <el-table-column label="位置" min-width="180">
                <template #default="{ row }"><PathText :path="row.root_path" /></template>
              </el-table-column>
              <el-table-column label="链接" width="150">
                <template #default="{ row }">
                  {{ row.link_type }} / {{ { anonymous: '任何人', organization: '全组织', users: '指定人' }[row.link_scope] || row.link_scope }}
                </template>
              </el-table-column>
              <el-table-column label="身份" width="100" align="center">
                <template #default="{ row }">
                  <el-tag size="small" :type="row.is_recipient ? 'primary' : 'info'">
                    {{ row.is_recipient ? '收件人' : '创建者' }}
                  </el-tag>
                </template>
              </el-table-column>
            </el-table>
          </template>

          <div v-if="!selectionCount" class="hint-footer">
            勾选需要清理的授权、组成员身份或共享链接，将弹出吸底操作栏生成清理方案（预览默认，全程审计）
          </div>
        </template>
        <el-empty
          v-else-if="!loadingGrants"
          description="左侧选择成员或组后显示其权限"
          :image-size="60"
        />

        <el-alert
          v-if="lastResult"
          type="success"
          :closable="true"
          style="margin-top:14px"
          @close="lastResult = null"
        >
          <template #title>
            上次执行：成功 {{ lastResult.ok }} / 失败 {{ lastResult.failed }}
            <el-button link type="primary" style="margin-left:8px" @click="router.push('/audit')">
              查看操作日志
              <RiArrowRightLine class="inline-icon" style="margin-left:3px" />
            </el-button>
          </template>
        </el-alert>
      </el-card>
    </div>

    <!-- 吸底浮动操作栏 -->
    <div v-if="selectionCount > 0" class="sticky-action-bar">
      <div class="sticky-action-info">
        <span class="sticky-count-pill">{{ selectionCount }}</span>
        <span>
          已勾选待清理项（直接授权 {{ selGrants.length }} · 站点组 {{ selGroups.length }} · 共享链接 {{ selLinks.length }}）
        </span>
      </div>
      <div class="sticky-action-btns">
        <el-button size="default" plain @click="clearSelection">
          <RiCloseLine class="btn-icon" />
          清空勾选
        </el-button>
        <el-button type="danger" size="default" :loading="planning" @click="makePlan">
          <RiDeleteBin6Line class="btn-icon" />
          生成清理方案（{{ selectionCount }} 项）
        </el-button>
      </div>
    </div>

    <!-- 方案预览 -->
    <el-dialog v-model="planDialog" title="清理方案预览" width="800px">
      <el-alert v-if="plan" type="warning" :closable="false" style="margin-bottom:12px">
        <template #title>
          执行前汇总：勾选 {{ plan.summary.selected }} 项 ｜ 涉及资源
          {{ uniqueTargets }} 个 ｜ 可自动执行 {{ plan.summary.auto_operations }} 项 ｜
          需人工处理 {{ plan.summary.manual_operations }} 项
          <span v-if="plan.skipped?.length"> ｜ 无效跳过 {{ plan.skipped.length }} 项</span>
        </template>
        <div class="dim" style="font-size:12px;margin-top:4px">
          operation_id: {{ plan.operation_id }}。"统计覆盖"为该作用域自身 + 继承下游的对象数；
          组授权移除影响该组全部成员。所有写入进入审计日志。
        </div>
      </el-alert>
      <el-table :data="plan?.operations || []" size="small" border>
        <el-table-column prop="op" label="操作" min-width="210" />
        <el-table-column label="方式" width="80" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="row.method === 'graph' ? 'success' : row.method === 'rest' ? 'primary' : 'info'">
              {{ row.method || '—' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="目标" min-width="220">
          <template #default="{ row }">
            <PathText v-if="row.path" :path="row.path" />
            <span v-else>{{ row.group || row.principal_key || row.link_id || '' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="影响面" min-width="170">
          <template #default="{ row }">
            <span v-if="row.impact?.covered_objects != null">统计覆盖 {{ row.impact.covered_objects }} 项对象（含继承下游）</span>
            <span v-if="row.impact?.group_members != null">影响组内 {{ row.impact.group_members }} 名成员</span>
            {{ row.impact?.note || row.note || '' }}
          </template>
        </el-table-column>
        <el-table-column label="手动" width="100" align="center">
          <template #default="{ row }">
            <el-link
              v-if="row.ui_links?.permission_page || row.ui_links?.item_url"
              type="primary"
              :href="row.ui_links.permission_page_filtered || row.ui_links.permission_page || row.ui_links.item_url"
              target="_blank"
            >网页办理 ↗</el-link>
            <span v-else class="dim">—</span>
          </template>
        </el-table-column>
      </el-table>
      <el-alert
        v-if="plan?.skipped?.length"
        type="warning"
        :closable="false"
        style="margin-top:10px"
        :title="`${plan.skipped.length} 项被跳过（无效或缺少标识）`"
      />
      <template #footer>
        <el-button @click="planDialog = false">取消</el-button>
        <el-button @click="applyPlan(false)" :loading="applying">仅预览（dry-run）</el-button>
        <el-button type="danger" :loading="applying" @click="confirmApplyPlan">
          确认执行（{{ plan?.summary?.auto_operations || 0 }} 项自动操作）
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onUnmounted, ref, watch } from 'vue'
import { selectedSite, siteParam, onSiteChanged } from '@/siteState'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRouter } from 'vue-router'
import { api } from '@/api/governance'
import PageHeader from '@/components/governance/PageHeader.vue'
import PathText from '@/components/governance/PathText.vue'

import RiUserLine from '~icons/ri/user-line'
import RiGroupLine from '~icons/ri/group-line'
import RiSearchLine from '~icons/ri/search-line'
import RiShieldKeyholeLine from '~icons/ri/shield-keyhole-line'
import RiDeleteBin6Line from '~icons/ri/delete-bin-6-line'
import RiCloseLine from '~icons/ri/close-line'
import RiArrowRightLine from '~icons/ri/arrow-right-line'

const listTab = ref('members')
const listFilter = ref('')
const members = ref([])
const groups = ref([])
const selectedKey = ref('')
const selectedPrincipal = ref(null)
const grantsReport = ref(null)
const loadingGrants = ref(false)

const grantTable = ref(null)
const groupTable = ref(null)
const linkTable = ref(null)
const selGrants = ref([])
const selGroups = ref([])
const selLinks = ref([])
const planDialog = ref(false)
const plan = ref(null)
const planning = ref(false)
const applying = ref(false)
const lastResult = ref(null)
const router = useRouter()

const selectionCount = computed(() =>
  selGrants.value.length + selGroups.value.length + selLinks.value.length
)

const uniqueTargets = computed(() => {
  const ops = plan.value?.operations || []
  return new Set(ops.map(o => o.path || o.group || o.link_id || o.principal_key || '')).size
})

const filteredMembers = computed(() => {
  const q = listFilter.value.trim().toLowerCase()
  if (!q) return members.value
  return members.value.filter(m =>
    (m.email || '').toLowerCase().includes(q) ||
    (m.name || '').toLowerCase().includes(q)
  )
})

const filteredGroups = computed(() => {
  const q = listFilter.value.trim().toLowerCase()
  if (!q) return groups.value
  return groups.value.filter(g =>
    (g.group_name || '').toLowerCase().includes(q)
  )
})

function initials(str) {
  const s = (str || '?').trim()
  if (/[\u4e00-\u9fa5]/.test(s)) return s.slice(-2)
  const parts = s.split(/[\s.@_-]+/).filter(Boolean)
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase()
  return s.slice(0, 2).toUpperCase()
}

function clearSelection() {
  grantTable.value?.clearSelection()
  groupTable.value?.clearSelection()
  linkTable.value?.clearSelection()
  selGrants.value = []
  selGroups.value = []
  selLinks.value = []
}

/** 站点组的键带站点（不同站点的 3 号组是不同的组） */
function groupKey(g) { return 'spgroup:' + g.site_id + ':' + g.group_id }

async function loadLists() {
  if (!selectedSite.value) return
  try {
    const q = new URLSearchParams(siteParam())
    const [m, g] = await Promise.all([
      api(`/api/members${q.toString() ? '?' + q : ''}`),
      api(`/api/groups${q.toString() ? '?' + q : ''}`),
    ])
    members.value = m.members || []
    groups.value = g.groups || []
  } catch (e) { ElMessage.error(String(e)) }
}

async function selectPrincipal(key) {
  selectedKey.value = key
  grantsReport.value = null
  selGrants.value = []; selGroups.value = []; selLinks.value = []
  loadingGrants.value = true
  try {
    const params = new URLSearchParams({ ...siteParam(), key })
    const q = params.toString()
    const data = await api(`/api/principals/${encodeURIComponent(key)}/grants${q ? '?' + q : ''}`)
    grantsReport.value = data
    selectedPrincipal.value = data.principal
  } catch (e) { ElMessage.error(String(e)) }
  finally { loadingGrants.value = false }
}

async function makePlan() {
  const selection = [
    ...selGrants.value.map(g => ({ kind: 'grant', scope_id: g.scope_id })),
    ...selGroups.value.map(g => ({ kind: 'group_member', group_id: g.group_id })),
    ...selLinks.value.map(l => ({ kind: 'link', link_id: l.link_id })),
  ]
  if (!selection.length || !selectedKey.value) return
  planning.value = true
  plan.value = null
  try {
    plan.value = await api('/api/grants/remediate', {
      method: 'POST',
      body: JSON.stringify({ principal_key: selectedKey.value, selection })
    })
    planDialog.value = true
  } catch (e) { ElMessage.error(String(e)) }
  finally { planning.value = false }
}

async function applyPlan(confirm) {
  applying.value = true
  try {
    const res = await api('/api/apply', {
      method: 'POST', body: JSON.stringify({ plan: plan.value, confirm })
    })
    const s = res.summary
    if (!confirm) {
      ElMessage.info(`预览完成：将执行 ${s.executed} 项（未写任何数据）`)
    } else {
      lastResult.value = { ...s, operation_id: plan.value?.operation_id }
      ElMessage.success(`执行 ${s.executed} 项：成功 ${s.ok} / 失败 ${s.failed} —— 已写入审计日志`)
      planDialog.value = false
      if (selectedKey.value) selectPrincipal(selectedKey.value)
      loadLists()
    }
  } catch (e) { ElMessage.error(String(e)) }
  finally { applying.value = false }
}

async function confirmApplyPlan() {
  const auto = plan.value?.summary?.auto_operations || 0
  try {
    await ElMessageBox.confirm(
      `将对 ${selectedPrincipal.value?.display_name || selectedKey.value} 执行 ${auto} 项写操作` +
      `（撤销授权 / 移出组 / 清理链接）。每步写入审计日志。确认执行？`,
      '执行确认', { type: 'warning', confirmButtonText: '确认执行', cancelButtonText: '取消' }
    )
  } catch { return }
  await applyPlan(true)
}

watch(selectedSite, () => {
  selectedKey.value = ''; grantsReport.value = null; selectedPrincipal.value = null
  clearSelection()
  loadLists()
})
const unsubSite = onSiteChanged(() => {
  selectedKey.value = ''; grantsReport.value = null; selectedPrincipal.value = null
  clearSelection()
  loadLists()
})
onUnmounted(() => { unsubSite?.() })
loadLists()
</script>

<style scoped>
.console-grid {
  display: grid;
  grid-template-columns: 4fr 8fr;
  gap: 16px;
  align-items: start;
}
@media (max-width: 960px) {
  .console-grid { grid-template-columns: 1fr; }
}
.tab-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.tab-count {
  font-size: 11px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: 999px;
  background: #f1f5f9;
  color: var(--text-secondary);
  font-variant-numeric: tabular-nums;
}
.pick-list {
  max-height: 580px;
  overflow: auto;
  padding-right: 2px;
}
.pick-row {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  border: 1px solid transparent;
  border-left: 3px solid transparent;
  margin-bottom: 6px;
  transition: background-color 0.15s ease, border-color 0.15s ease;
}
.pick-row:hover {
  background: var(--bg-page);
}
.pick-row.active {
  background: #eef3f8;
  border-color: #cbd5e1;
  border-left-color: var(--gov-primary);
}
.pick-avatar {
  width: 34px;
  height: 34px;
  border-radius: 9px;
  background: #e2e8f0;
  color: var(--gov-primary);
  font-size: 12px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  flex: none;
  margin-top: 1px;
}
.pick-row.active .pick-avatar {
  background: var(--gov-primary);
  color: #ffffff;
}
.pick-avatar.group {
  font-size: 16px;
}
.pick-info {
  min-width: 0;
  flex: 1;
}
.pick-name {
  font-weight: 600;
  font-size: 14px;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.pick-sub {
  font-size: 12px;
  color: var(--text-tertiary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  margin-top: 2px;
}
.pick-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 6px;
}
.hint-footer {
  margin-top: 16px;
  padding: 10px 14px;
  border-radius: var(--radius-sm);
  background: var(--bg-page);
  color: var(--text-secondary);
  font-size: 12px;
}
</style>
