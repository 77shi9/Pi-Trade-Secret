import { ref } from 'vue'

/** Global path display mode: 'short' (last segment only, e.g. "General")
 *  vs 'full' (server-relative path). Clicking any PathText toggles it for
 *  the whole app; the choice sticks in localStorage. */
const KEY = 's3scope-path-mode'
export const pathFull = ref(localStorage.getItem(KEY) === 'full')

export function togglePath() {
  pathFull.value = !pathFull.value
  localStorage.setItem(KEY, pathFull.value ? 'full' : 'short')
}

export function displayPath(path) {
  if (!path) return '—'
  const s = String(path)
  return pathFull.value ? s : (s.split('/').filter(Boolean).pop() || s)
}
