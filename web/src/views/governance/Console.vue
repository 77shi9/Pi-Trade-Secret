<template>
  <div class="page">
    <PageHeader title="治理操作台" subtitle="生成清除方案、预览执行、验证零残留（写操作需二次确认）" />
    <el-alert type="warning" :closable="false" style="margin-bottom:12px"
              title="安全说明：清除操作默认预览；真正执行需要二次确认并写入审计日志。系统组与 M365 组不会被自动修改。" />

    <el-card>
      <div style="display:flex;gap:10px">
        <el-input v-model="email" placeholder="输入要清权的成员邮箱" style="max-width:380px" clearable @keyup.enter="makePlan" />
        <el-button type="primary" :loading="planning" @click="makePlan">生成清除方案</el-button>
      </div>
    </el-card>

    <template v-if="plan">
      <div class="section-title">方案 {{ plan.operation_id }} —— {{ plan.summary.total }} 项操作</div>
      <el-table :data="plan.operations" size="small" stripe border>
        <el-table-column label="#" width="50"><template #default="{$index}">{{ $index + 1 }}</template></el-table-column>
        <el-table-column prop="op" label="操作" min-width="230" />
        <el-table-column label="方式" width="90">
          <template #default="{row}">
            <el-tag size="small" :type="row.method === 'graph' ? 'success' : row.method === 'rest' ? 'primary' : 'info'">
              {{ row.method || '—' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="目标" min-width="300">
          <template #default="{row}">{{ row.path || row.group || row.link || '' }}</template>
        </el-table-column>
        <el-table-column label="执行" width="130">
          <template #default="{row}">
            <template v-if="row.ui_links">
              <el-link type="primary" :href="row.ui_links.permission_page_filtered || row.ui_links.permission_page || row.ui_links.group_page || row.ui_links.item_url"
                       target="_blank">网页办理 ↗</el-link>
            </template>
            <span v-else-if="row.op.startsWith('skip')" class="mono">—</span>
            <span v-else class="op-auto">自动</span>
          </template>
        </el-table-column>
      </el-table>

      <div style="margin-top:14px;display:flex;gap:10px">
        <el-button @click="apply(false)" :loading="applying">仅预览（dry-run）</el-button>
        <el-button type="danger" :disabled="!plan.summary.executable" :loading="applying" @click="confirmApply">
          执行清理（{{ plan.summary.executable }} 项自动操作）
        </el-button>
        <el-button v-if="applied" type="success" :loading="verifying" @click="doVerify">
          验证零残留（会复扫全站，约需数分钟）
        </el-button>
      </div>

      <el-alert v-if="applySummary" :type="applySummary.failed ? 'error' : 'success'" :closable="false" style="margin-top:12px"
                :title="`执行 ${applySummary.executed} 项：成功 ${applySummary.ok} / 失败 ${applySummary.failed} / 跳过 ${applySummary.skipped}`" />

      <template v-if="verifyResult">
        <el-alert :type="verifyResult.residual ? 'warning' : 'success'" :closable="false" style="margin-top:12px"
                  :title="verifyResult.residual ? '仍有残留' : '✅ 零残留验证通过'"
                  :description="`清除后状态：${JSON.stringify(verifyResult.after)}`" />
      </template>
      <el-alert v-else-if="verifying" type="info" :closable="false" style="margin-top:12px"
                title="正在复扫验证…全站扫描需要数分钟，请勿关闭页面" />
    </template>
  </div>
</template>

<script setup>
import { onSiteChanged } from '@/siteState'
import { ref } from 'vue'
import { ElMessageBox, ElMessage } from 'element-plus'
import { api } from '@/api/governance'
import PageHeader from '@/components/governance/PageHeader.vue'

const email = ref('')
const plan = ref(null)
const planning = ref(false)
const applying = ref(false)
const applied = ref(false)
const verifying = ref(false)
const applySummary = ref(null)
const verifyResult = ref(null)

async function makePlan() {
  if (!email.value) return
  planning.value = true
  plan.value = null; applySummary.value = null; verifyResult.value = null; applied.value = false
  try { plan.value = await api('/api/plans', { method: 'POST', body: JSON.stringify({ email: email.value }) }) }
  catch (e) { ElMessage.error(String(e)) }
  finally { planning.value = false }
}

async function apply(confirm) {
  applying.value = true
  try {
    const res = await api('/api/apply', {
      method: 'POST',
      body: JSON.stringify({ plan: plan.value, confirm })
    })
    applySummary.value = res.summary
    applied.value = res.apply_changes
    if (!confirm) ElMessage.info('预览完成，未执行任何写操作')
  } catch (e) { ElMessage.error(String(e)) }
  finally { applying.value = false }
}

async function confirmApply() {
  try {
    await ElMessageBox.confirm(
      `将以 ${email.value} 为目标执行 ${plan.value.summary.executable} 项写操作（删除直接授权/更新链接）。确认执行？`,
      '执行确认', { type: 'warning', confirmButtonText: '确认执行', cancelButtonText: '取消' })
  } catch { return }
  await apply(true)
}

async function doVerify() {
  verifying.value = true
  try {
    verifyResult.value = await api('/api/verify', {
      method: 'POST', body: JSON.stringify({ email: email.value })
    })
  } catch (e) { ElMessage.error(String(e)) }
  finally { verifying.value = false }
}

// 站点切换时清空当前方案（避免跨站点误操作）
onSiteChanged(() => { plan.value = null; applySummary.value = null; verifyResult.value = null })
</script>
