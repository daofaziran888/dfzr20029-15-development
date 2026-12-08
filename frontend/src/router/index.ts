import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import ModuleRouteView from '@/views/ModuleRouteView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // 单段地址统一进入解析层：在用模块挂工作台、已撤下模块挂恢复页、
    // 未登记地址挂无效说明页；三者都保持地址栏不变，不做任何重定向。
    { path: '/:moduleKey', name: 'module', component: ModuleRouteView, props: true },
  ],
  scrollBehavior() {
    return { top: 0 }
  },
})

export default router
