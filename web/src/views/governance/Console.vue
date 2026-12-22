<template>
  <div class="page">
    <PageHeader title="治理操作台"
                subtitle="选成员或组 → 查看其全部权限 → 勾选清理（预览默认，执行需二次确认并写入审计）" />
    <el-alert type="warning" :closable="false" style="margin-bottom:12px"
              title="安全说明：勾选只生成方案；执行前可 dry-run 预览。组授权移除影响组内全部成员，界面会显示影响面。" />

    <div style="display:grid;grid-template-columns: 4fr 8fr;gap:16px">
      <!-- 左：成员 / 组列表 -->
      <el-card shadow="never">
        <template #header>
          <el-tabs v-model="listTab" style="margin-bottom:-14px">
            <el-tab-pane label="👤 成员" name="members" />
            <el-tab-pane label="👥 组" name="groups" />
          </el-tabs>
        </template>
        <el-input v-model="listFilter" placeholder="搜索邮箱 / 姓名 / 组名" clearable
                  style="margin-bottom:10px" />
        <div style="max-height:560px;overflow:auto">
          <template v-if="listTab === 'members'">
            <div v-for="m in filteredMembers" :key="m.key"
                 class="pick-row" :class="{ active: selectedKey === m.key }"
                 @click="selectPrincipal(m.key)">
              <div style="font-weight:600">{{ m.name || m.email || m.key }}</div>
              <div class="dim" style="font-size:12px">{{ m.email || m.key }}</div>
              <div style="margin-top:4px">
                <el-tag size="small" type="info" v-if="m.group_count">{{ m.group_count }} 组</el-tag>
                <el-tag size="small" type="warning" v-if="m.direct_grant_count" style="margin-left:4px">
                  {{ m.direct_grant_count }} 直接授权</el-tag>
                <el-tag size="small" v-if="m.links_owned" style="margin-left:4px">{{ m.links_owned }} 链接</el-tag>
              </div>
            </div>
            <el-empty v-if="!filteredMembers.length" description="无成员" :image-size="40" />
          </template>
          <template v-else>
            <div v-for="g in filteredGroups" :key="g.group_id"
                 class="pick-row" :class="{ active: selectedKey === groupKey(g) }"
                 @click="selectPrincipal(groupKey(g))">
              <div style="font-weight:600">{{ g.group_name }}
                <el-tag v-if="g.is_system" size="small" type="info" style="margin-left:6px">系统组</el-tag>
              </div>
              <div class="dim" style="font-size:12px">ID {{ g.group_id }} · {{ g.member_count }} 名成员</div>
            </div>
            <el-empty v-if="!filteredGroups.length" description="无组" :image-size="40" />
          </template>
        </div>
      </el-card>

      <!-- 右：权限清单 + 勾选 -->
      <el-card shadow="never" v-loading="loadingGrants">
        <template #header>
          <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
            <span style="font-weight:700;font-size:16px">
              {{ selectedPrincipal ? `权限清单 — ${selectedPrincipal.display_name || selectedPrincipal.principal_key}` : '权限清单（先在左侧选择成员或组）' }}
            </span>
            <span v-if="selectionCount" class="dim">已勾选 {{ selectionCount }} 项</span>
          </div>
        </template>
        <template v-if="selectedKey && grantsReport">
          <!-- 直接授权 -->
          <div class="section-title">直接授权（{{ grantsReport.grants.length }}）</div>
          <el-table :data="grantsReport.grants" size="small" border
                    @selection-change="s => selGrants = s" ref="grantTable">
            <el-table-column type="selection" width="40" />
            <el-table-column label="位置" min-width="160" class="mono">
              <template #default="{row}"><PathText :path="row.root_path" /></template>
            </el-table-column>
            <el-table-column prop="roles" label="角色" width="110" />
            <el-table-column label="方式" width="90">
              <template #default="{row}">
                <el-tag size="small" :type="row.auto === 'graph' ? 'success' : row.auto === 'rest' ? 'primary' : 'info'">
                  {{ { graph: '自动', rest: '自动', manual: '手动' }[row.auto] }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column label="影响面" width="130">
              <template #default="{row}">覆盖 {{ row.covered_objects }} 项</template>
            </el-table-column>
          </el-table>

          <!-- 组成员身份（仅用户） -->
          <template v-if="grantsReport.group_memberships.length">
            <div class="section-title" style="margin-top:14px">
              站点组成员身份（{{ grantsReport.group_memberships.length }}）</div>
            <el-table :data="grantsReport.group_memberships" size="small" border
                      @selection-change="s => selGroups = s" ref="groupTable">
              <el-table-column type="selection" width="40" />
              <el-table-column prop="group_name" label="组" min-width="180" />
              <el-table-column label="方式" width="90">
                <template #default><el-tag size="small" type="primary">自动</el-tag></template>
              </el-table-column>
              <el-table-column label="说明" min-width="180">
                <template #default>将此人移出该组（影响组内全部访问）</template>
              </el-table-column>
            </el-table>
          </template>

          <!-- 共享链接（仅用户） -->
          <template v-if="grantsReport.links.length">
            <div class="section-title" style="margin-top:14px">共享链接（{{ grantsReport.links.length }}）</div>
            <el-table :data="grantsReport.links" size="small" border
                      @selection-change="s => selLinks = s" ref="linkTable">
              <el-table-column type="selection" width="40" />
              <el-table-column label="位置" min-width="160" class="mono">
              <template #default="{row}"><PathText :path="row.root_path" /></template>
            </el-table-column>
              <el-table-column label="链接" width="150">
                <template #default="{row}">
                  {{ row.link_type }} / {{ { anonymous: '任何人', organization: '全组织', users: '指定人' }[row.link_scope] || row.link_scope }}
                </template>
              </el-table-column>
              <el-table-column label="身份" width="110">
                <template #default="{row}">
                  <el-tag size="small" :type="row.is_recipient ? 'primary' : 'info'">
                    {{ row.is_recipient ? '收件人' : '创建者' }}</el-tag>
                </template>
              </el-table-column>
            </el-table>
          </template>

          <div style="margin-top:16px;display:flex;gap:10px;align-items:center">
            <el-button type="danger" :disabled="!selectionCount" :loading="planning"
                       @click="makePlan">
              生成清理方案（{{ selectionCount }} 项）
            </el-button>
            <span class="dim">勾选 → 生成方案 → 预览 → 确认执行（全程审计）</span>
          </div>
        </template>
        <el-empty v-else-if="!loadingGrants" description="左侧选择成员或组后显示其权限"
                  :image-size="60" />

        <el-alert v-if="lastResult" type="success" :closable="true" style="margin-top:12px"
                  @close="lastResult = null">
          <template #title>
            上次执行：成功 {{ lastResult.ok }} / 失败 {{ lastResult.failed }}
            <el-button link type="primary" style="margin-left:8px" @click="router.push('/audit')">
              查看操作日志 →
            </el-button>
          </template>
        </el-alert>
      </el-card>
    </div>

    <!-- 方案预览 -->
    <el-dialog v-model="planDialog" title="清理方案预览" width="780px">
      <el-alert v-if="plan" type="warning" :closable="false" style="margin-bottom:10px">
        <template #title>
          执行前汇总：勾选 {{ plan.summary.selected }} 项 ｜ 涉及资源
          {{ uniqueTargets }} 个 ｜ 可自动执行 {{ plan.summary.auto_operations }} 项 ｜
          需人工处理 {{ plan.summary.manual_operations }} 项
          <span v-if="plan.skipped?.length"> ｜ 无效跳过 {{ plan.skipped.length }} 项</span>
        </template>
        <div class="dim" style="font-size:12px">
          operation_id: {{ plan.operation_id }}。"统计覆盖"为该作用域自身 + 继承下游的对象数；
          组授权移除影响该组全部成员。所有写入进入审计日志。
        </div>
      </el-alert>
      <el-table :data="plan?.operations || []" size="small" border>
        <el-table-column prop="op" label="操作" min-width="210" />
        <el-table-column label="方式" width="80">
          <template #default="{row}">
            <el-tag size="small" :type="row.method === 'graph' ? 'success' : row.method === 'rest' ? 'primary' : 'info'">
              {{ row.method || '—' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="目标" min-width="220">
          <template #default="{row}">
            <PathText v-if="row.path" :path="row.path" />
            <span v-else>{{ row.group || row.principal_key || row.link_id || '' }}</span>
          </template>
        </el-table-column>
        <el-table-column label="影响面" min-width="170">
          <template #default="{row}">
            <span v-if="row.impact?.covered_objects != null">统计覆盖 {{ row.impact.covered_objects }} 项对象（含继承下游）</span>
            <span v-if="row.impact?.group_members != null">影响组内 {{ row.impact.group_members }} 名成员</span>
            {{ row.impact?.note || row.note || '' }}
          </template>
        </el-table-column>
        <el-table-column label="手动" width="100">
          <template #default="{row}">
            <el-link v-if="row.ui_links?.permission_page || row.ui_links?.item_url" type="primary"
                     :href="row.ui_links.permission_page_filtered || row.ui_links.permission_page || row.ui_links.item_url"
                     target="_blank">网页办理 ↗</el-link>
            <span v-else>—</span>
          </template>
        </el-table-column>
      </el-table>
      <el-alert v-if="plan?.skipped?.length" type="warning" :closable="false" style="margin-top:10px"
                :title="`${plan.skipped.length} 项被跳过（无效或缺少标识）`" />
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
import { computed, ref, watch } from 'vue'
import { selectedSite, siteParam, onSiteChanged } from '@/siteState'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRouter } from 'vue-router'
import { api } from '@/api/governance'
import PageHeader from '@/components/governance/PageHeader.vue'
import PathText from '@/components/governance/PathText.vue'

const listTab = ref('members')
const listFilter = ref('')
const members = ref([])
const groups = ref([])
const selectedKey = ref('')
const selectedPrincipal = ref(null)
const grantsReport = ref(null)
const loadingGrants = ref(false)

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
  selGrants.value.length + selGroups.value.length + selLinks.value.length)

const filteredMembers = computed(() => {
  const q = listFilter.value.trim().toLowerCase()
  if (!q) return members.value
  return members.value.filter(m =>
    (m.email || '').toLowerCase().includes(q) ||
    (m.name || '').toLowerCase().includes(q))
})

const filteredGroups = computed(() => {
  const q = listFilter.value.trim().toLowerCase()
  if (!q) return groups.value
  return groups.value.filter(g =>
    (g.group_name || '').toLowerCase().includes(q))
})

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
      // 清理完成后刷新该主体权限与左侧清单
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
      '执行确认', { type: 'warning', confirmButtonText: '确认执行', cancelButtonText: '取消' })
  } catch { return }
  await applyPlan(true)
}

watch(selectedSite, () => {
  selectedKey.value = ''; grantsReport.value = null; selectedPrincipal.value = null
  loadLists()
})
onSiteChanged(() => {
  selectedKey.value = ''; grantsReport.value = null; selectedPrincipal.value = null
  loadLists()
})
loadLists()
</script>

<style scoped>
.pick-row {
  padding: 10px 12px; border-radius: 10px; cursor: pointer;
  border: 1px solid transparent; margin-bottom: 6px;
}
.pick-row:hover { background: #f9fafb; }
.pick-row.active { background: #eff6ff; border-color: #93c5fd; }
.mono { font-family: ui-monospace, Consolas, monospace; }
.section-title {
  font-weight: 700; font-size: 14px; margin-bottom: 8px;
  padding-left: 8px; border-left: 3px solid #1e3a5f;
}
</style>
