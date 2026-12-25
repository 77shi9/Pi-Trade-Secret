<script setup lang="ts">
import { ref, onMounted, onUnmounted } from "vue";
import { ElMessage, ElMessageBox } from "element-plus";
import { api } from "@/api/governance";
import { selectedSite } from "@/siteState";
import RiUser3Line from "~icons/ri/user-3-line";
import RiLogoutBoxRLine from "~icons/ri/logout-box-r-line";
import RiRefreshLine from "~icons/ri/refresh-line";

/** 顶栏全局站点选择器 + 当前 Microsoft 登录账号状态与切换入口 */
const sites = ref<Array<{ site_id: string; title: string; site_url: string }>>([]);
const loading = ref(false);
const authAccount = ref<{ username?: string; name?: string; tenant_id?: string } | null>(null);

async function loadSites() {
  loading.value = true;
  try {
    sites.value = (await api("/api/sites")).sites;
    if (sites.value.length && !selectedSite.value) {
      selectedSite.value = sites.value[0].site_id;
    }
  } catch (e) {
    console.warn("[site-selector] load failed", e);
  } finally {
    loading.value = false;
  }
}

async function loadAuthStatus() {
  try {
    const res = await api("/api/auth/status");
    authAccount.value = res?.signed_in ? res.account : null;
  } catch {
    authAccount.value = null;
  }
}

async function handleAuthCommand(cmd: string) {
  if (cmd === "refresh") {
    await loadAuthStatus();
    ElMessage.info(authAccount.value?.username ? `当前账号：${authAccount.value.username}` : "当前无缓存登录态");
    return;
  }
  if (cmd === "logout") {
    try {
      await ElMessageBox.confirm(
        "将清除本机 Microsoft 令牌缓存；下次执行扫描、实时核查或权限变更时会弹出浏览器重新登录。确认清除？",
        "退出 / 切换账号",
        { type: "warning", confirmButtonText: "确认清除", cancelButtonText: "取消" }
      );
    } catch {
      return;
    }
    try {
      await api("/api/auth/logout", { method: "POST" });
      authAccount.value = null;
      ElMessage.success("已清除本地登录缓存，下次操作将重新登录");
    } catch (e) {
      ElMessage.error(`清除失败：${e}`);
    }
  }
}

function onChange(v: string) {
  selectedSite.value = v;
  window.dispatchEvent(new CustomEvent("site-changed", { detail: v }));
}

onMounted(() => {
  loadSites();
  loadAuthStatus();
});
const timer = setInterval(() => {
  loadSites();
  loadAuthStatus();
}, 30000);
onUnmounted(() => clearInterval(timer));
</script>

<template>
  <div class="topbar-gov-controls">
    <el-select
      :model-value="selectedSite"
      placeholder="选择站点"
      size="default"
      style="width: 220px"
      :loading="loading"
      filterable
      class="site-selector"
      @change="onChange"
    >
      <el-option
        v-for="s in sites"
        :key="s.site_id"
        :label="s.title"
        :value="s.site_id"
      >
        <span>{{ s.title }}</span>
        <span class="site-url">{{ s.site_url }}</span>
      </el-option>
    </el-select>

    <el-dropdown trigger="click" @command="handleAuthCommand">
      <button type="button" class="auth-pill" :class="{ signed: !!authAccount }" :title="authAccount?.username || '尚未缓存 Microsoft 账号'">
        <span class="auth-dot" />
        <RiUser3Line class="auth-icon" />
        <span class="auth-label">{{ authAccount?.username || "未登录" }}</span>
      </button>
      <template #dropdown>
        <el-dropdown-menu>
          <el-dropdown-item disabled>
            <div style="font-size: 12px; color: #64748b">
              {{ authAccount?.username ? `已缓存：${authAccount.username}` : "暂无本地登录缓存" }}
            </div>
          </el-dropdown-item>
          <el-dropdown-item command="refresh" divided>
            <RiRefreshLine style="width: 14px; height: 14px; margin-right: 6px" />
            刷新登录状态
          </el-dropdown-item>
          <el-dropdown-item command="logout" :disabled="!authAccount" style="color: #dc2626">
            <RiLogoutBoxRLine style="width: 14px; height: 14px; margin-right: 6px" />
            退出 / 切换账号
          </el-dropdown-item>
        </el-dropdown-menu>
      </template>
    </el-dropdown>
  </div>
</template>

<style scoped>
.topbar-gov-controls {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-right: 8px;
}
.site-url {
  float: right;
  color: var(--el-text-color-secondary);
  font-size: 11px;
  margin-left: 12px;
  max-width: 260px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.auth-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 32px;
  padding: 0 11px;
  border-radius: 8px;
  border: 1px solid #e2e8f0;
  background: #f8fafc;
  color: #475569;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  max-width: 190px;
  transition: border-color 0.15s ease, background-color 0.15s ease;
}
.auth-pill:hover {
  border-color: #cbd5e1;
  background: #f1f5f9;
}
.auth-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: #94a3b8;
  flex: none;
}
.auth-pill.signed .auth-dot {
  background: #0d9488;
}
.auth-icon {
  width: 14px;
  height: 14px;
  flex: none;
}
.auth-label {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
