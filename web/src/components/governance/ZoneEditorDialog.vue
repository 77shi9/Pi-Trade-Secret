<template>
  <el-dialog
    :model-value="modelValue"
    title="新建受保护区域"
    width="520px"
    @update:model-value="v => emit('update:modelValue', v)"
  >
    <el-form label-width="90px">
      <el-form-item label="区域名称">
        <el-input v-model="form.name" placeholder="如 TS-L1 核心配方区" />
      </el-form-item>
      <el-form-item label="目录路径">
        <el-autocomplete
          v-model="form.folder_path"
          style="width:100%"
          :fetch-suggestions="searchFolders"
          value-key="path"
          :trigger-on-focus="false"
          clearable
          placeholder="粘贴完整 URL（自动解析）或输入关键字选目录，如 General / Confidential / 01_Technology"
        >
          <template #default="{ item }">
            <span class="mono" style="font-size:12px">{{ item.path }}</span>
            <el-tag size="small" style="margin-left:8px">
              {{ { site: '站点', library: '文档库', folder: '文件夹' }[item.object_type] || item.object_type }}
            </el-tag>
          </template>
        </el-autocomplete>
        <div class="dim" style="font-size:12px;margin-top:4px">
          支持直接粘贴浏览器地址（含 %20 编码），系统自动转成服务端相对路径
        </div>
      </el-form-item>
      <el-form-item label="链接政策">
        <el-select v-model="form.link_policy" style="width:100%">
          <el-option label="禁止任何链接（none）" value="none" />
          <el-option label="仅指定人链接，收件人须在名单内（people）" value="people" />
          <el-option label="宽松（组织/任何人链接仍会作为盲区上报）（any）" value="any" />
        </el-select>
      </el-form-item>
      <el-form-item label="权限上限">
        <el-select v-model="form.max_role" style="width:100%">
          <el-option label="read（只读）" value="read" />
          <el-option label="write（可编辑）" value="write" />
          <el-option label="owner（完全控制）" value="owner" />
        </el-select>
      </el-form-item>
      <el-form-item label="描述">
        <el-input v-model="form.description" type="textarea" :rows="2" />
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button @click="emit('update:modelValue', false)">取消</el-button>
      <el-button type="primary" :loading="creating" @click="createZone">创建</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref } from 'vue'
import { ElMessage } from 'element-plus'
import { api } from '@/api/governance'
import { selectedSite, siteParam } from '@/siteState'

defineProps({
  modelValue: { type: Boolean, default: false },
})

const emit = defineEmits(['update:modelValue', 'created'])

const emptyForm = () => ({
  name: '',
  folder_path: '',
  link_policy: 'people',
  max_role: 'write',
  description: '',
})

const form = ref(emptyForm())
const creating = ref(false)

function normalizePathInput(p) {
  let s = (p || '').trim()
  if (/^https?:\/\//i.test(s)) {
    try { s = new URL(s).pathname } catch {}
  }
  try { s = decodeURIComponent(s) } catch {}
  return s
}

async function searchFolders(keyword, cb) {
  try {
    const params = new URLSearchParams({ ...siteParam(), keyword: keyword || '' })
    const data = await api(`/api/folders?${params}`)
    cb(data.folders.map(f => ({ path: f.path, object_type: f.object_type, name: f.name })))
  } catch { cb([]) }
}

async function createZone() {
  creating.value = true
  try {
    await api('/api/zones', {
      method: 'POST',
      body: JSON.stringify({
        ...form.value,
        folder_path: normalizePathInput(form.value.folder_path),
        site: selectedSite.value,
      }),
    })
    form.value = emptyForm()
    emit('update:modelValue', false)
    ElMessage.success('区域已创建。建议先"从当前权限导入"生成初始名单')
    emit('created')
  } catch (e) {
    ElMessage.error(String(e))
  } finally {
    creating.value = false
  }
}
</script>
