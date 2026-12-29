<template>
  <el-dialog
    :model-value="modelValue"
    title="清理方案预览"
    width="800px"
    @update:model-value="v => emit('update:modelValue', v)"
  >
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
          <el-tag
            size="small"
            :type="row.method === 'graph' ? 'success' : row.method === 'rest' ? 'primary' : 'info'"
          >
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
          <span v-if="row.impact?.covered_objects != null">
            统计覆盖 {{ row.impact.covered_objects }} 项对象（含继承下游）
          </span>
          <span v-if="row.impact?.group_members != null">
            影响组内 {{ row.impact.group_members }} 名成员
          </span>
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
          >
            网页办理 ↗
          </el-link>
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
      <el-button @click="emit('update:modelValue', false)">取消</el-button>
      <el-button :loading="applying" @click="emit('dry-run')">仅预览（dry-run）</el-button>
      <el-button type="danger" :loading="applying" @click="handleConfirmApply">
        确认执行（{{ plan?.summary?.auto_operations || 0 }} 项自动操作）
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed } from 'vue'
import { ElMessageBox } from 'element-plus'
import PathText from '@/components/governance/PathText.vue'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  plan: { type: Object, default: null },
  principalLabel: { type: String, default: '' },
  applying: { type: Boolean, default: false },
})

const emit = defineEmits(['update:modelValue', 'dry-run', 'confirm-apply'])

const uniqueTargets = computed(() => {
  const ops = props.plan?.operations || []
  return new Set(ops.map(o => o.path || o.group || o.link_id || o.principal_key || '')).size
})

async function handleConfirmApply() {
  const auto = props.plan?.summary?.auto_operations || 0
  try {
    await ElMessageBox.confirm(
      `将对 ${props.principalLabel || '目标主体'} 执行 ${auto} 项写操作` +
      `（撤销授权 / 移出组 / 清理链接）。每步写入审计日志。确认执行？`,
      '执行确认',
      { type: 'warning', confirmButtonText: '确认执行', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  emit('confirm-apply')
}
</script>
