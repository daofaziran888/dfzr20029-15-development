import { ApiError, request } from './client'
import { moduleMeta } from '@/data/modules'
import type { ActionResult, EntryRow, OverviewResult, PageResult, RetiredView } from '@/data/types'

export { moduleMeta }

/** 后端 detail 字段（FastAPI HTTPException 的可读原因）。 */
async function explain(response: Response, fallback: string): Promise<string> {
  try {
    const data = await response.json()
    if (data && typeof data.detail === 'string' && data.detail) return data.detail
  } catch {
    // 非 JSON 响应时回退到通用说明
  }
  return fallback
}

export async function listEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const items: EntryRow[] = []
  for (let page = 1; ; page++) {
    query.set('page', String(page))
    const response = await request(`/api/${key}?${query}`)
    if (!response.ok) {
      // 保留状态码：503=接口暂时离线（可重试），410=地址已失效，404=未登记。
      throw new ApiError(response.status, await explain(response, '业务数据读取失败'))
    }
    const result: PageResult = await response.json()
    items.push(...result.items)
    if (!result.items.length || items.length >= result.total) {
      return { ...result, items, total: items.length }
    }
  }
}

export async function createEntry(
  key: string,
  values: Record<string, string>,
): Promise<ActionResult> {
  const response = await request(`/api/${key}`, {
    method: 'POST',
    body: JSON.stringify({ values }),
  })
  return await response.json()
}

export async function runAction(
  key: string,
  id: number,
  action: string,
): Promise<ActionResult> {
  const response = await request(`/api/${key}/${id}/actions`, {
    method: 'POST',
    body: JSON.stringify({ action }),
  })
  return await response.json()
}

export async function downloadEntries(
  key: string,
  filters: Record<string, string> = {},
): Promise<void> {
  const query = new URLSearchParams(filters).toString()
  const response = await request(`/api/${key}/export?${query}`)
  if (!response.ok) throw new ApiError(response.status, await explain(response, '业务数据导出失败'))
  const url = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = `${key}.csv`
  document.body.appendChild(anchor)
  anchor.click()
  document.body.removeChild(anchor)
  URL.revokeObjectURL(url)
}

export async function loadOverview(): Promise<OverviewResult> {
  const response = await request('/api/overview')
  if (!response.ok) throw new ApiError(response.status, await explain(response, '运营概览读取失败'))
  return await response.json()
}

// ----- 停用模块（/retired-feed）受控入口 -----

export type OperatorRole = 'readonly' | 'origin' | 'source'

function roleHeaders(role: OperatorRole): HeadersInit {
  return { 'X-Operator-Role': role }
}

/** 恢复页只读视图：按接班身份返回停用前收据、可签列表与交接回执。 */
export async function loadRetiredView(role: OperatorRole): Promise<RetiredView> {
  const response = await request('/api/retired/receipts', { headers: roleHeaders(role) })
  if (!response.ok) throw new ApiError(response.status, await explain(response, '停用模块数据读取失败'))
  return await response.json()
}

export async function transferRetiredReceipt(
  receiptId: number,
  action: 'source_takeover' | 'return_origin',
  role: OperatorRole,
  note: string,
  operatorName: string,
): Promise<{ ok: boolean; receipt: RetiredView['receipts'][number]; audit: RetiredView['audits'][number] }> {
  const response = await request(`/api/retired/receipts/${receiptId}/transfer`, {
    method: 'POST',
    headers: roleHeaders(role),
    body: JSON.stringify({ action, note, operator_name: operatorName }),
  })
  if (!response.ok) throw new ApiError(response.status, await explain(response, '交接失败'))
  return await response.json()
}

/** 演练/运维用：让接收岗（来源岗）离线或恢复。 */
export async function setSourcePostOffline(offline: boolean): Promise<{ online: boolean; message: string }> {
  const response = await request('/api/retired/source-post/offline', {
    method: 'POST',
    body: JSON.stringify({ offline }),
  })
  if (!response.ok) throw new ApiError(response.status, await explain(response, '接收岗状态切换失败'))
  return await response.json()
}

/** 演练/运维用：让一个在用业务模块接口短暂中断或恢复。 */
export async function setModuleOffline(key: string, offline: boolean): Promise<void> {
  const response = await request(`/api/_fault/${key}/offline`, {
    method: 'POST',
    body: JSON.stringify({ offline }),
  })
  if (!response.ok) throw new ApiError(response.status, await explain(response, '故障开关切换失败'))
}
