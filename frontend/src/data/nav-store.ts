import { computed, reactive, readonly } from 'vue'
import type { RouteLocationNormalizedLoaded } from 'vue-router'

import {
  MODULES,
  RETIRED_MODULES,
  isActiveModule,
  isRegisteredModule,
  isRetiredModule,
  resolveModuleRoute,
} from '@/data/modules'

export type NavEntry = {
  label: string
  path: string
  lifecycle: 'active' | 'retired'
  key: string
}

/**
 * 路由恢复结果的单一事实来源：导航列表、激活态与地址解析都从这里取，
 * 保证「导航状态与地址相符」。无效地址不会被伪装成任何在用模块。
 */
const state = reactive({
  path: '/',
  moduleKey: '' as string,
  kind: 'overview' as 'overview' | 'active' | 'retired' | 'unknown',
})

const navEntries: NavEntry[] = [
  { label: '运营概览', path: '/', lifecycle: 'active', key: '' },
  ...MODULES.map((meta) => ({
    label: meta.name,
    path: `/${meta.key}`,
    lifecycle: 'active' as const,
    key: meta.key,
  })),
  ...RETIRED_MODULES.map((meta) => ({
    label: `${meta.name}（已撤下）`,
    path: `/${meta.key}`,
    lifecycle: 'retired' as const,
    key: meta.key,
  })),
]

export const navStore = readonly(state)

export function navigationEntries(): NavEntry[] {
  return navEntries
}

/** 每次路由变化后同步：导航高亮、撤下标记都以此为准。 */
export function syncRouteState(route: RouteLocationNormalizedLoaded): void {
  state.path = route.path
  if (route.name === 'overview' || route.path === '/') {
    state.kind = 'overview'
    state.moduleKey = ''
    return
  }
  const key = String(route.params.moduleKey ?? route.path.replace(/^\//, ''))
  state.moduleKey = key
  if (isRetiredModule(key)) state.kind = 'retired'
  else if (isActiveModule(key)) state.kind = 'active'
  else if (isRegisteredModule(key)) state.kind = 'retired'
  else state.kind = 'unknown'
}

export function isNavActive(entry: NavEntry): boolean {
  if (entry.path === '/') return state.kind === 'overview'
  return state.moduleKey === entry.key
}

export const currentResolution = computed(() =>
  state.moduleKey ? resolveModuleRoute(state.moduleKey) : null,
)
