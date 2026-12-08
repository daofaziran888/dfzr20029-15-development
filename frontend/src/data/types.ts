/** 工作台的记录、分页结果与操作回执。 */

export type EntryRow = {
  id: number
  status: string
  pending: boolean
  abnormal: boolean
  [field: string]: string | number | boolean
}

/** 模块在路由注册表里的登记状态。 */
export type ModuleLifecycle = 'active' | 'retired'

export type ModuleMeta = {
  key: string
  name: string
  entity: string
  desc: string
  fields: string[]
  statuses: string[]
  actions: string[]
  actionTargets: Record<string, string>
  hold?: { action: string; source: string; match_field: string; source_status: string; message: string } | null
  metrics: string[]
  /** active=已登记可直达；retired=已撤下，书签打开恢复页。 */
  lifecycle?: ModuleLifecycle
  /** 撤下时间与替代去向，仅 retired 模块使用。 */
  retiredAt?: string
  recoveryHint?: string
}

export type PageResult = {
  items: EntryRow[]
  total: number
  page: number
  size: number
}

export type ActionResult = {
  ok: boolean
  message: string
}

export type OverviewResult = {
  cards: { label: string; value: number }[]
  modules: { name: string; created: number; pending: number; abnormal: number }[]
}

/** 停用模块恢复页数据。 */
export type RetiredReceipt = {
  id: number
  receipt_no: string
  title: string
  opened_at: string
  retired_at: string
  case_status: string
  custody: 'origin' | 'source'
  last_transfer_no: string | null
  summary: string
}

export type RetiredAudit = {
  id: number
  transfer_no: string
  receipt_id: number
  receipt_no?: string
  action: string
  action_label?: string
  from_custody: 'origin' | 'source' | null
  to_custody: 'origin' | 'source'
  operator_role: 'readonly' | 'origin' | 'source'
  operator_name: string
  note: string
  created_at: string
}

export type RetiredView = {
  module: string
  status: 'retired'
  role: 'readonly' | 'origin' | 'source'
  role_label: string
  can_transfer: boolean
  source_post: { post: 'source'; online: boolean; message: string }
  receipts: RetiredReceipt[]
  /** 当前在本岗保管、可由本岗签署的未结案凭据（各岗位互斥）。 */
  signable_receipts: RetiredReceipt[]
  /** 仅来源岗：仍在原岗、可接手但接手前不可签的未结案凭据。 */
  takeover_candidates: RetiredReceipt[]
  audits: RetiredAudit[]
}
