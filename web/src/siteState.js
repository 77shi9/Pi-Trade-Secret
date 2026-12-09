import { ref } from 'vue'

/** Globally selected site id. null = not chosen yet (pages should wait).
 *  Populated by the topbar SiteSelector; changes broadcast via
 *  window 'site-changed' CustomEvent. */
export const selectedSite = ref(null)

/** Query params for fetch calls; empty until a site is chosen. */
export function siteParam() {
  return selectedSite.value ? { site: selectedSite.value } : {}
}

export function onSiteChanged(handler) {
  const fn = (e) => handler(e.detail)
  window.addEventListener('site-changed', fn)
  return () => window.removeEventListener('site-changed', fn)
}
