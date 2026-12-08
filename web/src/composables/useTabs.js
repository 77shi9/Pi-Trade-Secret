/** 多标签页状态（Soybean 式）：已访问路由 + 激活页，会话内持久化。 */
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { routes } from '../router'

const HOME = '/dashboard'

const tabs = ref([{ path: HOME, title: '仪表盘', affix: true }])
const active = ref(HOME)

function metaOf(route) {
  const r = routes.find(x => x.path === route.path)
  return r?.meta || { title: route.path }
}

export function useTabs() {
  const route = useRoute()
  const router = useRouter()

  function addTab(route) {
    const meta = metaOf(route)
    if (!tabs.value.find(t => t.path === route.path)) {
      tabs.value.push({ path: route.path, title: meta.title, affix: !!meta.affix })
    }
    active.value = route.path
  }

  function initFromRoute() {
    addTab(route)
  }

  function close(path) {
    const idx = tabs.value.findIndex(t => t.path === path)
    if (idx === -1) return
    const tab = tabs.value[idx]
    if (tab.affix) return
    tabs.value.splice(idx, 1)
    if (active.value === path) {
      const next = tabs.value[Math.max(0, idx - 1)]
      active.value = next.path
      router.push(next.path)
    }
  }

  function closeOthers(path) {
    tabs.value = tabs.value.filter(t => t.affix || t.path === path)
    active.value = path
    router.push(path)
  }

  function go(path) {
    router.push(path)
  }

  return { tabs, active, addTab, initFromRoute, close, closeOthers, go }
}
