export async function api(path, options = {}) {
  const { headers, ...rest } = options
  const res = await fetch(path, {
    ...rest,
    headers: { 'Content-Type': 'application/json', ...(headers || {}) },
  })
  if (!res.ok) {
    let detail = res.statusText
    try { detail = (await res.json()).detail || detail } catch {}
    throw new Error(`${res.status}: ${detail}`)
  }
  return res.json()
}

export const roleTagType = (role) => {
  if (/owner|full control/i.test(role)) return 'danger'
  if (/write|contribute|edit/i.test(role)) return 'warning'
  return 'info'
}

/** Format an ISO UTC timestamp from the API as browser-local time. */
export function fmt(iso, withSeconds = false) {
  if (!iso) return '—'
  const d = new Date(iso)
  if (isNaN(d)) return iso
  const pad = (n) => String(n).padStart(2, '0')
  const base = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ` +
               `${pad(d.getHours())}:${pad(d.getMinutes())}`
  return withSeconds ? base + ':' + pad(d.getSeconds()) : base
}
