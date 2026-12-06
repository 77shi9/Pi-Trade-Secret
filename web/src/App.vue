<template>
  <el-container>
    <el-header class="header">
      <h1>s3scope 权限治理平台</h1>
      <span class="sub">Trade Secret · Permission Scope Governance · Base 3.0</span>
    </el-header>
    <el-main>
      <el-tabs v-model="tab">
        <!-- lazy panes: chart components must mount only when visible,
             otherwise echarts initializes with a 0x0 container -->
        <el-tab-pane label="仪表盘" name="dashboard"><Dashboard v-if="tab === 'dashboard'" /></el-tab-pane>
        <el-tab-pane label="成员目录" name="members"><MembersView @open-member="openMember" /></el-tab-pane>
        <el-tab-pane label="成员权限查询" name="member"><MemberView v-if="tab === 'member'" :initial-email="memberEmail" /></el-tab-pane>
        <el-tab-pane label="组成员" name="groups"><GroupsView v-if="tab === 'groups'" /></el-tab-pane>
        <el-tab-pane label="变化对比" name="diff"><DiffView v-if="tab === 'diff'" /></el-tab-pane>
        <el-tab-pane label="时间线" name="timeline"><TimelineView v-if="tab === 'timeline'" /></el-tab-pane>
        <el-tab-pane label="历史记录" name="history"><HistoryView v-if="tab === 'history'" /></el-tab-pane>
        <el-tab-pane label="治理操作台" name="console"><ConsoleView v-if="tab === 'console'" /></el-tab-pane>
      </el-tabs>
    </el-main>
  </el-container>
</template>

<script setup>
import { ref } from 'vue'
import Dashboard from './components/Dashboard.vue'
import MembersView from './components/MembersView.vue'
import MemberView from './components/MemberView.vue'
import DiffView from './components/DiffView.vue'
import ConsoleView from './components/ConsoleView.vue'
import GroupsView from './components/GroupsView.vue'
import HistoryView from './components/HistoryView.vue'

const tab = ref('dashboard')
const memberEmail = ref('')

function openMember(email) {
  memberEmail.value = email
  tab.value = 'member'
}
</script>
