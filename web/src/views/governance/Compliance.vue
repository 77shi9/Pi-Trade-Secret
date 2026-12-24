<template>
  <div class="page-view">
    <PageHeader
      title="白名单合规"
      subtitle="受保护目录 × 允许名单 —— 名单外授权、超标权限、违规链接与不可核验盲区一目了然"
    >
      <el-button @click="checkAll" :loading="checkingAll">
        <RiRadarLine class="btn-icon" />
        全部基线核查
      </el-button>
      <el-button @click="exportReport" :loading="exporting">
        <RiDownload2Line class="btn-icon" />
        导出报告
      </el-button>
      <el-button type="primary" @click="zoneDialog = true">
        <RiAddLine class="btn-icon" />
        新建区域
      </el-button>
    </PageHeader>

    <!-- 4 列核心 KPI -->
    <template v-if="summary">
      <div class="kpi-grid-4">
        <div class="kpi-card">
          <div class="kpi-icon-badge"><RiShieldCheckLine /></div>
          <div class="kpi-body">
            <div class="kpi-num">{{ summary.zones_enabled }}</div>
            <div class="kpi-label">受保护区域（启用）</div>
          </div>
        </div>
        <div class="kpi-card" :class="summary.open_findings > 0 ? 'danger' : 'teal'">
          <div class="kpi-icon-badge" :class="summary.open_findings > 0 ? 'danger' : 'teal'">
            <RiAlarmWarningLine v-if="summary.open_findings > 0" />
            <RiCheckboxCircleLine v-else />
          </div>
          <div class="kpi-body">
            <div class="kpi-num">{{ summary.open_findings }}</div>
            <div class="kpi-label">开放违规</div>
          </div>
        </div>
        <div class="kpi-card" :class="{ danger: severeCount > 0 }">
          <div class="kpi-icon-badge" :class="severeCount > 0 ? 'danger' : 'neutral'">
            <RiErrorWarningLine />
          </div>
          <div class="kpi-body">
            <div class="kpi-num">{{ severeCount }}</div>
            <div class="kpi-label">严重 + 高危</div>
          </div>
        </div>
        <div class="kpi-card" :class="{ warn: (summary.by_type?.disallowed_link || 0) > 0 }">
          <div class="kpi-icon-badge" :class="(summary.by_type?.disallowed_link || 0) > 0 ? 'warn' : 'neutral'">
            <RiLink />
          </div>
          <div class="kpi-body">
            <div class="kpi-num">{{ summary.by_type?.disallowed_link || 0 }}</div>
            <div class="kpi-label">违规链接</div>
          </div>
        </div>
      </div>

      <!-- 次要元信息条 -->
      <div class="meta-strip">
        <span class="meta-item">
          <RiTimeLine class="meta-item-icon" />
          <span>最近核查时间</span>
          <span class="meta-item-val">{{ fmt(summary.last_checked_at) }}</span>
        </span>
        <span class="meta-divider" />
        <span class="meta-item">
          <RiShieldKeyholeLine class="meta-item-icon" />
          <span>已配置区域</span>
          <span class="meta-item-val">{{ zones.length }} 个</span>
        </span>
      </div>
    </template>
    <el-empty v-else description="选择站点后加载合规状态" :image-size="60" />

    <!-- 受保护区域 -->
    <el-card shadow="never" class="gov-card">
      <template #header>
        <div class="card-header-bar">
          <span class="card-title">
            <RiShieldKeyholeLine class="card-title-icon" />
            受保护区域（白名单）
          </span>
          <span class="dim">点击「名单」配置允许主体，点击「核查」执行基线核验</span>
        </div>
      </template>

      <el-table :data="zones" size="default" stripe>
        <el-table-column prop="name" label="区域" min-width="150">
          <template #default="{ row }">
            <span style="font-weight:600;color:var(--text-primary)">{{ row.name }}</span>
            <el-tag v-if="!row.enabled" size="small" type="info" style="margin-left:6px">已停用</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="目录" min-width="180">
          <template #default="{ row }">
            <PathText :path="row.folder_path" />
            <el-tag
              v-if="!row.in_baseline"
              size="small"
              type="warning"
              style="margin-left:6px"
              title="底账中未找到该路径，请检查拼写或先重新扫描"
            >底账未找到</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="链接政策" width="96" align="center">
          <template #default="{ row }">
            <el-tag
              size="small"
              :type="row.link_policy === 'none' ? 'danger' : row.link_policy === 'people' ? 'primary' : 'warning'"
            >
              {{ { none: '禁止', people: '指定人', any: '宽松' }[row.link_policy] }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column prop="max_role" label="权限上限" width="88" align="center" />
        <el-table-column label="允许名单" width="104" align="center">
          <template #default="{ row }">
            <el-tag v-if="!row.allowlist_count" size="small" type="warning">未配置</el-tag>
            <span v-else class="inline-stat">
              <RiGroupLine class="inline-icon" style="color:var(--text-tertiary)" />
              {{ row.allowlist_count }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="开放违规" width="100" align="center">
          <template #default="{ row }">
            <el-badge
              :value="row.open_findings"
              :type="row.open_severe ? 'danger' : 'info'"
              :hidden="!row.open_findings"
            >
              <span style="font-weight:700;font-variant-numeric:tabular-nums">{{ row.open_findings }}</span>
            </el-badge>
          </template>
        </el-table-column>
        <el-table-column label="最近核查" width="160">
          <template #default="{ row }">
            <span class="table-time">{{ fmt(row.last_checked_at) }}</span>
            <el-tag v-if="row.last_check_mode === 'live'" size="small" type="success" style="margin-left:4px">实时</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="210" fixed="right">
          <template #default="{ row }">
            <div style="display:flex;align-items:center;gap:6px">
              <el-button size="small" type="primary" plain @click="openAllowlist(row)">
                名单 ({{ row.allowlist_count }})
              </el-button>
              <el-button
                size="small"
                type="primary"
                :loading="row._checking || row._liveChecking"
                @click="checkZone(row, 'baseline')"
              >核查</el-button>
              <el-dropdown trigger="click" @command="cmd => zoneCommand(cmd, row)">
                <el-button size="small" class="icon-only-btn" title="更多操作">
                  <RiMore2Fill class="inline-icon" />
                </el-button>
                <template #dropdown>
                  <el-dropdown-menu>
                    <el-dropdown-item command="live">实时核查（直连 SharePoint）</el-dropdown-item>
                    <el-dropdown-item command="toggle">{{ row.enabled ? '停用区域' : '启用区域' }}</el-dropdown-item>
                    <el-dropdown-item command="delete" divided style="color:var(--gov-danger)">删除区域</el-dropdown-item>
                  </el-dropdown-menu>
                </template>
              </el-dropdown>
            </div>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 允许名单管理 -->
    <el-dialog v-model="allowDialog" :title="`允许名单 —— ${allowZone?.name || ''}`" width="820px">
      <div class="dim" style="font-size:13px;margin-bottom:10px">
        <PathText :path="allowZone?.folder_path" />
        <el-tag size="small" style="margin-left:10px">
          链接政策：{{ { none: '禁止', people: '指定人', any: '宽松' }[allowZone?.link_policy] }}
        </el-tag>
        <el-tag size="small" style="margin-left:6px">权限上限：{{ allowZone?.max_role }}</el-tag>
      </div>
      <el-alert
        v-if="!allowEntries.length"
        type="warning"
        :closable="false"
        style="margin-bottom:12px"
        title="名单为空 —— 建议先点「从当前权限导入」冻结现状为初始名单，之后只盯增量偏离"
      />
      <div style="display:flex;gap:10px;align-items:center;margin-bottom:12px;flex-wrap:wrap">
        <el-select
          v-model="allowKey"
          filterable
          remote
          clearable
          allow-create
          default-first-option
          :remote-method="searchCandidates"
          :loading="allowSearching"
          style="width:330px"
          placeholder="搜索底账成员/组，或直接输入邮箱"
          @visible-change="v => v && searchCandidates('')"
        >
          <el-option
            v-for="c in allowCandidates"
            :key="c.principal_key"
            :label="`${c.display_name || c.email || c.principal_key}（${c.principal_type === 'user' ? '成员' : '组'}）`"
            :value="c.principal_key"
          >
            <span>{{ c.display_name || c.email || c.principal_key }}</span>
            <el-tag size="small" style="margin-left:8px">{{ c.principal_type === 'user' ? '成员' : '组' }}</el-tag>
            <span v-if="c.email" class="dim" style="margin-left:6px;font-size:12px">{{ c.email }}</span>
            <span v-if="c.summary" class="dim" style="margin-left:6px;font-size:12px">{{ c.summary }}</span>
          </el-option>
        </el-select>
        <el-select v-model="allowRole" style="width:130px" placeholder="权限上限">
          <el-option label="区域默认" value="" />
          <el-option label="read" value="read" />
          <el-option label="write" value="write" />
          <el-option label="owner" value="owner" />
        </el-select>
        <el-button type="primary" @click="addEntry">加入名单</el-button>
        <el-button @click="importCurrent" :loading="allowImporting">从当前权限导入</el-button>
      </div>
      <el-table :data="allowEntries" size="default" border v-loading="allowLoading">
        <el-table-column prop="principal_type" label="类型" width="100" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="row.principal_type === 'user' ? 'primary' : 'success'">
              {{ { user: '成员', spgroup: '站点组', m365group: 'M365组' }[row.principal_type] || row.principal_type }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="主体" min-width="230">
          <template #default="{ row }">
            <span v-if="row.display_name || row.email">{{ row.display_name || row.email }}</span>
            <span v-else class="mono">{{ row.principal_key }}</span>
          </template>
        </el-table-column>
        <el-table-column label="权限上限" width="150">
          <template #default="{ row }">
            <el-select
              :model-value="row.max_role || ''"
              size="small"
              style="width:120px"
              @change="v => setCeiling(row, v)"
            >
              <el-option label="区域默认" value="" />
              <el-option label="read" value="read" />
              <el-option label="write" value="write" />
              <el-option label="owner" value="owner" />
            </el-select>
          </template>
        </el-table-column>
        <el-table-column prop="note" label="备注" min-width="150" />
        <el-table-column label="" width="80" align="center">
          <template #default="{ row }">
            <el-button size="small" text type="danger" @click="removeEntry(row)">移除</el-button>
          </template>
        </el-table-column>
      </el-table>
      <el-empty v-if="!allowLoading && !allowEntries.length" description="名单为空" :image-size="50" />
    </el-dialog>

    <!-- 核查历史（趋势） -->
    <el-card shadow="never" class="gov-card" style="margin-top:16px" v-if="trend.length">
      <template #header>
        <div class="card-header-bar">
          <span class="card-title">
            <RiLineChartLine class="card-title-icon" />
            核查历史（最近 {{ trend.length }} 次）
          </span>
          <span class="dim">追踪违规何时出现与消除</span>
        </div>
      </template>
      <el-table :data="trend" size="small" stripe border>
        <el-table-column label="时间" width="165">
          <template #default="{ row }"><span class="table-time">{{ fmt(row.checked_at, true) }}</span></template>
        </el-table-column>
        <el-table-column label="区域" min-width="140">
          <template #default="{ row }">{{ row.zone_name }}</template>
        </el-table-column>
        <el-table-column label="方式" width="84" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="row.check_mode === 'live' ? 'success' : 'info'">
              {{ row.check_mode === 'live' ? '实时' : '基线' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="开放违规" width="100" align="center">
          <template #default="{ row }">
            <span :style="row.findings_count ? 'font-weight:700;color:var(--gov-danger)' : 'color:var(--gov-accent);font-weight:700'">
              {{ row.findings_count }}
            </span>
          </template>
        </el-table-column>
        <el-table-column label="严重 / 高危" width="104" align="center">
          <template #default="{ row }">{{ row.critical }} / {{ row.high }}</template>
        </el-table-column>
        <el-table-column label="新增" width="76" align="center">
          <template #default="{ row }">
            <span :style="row.new_findings ? 'color:var(--gov-danger);font-weight:700' : ''">{{ row.new_findings }}</span>
          </template>
        </el-table-column>
        <el-table-column label="已消除" width="76" align="center">
          <template #default="{ row }">
            <span :style="row.resolved_findings ? 'color:var(--gov-accent);font-weight:700' : ''">{{ row.resolved_findings }}</span>
          </template>
        </el-table-column>
      </el-table>
    </el-card>

    <!-- 违规清单 -->
    <el-card shadow="never" class="gov-card" style="margin-top:16px">
      <template #header>
        <div class="card-header-bar">
          <span class="card-title">
            <RiAlarmWarningLine class="card-title-icon" style="color:var(--gov-danger)" />
            违规清单
          </span>
          <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
            <el-tooltip placement="top" effect="light">
              <template #content>
                治理状态只记录人工处理进度。"已确认"表示已知晓该违规，<br />
                但授权仍然存在，直到通过清除方案真正移除后再次核查，该项才会消失。
              </template>
              <span class="dim help-chip">
                <RiInformationLine class="inline-icon" />
                已确认 ≠ 已清理
              </span>
            </el-tooltip>
            <el-select v-model="statusFilter" size="default" style="width:168px">
              <el-option label="未处理" value="open" />
              <el-option label="已确认（未清理）" value="acknowledged" />
              <el-option label="已忽略" value="dismissed" />
              <el-option label="全部" value="" />
            </el-select>
            <el-select v-model="zoneFilter" size="default" style="width:160px" clearable placeholder="全部区域">
              <el-option v-for="z in zones" :key="z.zone_id" :label="z.name" :value="z.zone_id" />
            </el-select>
            <el-button size="default" @click="loadFindings" :loading="loadingFindings">
              <RiRefreshLine class="btn-icon" />
              刷新
            </el-button>
          </div>
        </div>
      </template>

      <el-table
        ref="findingsTable"
        :data="findings"
        size="default"
        stripe
        border
        @selection-change="s => selection = s"
        v-loading="loadingFindings"
      >
        <el-table-column type="selection" width="42" />
        <el-table-column label="检测结果" width="96" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="sevType(row.severity)" effect="dark">{{ sevLabel(row.severity) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="类型" width="126">
          <template #default="{ row }">{{ typeLabel(row.finding_type) }}</template>
        </el-table-column>
        <el-table-column label="区域" width="130">
          <template #default="{ row }">{{ row.zone_name }}</template>
        </el-table-column>
        <el-table-column label="位置" min-width="175">
          <template #default="{ row }"><PathText :path="row.object_path" /></template>
        </el-table-column>
        <el-table-column label="主体 / 链接" min-width="200">
          <template #default="{ row }">
            <span :title="detailText(row)">
              <span v-if="row.principal_email" style="font-weight:600">{{ row.principal_email }}</span>
              <span v-else-if="row.principal_key" :title="row.principal_key">{{ row.principal_name || row.principal_key }}</span>
              <span v-else class="mono">{{ row.link_id }}</span>
            </span>
          </template>
        </el-table-column>
        <el-table-column prop="roles" label="权限" width="106" />
        <el-table-column label="治理状态" width="106" align="center">
          <template #default="{ row }">
            <el-tooltip placement="top" effect="light">
              <template #content>{{ GOV_STATUS[row.status]?.hint || row.status }}</template>
              <el-tag size="small" :type="govTagType(row.status)">
                {{ GOV_STATUS[row.status]?.label || row.status }}
              </el-tag>
            </el-tooltip>
          </template>
        </el-table-column>
        <el-table-column label="核查" width="76" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="row.check_mode === 'live' ? 'success' : 'info'">
              {{ row.check_mode === 'live' ? '实时' : '基线' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="" width="68" align="center">
          <template #default="{ row }">
            <el-button size="small" link type="primary" @click="openDetail(row)">详情</el-button>
          </template>
        </el-table-column>
      </el-table>

      <el-empty v-if="!loadingFindings && !findings.length" description="没有违规记录 —— 白名单之内，一切干净">
        <template #image>
          <RiCheckboxCircleLine style="width:44px;height:44px;color:var(--gov-accent)" />
        </template>
      </el-empty>
    </el-card>

    <!-- 吸底浮动批量操作栏 -->
    <div v-if="selection.length > 0" class="sticky-action-bar">
      <div class="sticky-action-info">
        <span class="sticky-count-pill">{{ selection.length }}</span>
        <span>已勾选 {{ selection.length }} 项违规记录</span>
      </div>
      <div class="sticky-action-btns">
        <el-button size="default" plain @click="clearFindingsSelection">
          <RiCloseLine class="btn-icon" />
          清空
        </el-button>
        <el-button size="default" @click="markStatus('acknowledged')">标记已确认</el-button>
        <el-button size="default" @click="markStatus('dismissed')">忽略</el-button>
        <el-button size="default" @click="markStatus('open')">恢复开放</el-button>
        <el-button size="default" type="danger" :loading="planning" @click="makeRemediationPlan">
          <RiDeleteBin6Line class="btn-icon" />
          生成清除方案（{{ selection.length }}）
        </el-button>
      </div>
    </div>

    <!-- 新建区域 -->
    <el-dialog v-model="zoneDialog" title="新建受保护区域" width="520px">
      <el-form label-width="90px">
        <el-form-item label="区域名称"><el-input v-model="form.name" placeholder="如 TS-L1 核心配方区" /></el-form-item>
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
        <el-form-item label="描述"><el-input v-model="form.description" type="textarea" :rows="2" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="zoneDialog = false">取消</el-button>
        <el-button type="primary" :loading="creating" @click="createZone">创建</el-button>
      </template>
    </el-dialog>

    <!-- 违规详情抽屉 -->
    <el-drawer v-model="detailDrawer" title="违规详情" size="440px">
      <template v-if="detailRow">
        <div class="detail-block">
          <div class="detail-label">检测结果</div>
          <div>
            <el-tag size="small" :type="sevType(detailRow.severity)" effect="dark">{{ sevLabel(detailRow.severity) }}</el-tag>
            <el-tag size="small" style="margin-left:6px">{{ typeLabel(detailRow.finding_type) }}</el-tag>
          </div>
        </div>
        <div class="detail-block">
          <div class="detail-label">区域</div>
          <div>{{ detailRow.zone_name }}</div>
        </div>
        <div class="detail-block">
          <div class="detail-label">资源完整路径</div>
          <div class="mono" style="word-break:break-all">{{ detailRow.object_path || '—' }}</div>
        </div>
        <div class="detail-block">
          <div class="detail-label">授权主体</div>
          <div>
            {{ detailRow.principal_email || detailRow.principal_name || detailRow.principal_key || '—' }}
            <span v-if="detailRow.principal_key" class="mono dim">（{{ detailRow.principal_key }}）</span>
          </div>
        </div>
        <div class="detail-block">
          <div class="detail-label">权限</div>
          <div>{{ detailRow.roles || '—' }}</div>
        </div>
        <div class="detail-block" v-if="detailRow.link_id">
          <div class="detail-label">链接</div>
          <div class="mono">
            ID {{ detailRow.link_id }} · {{ detailRow.link_type }} /
            {{ { anonymous: '任何人', organization: '全组织', users: '指定人' }[detailRow.link_scope] || detailRow.link_scope }}
          </div>
        </div>
        <div class="detail-block">
          <div class="detail-label">触发规则</div>
          <div>{{ detailText(detailRow) || '—' }}</div>
          <div
            v-for="(v, k) in detailRow.detail"
            :key="k"
            class="dim mono"
            style="font-size:12px;margin-top:4px;word-break:break-all"
          >{{ k }}: {{ JSON.stringify(v) }}</div>
        </div>
        <div class="detail-block">
          <div class="detail-label">治理状态</div>
          <div>
            <el-tag size="small" :type="govTagType(detailRow.status)">{{ GOV_STATUS[detailRow.status]?.label || detailRow.status }}</el-tag>
            <span class="dim" style="margin-left:6px">{{ GOV_STATUS[detailRow.status]?.hint }}</span>
          </div>
        </div>
        <div class="detail-block">
          <div class="detail-label">核查来源</div>
          <div>{{ detailRow.check_mode === 'live' ? '实时核查' : '基线核查' }} · {{ fmt(detailRow.checked_at, true) }}</div>
          <div class="dim mono" style="font-size:12px">{{ detailRow.check_run_id }}</div>
        </div>
      </template>
    </el-drawer>

    <!-- 清除方案预览 -->
    <el-dialog v-model="planDialog" title="清除方案预览" width="760px">
      <el-alert
        v-if="plan"
        type="info"
        :closable="false"
        style="margin-bottom:10px"
        :title="`区域 ${plan.zone_name}：自动操作 ${plan.summary.auto_operations} 项 / 人工处理 ${plan.summary.manual_operations} 项`"
      />
      <el-table :data="plan?.operations || []" size="small" border>
        <el-table-column prop="op" label="操作" min-width="220" />
        <el-table-column label="方式" width="80" align="center">
          <template #default="{ row }">
            <el-tag size="small" :type="row.method === 'graph' ? 'success' : row.method === 'rest' ? 'primary' : 'info'">
              {{ row.method || '—' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="目标" min-width="220">
          <template #default="{ row }">
            <PathText v-if="row.path" :path="row.path" />
            <span v-else>{{ row.principal_email || row.principal_key || row.link_id || '' }}</span>
          </template>
        </el-table-column>
        <el-table-column prop="note" label="说明" min-width="200" />
        <el-table-column label="手动" width="110" align="center">
          <template #default="{ row }">
            <el-link
              v-if="row.ui_links?.permission_page || row.ui_links?.item_url"
              type="primary"
              :href="row.ui_links.permission_page_filtered || row.ui_links.permission_page || row.ui_links.item_url"
              target="_blank"
            >网页办理 ↗</el-link>
            <span v-else class="dim">—</span>
          </template>
        </el-table-column>
      </el-table>
      <el-alert
        v-if="plan?.skipped?.length"
        type="warning"
        :closable="false"
        style="margin-top:10px"
        :title="`${plan.skipped.length} 项无自动路径，请人工处理`"
      />
      <template #footer>
        <el-button @click="planDialog = false">取消</el-button>
        <el-button @click="applyPlan(false)" :loading="applying">仅预览（dry-run）</el-button>
        <el-button type="danger" :loading="applying" @click="confirmApplyPlan">
          确认执行（{{ plan?.summary?.auto_operations || 0 }} 项自动操作）
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { selectedSite, siteParam, onSiteChanged } from '@/siteState'
import { ElMessage, ElMessageBox } from 'element-plus'
import { api, fmt } from '@/api/governance'
import PageHeader from '@/components/governance/PageHeader.vue'
import PathText from '@/components/governance/PathText.vue'

import RiShieldCheckLine from '~icons/ri/shield-check-line'
import RiShieldKeyholeLine from '~icons/ri/shield-keyhole-line'
import RiAlarmWarningLine from '~icons/ri/alarm-warning-line'
import RiErrorWarningLine from '~icons/ri/error-warning-line'
import RiCheckboxCircleLine from '~icons/ri/checkbox-circle-line'
import RiLink from '~icons/ri/link'
import RiTimeLine from '~icons/ri/time-line'
import RiGroupLine from '~icons/ri/group-line'
import RiRadarLine from '~icons/ri/radar-line'
import RiDownload2Line from '~icons/ri/download-2-line'
import RiAddLine from '~icons/ri/add-line'
import RiMore2Fill from '~icons/ri/more-2-fill'
import RiLineChartLine from '~icons/ri/line-chart-line'
import RiInformationLine from '~icons/ri/information-line'
import RiRefreshLine from '~icons/ri/refresh-line'
import RiCloseLine from '~icons/ri/close-line'
import RiDeleteBin6Line from '~icons/ri/delete-bin-6-line'

const zones = ref([])
const summary = ref(null)
const trend = ref([])
const findings = ref([])
const findingsTable = ref(null)
const selection = ref([])
const detailDrawer = ref(false)
const detailRow = ref(null)

function openDetail(row) { detailRow.value = row; detailDrawer.value = true }
function clearFindingsSelection() {
  findingsTable.value?.clearSelection()
  selection.value = []
}

const statusFilter = ref('open')
const zoneFilter = ref(null)
const loadingFindings = ref(false)
const checkingAll = ref(false)
const exporting = ref(false)
const zoneDialog = ref(false)
const creating = ref(false)
const planDialog = ref(false)
const plan = ref(null)
const planning = ref(false)
const applying = ref(false)

const form = ref({ name: '', folder_path: '', link_policy: 'people', max_role: 'write', description: '' })

const severeCount = computed(() =>
  (summary.value?.by_severity?.critical || 0) + (summary.value?.by_severity?.high || 0)
)

// —— 允许名单对话框状态 ——
const allowDialog = ref(false)
const allowZone = ref(null)
const allowEntries = ref([])
const allowCandidates = ref([])
const allowKey = ref('')
const allowRole = ref('')
const allowLoading = ref(false)
const allowSearching = ref(false)
const allowImporting = ref(false)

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
const govTagType = (s) => ({ open: 'warning', acknowledged: 'primary',
                             dismissed: 'info', resolved: 'success' }[s] || 'info')
const sevType = s => SEV[s]?.type || 'info'
const sevLabel = s => SEV[s]?.label || s
const typeLabel = t => TYPES[t] || t

function detailText(row) {
  const d = row.detail || {}
  if (d.reason) return d.reason
  if (d.allowed_ceiling) return `允许上限 ${d.allowed_ceiling}，超出：${(d.excess_roles || []).join('/')}`
  if (d.note) return d.note
  return d.offending_recipients?.length
    ? `名单外收件人：${d.offending_recipients.map(r => r.email).join(', ')}`
    : '—'
}

function siteQuery() {
  const q = new URLSearchParams(siteParam())
  return q.toString() ? '?' + q.toString() : ''
}

async function loadSummary() {
  try { summary.value = await api(`/api/compliance/summary${siteQuery()}`) }
  catch (e) { ElMessage.error(String(e)) }
}

async function loadFindings() {
  loadingFindings.value = true
  try {
    const params = new URLSearchParams(siteParam())
    if (statusFilter.value) params.set('status', statusFilter.value)
    if (zoneFilter.value) params.set('zone_id', zoneFilter.value)
    const data = await api(`/api/compliance/findings?${params}`)
    findings.value = data.findings
  } catch (e) { ElMessage.error(String(e)) }
  finally { loadingFindings.value = false }
}

async function loadTrend() {
  try {
    const qp = new URLSearchParams(siteParam()).toString()
    trend.value = (await api(`/api/compliance/trend${qp ? '?' + qp : ''}`)).trend
  } catch { trend.value = [] }
}

function load() { loadSummary(); loadZones(); loadFindings(); loadTrend() }

async function loadZones() {
  try {
    const data = await api(`/api/zones${siteQuery()}`)
    zones.value = data.zones
  } catch (e) { ElMessage.error(String(e)) }
}

async function openAllowlist(row) {
  allowZone.value = row
  allowKey.value = ''; allowRole.value = ''
  allowDialog.value = true
  allowLoading.value = true
  try {
    const data = await api(`/api/zones/${row.zone_id}/allowlist`)
    allowEntries.value = data.allowlist
  } catch (e) { ElMessage.error(String(e)) }
  finally { allowLoading.value = false }
  searchCandidates('')
}

async function searchCandidates(keyword) {
  if (!allowZone.value) return
  allowSearching.value = true
  try {
    const data = await api(`/api/zones/${allowZone.value.zone_id}/candidates?keyword=${encodeURIComponent(keyword || '')}`)
    allowCandidates.value = [...data.groups, ...data.users]
  } catch (e) { allowCandidates.value = [] }
  finally { allowSearching.value = false }
}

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

async function addEntry() {
  const key = (allowKey.value || '').trim()
  if (!key || !allowZone.value) return
  const cand = allowCandidates.value.find(c => c.principal_key === key)
  const type = cand?.principal_type
    || (key.startsWith('spgroup:') ? 'spgroup'
        : key.startsWith('m365group:') ? 'm365group' : 'user')
  try {
    await api(`/api/zones/${allowZone.value.zone_id}/allowlist`, {
      method: 'POST',
      body: JSON.stringify({
        principal_key: key,
        principal_type: type,
        display_name: cand?.display_name || null,
        email: cand?.email || (type === 'user' ? key.toLowerCase() : null),
        max_role: allowRole.value || null
      })
    })
    allowKey.value = ''; allowRole.value = ''
    const data = await api(`/api/zones/${allowZone.value.zone_id}/allowlist`)
    allowEntries.value = data.allowlist
    allowZone.value.allowlist_count = allowEntries.value.length
    searchCandidates('')
    ElMessage.success('已加入允许名单')
  } catch (e) { ElMessage.error(String(e)) }
}

async function setCeiling(entry, maxRole) {
  try {
    await api(`/api/zones/${allowZone.value.zone_id}/allowlist/${entry.entry_id}`, {
      method: 'PUT', body: JSON.stringify({ max_role: maxRole || null })
    })
    entry.max_role = maxRole || null
    ElMessage.success(`权限上限已更新为 ${maxRole || '区域默认'}`)
  } catch (e) { ElMessage.error(String(e)) }
}

async function removeEntry(entry) {
  try {
    await api(`/api/zones/${allowZone.value.zone_id}/allowlist/${entry.entry_id}`, { method: 'DELETE' })
    allowEntries.value = allowEntries.value.filter(e => e.entry_id !== entry.entry_id)
    allowZone.value.allowlist_count = allowEntries.value.length
  } catch (e) { ElMessage.error(String(e)) }
}

async function importCurrent() {
  allowImporting.value = true
  try {
    const r = await api(`/api/zones/${allowZone.value.zone_id}/import-current`, { method: 'POST' })
    ElMessage.success(`已导入：新增 ${r.added}，跳过 ${r.skipped}（重复/系统主体）`)
    const data = await api(`/api/zones/${allowZone.value.zone_id}/allowlist`)
    allowEntries.value = data.allowlist
    allowZone.value.allowlist_count = allowEntries.value.length
  } catch (e) { ElMessage.error(String(e)) }
  finally { allowImporting.value = false }
}

async function checkZone(row, mode) {
  if (mode === 'baseline') row._checking = true; else row._liveChecking = true
  try {
    const r = await api(`/api/zones/${row.zone_id}/check`, {
      method: 'POST', body: JSON.stringify({ mode })
    })
    const sev = r.by_severity || {}
    if (!r.findings_count) {
      ElMessage.success(`${row.name}：${r.scopes_checked} 个作用域核查完成，零违规`)
    } else {
      ElMessage.warning(`${row.name}：发现 ${r.findings_count} 项违规 ` +
        `(严重 ${sev.critical || 0} / 高危 ${sev.high || 0} / 中危 ${sev.medium || 0})`)
    }
    for (const n of r.live_notes || []) ElMessage.info(n)
    load()
  } catch (e) { ElMessage.error(String(e)) }
  finally { row._checking = false; row._liveChecking = false }
}

async function checkAll() {
  checkingAll.value = true
  try {
    for (const z of zones.value.filter(z => z.enabled)) {
      await api(`/api/zones/${z.zone_id}/check`, {
        method: 'POST', body: JSON.stringify({ mode: 'baseline' })
      })
    }
    ElMessage.success('全部区域基线核查完成')
    load()
  } catch (e) { ElMessage.error(String(e)) }
  finally { checkingAll.value = false }
}

async function createZone() {
  creating.value = true
  try {
    await api('/api/zones', {
      method: 'POST',
      body: JSON.stringify({
        ...form.value,
        folder_path: normalizePathInput(form.value.folder_path),
        site: selectedSite.value
      })
    })
    zoneDialog.value = false
    form.value = { name: '', folder_path: '', link_policy: 'people', max_role: 'write', description: '' }
    ElMessage.success('区域已创建。建议先"从当前权限导入"生成初始名单')
    load()
  } catch (e) { ElMessage.error(String(e)) }
  finally { creating.value = false }
}

async function zoneCommand(cmd, row) {
  if (cmd === 'live') {
    await checkZone(row, 'live')
  } else if (cmd === 'toggle') {
    try {
      await api(`/api/zones/${row.zone_id}`, {
        method: 'PUT', body: JSON.stringify({ enabled: !row.enabled })
      })
      load()
    } catch (e) { ElMessage.error(String(e)) }
  } else if (cmd === 'delete') {
    try {
      await ElMessageBox.confirm(`删除区域「${row.name}」？其允许名单与违规记录将一并删除。`, '删除确认',
        { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' })
    } catch { return }
    try {
      await api(`/api/zones/${row.zone_id}`, { method: 'DELETE' })
      ElMessage.success('已删除')
      load()
    } catch (e) { ElMessage.error(String(e)) }
  }
}

async function markStatus(status) {
  const ids = selection.value.map(f => f.finding_id)
  try {
    await api('/api/compliance/findings/status', {
      method: 'POST', body: JSON.stringify({ finding_ids: ids, status })
    })
    ElMessage.success(`已更新 ${ids.length} 项`)
    clearFindingsSelection()
    loadFindings(); loadSummary()
  } catch (e) { ElMessage.error(String(e)) }
}

async function makeRemediationPlan() {
  planning.value = true
  plan.value = null
  try {
    plan.value = await api('/api/compliance/remediate', {
      method: 'POST',
      body: JSON.stringify({ finding_ids: selection.value.map(f => f.finding_id) })
    })
    planDialog.value = true
  } catch (e) { ElMessage.error(String(e)) }
  finally { planning.value = false }
}

async function applyPlan(confirm) {
  applying.value = true
  try {
    const res = await api('/api/apply', {
      method: 'POST', body: JSON.stringify({ plan: plan.value, confirm })
    })
    const s = res.summary
    if (!confirm) {
      ElMessage.info(`预览完成：将执行 ${s.executed} 项（未写任何数据）`)
    } else {
      ElMessage.success(`执行 ${s.executed} 项：成功 ${s.ok} / 失败 ${s.failed}`)
      planDialog.value = false
      clearFindingsSelection()
      load()
    }
  } catch (e) { ElMessage.error(String(e)) }
  finally { applying.value = false }
}

async function confirmApplyPlan() {
  try {
    await ElMessageBox.confirm(
      `将对区域「${plan.value.zone_name}」执行 ${plan.value.summary.auto_operations} 项写操作` +
      `（撤销名单外授权 / 撤销或收紧链接）。每步写入审计日志。确认执行？`,
      '执行确认', { type: 'warning', confirmButtonText: '确认执行', cancelButtonText: '取消' }
    )
  } catch { return }
  await applyPlan(true)
}

async function exportReport() {
  exporting.value = true
  try {
    const report = await api(`/api/compliance/report${siteQuery()}`)
    const blob = new Blob([JSON.stringify(report, null, 2)],
                          { type: 'application/json;charset=utf-8' })
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = `compliance-report-${new Date().toISOString().slice(0, 10)}.json`
    a.click(); URL.revokeObjectURL(a.href)
  } catch (e) { ElMessage.error(String(e)) }
  finally { exporting.value = false }
}

let unsubSite = null
onMounted(() => {
  unsubSite = onSiteChanged(() => load())
  if (selectedSite.value) load()
})
onUnmounted(() => { unsubSite?.() })
watch(selectedSite, () => load())
</script>

<style scoped>
.inline-stat {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-weight: 700;
  color: var(--text-primary);
  font-variant-numeric: tabular-nums;
}
.icon-only-btn {
  padding-left: 8px;
  padding-right: 8px;
}
.help-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  cursor: help;
  font-size: 13px;
}
.detail-block { margin-bottom: 14px; }
.detail-label {
  font-size: 12px;
  color: var(--text-tertiary);
  font-weight: 600;
  margin-bottom: 4px;
  text-transform: uppercase;
  letter-spacing: 0.3px;
}
.el-table :deep(.mono) { font-family: ui-monospace, Consolas, monospace; font-size: 12px; }
</style>
