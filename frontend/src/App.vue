<template>
  <div class="app-shell">
    <aside class="app-side">
      <h1 class="app-title">网络舆情智能预警平台</h1>
      <nav class="nav-list" aria-label="业务模块导航">
        <RouterLink
          v-for="item in navItems"
          :key="item.path"
          :to="item.path"
          class="nav-item"
          :class="{ active: isNavActive(item), retired: item.lifecycle === 'retired' }"
          :data-testid="`nav-${item.key || 'overview'}`"
          :data-lifecycle="item.lifecycle"
        >
          <span>{{ item.label }}</span>
          <em v-if="item.lifecycle === 'retired'" class="nav-tag">已撤下</em>
        </RouterLink>
      </nav>
    </aside>
    <main class="app-main">
      <header class="app-head">
        <span class="head-desc">采集多源舆情数据，用本地文本分类模型判断情感倾向与预警等级，低置信度转人工研判。</span>
        <span v-if="routeBadge" class="route-badge" :data-testid="'route-badge'" :data-kind="routeBadge.kind">
          {{ routeBadge.text }}
        </span>
      </header>
      <RouterView :key="$route.path" />
    </main>
  </div>
</template>

<script setup lang="ts">
import { computed, watch } from 'vue'
import { useRoute } from 'vue-router'

import { isNavActive, navigationEntries, navStore, syncRouteState } from '@/data/nav-store'

const route = useRoute()
const navItems = navigationEntries()

syncRouteState(route)
watch(
  () => route.fullPath,
  () => syncRouteState(route),
)

// 地址状态徽标：与地址栏严格相符，撤下/无效地址都有明确说明，不再静默显示原模块。
const routeBadge = computed(() => {
  if (navStore.kind === 'retired') return { kind: 'retired', text: '该地址对应模块已撤下 · 恢复页' }
  if (navStore.kind === 'unknown') return { kind: 'unknown', text: '地址未登记 · 无法直达业务' }
  return null
})
</script>
