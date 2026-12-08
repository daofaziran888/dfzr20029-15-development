<template>
  <WorkbenchView v-if="resolution.kind === 'active'" :module-key="resolution.key" />
  <RetiredModuleView v-else-if="resolution.kind === 'retired'" :module-key="resolution.key" />
  <InvalidAddressView v-else :module-key="resolution.key" />
</template>

<script setup lang="ts">
import { computed } from 'vue'

import InvalidAddressView from '@/views/InvalidAddressView.vue'
import RetiredModuleView from '@/views/RetiredModuleView.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import { resolveModuleRoute } from '@/data/modules'

const props = defineProps<{ moduleKey: string }>()

/**
 * 单一捕获路由的解析层：按地址实时决定挂载哪个视图，但不改变地址栏，
 * 因此在用模块、已撤下模块、未登记地址都保留原始书签 URL，
 * 浏览器前进/后退与恢复导航天然对得上，也不会把故障一律跳回首页。
 */
const resolution = computed(() => resolveModuleRoute(props.moduleKey))
</script>
