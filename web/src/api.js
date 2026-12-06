export async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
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
