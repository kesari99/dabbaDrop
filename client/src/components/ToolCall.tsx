import { cn } from '@/lib/utils'
import type { RefundResult, ToolTrace } from '@/services/chatApi'
import { StatusBadge, toolStatusTone } from './StatusBadge'

type PaymentRow = {
  payment_id: number
  kind: string
  amount_inr: number
  ref_payment_id: number | null
}

const inr = (n: unknown) => (typeof n === 'number' ? `₹${n}` : '—')

const time = (iso: unknown) =>
  typeof iso === 'string'
    ? new Date(iso).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    : '—'

function RefundView({ call }: { call: ToolTrace }) {
  const r = call.result as RefundResult
  const refunds = r.refunds ?? []
  return (
    <div className="space-y-1.5 text-xs">
      <p>{r.customer_reply}</p>
      {refunds.length > 0 && (
        <ul className="font-mono">
          {refunds.map((x) => (
            <li key={x.txn_ref}>
              {x.rule} · {inr(x.amount_inr)} · {x.txn_ref}
            </li>
          ))}
        </ul>
      )}
      {r.request_id != null && (
        <p className="text-muted-foreground">refund request #{r.request_id}</p>
      )}
    </div>
  )
}

function ResultView({ call }: { call: ToolTrace }) {
  const { result } = call

  if (call.tool_name === 'submit_refund_request') return <RefundView call={call} />

  if (call.status !== 'success') {
    return (
      <p className="text-muted-foreground">
        {String(result.message ?? 'No details returned.')}
      </p>
    )
  }

  if (call.tool_name === 'get_payment_details' && Array.isArray(result.payments)) {
    const payments = result.payments as PaymentRow[]
    if (payments.length === 0) {
      return <p className="text-muted-foreground">Lookup worked: no payment records for this order.</p>
    }
    return (
      <table className="w-full text-left text-xs">
        <thead className="text-muted-foreground">
          <tr>
            <th className="py-1 pr-3 font-medium">Payment</th>
            <th className="py-1 pr-3 font-medium">Kind</th>
            <th className="py-1 pr-3 font-medium">Amount</th>
            <th className="py-1 font-medium">Reverses</th>
          </tr>
        </thead>
        <tbody className="font-mono">
          {payments.map((p) => (
            <tr key={p.payment_id} className="border-t">
              <td className="py-1 pr-3">payment:{p.payment_id}</td>
              <td className="py-1 pr-3">{p.kind}</td>
              <td className="py-1 pr-3">{inr(p.amount_inr)}</td>
              <td className="py-1">{p.ref_payment_id ?? '—'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    )
  }

  // get_order_details
  const rows: [string, string][] = [
    ['Order', `order:${String(result.order_id)}`],
    ['Total', inr(result.total_inr)],
    ['Promised', time(result.promised_at)],
    ['Delivered', time(result.delivered_at)],
    ['Note', result.note ? String(result.note) : '—'],
  ]
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-0.5 text-xs">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-muted-foreground">{k}</dt>
          <dd className="font-mono">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

export function ToolCall({ call, step }: { call: ToolTrace; step: number }) {
  const args = Object.entries(call.args)
    .map(([k, v]) => `${k}=${String(v)}`)
    .join(', ')

  return (
    <li
      className={cn(
        'rounded-lg border border-l-4 bg-background/80 p-3',
        toolStatusTone(call.status) === 'success'
          ? 'border-l-emerald-500'
          : toolStatusTone(call.status) === 'danger'
            ? 'border-l-red-500'
            : 'border-l-amber-500',
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className="flex size-5 items-center justify-center rounded-full bg-muted text-xs font-medium text-muted-foreground">
          {step}
        </span>
        <code className="text-xs font-semibold">{call.tool_name}</code>
        <StatusBadge tone={toolStatusTone(call.status)}>{call.status}</StatusBadge>
      </div>
      <p className="mt-1 font-mono text-xs text-muted-foreground">({args})</p>
      <div className="mt-2 text-sm">
        <ResultView call={call} />
      </div>
    </li>
  )
}
