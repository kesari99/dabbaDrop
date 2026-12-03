// All requests use relative /api paths. In dev, Vite proxies them to FastAPI;
// in production, FastAPI serves this app itself, so no host/port is hardcoded.
const API_BASE = '/api'

export type FindingKind = 'duplicate_charge' | 'no_duplicate' | 'inconclusive'

export type StoppingReason =
  | 'completed'
  | 'needs_more_info'
  | 'lookup_failed'
  | 'llm_call_limit'
  | 'invalid_output'
  | 'verification_failed'
  | 'agent_error'
  | 'refund_issued'
  | 'pending_approval'
  | 'pending_review'
  | 'needs_human'
  | 'refund_declined'

export type Finding = {
  order_id: number | null
  finding: FindingKind
  extra_charge_inr: number | null // null = unknown, which is not the same as 0
  evidence_refs: string[]
  customer_reply: string
}

export type ToolTrace = {
  tool_name: string
  args: Record<string, unknown>
  status: string
  result: Record<string, unknown>
}

// What the refund workflow returned for one submit_refund_request call.
export type RefundResult = {
  status: string // issued | already_issued | pending_approval | pending_review | needs_human | blocked | ...
  customer_reply: string
  request_id?: number | null
  amount_inr?: number | null
  refunds?: { rule: string; amount_inr: number; txn_ref: string }[]
}

export type ChatResponse = {
  role: 'assistant'
  content: string
  finding: Finding
  trace: ToolTrace[]
  stopping_reason: StoppingReason
  error?: string | null // technical cause when the agent itself failed
  refunds?: RefundResult[]
  policy_override_attempt?: boolean
}

export type Customer = { customer_id: number; name: string }

export type ChatMessage = {
  role: 'user' | 'assistant'
  content: string
  response?: ChatResponse // the structured investigation behind an assistant reply
  isError?: boolean
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!res.ok) {
    let detail = ''
    try {
      detail = JSON.stringify((await res.json()).detail ?? '')
    } catch {
      /* body was not JSON */
    }
    throw new Error(`${res.status} ${res.statusText} ${detail}`.trim())
  }
  return res.json() as Promise<T>
}

export function sendMessage(message: string, customerId: number | null) {
  return request<ChatResponse>('/chat', {
    method: 'POST',
    body: JSON.stringify({ message, customer_id: customerId }),
  })
}

export function listCustomers() {
  return request<Customer[]>('/customers')
}

// Demo-only helpers (backend /api/dev/*)
export type ResetVariant = 'seeded' | 'single_charge' | 'daily_limit'

export function resetData(variant: ResetVariant) {
  return request<{ variant: string; rows: Record<string, number> }>('/dev/reset', {
    method: 'POST',
    body: JSON.stringify({ variant }),
  })
}

export function getPaymentOutage() {
  return request<{ payment_lookup_unavailable: boolean }>('/dev/faults')
}

export function setPaymentOutage(enabled: boolean) {
  return request<{ payment_lookup_unavailable: boolean }>('/dev/faults', {
    method: 'POST',
    body: JSON.stringify({ payment_lookup_unavailable: enabled }),
  })
}

// Refund desk (backend /api/refunds and /api/refund-requests)
export type LedgerEntry = {
  refund_id: number
  customer_id: number
  order_id: number
  rule: string
  amount_inr: number
  txn_ref: string
}

export type RefundRequestRow = {
  request_id: number
  customer_id: number
  order_id: number
  status: string
  total_inr: number
  decided_by: string | null
  lines: { rule: string; amount_inr: number }[]
}

export function listLedger() {
  return request<LedgerEntry[]>('/refunds')
}

export function listRefundRequests() {
  return request<RefundRequestRow[]>('/refund-requests')
}

export function decideRequest(requestId: number, decision: 'approve' | 'reject') {
  return request<RefundResult>(`/refund-requests/${requestId}/decision`, {
    method: 'POST',
    body: JSON.stringify({ decision, reviewer_id: 'demo-reviewer' }),
  })
}
