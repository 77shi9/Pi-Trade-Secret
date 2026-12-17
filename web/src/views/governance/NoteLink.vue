<template>
  <div class="page-view">
    <PageHeader title="链接解析"
                subtitle="粘贴 OneNote / SharePoint 分享链接 → 得到实际存储地址与可打开的链接（纯解析，不访问租户）" />

    <el-card shadow="never">
      <div style="display:flex;gap:10px;align-items:flex-start;flex-wrap:wrap">
        <el-input v-model="link" placeholder="粘贴分享链接，如 https://danfoss.sharepoint.com/:o:/r/sites/..."
                  style="flex:1;min-width:420px" clearable @keyup.enter="resolve" />
        <el-button type="primary" :loading="loading" @click="resolve">解析</el-button>
      </div>
      <div class="dim" style="font-size:12px;margin-top:8px">
        支持：/:o:/ 等原生分享链接（含只读 :b:）、直接粘贴 SharePoint 存储地址。
        OneNote 客户端的 sourcedoc/resid 形态路径不在 URL 里，暂不支持——请改从浏览器地址栏复制。
      </div>
    </el-card>

    <el-card shadow="never" style="margin-top:16px" v-if="result">
      <template #header>
        <span style="font-weight:700;font-size:16px">✅ 解析结果（{{ result.form === 'native_share' ? '原生分享链接' : result.form === 'direct_url' ? '存储地址（已规范化）' : result.form }}）</span>
      </template>
      <div class="result-row">
        <div class="result-label">站点</div>
        <div class="result-value">
          {{ result.site_name }}
          <el-link type="primary" :href="result.site_url" target="_blank" style="margin-left:8px">打开站点 ↗</el-link>
        </div>
      </div>
      <div class="result-row">
        <div class="result-label">文档库</div>
        <div class="result-value">{{ result.library || '—' }}</div>
      </div>
      <div class="result-row">
        <div class="result-label">对象</div>
        <div class="result-value">{{ result.object_name || '—' }}</div>
      </div>
      <div class="result-row">
        <div class="result-label">服务器相对路径</div>
        <div class="result-value mono">{{ result.server_relative_path }}</div>
      </div>
      <div class="result-row" v-if="result.item_guid">
        <div class="result-label">DriveItem GUID</div>
        <div class="result-value mono">{{ result.item_guid }}</div>
      </div>
      <div class="result-row highlight">
        <div class="result-label">SharePoint 存储位置</div>
        <div class="result-value">
          <el-link type="primary" :href="result.storage_url" target="_blank"
                   style="font-size:14px">打开存储位置（父文件夹）↗</el-link>
          <el-button size="small" text type="primary" style="margin-left:10px"
                     @click="copy(result.storage_url)">复制</el-button>
        </div>
      </div>
      <div class="result-row" v-if="result.library_url && result.library_url !== result.storage_url">
        <div class="result-label">文档库</div>
        <div class="result-value">
          <el-link type="primary" :href="result.library_url" target="_blank">打开 {{ result.library }} ↗</el-link>
        </div>
      </div>
      <div class="dim" style="font-size:12px;margin-top:8px">{{ result.notes }}</div>
    </el-card>

    <el-alert v-if="error" type="error" :closable="false" style="margin-top:16px"
              :title="error" />
    <el-empty v-else-if="!result && !loading" description="粘贴链接后点击解析"
              :image-size="60" />
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '@/api/governance'
import PageHeader from '@/components/governance/PageHeader.vue'

const link = ref('')
const result = ref(null)
const error = ref('')
const loading = ref(false)

async function resolve() {
  const value = link.value.trim()
  if (!value) return
  loading.value = true
  error.value = ''
  result.value = null
  try {
    result.value = await api('/api/note/resolve', {
      method: 'POST', body: JSON.stringify({ link: value })
    })
  } catch (e) { error.value = String(e) }
  finally { loading.value = false }
}

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text)
    ElMessage.success('已复制')
  } catch { ElMessage.error('复制失败') }
}
</script>

<style scoped>
.result-row {
  display: flex; gap: 16px; align-items: baseline;
  padding: 10px 0; border-bottom: 1px solid #f1f5f9;
}
.result-row.highlight { background: #f0fdf4; padding: 12px; border-radius: 8px; border-bottom: none; }
.result-label {
  width: 150px; flex: none; font-size: 12px; color: #9ca3af;
  font-weight: 600; text-transform: uppercase; letter-spacing: .3px;
}
.result-value { word-break: break-all; font-size: 14px; }
.mono { font-family: ui-monospace, Consolas, monospace; }
</style>
