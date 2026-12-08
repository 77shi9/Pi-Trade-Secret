<template>
  <table class="matrix-table">
    <thead>
      <tr>
        <th class="name-col">名称</th>
        <th v-for="col in columns" :key="col.key" :style="{ width: col.width || '110px' }">
          {{ col.label }}
        </th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="(row, i) in rows" :key="i" :class="{ stripe: i % 2 === 1 }">
        <td class="name-col" :class="[`indent-${row.indent || 0}`, `kind-${row.kind || 'user'}`]">
          <span class="tree-label">
            <span class="ico">{{ icon(row) }}</span>
            <span :class="{ 'kind-parent': row.kind === 'parent' }">{{ row.label }}</span>
          </span>
        </td>
        <td v-for="col in columns" :key="col.key" class="check-col">
          <span v-if="row.roles?.[col.key]" class="check">✔</span>
        </td>
      </tr>
    </tbody>
  </table>
</template>

<script setup>
defineProps({
  /** columns: [{key,label,width?}] e.g. Full Control / Contribute / Read */
  columns: { type: Array, required: true },
  /**
   * rows: [{ label, kind: site|group|user|parent|list, indent, roles: {key:true} }]
   */
  rows: { type: Array, required: true },
})

const ICONS = {
  site: '🏛', group: '👥', user: '👤', list: '🗂', parent: '↳',
  folder: '📁', file: '📄', app: '⚙',
}
function icon(row) { return ICONS[row.kind] || '👤' }
</script>
