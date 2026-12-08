<template>
  <section class="page invalid-page" data-testid="invalid-address">
    <header class="page-head">
      <div>
        <h2>地址未登记，无法直达业务</h2>
        <p class="page-desc">
          地址 <code class="addr">/{{ moduleKey }}</code> 不属于任何已登记（含已撤下）的业务模块。
          这是地址失效，不是业务接口暂时离线，因此没有加载任何模块数据，也没有发起业务请求。
        </p>
      </div>
    </header>

    <div class="invalid-banner" role="alert">
      <strong>HTTP 404：地址未登记。</strong>
      <p>
        若您来自旧书签，该模块可能已被移除；已撤下模块会进入带交接入口的恢复页，
        而当前地址在系统中没有任何登记记录。
      </p>
    </div>

    <div class="page-actions recovery-actions">
      <RouterLink class="btn primary" to="/source" data-testid="goto-source">前往来源管理</RouterLink>
      <RouterLink class="btn" to="/" data-testid="goto-overview">返回研判台</RouterLink>
    </div>
  </section>
</template>

<script setup lang="ts">
// 纯说明页：不调用任何后端接口，保证针对无效模块的业务请求数为零。
defineProps<{ moduleKey: string }>()
</script>
