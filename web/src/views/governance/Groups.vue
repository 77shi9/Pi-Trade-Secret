<template>
  <div class="page">
    <PageHeader title="组成员" subtitle="全部站点组及其成员明细（系统组自动标注）" />
    <el-card>
      <div style="display:flex;gap:10px;align-items:center">
        <el-input v-model="keyword" placeholder="搜索组名 / 成员邮箱 / 姓名" style="max-width:360px" clearable />
        <el-tag type="info">共 {{ filtered.length }} 组 / {{ totalMembers }} 成员</el-tag>
        <el-button size="small" :loading="loading" @click="load">刷新</el-button>
      </div>
    </el-card>

    <el-table :data="filtered" size="small" stripe border style="margin-top:12px"
              row-key="group_id">
      <el-table-column type="expand">
        <template #default="{row}">
          <div style="padding:8px 24px" v-if="row.members.length">
            <el-table :data="row.members" size="small" border>
              <el-table-column prop="email" label="邮箱" min-width="220" />
              <el-table-column prop="name" label="姓名" min-width="140" />
              <el-table-column prop="login" label="登录名" min-width="220" class="mono" />
              <el-table-column prop="type" label="类型" width="110" />
            </el-table>
          </div>
          <el-empty v-else description="无成员记录" :image-size="30" />
        </template>
      </el-table-column>
      <el-table-column prop="group_id" label="ID" width="70" />
      <el-table-column label="组名" min-width="280">
        <template #default="{row}">
          {{ row.group_name }}
          <span v-if="row.is_system" class="tag sys" style="margin-left:6px">系统组</span>
        </template>
      </el-table-column>
      <el-table-column prop="member_count" label="成员数" width="90" />
    </el-table>
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { selectedSite, siteParam, onSiteChanged } from '@/siteState'
import { ElMessage } from 'element-plus'
import { api } from '@/api/governance'
import PageHeader from '@/components/governance/PageHeader.vue'

const groups = ref([])
const keyword = ref('')
const totalMembers = ref(0)
const loading = ref(false)

async function load() {
  loading.value = true
  try {
    const q = new URLSearchParams(siteParam())
    const data = await api(`/api/groups${q.toString() ? '?' + q : ''}`)
    groups.value = data.groups
    totalMembers.value = data.total_members
  } catch (e) { ElMessage.error(String(e)) }
  finally { loading.value = false }
}
onMounted(load)
watch(selectedSite, load)

const filtered = computed(() => {
  const tokens = keyword.value.trim().toLowerCase().split(/\s+/).filter(Boolean)
  if (!tokens.length) return groups.value
  return groups.value.filter(g => {
    const haystacks = [g.group_name.toLowerCase(),
      ...g.members.map(m => `${(m.email || '')} ${(m.name || '')}`.toLowerCase())]
    return tokens.every(tk => haystacks.some(h => h.includes(tk)))
  })
})

// 站点切换时重新加载
onSiteChanged(() => { if (typeof load === 'function') load() })
</script>
