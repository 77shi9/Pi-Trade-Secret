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
            <span class="ico">{{ icon(row) }}</span>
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
defineProps({
  /** columns: [{key,label,width?}] — key 对应权限级别色（fc/edit/read） */
  columns: { type: Array, required: true },
  /** rows: [{ label, kind: site|list|group|user|parent, indent, roles: {fc,edit,read} }] */
  rows: { type: Array, required: true },
})

const ICONS = {
  site: '◉', list: '▤', parent: '↳', group: '👥', user: '👤', app: '⚙',
}
function icon(row) { return ICONS[row.kind] || '👤' }
</script>

<style scoped>
/* v21.5 标准化：浅表头 / 居中标记 / 行分隔线 / hover */
.matrix-table {
  width: 100%; border-collapse: collapse; font-size: 13px;
  border: 1px solid #e5e7eb;
}
.matrix-table thead th {
  background: #f8fafc; color: #64748b; font-weight: 600; font-size: 12px;
  text-transform: uppercase; letter-spacing: .3px;
  padding: 9px 12px; text-align: center; border-bottom: 1px solid #e5e7eb;
}
.matrix-table thead th.name-col { text-align: left; }
.matrix-table tbody td {
  padding: 8px 12px; border-bottom: 1px solid #f1f5f9;
  text-align: center;
}
.matrix-table tbody tr:hover td { background: #f8fafc; }
.matrix-table td.check-col .dot { display: inline-block; }
.matrix-table td.name-col { text-align: left; color: #1e293b; }
.matrix-table td.name-col .ico { margin-right: 6px; color: #9ca3af; }
.matrix-table td.name-col .kind-parent { color: #6b7280; }
.matrix-table .indent-1 { padding-left: 28px; }
.matrix-table .indent-2 { padding-left: 44px; }
.matrix-table td.name-col.kind-group { font-weight: 600; }
.matrix-table td.name-col.kind-user { color: #334155; }
</style>
