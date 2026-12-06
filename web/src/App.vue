<template>
  <el-container>
    <el-header class="header">
      <h1>s3scope 权限治理平台</h1>
      <span class="sub">Trade Secret · Permission Scope Governance · Base 3.0</span>
    </el-header>
    <el-main>
      <el-tabs v-model="tab">
        <el-tab-pane label="仪表盘" name="dashboard"><Dashboard /></el-tab-pane>
        <el-tab-pane label="成员权限查询" name="member"><MemberView /></el-tab-pane>
        <el-tab-pane label="组成员" name="groups"><GroupsView /></el-tab-pane>
        <el-tab-pane label="变化对比" name="diff"><DiffView /></el-tab-pane>
        <el-tab-pane label="时间线" name="timeline"><TimelineView /></el-tab-pane>
        <el-tab-pane label="历史记录" name="history"><HistoryView /></el-tab-pane>
        <el-tab-pane label="治理操作台" name="console"><ConsoleView /></el-tab-pane>
      </el-tabs>
    </el-main>
  </el-container>
</template>

<script setup>
import { ref } from 'vue'
import Dashboard from './components/Dashboard.vue'
import MemberView from './components/MemberView.vue'
import DiffView from './components/DiffView.vue'
import ConsoleView from './components/ConsoleView.vue'
import GroupsView from './components/GroupsView.vue'
import HistoryView from './components/HistoryView.vue'

const tab = ref('dashboard')
</script>
