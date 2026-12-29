<template>
  <el-dialog
    :model-value="modelValue"
    title="批量导入 OneNote / SharePoint 链接"
    width="640px"
    @update:model-value="v => emit('update:modelValue', v)"
  >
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
      <el-button @click="emit('update:modelValue', false)">关闭</el-button>
      <el-button type="primary" :loading="batchImporting" @click="submitBatchImport">
        开始导入
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, watch } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '@/api/governance'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
})

const emit = defineEmits(['update:modelValue', 'imported'])

const batchText = ref('')
const batchImporting = ref(false)
const batchResult = ref(null)

watch(() => props.modelValue, (open) => {
  if (open) {
    batchResult.value = null
  }
})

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
      timeoutMs: 120000,
      body: JSON.stringify({ links: lines }),
    })
    batchResult.value = res
    ElMessage.success(`批量导入完成：新增 ${res.added}，跳过 ${res.skipped}，失败 ${res.failed}`)
    if (res.added > 0) {
      emit('imported', res)
    }
  } catch (e) {
    ElMessage.error(`批量导入失败：${e}`)
  } finally {
    batchImporting.value = false
  }
}
</script>

<style scoped>
.batch-result-box {
  margin-top: 14px;
  padding: 12px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--border-subtle);
  background: var(--bg-page);
}
.batch-result-list {
  max-height: 240px;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.batch-result-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border-radius: 6px;
  background: var(--bg-card);
  border: 1px solid var(--border-subtle);
}
</style>
