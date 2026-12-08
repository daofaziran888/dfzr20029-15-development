/** 统一请求封装：拼后端地址、抛网络错误、给页脚留一句可读的说明。 */
const API_BASE = import.meta.env.VITE_API_BASE ?? ''

/** 带 HTTP 状态的业务错误：页面据此区分地址失效(410)与接口离线(503)等故障。 */
export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

export function request(path: string, init?: RequestInit): Promise<Response> {
  const url = path.startsWith('http') ? path : `${API_BASE}${path}`
  return fetch(url, {
    ...init,
    // 合并而非覆盖：保留默认 JSON 头，同时允许调用方追加 X-Operator-Role 等头。
    headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
  }).catch((error: unknown) => {
    const detail = error instanceof Error ? error.message : '请求未送达'
    // 网络层失败（含后端短暂不可达）统一按 503 处理：地址仍有效，可原地重试。
    throw new ApiError(503, `接口请求失败：${detail}`)
  })
}

export async function fetchJson<T>(path: string): Promise<T> {
  const response = await request(path)
  if (!response.ok) {
    throw new ApiError(response.status, `接口返回 ${response.status}，数据未更新`)
  }
  return (await response.json()) as T
}
