const DEFAULT_TIMEOUT_MS = 60000

function formatErrorDetail(payload, fallback) {
  if (!payload) return fallback
  const detail = payload.detail
  if (typeof detail === 'string' && detail.trim()) return detail
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map(item => (typeof item === 'string' ? item : item?.msg || JSON.stringify(item)))
      .join('; ')
  }
  return fallback
}

export async function api(path, options = {}) {
  const { headers, timeoutMs = DEFAULT_TIMEOUT_MS, signal: externalSignal, ...rest } = options
  const controller = new AbortController()
  let timedOut = false
  let timer = null

  const onExternalAbort = () => controller.abort()
  if (externalSignal) {
    if (externalSignal.aborted) controller.abort()
    else externalSignal.addEventListener('abort', onExternalAbort, { once: true })
  }
  if (timeoutMs > 0) {
    timer = setTimeout(() => {
      timedOut = true
      controller.abort()
    }, timeoutMs)
  }

  let res
  try {
    res = await fetch(path, {
      ...rest,
      signal: controller.signal,
      headers: { 'Content-Type': 'application/json', ...(headers || {}) },
    })
  } catch (err) {
    if (timedOut) {
      throw new Error(`请求超时（${Math.round(timeoutMs / 1000)}s），请稍后重试或检查后端服务状态`)
    }
    if (err?.name === 'AbortError') throw err
    throw new Error(`网络请求失败：${err?.message || '请确认后端服务已启动'}`)
  } finally {
    if (timer) clearTimeout(timer)
    if (externalSignal) externalSignal.removeEventListener('abort', onExternalAbort)
  }

  if (!res.ok) {
    let detail = res.statusText || '请求失败'
    try {
      const payload = await res.json()
      detail = formatErrorDetail(payload, detail)
    } catch {
      try {
        const text = (await res.text()).trim()
        if (text) detail = text.slice(0, 300)
      } catch {}
    }
    throw new Error(`${res.status}: ${detail}`)
  }

  if (res.status === 204) return null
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
