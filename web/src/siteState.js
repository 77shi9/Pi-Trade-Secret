import { ref } from 'vue'

/** Globally selected site ('' = all sites). Populated by the topbar site selector. */
export const selectedSite = ref('')

/** Query-string fragment for fetch calls: '?site=...' or ''. */
export function siteQuery() {
  return selectedSite.value ? `site=${encodeURIComponent(selectedSite.value)}` : ''
}

/** Params object for fetch calls. */
export function siteParam() {
  return selectedSite.value ? { site: selectedSite.value } : {}
}
