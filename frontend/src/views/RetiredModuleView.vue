<template>
  <section class="page retired-page" :data-module="moduleKey" data-testid="retired-recovery">
    <header class="page-head">
      <div>
        <h2>{{ meta.name }}</h2>
        <p class="page-desc">
          该地址属于上一版已停用的业务模块，停用时间 {{ meta.retiredAt }}。原业务不再新建，
          以下为可操作的恢复入口。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn primary" to="/source" data-testid="goto-source">前往来源管理</RouterLink>
        <RouterLink class="btn" to="/" data-testid="back-overview">返回研判台</RouterLink>
      </div>
    </header>

    <div class="retired-banner" role="alert">
      <strong>地址仍可识别，但模块已撤下（HTTP 410：地址失效，区别于接口暂时离线）。</strong>
      <p>{{ meta.recoveryHint }}</p>
    </div>

    <div class="role-bar" data-testid="role-bar">
      <span class="role-label">当前接班身份：</span>
      <button
        v-for="option in roleOptions"
        :key="option.value"
        type="button"
        class="btn"
        :class="{ primary: role === option.value }"
        :data-testid="`role-${option.value}`"
        @click="switchRole(option.value)"
      >
        {{ option.label }}
      </button>
      <span class="role-hint" data-testid="role-hint">{{ roleHint }}</span>
    </div>

    <p v-if="loading" class="state-text" data-testid="retired-loading">正在读取停用前收据…</p>
    <p v-else-if="loadError" class="error-text" data-testid="retired-error">{{ loadError }}</p>

    <template v-else-if="view">
      <section v-if="view" class="retired-section">
        <h3>来源岗（接收岗）状态</h3>
        <p class="state-text" :data-testid="'source-post-state'" :data-online="String(view.source_post.online)">
          <span :class="view.source_post.online ? 'dot online' : 'dot offline'"></span>
          {{ view.source_post.message }}
        </p>
        <div class="page-actions fault-actions">
          <button class="btn ghost" type="button" data-testid="source-offline" @click="toggleSourcePost(true)">
            模拟接收岗离线
          </button>
          <button class="btn ghost" type="button" data-testid="source-online" @click="toggleSourcePost(false)">
            接收岗恢复
          </button>
        </div>
      </section>

      <section class="retired-section">
        <h3>停用前受理收据（只读回查）</h3>
        <div class="table-scroll">
          <table class="data-table" data-testid="receipt-table">
            <thead>
              <tr>
                <th>凭据编号</th>
                <th>名称</th>
                <th>立案时间</th>
                <th>结案状态</th>
                <th>当前保管岗位</th>
                <th>最近交接回执</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="receipt in view.receipts" :key="receipt.id" :data-testid="`receipt-${receipt.id}`">
                <td>{{ receipt.receipt_no }}</td>
                <td>{{ receipt.title }}</td>
                <td>{{ receipt.opened_at }}</td>
                <td :data-testid="`receipt-status-${receipt.id}`">{{ receipt.case_status }}</td>
                <td :data-testid="`receipt-custody-${receipt.id}`">{{ custodyLabel(receipt.custody) }}</td>
                <td>{{ receipt.last_transfer_no ?? '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section class="retired-section">
        <h3>当前身份可签列表</h3>
        <p v-if="!view.can_transfer" class="state-text" data-testid="readonly-note">
          历史只读身份只能查看停用前收据，没有恢复/交接入口。
        </p>
        <p v-else-if="!view.signable_receipts.length" class="state-text" data-testid="no-signable">
          当前身份名下没有可签凭据（同一凭据同一时刻只在一个岗位的可签列表中）。
        </p>
        <div v-else class="signable-list">
          <article
            v-for="receipt in view.signable_receipts"
            :key="receipt.id"
            class="signable-card"
            :data-testid="`signable-${receipt.id}`"
          >
            <div>
              <strong>{{ receipt.receipt_no }} · {{ receipt.title }}</strong>
              <p>{{ receipt.summary }}</p>
            </div>
            <div class="page-actions">
              <button
                v-if="role === 'origin'"
                class="btn"
                type="button"
                :data-testid="`return-${receipt.id}`"
                @click="openTransfer(receipt, 'return_origin')"
              >
                只读回查后交回原岗
              </button>
            </div>
          </article>
        </div>
      </section>

      <section v-if="role === 'source'" class="retired-section">
        <h3>待来源岗接手（接手前不在来源岗可签列表）</h3>
        <p v-if="!view.takeover_candidates.length" class="state-text" data-testid="no-candidate">
          没有仍在原岗等待接手的未结案凭据。
        </p>
        <div v-else class="signable-list">
          <article
            v-for="receipt in view.takeover_candidates"
            :key="receipt.id"
            class="signable-card candidate"
            :data-testid="`candidate-${receipt.id}`"
          >
            <div>
              <strong>{{ receipt.receipt_no }} · {{ receipt.title }}</strong>
              <p>{{ receipt.summary }}</p>
            </div>
            <div class="page-actions">
              <button
                class="btn primary"
                type="button"
                :data-testid="`takeover-${receipt.id}`"
                :disabled="!view.source_post.online"
                :title="view.source_post.online ? '' : '来源岗暂时离线，恢复后可接手'"
                @click="openTransfer(receipt, 'source_takeover')"
              >
                {{ view.source_post.online ? '接手兼容凭据后继续' : '接收岗离线，暂不可接手' }}
              </button>
            </div>
          </article>
        </div>
      </section>

      <section class="retired-section">
        <h3>交接回执（可核查）</h3>
        <div class="table-scroll">
          <table class="data-table" data-testid="audit-table">
            <thead>
              <tr>
                <th>回执编号</th>
                <th>凭据</th>
                <th>动作</th>
                <th>从</th>
                <th>到</th>
                <th>办理人</th>
                <th>办理说明</th>
                <th>时间</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="audit in view.audits" :key="audit.id" :data-testid="`audit-${audit.id}`">
                <td>{{ audit.transfer_no }}</td>
                <td>{{ audit.receipt_no ?? audit.receipt_id }}</td>
                <td>{{ audit.action_label ?? audit.action }}</td>
                <td>{{ audit.from_custody ? custodyLabel(audit.from_custody) : '—' }}</td>
                <td>{{ custodyLabel(audit.to_custody) }}</td>
                <td>{{ audit.operator_name }}（{{ roleLabel(audit.operator_role) }}）</td>
                <td>{{ audit.note }}</td>
                <td>{{ audit.created_at }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>

    <div v-if="transfer.open" class="modal-backdrop" data-testid="transfer-modal">
      <form class="modal" @submit.prevent="submitTransfer">
        <h3>{{ transfer.action === 'source_takeover' ? '来源岗接手兼容凭据' : '只读回查后交回原岗' }}</h3>
        <p class="state-text">凭据：{{ transfer.receipt?.receipt_no }}</p>
        <label class="create-field">
          <span>办理人</span>
          <input v-model="transfer.operatorName" data-testid="transfer-operator" required />
        </label>
        <label class="create-field">
          <span>办理说明（必填，写入交接回执）</span>
          <textarea v-model="transfer.note" data-testid="transfer-note" rows="3" required></textarea>
        </label>
        <p v-if="transfer.error" class="error-text" data-testid="transfer-error">{{ transfer.error }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="transfer.open = false">取消</button>
          <button class="btn primary" type="submit" :disabled="transfer.submitting" data-testid="transfer-submit">
            {{ transfer.submitting ? '提交中…' : '确认交接' }}
          </button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import { ApiError } from '@/api/client'
import {
  loadRetiredView,
  setSourcePostOffline,
  transferRetiredReceipt,
  type OperatorRole,
} from '@/api/backend-service'
import { retiredMeta } from '@/data/modules'
import type { RetiredReceipt, RetiredView } from '@/data/types'

const props = defineProps<{ moduleKey: string }>()
const meta = retiredMeta(props.moduleKey)

const roleOptions: { value: OperatorRole; label: string }[] = [
  { value: 'readonly', label: '历史只读' },
  { value: 'origin', label: '原岗值班员' },
  { value: 'source', label: '来源岗接手人' },
]

const role = ref<OperatorRole>('readonly')
const view = ref<RetiredView | null>(null)
const loading = ref(false)
const loadError = ref('')

const transfer = reactive({
  open: false,
  submitting: false,
  action: 'return_origin' as 'return_origin' | 'source_takeover',
  receipt: null as RetiredReceipt | null,
  note: '',
  operatorName: '',
  error: '',
})

const roleHint = computed(() => {  if (role.value === 'readonly') return '仅可查看停用前收据，不能办理。'
  if (role.value === 'origin') return '可只读回查，并把名下未结案凭据交回原岗封存。'
  return '来源岗在线时可接手兼容凭据继续办理。'
})

function custodyLabel(custody: 'origin' | 'source'): string {
  return custody === 'origin' ? '原岗' : '来源岗'
}

function roleLabel(value: OperatorRole): string {
  return roleOptions.find((item) => item.value === value)?.label ?? value
}

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    view.value = await loadRetiredView(role.value)
  } catch (error) {
    loadError.value = error instanceof Error ? error.message : '停用模块数据读取失败'
  } finally {
    loading.value = false
  }
}

function switchRole(next: OperatorRole) {
  role.value = next
  void load()
}

async function toggleSourcePost(offline: boolean) {
  try {
    await setSourcePostOffline(offline)
    await load()
  } catch (error) {
    loadError.value = error instanceof Error ? error.message : '接收岗状态切换失败'
  }
}

function openTransfer(receipt: RetiredReceipt, action: 'return_origin' | 'source_takeover') {
  transfer.open = true
  transfer.action = action
  transfer.receipt = receipt
  transfer.note = ''
  transfer.operatorName = ''
  transfer.error = ''
}

async function submitTransfer() {
  if (!transfer.receipt) return
  transfer.submitting = true
  transfer.error = ''
  try {
    await transferRetiredReceipt(
      transfer.receipt.id,
      transfer.action,
      role.value,
      transfer.note,
      transfer.operatorName,
    )
    transfer.open = false
    await load()
  } catch (error) {
    // 503=接收岗暂时离线（地址仍有效）；403=权限不足；409=归属冲突。原样展示，不跳页。
    transfer.error =
      error instanceof ApiError
        ? `${error.status === 503 ? '接口暂时离线：' : ''}${error.message}`
        : '交接失败'
  } finally {
    transfer.submitting = false
  }
}

onMounted(load)
</script>
