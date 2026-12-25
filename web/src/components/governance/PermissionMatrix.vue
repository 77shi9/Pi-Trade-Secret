<template>
  <table class="matrix-table">
    <thead>
      <tr>
        <th class="name-col">名称</th>
        <th v-for="col in columns" :key="col.key" :style="{ width: col.width || '120px' }">
          {{ col.label }}
        </th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="(row, i) in rows" :key="i">
        <td class="name-col" :class="[`indent-${row.indent || 0}`, `kind-${row.kind || 'user'}`]">
          <span class="tree-label">
            <component :is="iconOf(row)" class="ico" />
            <span :class="{ 'kind-parent': row.kind === 'parent' }">{{ row.label }}</span>
          </span>
        </td>
        <td v-for="col in columns" :key="col.key" class="check-col">
          <span v-if="row.roles?.[col.key]" class="dot" :class="col.key" :title="col.label" />
        </td>
      </tr>
    </tbody>
  </table>
</template>

<script setup>
import RiGlobalLine from '~icons/ri/global-line'
import RiFolder2Line from '~icons/ri/folder-2-line'
import RiCornerDownRightLine from '~icons/ri/corner-down-right-line'
import RiGroupLine from '~icons/ri/group-line'
import RiUserLine from '~icons/ri/user-line'
import RiSettings3Line from '~icons/ri/settings-3-line'

defineProps({
  /** columns: [{key,label,width?}] — key 对应权限级别色（fc/edit/read） */
  columns: { type: Array, required: true },
  /** rows: [{ label, kind: site|list|group|user|parent|app, indent, roles: {fc,edit,read} }] */
  rows: { type: Array, required: true },
})

const ICONS = {
  site: RiGlobalLine,
  list: RiFolder2Line,
  parent: RiCornerDownRightLine,
  group: RiGroupLine,
  user: RiUserLine,
  app: RiSettings3Line,
}

function iconOf(row) {
  return ICONS[row.kind] || RiUserLine
}
</script>

<style scoped>
.matrix-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
  border: 1px solid var(--border-subtle, #e2e8f0);
}
.matrix-table thead th {
  background: #f8fafc;
  color: var(--text-tertiary, #64748b);
  font-weight: 600;
  font-size: 12px;
  text-transform: uppercase;
  letter-spacing: 0.3px;
  padding: 9px 12px;
  text-align: center;
  border-bottom: 1px solid var(--border-subtle, #e2e8f0);
}
.matrix-table thead th.name-col { text-align: left; }
.matrix-table tbody td {
  padding: 8px 12px;
  border-bottom: 1px solid #f1f5f9;
  text-align: center;
}
.matrix-table tbody tr:hover td { background: #f8fafc; }
.matrix-table td.check-col .dot { display: inline-block; }
.matrix-table td.name-col { text-align: left; color: var(--text-primary, #0f172a); }
.matrix-table .tree-label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.matrix-table td.name-col .ico {
  width: 15px;
  height: 15px;
  flex: none;
  color: var(--text-tertiary, #64748b);
}
.matrix-table td.name-col .kind-parent { color: var(--text-secondary, #475569); }
.matrix-table .indent-1 { padding-left: 28px; }
.matrix-table .indent-2 { padding-left: 44px; }
.matrix-table td.name-col.kind-group { font-weight: 600; }
.matrix-table td.name-col.kind-user { color: var(--text-secondary, #334155); }
</style>
