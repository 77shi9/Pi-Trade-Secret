/** Backend operation identifiers -> display labels (governance op log). */
export const ACTION_LABELS = {
  delete_role_assignment: '删除直接授权',
  remove_site_group_member: '移除组成员',
  revoke_sharing_link: '撤销共享链接',
  update_sharing_link_recipients: '更新链接收件人',
  skip_system_group: '跳过系统组',
  skip_m365_group_manual: '跳过 M365 组（人工）',
  review_extra_principal: '人工核实：名单外授权',
  review_grant: '人工核实：授权',
  review_group_member: '人工核实：组成员',
  review_link: '人工核实：链接',
  review_link_owner: '人工核实：链接创建者',
  review_role_change: '人工处理：权限级别调整',
  review_sharing_link: '人工核实：共享链接',
}
export const actionLabel = (t) => ACTION_LABELS[t] || t || '—'

export const RESULT_LABELS = {
  ok: '成功', failed: '失败',
  skipped_manual: '跳过（需人工）', skipped_protected: '跳过（受保护）',
}
export const resultLabel = (r) => RESULT_LABELS[r] || r || '—'
