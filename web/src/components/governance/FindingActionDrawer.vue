<template>
  <el-drawer
    :model-value="modelValue"
    title="违规详情"
    size="440px"
    @update:model-value="v => emit('update:modelValue', v)"
  >
    <template v-if="finding">
      <div class="detail-block">
        <div class="detail-label">检测结果</div>
        <div>
          <el-tag size="small" :type="sevType(finding.severity)" effect="dark">
            {{ sevLabel(finding.severity) }}
          </el-tag>
          <el-tag size="small" style="margin-left:6px">{{ typeLabel(finding.finding_type) }}</el-tag>
        </div>
      </div>

      <div class="detail-block">
        <div class="detail-label">区域</div>
        <div>{{ finding.zone_name }}</div>
      </div>

      <div class="detail-block">
        <div class="detail-label">资源完整路径</div>
        <div class="mono" style="word-break:break-all">{{ finding.object_path || '—' }}</div>
      </div>

      <div class="detail-block">
        <div class="detail-label">授权主体</div>
        <div>
          {{ finding.principal_email || finding.principal_name || finding.principal_key || '—' }}
          <span v-if="finding.principal_key" class="mono dim">（{{ finding.principal_key }}）</span>
        </div>
      </div>

      <div class="detail-block">
        <div class="detail-label">权限</div>
        <div>{{ finding.roles || '—' }}</div>
      </div>

      <div class="detail-block" v-if="finding.link_id">
        <div class="detail-label">链接</div>
        <div class="mono">
          ID {{ finding.link_id }} · {{ finding.link_type }} /
          {{ { anonymous: '任何人', organization: '全组织', users: '指定人' }[finding.link_scope] || finding.link_scope }}
        </div>
      </div>

      <div class="detail-block">
        <div class="detail-label">触发规则</div>
        <div>{{ detailText(finding) || '—' }}</div>
        <div
          v-for="(v, k) in finding.detail"
          :key="k"
          class="dim mono"
          style="font-size:12px;margin-top:4px;word-break:break-all"
        >
          {{ k }}: {{ JSON.stringify(v) }}
        </div>
      </div>

      <div class="detail-block">
        <div class="detail-label">治理状态</div>
        <div>
          <el-tag size="small" :type="govTagType(finding.status)">
            {{ GOV_STATUS[finding.status]?.label || finding.status }}
          </el-tag>
          <span class="dim" style="margin-left:6px">{{ GOV_STATUS[finding.status]?.hint }}</span>
        </div>
      </div>

      <div class="detail-block">
        <div class="detail-label">核查来源</div>
        <div>{{ finding.check_mode === 'live' ? '实时核查' : '基线核查' }} · {{ fmt(finding.checked_at, true) }}</div>
        <div class="dim mono" style="font-size:12px">{{ finding.check_run_id }}</div>
      </div>

      <div v-if="finding.status !== 'resolved'" class="drawer-actions">
        <el-button size="small" @click="emit('mark-status', { finding, status: 'acknowledged' })">
          标记已确认
        </el-button>
        <el-button size="small" @click="emit('mark-status', { finding, status: 'dismissed' })">
          忽略
        </el-button>
        <el-button size="small" type="danger" @click="emit('remediate', finding)">
          生成清除方案
        </el-button>
      </div>
    </template>
  </el-drawer>
</template>

<script setup>
import { fmt } from '@/api/governance'

defineProps({
  modelValue: { type: Boolean, default: false },
  finding: { type: Object, default: null },
})

const emit = defineEmits(['update:modelValue', 'mark-status', 'remediate'])

const SEV = {
  critical: { label: '严重', type: 'danger' },
  high: { label: '高危', type: 'warning' },
  medium: { label: '中危', type: 'primary' },
  info: { label: '提示', type: 'info' },
}
const TYPES = {
  extra_principal: '名单外授权',
  excess_role: '权限超标',
  disallowed_link: '违规链接',
  unverifiable: '不可核验盲区',
}
const GOV_STATUS = {
  open:         { label: '未处理', hint: '尚未处理' },
  acknowledged: { label: '已确认', hint: '已知晓，但授权仍存在，尚未清理' },
  dismissed:    { label: '已忽略', hint: '人工判定无需处理' },
  resolved:     { label: '已解决', hint: '已通过清除方案移除' },
}

const govTagType = (s) => ({ open: 'warning', acknowledged: 'primary', dismissed: 'info', resolved: 'success' }[s] || 'info')
const sevType = (s) => SEV[s]?.type || 'info'
const sevLabel = (s) => SEV[s]?.label || s
const typeLabel = (t) => TYPES[t] || t

function detailText(row) {
  const d = row.detail || {}
  if (d.reason) return d.reason
  if (d.allowed_ceiling) return `允许上限 ${d.allowed_ceiling}，超出：${(d.excess_roles || []).join('/')}`
  if (d.note) return d.note
  return d.offending_recipients?.length
    ? `名单外收件人：${d.offending_recipients.map(r => r.email).join(', ')}`
    : '—'
}
</script>

<style scoped>
.detail-block {
  padding: 10px 0;
  border-bottom: 1px solid var(--border-subtle);
}
.detail-label {
  font-size: 12px;
  color: var(--text-tertiary);
  margin-bottom: 4px;
}
.drawer-actions {
  margin-top: 18px;
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
</style>
