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
